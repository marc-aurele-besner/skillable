// Pure rules for detecting a new deployment in an open tab and deciding how to react.
// No DOM, no fetch, no framework: copy this file into the project (adjust the path and
// the constants), and test it with the project's runner (see app-version-core.test.ts).

/** What the version endpoint returns. Extra fields are ignored. */
export type VersionInfo = {
  buildId: string
  /** Build time in ms. 0 when the stack cannot provide it (then never "older"). */
  builtAt: number
  /** Tabs built before this (ms) must reload. null when no force is set. */
  forceBefore: number | null
  /** Optional reason key ("security", "fix", "breaking"); unknown keys are ignored by the UI. */
  message: string | null
}

/** The build the running JavaScript came from (baked in at build time). */
export type ClientBuild = { buildId: string; builtAt: number }

export type ForceReason = "policy" | "age" | "error"

export type UpdateState =
  | { kind: "current" }
  | { kind: "available"; since: number }
  | { kind: "required"; reason: ForceReason; message: string | null }

export const CONFIG = {
  firstCheckDelayMs: 5_000,
  visibleIntervalMs: 60_000,
  eventThrottleMs: 15_000,
  maxStaleMs: 24 * 60 * 60_000,
  snoozeMs: 30 * 60_000,
  silentReloadHiddenMs: 10 * 60_000,
  forcedReloadDelayMs: 3_000,
  busyMaxWaitMs: 2 * 60_000,
  loopGuardMs: 30_000,
} as const

/** Placeholder build id used in dev servers, where the bundle has no real identity. */
export const DEV_BUILD_ID = "dev"

/**
 * Parse an endpoint answer defensively. Returns null for anything unusable,
 * so a proxy error page or an old endpoint never produces a false "update".
 */
export function parseVersionInfo(raw: unknown): VersionInfo | null {
  if (!raw || typeof raw !== "object") return null
  const r = raw as Record<string, unknown>
  if (typeof r.buildId !== "string" || r.buildId.length === 0) return null
  const num = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? v : null)
  return {
    buildId: r.buildId,
    builtAt: num(r.builtAt) ?? 0,
    forceBefore: num(r.forceBefore),
    message: typeof r.message === "string" && r.message ? r.message : null,
  }
}

/**
 * Decide how urgent an update is.
 * `staleSince` is when this tab first saw a newer build (null if never).
 * In dev, where the bundle id is DEV_BUILD_ID, the caller passes the first server
 * answer as `client` instead (see references/client.md).
 */
export function updateState(
  client: ClientBuild,
  server: VersionInfo,
  ctx: { now: number; staleSince: number | null },
): UpdateState {
  if (server.buildId === client.buildId) return { kind: "current" }
  // A slower edge or a rollback in progress answered with an older build: never update backwards.
  // A real rollback is forced through forceBefore instead.
  if (server.builtAt > 0 && client.builtAt > 0 && server.builtAt < client.builtAt) {
    return { kind: "current" }
  }
  if (server.forceBefore !== null && client.builtAt < server.forceBefore) {
    return { kind: "required", reason: "policy", message: server.message }
  }
  const since = ctx.staleSince ?? ctx.now
  if (ctx.now - since > CONFIG.maxStaleMs) {
    return { kind: "required", reason: "age", message: server.message }
  }
  return { kind: "available", since }
}

/**
 * Server side: combine the env lever (ISO date or ms) and the code constant.
 * Returns null when neither is set. An unparsable env value is ignored.
 */
export function resolveForceBefore(env: string | undefined, minClientBuiltAt: number | null): number | null {
  let fromEnv: number | null = null
  if (env && env.trim()) {
    const v = env.trim()
    const n = /^\d+$/.test(v) ? Number(v) : Date.parse(v)
    if (Number.isFinite(n)) fromEnv = n
  }
  const values = [fromEnv, minClientBuiltAt].filter((v): v is number => v !== null && v > 0)
  return values.length ? Math.max(...values) : null
}

/** Server side: only known reason keys reach the client. */
export function resolveMessage(env: string | undefined, known: readonly string[]): string | null {
  const v = env?.trim()
  return v && known.includes(v) ? v : null
}

// ---- Scheduling ----------------------------------------------------------

/** Throttle for event-driven checks (focus, visible, online). */
export function shouldCheckNow(lastCheckAt: number | null, now: number, force = false): boolean {
  if (force) return true
  return lastCheckAt === null || now - lastCheckAt >= CONFIG.eventThrottleMs
}

// ---- Banner snooze -------------------------------------------------------

export function isSnoozed(snoozedUntil: number | null, now: number): boolean {
  return snoozedUntil !== null && now < snoozedUntil
}

export function snoozeUntil(now: number): number {
  return now + CONFIG.snoozeMs
}

// ---- Silent reload on return --------------------------------------------

export type ReturnContext = {
  state: UpdateState
  hiddenAt: number | null
  now: number
  busy: boolean
  dirty: boolean
  mediaPlaying: boolean
}

/** Reload quietly when a stale tab comes back after a long absence and nothing is in progress. */
export function shouldSilentlyReload(c: ReturnContext): boolean {
  if (c.state.kind !== "available") return false
  if (c.hiddenAt === null || c.now - c.hiddenAt < CONFIG.silentReloadHiddenMs) return false
  return !c.busy && !c.dirty && !c.mediaPlaying
}

// ---- Forced reload and busy pages ---------------------------------------

/** While required: wait for busy work, but never longer than busyMaxWaitMs. */
export function canForceReloadNow(busySince: number | null, now: number): boolean {
  return busySince === null || now - busySince >= CONFIG.busyMaxWaitMs
}

// ---- Loop guard ----------------------------------------------------------

export type ReloadMarker = {
  at: number
  trigger: string
  /** Build the server reported when we reloaded. */
  targetBuildId: string | null
  /** 1 = plain reload, 2 = cache-busting reload already tried. */
  attempt: number
  scrollY?: number
}

/** Any automatic reload within loopGuardMs of the previous one is stuck: show the manual state. */
export function isReloadLoop(marker: ReloadMarker | null, now: number): boolean {
  return marker !== null && now - marker.at < CONFIG.loopGuardMs
}

/**
 * After a reload: did it stick? If the page still runs the old build while the server
 * reports the target, the HTML came from a cache. Try one cache-busting reload.
 */
export function afterReload(
  marker: ReloadMarker | null,
  client: ClientBuild,
  server: VersionInfo | null,
): "ok" | "bust-cache" | "give-up" {
  if (!marker || !server) return "ok"
  if (client.buildId === server.buildId) return "ok"
  if (marker.targetBuildId !== server.buildId) return "ok" // another deploy landed; normal flow handles it
  return marker.attempt < 2 ? "bust-cache" : "give-up"
}

export const CACHE_BUST_PARAM = "_v"

/** Same path, query and hash, plus ?_v=<buildId> to bypass cached HTML. */
export function cacheBustUrl(href: string, buildId: string): string {
  const url = new URL(href)
  url.searchParams.set(CACHE_BUST_PARAM, buildId)
  return url.toString()
}

/** Strip ?_v= once the new build runs (use with history.replaceState). Returns null if absent. */
export function stripCacheBust(href: string): string | null {
  const url = new URL(href)
  if (!url.searchParams.has(CACHE_BUST_PARAM)) return null
  url.searchParams.delete(CACHE_BUST_PARAM)
  return url.toString()
}

// ---- Errors caused by an old build --------------------------------------

const STALE_PATTERNS: RegExp[] = [
  /ChunkLoadError/i,
  /Loading (CSS )?chunk [\w-]+ failed/i,
  /Failed to fetch dynamically imported module/i, // Chrome, Vite
  /error loading dynamically imported module/i, // Firefox
  /Importing a module script failed/i, // Safari
  /Unable to preload CSS/i, // Vite
  /Server Action .* was not found on the server/i, // Next.js
  /UnrecognizedActionError/i, // Next.js
  /Failed to find Server Action/i, // Next.js
]

/** True when an error looks like the old build asking for something the new deployment removed. */
export function isStaleDeploymentError(err: unknown): boolean {
  if (!err) return false
  const parts: string[] = []
  if (typeof err === "string") parts.push(err)
  if (typeof err === "object") {
    const e = err as { name?: unknown; message?: unknown; digest?: unknown }
    for (const v of [e.name, e.message, e.digest]) if (typeof v === "string") parts.push(v)
  }
  const text = parts.join(" ")
  return STALE_PATTERNS.some((re) => re.test(text))
}

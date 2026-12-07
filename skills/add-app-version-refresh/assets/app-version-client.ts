// Browser controller for new-version detection. Framework-agnostic: wrap it in a React
// provider, a Vue composable, a Svelte store, or call it from a plain <script type="module">.
// It owns polling, triggers, reloads, the loop guard and the cache-bust fallback; the UI
// (banner, updating screen) only renders `getState()` and calls the methods below.
import {
  CONFIG,
  DEV_BUILD_ID,
  afterReload,
  cacheBustUrl,
  canForceReloadNow,
  isReloadLoop,
  isSnoozed,
  isStaleDeploymentError,
  parseVersionInfo,
  shouldCheckNow,
  shouldSilentlyReload,
  snoozeUntil,
  stripCacheBust,
  updateState,
  type ClientBuild,
  type ReloadMarker,
  type UpdateState,
  type VersionInfo,
} from "./app-version-core"

export type AppVersionEvent =
  | { type: "available"; ageMinutes: number }
  | { type: "snoozed" }
  | { type: "forced"; reason: string }
  | { type: "reloaded"; trigger: string }
  | { type: "stuck" }
  | { type: "bypassed_cache" }

export type AppVersionSnapshot = {
  update: UpdateState
  server: VersionInfo | null
  /** Banner hidden by "Later". */
  snoozed: boolean
  /** A busy page asked not to be reloaded. */
  busy: boolean
  /** An automatic reload would loop: show the manual "Almost there" state. */
  stuck: boolean
  /** Forced reload scheduled at this time (ms), for a countdown. null while waiting on busy work. */
  reloadAt: number | null
}

export type AppVersionOptions = {
  endpoint: string
  client: ClientBuild
  /** True when the page has unsaved input (a dirty form). Silent reloads skip dirty pages. */
  isDirty?: () => boolean
  /** Analytics hook. Keep it fire-and-forget. */
  onEvent?: (e: AppVersionEvent) => void
}

/** Forms listen for this and write their draft before any deployment reload. */
export const SAVING_EVENT = "app-version:saving"
const MARKER_KEY = "app-version:reloaded"
const SNOOZE_KEY = "app-version:snoozed-until"

const store = {
  get<T>(key: string): T | null {
    try {
      const raw = sessionStorage.getItem(key)
      return raw ? (JSON.parse(raw) as T) : null
    } catch {
      return null
    }
  },
  set(key: string, value: unknown) {
    try {
      sessionStorage.setItem(key, JSON.stringify(value))
    } catch {
      /* private mode or quota: the guard degrades to "no marker" */
    }
  },
}

/** For forms: was this page load a deployment reload (so a saved draft should be restored)? */
export function readReloadMarker(maxAgeMs = 60_000): ReloadMarker | null {
  const m = store.get<ReloadMarker>(MARKER_KEY)
  return m && Date.now() - m.at < maxAgeMs ? m : null
}

function anyMediaPlaying(): boolean {
  return Array.from(document.querySelectorAll("video, audio")).some(
    (el) => !(el as HTMLMediaElement).paused && !(el as HTMLMediaElement).ended,
  )
}

export function createAppVersion(opts: AppVersionOptions) {
  const isDev = opts.client.buildId === DEV_BUILD_ID
  let baseline: ClientBuild | null = isDev ? null : opts.client
  let staleSince: number | null = null
  let lastCheckAt: number | null = null
  let hiddenAt: number | null = document.visibilityState === "hidden" ? Date.now() : null
  let busySince: number | null = null
  const busyTokens = new Set<symbol>()
  let errorForced = false
  let announced = false
  let interval: ReturnType<typeof setInterval> | undefined
  let forceTimer: ReturnType<typeof setTimeout> | undefined
  let firstTimer: ReturnType<typeof setTimeout> | undefined
  let inFlight: Promise<void> | null = null
  const startupMarker = readReloadMarker()
  let afterReloadChecked = false
  const listeners = new Set<() => void>()

  let snap: AppVersionSnapshot = {
    update: { kind: "current" },
    server: null,
    snoozed: isSnoozed(store.get<number>(SNOOZE_KEY), Date.now()),
    busy: false,
    stuck: false,
    reloadAt: null,
  }

  const emit = (e: AppVersionEvent) => {
    try {
      opts.onEvent?.(e)
    } catch {
      /* analytics must never break the page */
    }
  }
  const setSnap = (patch: Partial<AppVersionSnapshot>) => {
    snap = { ...snap, ...patch }
    listeners.forEach((l) => l())
  }

  function reload(trigger: string, opt: { automatic: boolean; url?: string; attempt?: number } = { automatic: false }) {
    const now = Date.now()
    if (opt.automatic && isReloadLoop(store.get<ReloadMarker>(MARKER_KEY), now)) {
      setSnap({ stuck: true, reloadAt: null })
      emit({ type: "stuck" })
      return
    }
    window.dispatchEvent(new CustomEvent(SAVING_EVENT, { detail: { trigger } }))
    store.set(MARKER_KEY, {
      at: now,
      trigger,
      targetBuildId: snap.server?.buildId ?? null,
      attempt: opt.attempt ?? 1,
      scrollY: window.scrollY,
    } satisfies ReloadMarker)
    emit({ type: "reloaded", trigger })
    // Let synchronous draft writers finish before navigating away.
    setTimeout(() => (opt.url ? window.location.assign(opt.url) : window.location.reload()), 0)
  }

  function scheduleForcedReload() {
    clearTimeout(forceTimer)
    const now = Date.now()
    if (!canForceReloadNow(busySince, now)) {
      setSnap({ reloadAt: null })
      // Re-evaluate when the busy window expires; endBusy() also re-runs this.
      forceTimer = setTimeout(scheduleForcedReload, CONFIG.busyMaxWaitMs - (now - (busySince ?? now)))
      return
    }
    const at = now + CONFIG.forcedReloadDelayMs
    setSnap({ reloadAt: at })
    forceTimer = setTimeout(() => reload("forced", { automatic: true }), CONFIG.forcedReloadDelayMs)
  }

  function apply(server: VersionInfo) {
    const now = Date.now()
    if (!baseline) baseline = { buildId: server.buildId, builtAt: server.builtAt } // dev: first answer
    let next = updateState(baseline, server, { now, staleSince })
    if (errorForced && next.kind !== "current") next = { kind: "required", reason: "error", message: server.message }
    if (next.kind !== "current" && staleSince === null) {
      staleSince = now
      navigator.serviceWorker?.getRegistration().then((r) => r?.update()).catch(() => {})
    }
    const prev = snap.update.kind
    setSnap({ update: next, server })
    if (next.kind === "available" && !announced) {
      announced = true
      emit({ type: "available", ageMinutes: Math.round((now - (staleSince ?? now)) / 60_000) })
    }
    if (next.kind === "required" && prev !== "required") {
      emit({ type: "forced", reason: next.reason })
      scheduleForcedReload()
    }
  }

  async function check(force = false): Promise<void> {
    const now = Date.now()
    if (!shouldCheckNow(lastCheckAt, now, force)) return
    if (inFlight) return inFlight
    lastCheckAt = now
    inFlight = (async () => {
      try {
        const sep = opts.endpoint.includes("?") ? "&" : "?"
        const res = await fetch(`${opts.endpoint}${sep}t=${now}`, { cache: "no-store", credentials: "omit" })
        if (!res.ok) return
        const server = parseVersionInfo(await res.json())
        if (!server) return
        if (!afterReloadChecked) {
          afterReloadChecked = true
          const verdict = afterReload(startupMarker, opts.client, server)
          if (verdict === "bust-cache") {
            emit({ type: "bypassed_cache" })
            reload("cache-bust", { automatic: false, attempt: 2, url: cacheBustUrl(location.href, server.buildId) })
            return
          }
        }
        apply(server)
      } catch {
        /* offline or blocked: never a false positive */
      } finally {
        inFlight = null
      }
    })()
    return inFlight
  }

  const onVisibility = () => {
    if (document.visibilityState === "hidden") {
      hiddenAt = Date.now()
      clearInterval(interval)
      interval = undefined
      return
    }
    const ctx = {
      state: snap.update,
      hiddenAt,
      now: Date.now(),
      busy: busyTokens.size > 0,
      dirty: opts.isDirty?.() ?? false,
      mediaPlaying: anyMediaPlaying(),
    }
    hiddenAt = null
    if (shouldSilentlyReload(ctx)) return reload("return", { automatic: true })
    void check()
    interval ??= setInterval(() => void check(true), CONFIG.visibleIntervalMs)
  }
  const onFocusOrOnline = () => void check()

  function restoreAfterReload() {
    const href = stripCacheBust(location.href)
    if (href) history.replaceState(history.state, "", href)
    const m = readReloadMarker()
    if (m?.scrollY) requestAnimationFrame(() => window.scrollTo(0, m.scrollY ?? 0))
  }

  return {
    start() {
      restoreAfterReload()
      const until = store.get<number>(SNOOZE_KEY)
      if (snap.snoozed && until) setTimeout(() => setSnap({ snoozed: false }), until - Date.now())
      document.addEventListener("visibilitychange", onVisibility)
      window.addEventListener("focus", onFocusOrOnline)
      window.addEventListener("online", onFocusOrOnline)
      firstTimer = setTimeout(() => void check(true), CONFIG.firstCheckDelayMs)
      if (document.visibilityState === "visible") {
        interval = setInterval(() => void check(true), CONFIG.visibleIntervalMs)
      }
    },
    stop() {
      document.removeEventListener("visibilitychange", onVisibility)
      window.removeEventListener("focus", onFocusOrOnline)
      window.removeEventListener("online", onFocusOrOnline)
      clearTimeout(firstTimer)
      clearTimeout(forceTimer)
      clearInterval(interval)
      interval = undefined
    },
    subscribe(listener: () => void) {
      listeners.add(listener)
      return () => void listeners.delete(listener)
    },
    getState: () => snap,
    /** Banner "Refresh", updating screen "Reload now", "Almost there" button. */
    reloadNow: (trigger = "banner") => reload(trigger, { automatic: false }),
    /** Banner "Later". Never escalates to forced; only the policy does. */
    snooze() {
      store.set(SNOOZE_KEY, snoozeUntil(Date.now()))
      setSnap({ snoozed: true })
      emit({ type: "snoozed" })
      setTimeout(() => setSnap({ snoozed: false }), CONFIG.snoozeMs)
    },
    /** Uploads, recordings, playback: hold while busy, call the returned function when done. */
    beginBusy(): () => void {
      const token = Symbol("busy")
      busyTokens.add(token)
      busySince ??= Date.now()
      setSnap({ busy: true })
      return () => {
        busyTokens.delete(token)
        if (busyTokens.size === 0) {
          busySince = null
          setSnap({ busy: false })
          if (snap.update.kind === "required" && !snap.stuck) scheduleForcedReload()
        }
      }
    },
    /** From error boundaries, window error/unhandledrejection, and action call sites. */
    async reportError(err: unknown): Promise<boolean> {
      if (!isStaleDeploymentError(err)) return false
      // No reload on the error alone: a flaky network produces the same messages.
      errorForced = true
      await check(true)
      if (snap.update.kind === "current") errorForced = false
      return snap.update.kind === "required"
    },
    checkNow: () => check(true),
  }
}

export type AppVersion = ReturnType<typeof createAppVersion>

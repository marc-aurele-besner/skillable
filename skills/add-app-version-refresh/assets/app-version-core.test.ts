// Runs as-is with `bun test`. For Vitest or Jest, change the import line to
// `import { describe, expect, it } from "vitest"` (or drop it with Jest globals).
import { describe, expect, it } from "bun:test"
import {
  CONFIG,
  afterReload,
  cacheBustUrl,
  canForceReloadNow,
  isReloadLoop,
  isSnoozed,
  isStaleDeploymentError,
  parseVersionInfo,
  resolveForceBefore,
  resolveMessage,
  shouldCheckNow,
  shouldSilentlyReload,
  snoozeUntil,
  stripCacheBust,
  updateState,
  type VersionInfo,
} from "./app-version-core"

const client = { buildId: "a", builtAt: 1_000 }
const server = (o: Partial<VersionInfo> = {}): VersionInfo => ({
  buildId: "b",
  builtAt: 2_000,
  forceBefore: null,
  message: null,
  ...o,
})
const now = 10_000_000

describe("updateState", () => {
  it("is current on the same build", () => {
    expect(updateState(client, server({ buildId: "a" }), { now, staleSince: null }).kind).toBe("current")
  })
  it("offers a newer build", () => {
    expect(updateState(client, server(), { now, staleSince: null })).toEqual({ kind: "available", since: now })
  })
  it("never updates backwards", () => {
    expect(updateState(client, server({ builtAt: 500 }), { now, staleSince: null }).kind).toBe("current")
  })
  it("treats a missing build time as unknown, not older", () => {
    expect(updateState(client, server({ builtAt: 0 }), { now, staleSince: null }).kind).toBe("available")
  })
  it("forces by policy", () => {
    const s = updateState(client, server({ forceBefore: 1_500, message: "security" }), { now, staleSince: null })
    expect(s).toEqual({ kind: "required", reason: "policy", message: "security" })
  })
  it("does not force a client built after forceBefore", () => {
    expect(updateState(client, server({ forceBefore: 900 }), { now, staleSince: null }).kind).toBe("available")
  })
  it("forces after 24 h stale", () => {
    const staleSince = now - CONFIG.maxStaleMs - 1
    expect(updateState(client, server(), { now, staleSince }).kind).toBe("required")
  })
  it("keeps the first stale time", () => {
    expect(updateState(client, server(), { now, staleSince: now - 5 })).toEqual({ kind: "available", since: now - 5 })
  })
})

describe("parseVersionInfo", () => {
  it("accepts the legacy { buildId } shape", () => {
    expect(parseVersionInfo({ buildId: "x" })).toEqual({ buildId: "x", builtAt: 0, forceBefore: null, message: null })
  })
  it("rejects junk", () => {
    expect(parseVersionInfo(null)).toBeNull()
    expect(parseVersionInfo("<html>")).toBeNull()
    expect(parseVersionInfo({ buildId: "" })).toBeNull()
  })
})

describe("server levers", () => {
  it("takes the max of env and constant", () => {
    expect(resolveForceBefore("5000", 3000)).toBe(5000)
    expect(resolveForceBefore("2026-01-01T00:00:00Z", null)).toBe(Date.parse("2026-01-01T00:00:00Z"))
    expect(resolveForceBefore(undefined, 3000)).toBe(3000)
    expect(resolveForceBefore("garbage", null)).toBeNull()
    expect(resolveForceBefore("", null)).toBeNull()
  })
  it("passes only known message keys", () => {
    expect(resolveMessage("security", ["security", "fix"])).toBe("security")
    expect(resolveMessage("<script>", ["security"])).toBeNull()
  })
})

describe("scheduling and snooze", () => {
  it("throttles event checks", () => {
    expect(shouldCheckNow(null, now)).toBe(true)
    expect(shouldCheckNow(now - 1_000, now)).toBe(false)
    expect(shouldCheckNow(now - CONFIG.eventThrottleMs, now)).toBe(true)
    expect(shouldCheckNow(now - 1_000, now, true)).toBe(true)
  })
  it("snoozes for 30 minutes", () => {
    const until = snoozeUntil(now)
    expect(isSnoozed(until, now + 1)).toBe(true)
    expect(isSnoozed(until, until)).toBe(false)
    expect(isSnoozed(null, now)).toBe(false)
  })
})

describe("silent reload", () => {
  const base = {
    state: { kind: "available", since: 0 } as const,
    hiddenAt: now - CONFIG.silentReloadHiddenMs,
    now,
    busy: false,
    dirty: false,
    mediaPlaying: false,
  }
  it("reloads a long-hidden idle tab", () => expect(shouldSilentlyReload(base)).toBe(true))
  it("not after a short switch", () => expect(shouldSilentlyReload({ ...base, hiddenAt: now - 1_000 })).toBe(false))
  it("not when busy, dirty or playing", () => {
    expect(shouldSilentlyReload({ ...base, busy: true })).toBe(false)
    expect(shouldSilentlyReload({ ...base, dirty: true })).toBe(false)
    expect(shouldSilentlyReload({ ...base, mediaPlaying: true })).toBe(false)
  })
  it("not when current", () => expect(shouldSilentlyReload({ ...base, state: { kind: "current" } })).toBe(false))
})

describe("forced reload, loop guard, cache bust", () => {
  it("waits for busy work at most 2 minutes", () => {
    expect(canForceReloadNow(null, now)).toBe(true)
    expect(canForceReloadNow(now - 1_000, now)).toBe(false)
    expect(canForceReloadNow(now - CONFIG.busyMaxWaitMs, now)).toBe(true)
  })
  it("detects a reload loop within 30 s", () => {
    expect(isReloadLoop(null, now)).toBe(false)
    expect(isReloadLoop({ at: now - 1_000, trigger: "forced", targetBuildId: "b", attempt: 1 }, now)).toBe(true)
    expect(isReloadLoop({ at: now - CONFIG.loopGuardMs, trigger: "forced", targetBuildId: "b", attempt: 1 }, now)).toBe(false)
  })
  it("busts the cache once when old HTML came back", () => {
    const m = { at: now, trigger: "banner", targetBuildId: "b", attempt: 1 }
    expect(afterReload(m, client, server())).toBe("bust-cache")
    expect(afterReload({ ...m, attempt: 2 }, client, server())).toBe("give-up")
    expect(afterReload(m, { buildId: "b", builtAt: 2_000 }, server())).toBe("ok")
    expect(afterReload(m, client, server({ buildId: "c" }))).toBe("ok")
    expect(afterReload(null, client, server())).toBe("ok")
  })
  it("builds and strips the cache-bust URL, keeping query and hash", () => {
    const busted = cacheBustUrl("https://x.test/a/b?q=1#top", "b")
    expect(busted).toBe("https://x.test/a/b?q=1&_v=b#top")
    expect(stripCacheBust(busted)).toBe("https://x.test/a/b?q=1#top")
    expect(stripCacheBust("https://x.test/a")).toBeNull()
  })
})

describe("isStaleDeploymentError", () => {
  it("matches stale-build errors across bundlers and browsers", () => {
    expect(isStaleDeploymentError({ name: "ChunkLoadError", message: "Loading chunk 42 failed." })).toBe(true)
    expect(isStaleDeploymentError(new TypeError("Failed to fetch dynamically imported module: https://x/a.js"))).toBe(true)
    expect(isStaleDeploymentError(new TypeError("error loading dynamically imported module"))).toBe(true)
    expect(isStaleDeploymentError(new TypeError("Importing a module script failed."))).toBe(true)
    expect(isStaleDeploymentError(new Error('Server Action "abc" was not found on the server.'))).toBe(true)
  })
  it("ignores ordinary errors", () => {
    expect(isStaleDeploymentError(new Error("Cannot read properties of undefined"))).toBe(false)
    expect(isStaleDeploymentError(new TypeError("Failed to fetch"))).toBe(false)
    expect(isStaleDeploymentError(null)).toBe(false)
  })
})

# Stack recipes

Where the version identity comes from, where the version endpoint lives, what the framework already does on a new deploy, and where to hook stale-build errors. Check the installed version before relying on an API (`npm ls <pkg>` or the lockfile): these change between majors.

## Contents

- [Build identity by host](#build-identity-by-host)
- [Next.js](#nextjs)
- [Vite SPA (React, Vue, Svelte, Solid, Preact)](#vite-spa)
- [SvelteKit](#sveltekit)
- [Nuxt](#nuxt)
- [Remix and React Router 7](#remix-and-react-router-7)
- [Astro](#astro)
- [Angular](#angular)
- [Gatsby](#gatsby)
- [Plain static site or no build step](#plain-static-site-or-no-build-step)
- [Server-rendered apps (Rails, Django, Laravel, Phoenix, Express templates)](#server-rendered-apps)
- [Adapters: wiring the controller into a UI framework](#adapters)

## Build identity by host

Prefer the host's deploy ID (traceable in its UI), then the commit SHA, then a random UUID for local builds. Compute it **once** per build and feed the same value to the client bundle and the server.

| Host | Variable (build time unless noted) |
|------|-----------------------------------|
| Netlify | `DEPLOY_ID`, `COMMIT_REF` |
| Vercel | `VERCEL_DEPLOYMENT_ID`, `VERCEL_GIT_COMMIT_SHA` |
| Cloudflare Pages | `CF_PAGES_COMMIT_SHA` |
| Render | `RENDER_GIT_COMMIT` |
| Railway | `RAILWAY_DEPLOYMENT_ID`, `RAILWAY_GIT_COMMIT_SHA` |
| Fly.io | `FLY_IMAGE_REF` (runtime only: use a build arg instead) |
| AWS Amplify | `AWS_COMMIT_ID` |
| Heroku | `SOURCE_VERSION` |
| GitHub Actions / any CI | `GITHUB_SHA` or `git rev-parse HEAD` passed as a build arg |
| Docker | `ARG BUILD_ID` + `ENV BUILD_ID=$BUILD_ID`, set by CI |

A commit SHA is not unique per deploy when the same commit is redeployed (env change). That is fine: same code, nothing to refresh. `builtAt` is `Date.now()` at build time.

**Two runtimes, one identity.** With serverless or edge functions, the endpoint must report the build that serves *new page loads*, which is the build that produced the function. Bake the ID into the function at build time (env inlining or a generated module); do not read a runtime env var that may differ between functions.

**Static hosting.** The endpoint is a file emitted by the build (`/version.json`), served with `Cache-Control: no-cache` (add a header rule on the host: `_headers` on Netlify and Cloudflare Pages, `vercel.json` `headers`, nginx `location = /version.json`). The force levers then come from build-time env and need a redeploy, which is how they work everywhere anyway.

## Next.js

**Already done by Next.** On every client navigation, `router.refresh()` and Server Action response, the router compares the server's build or deployment ID with its own and does a **hard navigation** on mismatch. A visitor who clicks around lands on the new build. The gap is the visitor who stays on one page. Before changing config, read the installed version's `deploymentId` page (recent versions ship their docs under `node_modules/next/dist/docs/`; otherwise the online docs for that major).

```ts
// next.config.ts
import { randomUUID } from "node:crypto"
const buildId = process.env.NEXT_DEPLOYMENT_ID || process.env.DEPLOY_ID || process.env.VERCEL_DEPLOYMENT_ID || randomUUID()
const builtAt = Date.now()

export default {
  generateBuildId: () => buildId,
  env: { NEXT_PUBLIC_BUILD_ID: buildId, NEXT_PUBLIC_BUILT_AT: String(builtAt) },
  // deploymentId: buildId, // optional: ?dpl= on assets + x-deployment-id header. Needed for Vercel skew protection; try on a preview first elsewhere.
}
```

`next dev` gives a new build per start; use `NEXT_PUBLIC_BUILD_ID ?? "dev"` on the client so dev falls back to first-answer comparison.

Endpoint `app/api/build-id/route.ts` (or `app/api/version/route.ts`):

```ts
import { resolveForceBefore, resolveMessage } from "@/lib/app-version/core"
export const dynamic = "force-dynamic"
const MIN_CLIENT_BUILT_AT: number | null = null // bump with a change that breaks old clients
export function GET() {
  return Response.json(
    {
      buildId: process.env.NEXT_PUBLIC_BUILD_ID,
      builtAt: Number(process.env.NEXT_PUBLIC_BUILT_AT),
      forceBefore: resolveForceBefore(process.env.FORCE_REFRESH_BEFORE, MIN_CLIENT_BUILT_AT),
      message: resolveMessage(process.env.FORCE_REFRESH_MESSAGE, ["security", "fix", "breaking"]),
    },
    { headers: { "Cache-Control": "no-store" } },
  )
}
```

`FORCE_REFRESH_BEFORE` is read at request time on Node and most serverless hosts, but some hosts inline env at build: then it takes a redeploy, which the lever already assumes.

Stale errors: `app/error.tsx`, every nested `error.tsx`, and **`app/global-error.tsx`** (renders its own `<html><body>`, sits outside i18n providers: give it a tiny inline message lookup). Server Actions called in `try/catch` go through `handleActionError(err)`. Missing actions show as `Server Action "…" was not found on the server` / `UnrecognizedActionError`.

Pages Router: same `generateBuildId`, endpoint in `pages/api/build-id.ts`, boundary in `pages/_error.tsx` plus a class `ErrorBoundary` in `_app.tsx`.

## Vite SPA

No built-in detection. Vite fires `vite:preloadError` on `window` when a dynamic import or its CSS fails to load: listen for it, call `event.preventDefault()` only after handing it to `reportError`.

Identity and endpoint with a tiny inline plugin in `vite.config.ts`:

```ts
const buildId = process.env.DEPLOY_ID || process.env.GITHUB_SHA || crypto.randomUUID()
const builtAt = Date.now()
export default defineConfig({
  define: { __BUILD_ID__: JSON.stringify(buildId), __BUILT_AT__: String(builtAt) },
  plugins: [{
    name: "version-json",
    apply: "build",
    generateBundle() {
      this.emitFile({ type: "asset", fileName: "version.json", source: JSON.stringify({ buildId, builtAt, forceBefore: resolveForceBefore(process.env.FORCE_REFRESH_BEFORE, null), message: null }) })
    },
  }],
})
```

Declare `__BUILD_ID__` / `__BUILT_AT__` in `vite-env.d.ts`. In `vite dev`, `__BUILD_ID__` is the dev server's value and `version.json` does not exist: guard with `import.meta.env.DEV` and skip the watcher (HMR already reloads).

With `vite-plugin-pwa`: its `registerType: "prompt"` / `onNeedRefresh` is a second update prompt. Pick one: either drive the banner from this controller and call `updateSW(true)` on Refresh, or keep the plugin prompt and skip the banner here. Never show two.

## SvelteKit

**Already done by SvelteKit.** It emits `/_app/version.json` and exposes `updated` (`$app/state` in Svelte 5, `$app/stores` before). With `kit.version.pollInterval` set, it polls and sets `updated.current` (or `$updated`); when updated, client navigations fall back to full-page loads.

Use it instead of a new endpoint for detection:

- `svelte.config.js`: `kit.version = { name: process.env.DEPLOY_ID ?? Date.now().toString(), pollInterval: 0 }` and call `updated.check()` from the controller's schedule (visibility-aware), or set `pollInterval: 60000` and accept hidden-tab polling.
- For `builtAt` / `forceBefore`, add `src/routes/api/version/+server.ts` (with `export const prerender = false`) and point the controller there; or, for static adapters, emit `static/version.json`-style output from a build script.
- Stale errors: `src/hooks.client.ts` `handleError`, `+error.svelte`.

## Nuxt

**Already done by Nuxt (3.8+).** With the app manifest enabled (default), Nuxt checks `/_nuxt/builds/latest.json` (`experimental.checkOutdatedBuildInterval`, default one hour) and fires the `app:manifest:update` hook. On chunk errors during navigation, `experimental.emitRouteChunkError: "automatic"` (default) reloads on the next navigation.

- Detection: in a client plugin, listen to `app:manifest:update` and also drive checks from visibility and focus with this controller against a server route `server/api/version.get.ts` (identity from `useRuntimeConfig().public.buildId` set in `nuxt.config.ts`).
- Stale errors: `app:chunkError` hook, `vueApp.config.errorHandler`, `error.vue`.

## Remix and React Router 7

React Router 7 with lazy route discovery fetches `/__manifest?version=…` and hard-reloads on a version mismatch during navigation (check the installed version). Remix v2 has no built-in check.

- Identity: `define` in `vite.config.ts` as in the Vite section; endpoint as a resource route `app/routes/api.version.ts` with a `loader` returning the JSON and `Cache-Control: no-store`.
- Stale errors: root `ErrorBoundary` in `app/root.tsx` (it renders its own document when the layout fails), and `clientAction` / fetcher error handling for actions.

## Astro

Static by default, no detection. Emit `version.json` from an integration (`astro:build:done` writes `dist/version.json`) or add `src/pages/api/version.json.ts` with `export const prerender = false` on an SSR adapter. Inject identity with `vite.define` in `astro.config.mjs`. Mount the controller from a `<script>` in the base layout. With `<ClientRouter />` (view transitions), soft navigations skip a reload: call `checkNow()` on `astro:page-load`, and if the state is not current, let the next navigation be a full load by setting `data-astro-reload` on links or calling `location.assign`.

## Angular

With `@angular/service-worker`, `SwUpdate.versionUpdates` emits `VERSION_READY` when a new app version is downloaded, and `SwUpdate.unrecoverable` when the old version cannot be served. Use them as the detection signal: `VERSION_READY` → `available`, `unrecoverable` → `required` (`error`), and `swUpdate.activateUpdate().then(() => location.reload())` for Refresh. `swUpdate.checkForUpdate()` replaces the fetch on the controller's schedule. Without the service worker, use the generic endpoint (`src/version.json` listed in `angular.json` assets, written by a prebuild script). Stale errors: a custom `ErrorHandler`.

## Gatsby

**Already done by Gatsby.** It compares `app-data.json` `webpackCompilationHash` on route changes and does a full reload on mismatch. Add the controller for one-page visitors, with `static/version.json` written in `onPostBuild` (`gatsby-node.js`). Stale errors: `onRouteUpdate` and a root error boundary in `wrapRootElement`.

## Plain static site or no build step

No bundle to bake an ID into. Two options:

1. **Content fingerprint.** The server (or a build script) hashes the shipped files (`index.html`, `css/`, `js/`) into `buildId` and serves `{ buildId, builtAt, forceBefore }` from `/version`. The page reads its own `buildId` from a `<meta name="app-version">` written by the same script, or treats the first answer as baseline (the dev rule) when it cannot.
2. **Epoch number.** An `APP_EPOCH` integer in the served config: bump it to force. `forceBefore` becomes "epoch greater than the page's epoch".

Load `app-version-client.ts` compiled to plain JS (`bun build assets/app-version-client.ts --outfile js/app-version.js`, or hand-port: it has no dependencies).

## Server-rendered apps

Rails, Django, Laravel, Phoenix and template-rendered Express apps reload HTML on every click, so most visitors pick up a deploy for free. The gap is long-lived pages (Hotwire/Turbo, htmx, LiveView, an SPA island):

- Identity: the asset digest or release SHA (`Rails.application.config.assets_version`, Laravel `mix-manifest`/Vite `manifest.json` hash, `RELEASE_SHA` env). Render it into `<meta name="app-version" content="…">` and return the same from `/version`.
- Turbo: `<meta name="turbo-visit-control" content="reload">` and `data-turbo-track="reload"` on asset tags already force a full load when assets change; add the controller for one-page visitors.
- htmx: an `htmx:responseError` / `HX-Refresh: true` response header from the server when the request's version header is older.
- LiveView: Phoenix reconnects and remounts; static asset changes are flagged by `phx-track-static`, with `socket` `static_changed?/1` to prompt a reload.

## Adapters

The controller exposes `subscribe` / `getState`, so each framework needs only a thin wrapper. Create one instance per page (module singleton), start it on mount in the root layout, and never during SSR.

**React** (`useSyncExternalStore`):

```tsx
const AppVersionContext = createContext<AppVersion | null>(null)
export function AppVersionProvider({ children }: { children: ReactNode }) {
  const [av] = useState(() => (typeof window === "undefined" ? null : createAppVersion({ endpoint: "/api/build-id", client: CLIENT_BUILD, onEvent: track })))
  useEffect(() => { av?.start(); return () => av?.stop() }, [av])
  return <AppVersionContext.Provider value={av}>{children}<UpdateBanner /><UpdatingScreen /></AppVersionContext.Provider>
}
export function useAppVersion() {
  const av = useContext(AppVersionContext)
  const state = useSyncExternalStore(av?.subscribe ?? noopSubscribe, () => av?.getState() ?? IDLE, () => IDLE)
  return { state, av }
}
export function useAppUpdateBusy(busy: boolean) {
  const av = useContext(AppVersionContext)
  useEffect(() => (busy && av ? av.beginBusy() : undefined), [busy, av])
}
```

**Vue / Nuxt**: a composable with `shallowRef(av.getState())` updated in `av.subscribe`, created in a client-only plugin and `provide`d.

**Svelte**: `readable(av.getState(), (set) => av.subscribe(() => set(av.getState())))`.

**Vanilla**: `av.subscribe(render)` where `render` toggles the banner and overlay elements.

# UI, copy, state preservation, analytics

Build every piece with the project's own design system: its tokens, button component, toast or card primitive, and i18n. The specs below are the behavior; the look comes from the repo.

## Contents

- [Update banner (ask)](#update-banner-ask)
- [Updating screen (force)](#updating-screen-force)
- [Error boundaries](#error-boundaries)
- [Copy](#copy)
- [Keeping what the visitor did](#keeping-what-the-visitor-did)
- [Analytics events](#analytics-events)

## Update banner (ask)

Shown when `state.update.kind === "available"`, not `snoozed`, not `busy`.

- Placement: desktop, a small card bottom-right (or wherever the repo shows toasts); phone, a full-width bar above any bottom navigation, inside the safe area, with the side gutter the app uses.
- Content: title, one-line body, **Refresh** (primary) and **Later** (ghost or secondary).
- Accessibility: `role="status"` and `aria-live="polite"`. It never steals focus, never traps it, and is reachable by Tab. Buttons are real `<button>`s with at least 44 px touch targets.
- **Refresh** → `reloadNow("banner")`.
- **Later** → `snooze()`: hidden for 30 minutes (sessionStorage), then back. Dismissing never escalates to forced; only the policy does.
- No animation beyond a short fade/slide; respect `prefers-reduced-motion`.
- If the repo already has a toast system, use it with a persistent (no auto-dismiss) toast instead of a new component.

## Updating screen (force)

Shown when `state.update.kind === "required"` or `state.stuck`. One component, also used by the error boundaries for stale-build errors.

1. Full-screen overlay above everything (`position: fixed; inset: 0`, the app's top z-index, the page background color). The rest of the page gets `inert` (or `aria-hidden` plus a focus trap where `inert` is unsupported). Focus moves to the heading.
2. Title and body: "Updating to the latest version". When `server.message` is a known key (`security`, `fix`, `breaking`), show the matching reason line under the body. Unknown keys show nothing.
3. A spinner and the countdown from `reloadAt` (about 3 s). A **Reload now** button calls `reloadNow("forced")`.
4. When a form on the page is dirty, add the "your draft will be back after the update" line.
5. While `reloadAt === null` and `busy`: "We'll update as soon as your upload finishes." (the controller waits up to 2 minutes, then reloads anyway).
6. When `stuck` (a second automatic reload within 30 s): title "Almost there", body "Reload the page to finish updating.", and a **Reload** button. No automatic reload in this state.

The overlay must render without network access and without lazy chunks: import it statically in the root layout, keep its icons inline, no dynamic `import()`.

## Error boundaries

Every boundary the stack offers (route-level, root-level, and the global one that replaces the root layout) checks `isStaleDeploymentError(error)`:

- true → render the updating screen. If no automatic reload happened in the last 30 s, reload at once (`reloadNow("error")` after writing the marker); otherwise show the "Almost there" state.
- false → the normal error screen.

The global boundary sits outside providers (i18n, theme, the version controller): give it its own minimal copy lookup by `document.documentElement.lang` and import the strings directly from the message files.

Keep stale-build errors out of the error reporter (Sentry `beforeSend`, the app's own error log): they are expected after a deploy and drown real errors. Count them with the `app_update_*` events instead.

## Copy

Add these keys to every locale the app ships, in the same commit (missing keys often throw at render). Match the repo's key naming and tone; English reference:

| Key | English |
|-----|---------|
| `appUpdate.title` | A new version is available |
| `appUpdate.body` | Refresh to get the latest fixes and features. |
| `appUpdate.refresh` | Refresh |
| `appUpdate.later` | Later |
| `appUpdating.title` | Updating to the latest version |
| `appUpdating.body` | This takes a second. |
| `appUpdating.reloadNow` | Reload now |
| `appUpdating.draftKept` | What you typed will be back after the update. |
| `appUpdating.waiting` | We'll update as soon as your upload finishes. |
| `appUpdating.stuckTitle` | Almost there |
| `appUpdating.stuckBody` | Reload the page to finish updating. |
| `appUpdating.reload` | Reload |
| `appUpdating.reasons.security` | This update includes a security fix. |
| `appUpdating.reasons.fix` | This update fixes a problem you may have run into. |
| `appUpdating.reasons.breaking` | This update changes how the app talks to the server. |

If the app has no i18n, hard-code English in one constants object so a later `add-i18n` pass finds it.

## Keeping what the visitor did

A deployment reload must not cost the visitor their work.

- **Drafts.** Every long form (submit, compose, edit, review, settings with many fields) saves to `sessionStorage` on the `app-version:saving` event, on `pagehide`, and on unmount, keyed by route and form. It restores only when `readReloadMarker()` says this load was a deployment reload, then deletes the draft. A normal visit never sees an old draft. If the repo already persists drafts (a store with persistence, a form library's persist plugin), wire the event to it instead.
- **Dirty signal.** `isDirty` in the controller options returns true while any guarded form differs from its initial value. A small registry (`Set` of dirty form keys) is enough.
- **Scroll.** The controller stores `scrollY` in the reload marker and restores it after load. Skip if the router already restores scroll on reload.
- **Media.** Optional: a player can store `currentTime` under the same marker and seek back on load.
- **Busy work.** Uploads, recordings, payments in progress, and playing media call `beginBusy()` and the returned `end()` when done. Busy pages hide the banner and delay a forced reload (up to 2 minutes).

## Analytics events

Wire `onEvent` to the repo's analytics helper. Skip entirely if the repo has none; do not add a vendor.

| Event | Params | When |
|-------|--------|------|
| `app_update_available` | `{ ageMinutes }` | banner state first reached in this tab |
| `app_update_snoozed` | | Later clicked |
| `app_update_forced` | `{ reason: "policy" \| "age" \| "error" }` | updating screen shown |
| `app_update_reloaded` | `{ trigger: "banner" \| "return" \| "forced" \| "error" \| "cache-bust" }` | before any deployment reload |
| `app_update_stuck` | | loop guard stopped an automatic reload |
| `app_update_bypassed_cache` | | `?_v=` reload used |

These answer how long tabs stay stale, how often people dismiss, and whether forced reloads loop.

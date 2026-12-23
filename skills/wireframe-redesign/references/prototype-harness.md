# Prototype harness: scaling it to a whole product

`assets/harness.html` is a working page. Open it first and click through it. This file explains the parts and how to grow them from four routes to forty.

## The parts

| Object | You write | The harness uses it for |
| --- | --- | --- |
| Token blocks (`.wf-screen`, `.wf-screen[data-theme="dark"]`) | the project's token names and values | theme switching, per frame |
| `DATA` | trimmed real content and true totals | shared by all variants, so a favorite added in A shows in B |
| `PRODUCT` | storage key and start path | saved toolbar choices, first page |
| `ROLES`, `STATES` | one entry per role and forced state | toolbar, coverage run |
| `VARIANTS` | `name`, `thesis`, `shell`, optional `overlay` and `pages` | toolbar, compare |
| `ROUTES` | `path`, `name`, `sample`, `render` | router, page list, coverage run |
| `ACTIONS`, `FORMS` | one function per `data-act`, `data-input`, and `data-form` | clicks, typing, and submits |
| `ASSUMPTIONS` | one line per invention | the "Assumed" list |

Each render function takes `ctx` and returns an HTML string:

| On `ctx` | Use |
| --- | --- |
| `v`, `path`, `params`, `role`, `state`, `data` | what to draw |
| `ui`, `set({…})` | state of this frame (open dialog, filter, form values); `set` redraws. Cleared when the page changes |
| `link(path)`, `go(path)` | every link and redirect inside the product |
| `gate(render, {loading, empty, error})` | wraps each section that loads data |
| `request(ms)` | a promise with latency that honors "Next request fails" |
| `toast(text)` | a message, also announced to screen readers |
| `id(name)` | ids that stay unique when compare shows several frames |

Escape every value from `DATA` or a form with `esc()`.

## Rules that keep it working

- **Links are hashes of the form `#<variant>--<segments joined by -->`**, built by `ctx.link()`. Slashes, `?`, and `=` do not survive in an artifact's shared link, so slugs may hold letters, digits, and single hyphens only. Keep filters, sort, and tabs in `ctx.ui`.
- **Breakpoints are `@container screen (…)`.** The frame is the container, so phone preview and compare lay out like the real width.
- **Overlays go in `overlay(ctx)`**, positioned `absolute`. They then stay inside their own frame. Give dialogs `role="dialog"` and a label to get focus handling and Esc.
- **Ids come from `ctx.id()`**, and labels point at them.
- **No iframes for compare.** A page that frames itself can be blocked as recursion.

## Growing to a whole product

- **Order**: all routes with plain pages first, then shells, then the pages where a concept differs. A variant's `pages` object holds only its own versions: `pages: {'': homeC, 'emoji/:slug': emojiC}`. Everything else falls back to the shared page.
- **Shared pages must still look at home.** Skin shared components per variant with `.wf-screen[data-v="c"] .panel { … }` placed after the shared rules, and override tokens the same way: `.wf-screen[data-v="c"] { --radius: 0; }`. Give a variant's dark values their own block, `.wf-screen[data-v="c"][data-theme="dark"]`.
- **Shells do the heavy lifting.** Two variants with the same shell read as one design.
- **Lists**: write one `filtered(ctx)` helper that reads `ctx.ui.query`, `ctx.ui.sort`, and `ctx.ui.page`, and let every variant use it. A field with `data-input="name"` calls that action on every keystroke, and focus and caret survive the redraw.
- **Search and palettes**: a dialog in `overlay` with a text field and a list of links marked `data-list`. Arrow keys move from the field into the list, Enter opens.
- **Sections**: keep the banner comments (`/* ===== Name ===== */`). `save-wireframe` splits the page at them.
- **Start call last**: `WF.start()` stays at the end, after everything it uses.

## Checking

`WF.coverage()` renders every variant × route × role × state off screen. It lists pages that throw, fall through to the not-found page, print `undefined`, link to a missing route, or name an action that does not exist. `wireframe_check.py check` runs it and prints the result. In the browser console, `WF.hashes()` lists every page's hash.

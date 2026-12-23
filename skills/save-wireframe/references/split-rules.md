# Split rules

What `scripts/save_wireframe.py` does with each part of a page, and why. Read this when a page needs a hand, or before editing a saved copy.

## What goes where

| In the source | In the saved folder |
| --- | --- |
| Outer publish skeleton (a second `<!doctype html>` inside the first) | Removed, but its reset `<style>` is kept, because it shapes the page |
| `<style>` | `styles/NN-<section>.css`, linked from the same spot, with `media` kept |
| `<script>` that only assigns a literal (`var DATA = {…}`) | `data/NN-<name>.js` |
| Any other classic `<script>` | `scripts/NN-<section>.js`, at the same spot |
| `<script type="application/json">`, templates | Left inline; code reads them from the page |
| `<script type="module">` | Left inline. Module files do not load from `file://` |
| A script that reads `document.currentScript` | Left inline |
| `data:` images over 4 KB in markup or CSS | `assets/<hash>.<ext>` |
| `data:` fonts | Left inline. Some browsers refuse font files opened from disk |
| `data:` URIs inside scripts | Left alone; the code may depend on them |
| CDN scripts and stylesheets | Reported, or copied to `vendor/` with `--vendor` |
| Google Fonts link | Kept. Offline, the page falls back to its system fonts |
| Inline `onclick` handlers | Left alone |

## Where a block is cut

Blocks are cut at banner comments, `/* ===== Name ===== */`, on their own line:

- **CSS** only where the banner is outside every rule and `@media` block.
- **JS** only where each piece is valid on its own (checked with `node` or `bun`; without either, scripts stay whole).

A script stays in one file when it starts with `"use strict"`, which would cover only the first piece. It also stays whole when code that runs at load uses a function from a later section: one script hoists its functions, separate files do not.

## Rules when editing a saved copy

- Classic scripts only. No `import`, `export`, or `type="module"` files.
- No `fetch` of local files. Data is a script that assigns a global.
- Relative paths only, so the folder works from disk, a static server, and any sub-path.
- Keep the file order. Later CSS rules win ties, and scripts share one global scope in order.
- `save --update` refuses to overwrite your edits; `verify` lists them.

## Checking over HTTP

Pages that work from disk also work from a server. To be sure: `python3 -m http.server --directory .wireframe`, then open the printed address.

# llms.txt format and stack recipes

Source: https://llmstxt.org (v2.1, November 2026) and its changes page, https://llmstxt.org/changes.html. Re-read both before changing the generator: the proposal is still evolving.

## Format (v2.1)

In this order:

1. Optional byte-order mark.
2. `# Name`: the only required element.
3. `> Summary`: one paragraph, the essentials an agent should know.
4. Optional `Base URL: https://example.com/docs/` line, when links are relative. Without it, relative links resolve against the URL the file was fetched from.
5. Optional detail: paragraphs, lists, code, H3 and lower headings. H1 and H2 are reserved.
6. Zero or more `## Section` blocks. Each may open with a one-sentence summary, then a list of `- [Title](https://example.com/page.md)` entries, each optionally followed by `: note`.

Changes worth knowing:

- **v2 (August 2026):** link relations (`rel="alternate" type="text/markdown"` from a page to its Markdown version; `rel="describedby"` from a page to the llms.txt covering it, as `<link>` or HTTP `Link`); `.md` URLs may append `.md` or replace the extension; subpath files cover the pages under their path and the most specific file applies; the context-expansion tooling (`llms_txt2ctx`, `llms-ctx.txt`) is no longer part of the proposal.
- **v2.1 (November 2026):** relative links and `Base URL:`; H3+ subheadings in the top section; section summaries; the special "Optional" section was dropped from the specification.
- **Not in the proposal:** `llms-full.txt`. It is a convention from docs platforms (all content concatenated as Markdown). Use it only when the content is small enough to be useful as one file.

## Example

```markdown
# Acme Battery Finder

> Acme Battery Finder is a free reference of 412 coin, button, and cylindrical batteries with dimensions, chemistry, capacity, and device compatibility, maintained by Acme Labs and updated weekly from manufacturer datasheets.

Base URL: https://example.com/

- Battery codes are case-insensitive; CR2032, DL2032, and ECR2032 are the same size.
- Capacity figures are manufacturer ratings unless marked "measured".

## Reference
Look up a battery or a group of batteries.

- [A to Z index](batteries.md): every battery with its code and aliases
- [Size chart](charts/coin-cell-battery-sizes.md): diameter and thickness for all coin cells
- [Glossary](glossary.md): terms such as mAh, cutoff voltage, and self-discharge

## Guides

- [How to replace a coin cell](guides/replace-a-coin-cell.md): tools, steps, and safety
- [Why a new battery does not work](problems/new-battery-not-working.md): the common causes in order

## About the data

- [Methodology](about/methodology.md): sources, update schedule, and how capacity is measured
```

## Generator recipes

All recipes read one summary source file and the nav or collection, filter to gated, canonical URLs, and write the file at build time.

- **Next.js (App Router):** `app/llms.txt/route.ts` with `export const dynamic = 'force-static'`, returning `new Response(text, { headers: { 'Content-Type': 'text/plain; charset=utf-8' } })`. Add the `describedby` link through the root layout's `<head>` (the Metadata API has no field for it, so render `<link rel="describedby" href="/llms.txt" />` in the layout).
- **Astro:** `src/pages/llms.txt.ts` exporting `GET`, reading `getCollection('docs')`. Starlight users can use `starlight-llms-txt` if maintained.
- **Nuxt:** `server/routes/llms.txt.ts` with `defineEventHandler`, added to `nitro.prerender.routes`. Nuxt Content: query the collections.
- **SvelteKit:** `src/routes/llms.txt/+server.ts` with `export const prerender = true`.
- **Remix / React Router:** a resource route `app/routes/llms[.]txt.ts` with a `loader` (the bracket escapes the dot); prerender if the app is static.
- **Gatsby:** write the file in `onPostBuild` from the same GraphQL query as the pages.
- **Docusaurus:** `docusaurus-plugin-llms` (community) reads the docs and sidebars; otherwise a `postBuild` hook in a small local plugin.
- **VitePress:** `vitepress-plugin-llms` (community), or a `buildEnd` hook reading the sidebar config.
- **MkDocs:** the `mkdocs-llmstxt` plugin (community), or a `on_post_build` hook.
- **Mintlify, GitBook, ReadMe:** these platforms generate `llms.txt` themselves; check the live file and configure it in the platform rather than in the repo.
- **Hugo:** a custom output format on the home page:

  ```toml
  [outputFormats.llms]
    mediaType = "text/plain"
    baseName = "llms"
    isPlainText = true
  [outputs]
    home = ["HTML", "RSS", "llms"]
  ```

  with a template `layouts/index.llms.txt` (or `layouts/home.llms.txt` in Hugo 0.146+) ranging over `.Site.RegularPages` filtered by section or a front matter flag.
- **Eleventy:** `llms.txt.njk` with `permalink: /llms.txt` and `eleventyExcludeFromCollections: true`, looping over a collection.
- **Plain HTML or anything else:** a Node or Python script run after the build that reads the sitemap or a nav JSON and writes `dist/llms.txt`; hook it into the `build` script.

For community plugins, check the last release date and issues before adding one; a 40-line generator in the repo is often the better dependency.

# Stack recipes for Markdown and JSON alternates

Every recipe follows the same rules: generate from the page's own source or loader, serve the right `Content-Type`, add `<link rel="alternate">` in the HTML, send `Link: <html-url>; rel="canonical"` on the alternate where the host allows headers, and keep alternates out of the sitemap. Check the framework version in `package.json` before copying: APIs below are current as of late 2026 and may differ in older majors.

## Next.js (App Router)

- **Markdown:** a route handler beside the page, for example `app/docs/[...slug]/route.ts` cannot share a segment with `page.tsx`, so use a sibling tree: `app/md/docs/[...slug]/route.ts`, plus a rewrite in `next.config.js` from `/docs/:path*.md` to `/md/docs/:path*`. Return `new Response(markdown, { headers: { 'Content-Type': 'text/markdown; charset=utf-8', Link: '<https://example.com/docs/x>; rel="canonical"' } })`. Add `export const dynamic = 'force-static'` and `generateStaticParams` to prerender.
- **JSON:** `app/batteries/[slug].json/route.ts` is not valid (dots in dynamic segments). Use `app/api/batteries/[slug]/route.ts` or a rewrite from `/batteries/:slug.json`.
- **Discovery:** `generateMetadata` returns `alternates: { types: { 'text/markdown': '/docs/x.md' } }`, which renders `<link rel="alternate" type="text/markdown">`.
- **Negotiation:** in `middleware.ts` (`proxy.ts` from Next.js 16), rewrite to the Markdown route when `request.headers.get('accept')` prefers `text/markdown`; set `Vary: Accept`. Check the host's cache honours `Vary`.

## Astro

- Static endpoints: `src/pages/docs/[...slug].md.ts` exporting `getStaticPaths` and `GET`, returning `new Response(body, { headers: { 'Content-Type': 'text/markdown; charset=utf-8' } })`. For content collections, `entry.body` is the raw Markdown; MDX needs components stripped.
- JSON: `src/pages/batteries/[slug].json.ts`.
- Headers on static output come from the host (`_headers` on Netlify and Cloudflare Pages, `vercel.json` `headers`).

## Nuxt

- Server routes: a Nitro route such as `server/routes/md/docs/[...slug].ts` with `defineEventHandler` and `setHeader(event, 'Content-Type', 'text/markdown; charset=utf-8')`, mapped from `/docs/**.md` with a small server middleware or kept at the `/md/` path. Static file routes with a suffix (`server/routes/feed.xml.ts`) work; test mixed dynamic segments such as `[slug].md.ts` on the project's Nitro version before relying on them. With Nuxt Content, query the document and serialize its body, or read the source file.
- Prerender: add the routes to `nitro.prerender.routes` or enable `crawlLinks` and link them.
- Discovery: `useHead({ link: [{ rel: 'alternate', type: 'text/markdown', href }] })`.

## SvelteKit

- `src/routes/docs/[slug].md/+server.ts` exporting `GET`, `export const prerender = true`, and `entries()` for the params. SvelteKit allows static text next to a parameter in one segment; check that the route does not shadow the HTML page route (`npm run build` lists the prerendered paths).
- JSON: `src/routes/batteries/[slug].json/+server.ts` with `json(data)`.
- Discovery in `+page.svelte` via `<svelte:head>`.

## Remix and React Router (framework mode)

- Resource routes: a route module with only a `loader` returning `new Response(markdown, { headers })`. React Router does not support a parameter and static text in one segment (`/docs/:slug.md`), so use a separate path such as `app/routes/md.docs.$slug.tsx` (`/md/docs/<slug>`) and link to it, or rewrite `.md` URLs at the server or host level.
- Discovery through the route's `links` or `meta` export.

## Gatsby

- Write files in `onPostBuild` (`gatsby-node.js`) from the same GraphQL query that builds the pages, into `public/`. Headers through the host or `gatsby-plugin-netlify` / adapter config.

## Docusaurus, VitePress, Starlight, Mintlify

- Docs frameworks have community plugins that emit `.md` copies and an `llms.txt` (for example `docusaurus-plugin-llms`, `vitepress-plugin-llms`, `starlight-llms-txt`); Mintlify serves `.md` versions of pages itself. Use one if already installed or clearly maintained; otherwise a post-build script that copies sources with front matter stripped.

## Hugo

- Custom output format in `hugo.toml`:

  ```toml
  [outputFormats.Markdown]
    mediaType = "text/markdown"
    baseName = "index"
    isPlainText = true
  [mediaTypes."text/markdown"]
    suffixes = ["md"]
  [outputs]
    page = ["HTML", "Markdown"]
  ```

  Template `layouts/_default/single.markdown.md` (or `layouts/page.markdown.md` with the template system of Hugo 0.146 and later) printing `{{ .RawContent }}`. Discovery: `{{ with .OutputFormats.Get "Markdown" }}<link rel="alternate" type="text/markdown" href="{{ .Permalink }}">{{ end }}`. JSON works the same way with the built-in `JSON` output format.

## Eleventy

- A second template per collection with `permalink: "{{ page.filePathStem }}.md"` (or a pagination template over the collection) and `eleventyExcludeFromCollections: true`, outputting `{{ item.rawInput }}` or the data as JSON with `| dump`.

## Plain HTML and static generators without hooks

- A build script (Node or Python) that reads each HTML file, extracts `<main>`, converts it with `turndown` or `markdownify`, and writes `<path>.md` next to it. Run it after the build step in `package.json` or CI.

## Backend frameworks

- **Django:** a second view or a `format` suffix (`format_suffix_patterns` in Django REST Framework) rendering the same object; `HttpResponse(md, content_type='text/markdown; charset=utf-8')`; set `Link` via `response['Link']`.
- **Rails:** `respond_to` with `format.md` after registering `Mime::Type.register "text/markdown", :md`; `format.json` for records.
- **Laravel:** a route with a `{slug}.md` pattern returning `response($md)->header('Content-Type', 'text/markdown; charset=utf-8')`.
- **Express / Fastify:** a route on `/:slug.md`; `res.type('text/markdown')`. For negotiation, `req.accepts(['text/html', 'text/markdown'])` and `res.vary('Accept')`.

## Headers on static hosts

- Netlify and Cloudflare Pages `_headers`:

  ```text
  /docs/install.md
    Content-Type: text/markdown; charset=utf-8
    Link: <https://example.com/docs/install>; rel="canonical"
  ```

  Generate one block per file at build time. Wildcard rules (`/docs/*`) cannot tell `.md` files from pages on every host, so check the host's matching rules before using one; `X-Robots-Tag: noindex` is the simpler fallback when per-file canonicals are impractical.
- Vercel: `headers` in `vercel.json` with `source` patterns.
- GitHub Pages: no custom headers. Rely on `rel="alternate"` in the HTML and keep alternates out of the sitemap.

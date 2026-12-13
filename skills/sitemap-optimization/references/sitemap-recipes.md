# Sitemap recipes by stack

Check the installed version's docs before copying: option names change between major versions. Prefer what the project already uses.

## Rules that apply everywhere

- Protocol: https://www.sitemaps.org/protocol.html. Google's guide: https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap
- Limits per file: 50,000 URLs and 50 MB (52,428,800 bytes) uncompressed. A sitemap index has the same limits and lists sitemaps, not pages. Indexes cannot nest.
- `<loc>`: absolute, canonical URL, same protocol and host as the sitemap (unless cross-host submission is proven through the other host's `robots.txt`). Escape `&` as `&amp;`.
- `<lastmod>`: W3C datetime (`2026-03-04` or `2026-03-04T10:15:00+00:00`). Google uses it only when it is consistently accurate. `<changefreq>` and `<priority>` are ignored by Google; omit them.
- Reference the index from `robots.txt` with an absolute `Sitemap:` line. Google retired its sitemap ping endpoint in 2023; submission happens through `robots.txt` and Search Console (see `setup-seo`).

Minimal index and child:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>https://example.com/sitemap-products.xml</loc><lastmod>2026-03-04</lastmod></sitemap>
  <sitemap><loc>https://example.com/sitemap-blog.xml</loc><lastmod>2026-02-28</lastmod></sitemap>
</sitemapindex>
```

```xml
<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://example.com/batteries/cr2032</loc><lastmod>2026-03-04</lastmod></url>
</urlset>
```

## Extensions

| Extension | Namespace | Use when | Docs |
|-----------|-----------|----------|------|
| Image | `http://www.google.com/schemas/sitemap-image/1.1` | Important images not easily found from the HTML (lazy galleries, CDN-hosted) | https://developers.google.com/search/docs/crawling-indexing/sitemaps/image-sitemaps |
| Video | `http://www.google.com/schemas/sitemap-video/1.1` | Pages whose main content is a video; needs thumbnail, title, description, and content or player URL | https://developers.google.com/search/docs/crawling-indexing/sitemaps/video-sitemaps |
| News | `http://www.google.com/schemas/sitemap-news/0.9` | Publisher news articles from the last two days; up to 1,000 URLs per news sitemap | https://developers.google.com/search/docs/crawling-indexing/sitemaps/news-sitemap |
| Hreflang | `http://www.w3.org/1999/xhtml` (`xhtml:link rel="alternate" hreflang`) | Localized alternates; each URL lists every alternate including itself | https://developers.google.com/search/docs/specialty/international/localized-versions |

## Next.js (App Router)

- `app/sitemap.ts` default export returns `MetadataRoute.Sitemap` (`url`, `lastModified`, optional `alternates.languages`, `images`, `videos`).
- Segments: `app/products/sitemap.ts` with `generateSitemaps()` returning `[{ id: 0 }, { id: 1 }]` serves `/products/sitemap/0.xml`, and so on. Next.js does not write an index for you: add a route handler (for example `app/sitemap.xml/route.ts`, removing `app/sitemap.ts`) that returns the `<sitemapindex>` XML with `Content-Type: application/xml`.
- Data: call the same data function the page uses; filter with the shared `shouldIndex`.
- Pages Router: `pages/sitemap.xml.ts` with `getServerSideProps` writing XML to `res`, or the community `next-sitemap` package if it is already installed.

## Astro

- `@astrojs/sitemap` writes `sitemap-index.xml` and `sitemap-0.xml`, ... Options: `filter(page)`, `entryLimit` (default 45000), `serialize(item)` to set per-URL `lastmod`, `customPages` for SSR routes it cannot see, `i18n` for alternates. Point `robots.txt` at `/sitemap-index.xml`.
- For type-based segments or SSR data, write endpoints instead: `src/pages/sitemap-products.xml.ts` exporting `GET` that returns XML, and a `src/pages/sitemap.xml.ts` index.

## Nuxt

- `@nuxtjs/sitemap` (Nuxt SEO). Multiple sitemaps with `sitemap: { sitemaps: { products: { sources: ['/api/__sitemap__/products'] }, pages: { includeAppSources: true } } }`; the index is served at `/sitemap_index.xml`. Source endpoints return `{ loc, lastmod }[]` from the database.
- Without the module: `server/routes/sitemap.xml.ts` returning XML with `setHeader(event, 'content-type', 'application/xml')`.

## SvelteKit

`src/routes/sitemap.xml/+server.ts` and `src/routes/sitemap-[segment].xml/+server.ts` exporting `GET` that returns `new Response(xml, { headers: { 'Content-Type': 'application/xml' } })`. Add `export const prerender = true` for static sites and list the segment entries in `entries()`.

## Remix and React Router v7

Resource routes such as `app/routes/sitemap[.]xml.ts` and `app/routes/sitemap-$segment[.]xml.ts` with a `loader` returning a `Response` with XML and a `Cache-Control` header.

## Gatsby

`gatsby-plugin-sitemap` writes `sitemap-index.xml` and numbered children. Use `query`, `resolvePages`, `filterPages`, and `serialize` to add `lastmod` from node data (`modifiedTime`).

## Hugo

Built in. Configure in `hugo.toml` under `[sitemap]`; set `enableGitInfo = true` so `.Lastmod` comes from git. Exclude a page with front matter `sitemap: { disable: true }` (recent Hugo) or by overriding `layouts/sitemap.xml` (older). Multilingual sites get an index automatically. Override `layouts/_default/sitemap.xml` to drop `changefreq` and `priority`.

## Eleventy

A template such as `sitemap.njk` with `permalink: /sitemap.xml` and `eleventyExcludeFromCollections: true`, looping `collections.all` (filter out `noindex` pages via front matter) and printing `page.date` or a `lastmod` data field. Segment with one template per collection.

## Docusaurus

`@docusaurus/plugin-sitemap` (in `preset-classic`): set `lastmod: 'date'` (uses git last update), `changefreq: null`, `priority: null`, and `ignorePatterns` for tag and pagination pages you do not want indexed.

## Backend frameworks

- Django: `django.contrib.sitemaps`, one `Sitemap` subclass per segment with `items()` and `lastmod()`, served through `django.contrib.sitemaps.views.index` and `sitemap` (pagination at `limit`, default 50,000).
- Rails: the `sitemap_generator` gem (`config/sitemap.rb`), run on deploy or on a schedule; it writes an index when needed.
- Laravel: `spatie/laravel-sitemap` with `SitemapIndex` and one `Sitemap` per model, generated by a scheduled command.
- Plain HTML: a small build script that walks the output folder, skips files with `noindex`, reads `lastmod` from git, and writes the index and segments.

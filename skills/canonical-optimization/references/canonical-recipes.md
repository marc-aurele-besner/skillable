# Canonical recipes by stack

Google's guide: https://developers.google.com/search/docs/crawling-indexing/consolidate-duplicate-urls. Signals, strongest first: permanent redirects, `rel="canonical"` (HTML or HTTP header), sitemap inclusion. Internal links and hreflang targets also count. All of them should name the same URL.

## Rules

- Absolute URL, same protocol and host as the canonical site. Relative canonicals work but break when content is scraped or served on another host.
- One per page, in `<head>` of the server-rendered HTML. Google also reads one injected by JavaScript, but a mismatch between the raw and rendered one is a conflict.
- Paginated series: each page is self-canonical. `rel="prev"` and `rel="next"` are not used by Google for indexing (harmless to keep).
- Do not canonicalize to a URL that redirects, returns 4xx or 5xx, is `noindex`, or is blocked by `robots.txt`.
- Cross-domain canonicals are allowed (syndication, mirrors).
- Non-HTML resources: HTTP `Link: <https://example.com/a.pdf>; rel="canonical"`.

## Next.js (App Router)

```ts
// app/layout.tsx
export const metadata = { metadataBase: new URL(process.env.SITE_URL!) };

// app/products/[slug]/page.tsx
export async function generateMetadata({ params }) {
  const { slug } = await params;
  return { alternates: { canonical: `/products/${slug}` } };
}
```

`metadataBase` resolves the relative path to an absolute URL. `trailingSlash` in `next.config.*` sets the URL form and redirects the other. Host redirects: `redirects()` with a `has: [{ type: 'host', value: 'www.example.com' }]` condition, middleware, or the host's dashboard.

## Astro

Set `site` and `trailingSlash` in `astro.config.*`. In the base layout:

```astro
---
const canonical = new URL(Astro.url.pathname, Astro.site);
---
<link rel="canonical" href={canonical} />
```

`Astro.url.pathname` drops query strings, which is what you want for parameter variants.

## Nuxt

`useHead({ link: [{ rel: 'canonical', href: canonical }] })` in the page or layout, or the Nuxt SEO module (`site.url`, `site.trailingSlash`) which adds a canonical by default and strips query parameters.

## SvelteKit

`<svelte:head><link rel="canonical" href={new URL($page.url.pathname, PUBLIC_SITE_URL).href} /></svelte:head>` in `+layout.svelte`; `trailingSlash` is exported from `+layout.js` (`'never'`, `'always'`, `'ignore'`).

## Remix and React Router v7

Return the canonical from the route's `meta` export as `{ tagName: 'link', rel: 'canonical', href }`, built from `request.url` in the loader with the query string removed.

## Gatsby

`Head` export: `<link rel="canonical" href={`${siteUrl}${location.pathname}`} />`. `gatsby-plugin-canonical-urls` exists if the project already uses it.

## Hugo

`<link rel="canonical" href="{{ .Permalink }}">` in `baseof.html`. URL form comes from `baseURL`, `uglyURLs`, and `canonifyURLs`. Front matter `aliases` generate redirect pages for old paths.

## Docusaurus

Canonical is generated from `url`, `baseUrl`, and `trailingSlash` in `docusaurus.config.*`. Set `trailingSlash` explicitly to match the host (GitHub Pages and others differ).

## Eleventy and plain HTML

A layout partial: `<link rel="canonical" href="{{ site.url }}{{ page.url }}">`. Keep `page.url` form consistent with how the host serves directories.

## Backend frameworks

- Django: a context processor or template tag building `request.build_absolute_uri(request.path)` with the configured host; `APPEND_SLASH` and `PREPEND_WWW` settings handle URL form.
- Rails: `tag.link rel: 'canonical', href: url_for(only_path: false)` in the layout; route-level redirects in `config/routes.rb`.
- Laravel: `url()->current()` (no query string) in the layout.

## Host and protocol redirects

| Host | Where |
|------|-------|
| Vercel | Domain settings (redirect www to apex), `vercel.json` `redirects` with `has` host |
| Netlify | `_redirects` or `netlify.toml` `[[redirects]]` with `force = true`; domain alias settings |
| Cloudflare | Redirect Rules or Bulk Redirects; Pages `_redirects` |
| nginx | `server { server_name www.example.com; return 301 https://example.com$request_uri; }` |
| Apache | `RewriteCond %{HTTP_HOST} ^www\. [NC]` then `RewriteRule ^ https://example.com%{REQUEST_URI} [L,R=301]` |

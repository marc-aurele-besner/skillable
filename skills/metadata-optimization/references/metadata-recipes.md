# Metadata recipes by stack

Google's guidance: title links https://developers.google.com/search/docs/appearance/title-link, snippets https://developers.google.com/search/docs/appearance/snippet, robots meta https://developers.google.com/search/docs/crawling-indexing/robots-meta-tag. Open Graph: https://ogp.me. X cards: https://developer.x.com/en/docs/x-for-websites/cards/overview/markup.

## Facts worth knowing

- Google builds the title link mostly from `<title>`, but may use the H1, other headings, anchor text, or `og:title` when the title is missing, boilerplate, too long, or does not match the page.
- There is no official character limit. Results truncate by pixel width; keeping titles short and front-loaded is the practical rule.
- Google often writes the snippet from page text that matches the query; a good description is used when it fits the query better. Bing uses descriptions more directly.
- `<meta name="keywords">` is ignored by Google and Bing for ranking.
- Snippet controls: `nosnippet`, `max-snippet:<n>`, `max-image-preview:none|standard|large`, `max-video-preview:<n>`, and `data-nosnippet` on elements.

## Next.js (App Router)

```ts
// app/layout.tsx
export const metadata: Metadata = {
  metadataBase: new URL(process.env.SITE_URL!),
  title: { default: 'Brand', template: '%s | Brand' },
  description: 'Default description for pages without their own.',
  openGraph: { siteName: 'Brand', type: 'website' },
  twitter: { card: 'summary_large_image' },
};

// app/products/[slug]/page.tsx
export async function generateMetadata({ params }): Promise<Metadata> {
  const { slug } = await params;
  const p = await getProduct(slug);           // same call the page uses (dedupe with React cache)
  return buildProductMeta(p);                 // { title, description, openGraph, alternates }
}
```

`opengraph-image.tsx` files generate images per route. Pages Router: `next/head` in each page or a shared `<Seo>` component.

## Astro

A `BaseHead.astro` component receiving `title`, `description`, `image` props, used by every layout; absolute URLs from `new URL(path, Astro.site)`. Content collections supply `data.title` and `data.description` from front matter.

## Nuxt

`useSeoMeta({ title, description, ogTitle, ogDescription, ogImage, twitterCard })` in pages; `titleTemplate` in `app.head` or `useHead`. Nuxt SEO modules add defaults and OG image generation if already installed.

## SvelteKit

`<svelte:head><title>{data.meta.title}</title><meta name="description" content={data.meta.description} /></svelte:head>` with `meta` built in `+page.server.ts` `load`.

## Remix and React Router v7

`export const meta: MetaFunction<typeof loader> = ({ data }) => [{ title: data.meta.title }, { name: 'description', content: data.meta.description }, { property: 'og:title', content: data.meta.title }]`. Child route meta replaces parent meta, so merge parent values when needed.

## Gatsby

`export const Head = ({ data }) => <Seo title={...} description={...} />`. Site defaults in `siteMetadata`.

## Hugo

`<title>{{ if .IsHome }}{{ site.Title }}{{ else }}{{ .Title }} | {{ site.Title }}{{ end }}</title>` and `<meta name="description" content="{{ with .Description }}{{ . }}{{ else }}{{ .Summary | plainify | truncate 155 }}{{ end }}">`. Built-in `opengraph.html` and `twitter_cards.html` internal templates.

## Eleventy

Layout reads `title` and `description` from front matter or computed data (`eleventyComputed`), with a filter for fallbacks.

## Docusaurus

Front matter `title`, `description`, `image`, `keywords` per doc; `themeConfig.metadata` and `themeConfig.image` for defaults; `<Head>` from `@docusaurus/Head` for extras.

## Backend frameworks

- Django: `{% block title %}` and `{% block meta_description %}` in the base template, filled from the view context.
- Rails: `content_for :title` and a `meta_tags` helper (or the `meta-tags` gem if installed).
- Laravel: `@section('title')` in Blade layouts.

## Social image sizes

Open Graph images around 1200 x 630 pixels display well on most platforms. Always absolute URLs, served with a correct image content type, publicly reachable.

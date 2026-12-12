# Image SEO recipes

Reference for `image-seo`. Check each recipe against the version of the framework in the repo; APIs move.

## Image sitemap format

Image entries live inside a normal `<url>` entry. Google reads `image:loc` only; `image:caption`, `image:title`, `image:geo_location`, and `image:license` were deprecated in 2022 and are ignored. Up to 1,000 images per `<url>`. Image URLs may be on another host (a CDN) as long as crawling them is allowed.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
        xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">
  <url>
    <loc>https://example.com/batteries/cr2032</loc>
    <lastmod>2026-11-02</lastmod>
    <image:image><image:loc>https://example.com/images/cr2032-coin-cell-front.jpg</image:loc></image:image>
    <image:image><image:loc>https://example.com/images/cr2032-coin-cell-back.jpg</image:loc></image:image>
  </url>
</urlset>
```

List only images on pages that are themselves indexable, and only images a visitor sees on that page.

## Image sitemap per stack

| Stack | How |
|-------|-----|
| Next.js App Router | Recent versions accept `images: string[]` per entry returned by `app/sitemap.ts`. On older versions, serve the XML from a route handler (`app/sitemap-images.xml/route.ts`) and list it in `robots.ts`. |
| Astro | `@astrojs/sitemap` `serialize(item)` can add `img: [{ url }]` (the underlying `sitemap` package supports it), or write `src/pages/sitemap-images.xml.ts` as an endpoint. |
| Nuxt | `@nuxtjs/sitemap` accepts `images: [{ loc }]` per URL and can discover images in page content. |
| SvelteKit | `src/routes/sitemap-images.xml/+server.ts` with `export const prerender = true`, built from the same loader as the pages. |
| Gatsby | Custom `serialize` in `gatsby-plugin-sitemap` if the installed version supports extra fields, otherwise write the file in `onPostBuild`. |
| Hugo | Override `layouts/_default/sitemap.xml` (or `layouts/sitemap.xml`) and loop over page resources of type image or an `images` front matter list. |
| Eleventy | A `sitemap-images.njk` template with `permalink: /sitemap-images.xml` looping over the collection. |
| Docusaurus | A small plugin with a `postBuild` hook that writes the file from the route list. |
| Backend (Express, Django, Rails, Laravel) | A route that streams the XML from the same query that feeds the pages; Django's sitemap framework needs a custom template for the image namespace. |

Reference a separate image sitemap from the sitemap index or with a `Sitemap:` line in `robots.txt`.

## ImageObject for licensable images

Only for images the owner holds rights to and has confirmed the license for. Either this JSON-LD or the same fields as IPTC photo metadata embedded in the file can earn the Licensable badge in Google Images.

```json
{
  "@context": "https://schema.org",
  "@type": "ImageObject",
  "contentUrl": "https://example.com/images/cr2032-coin-cell-front.jpg",
  "license": "https://example.com/image-license",
  "acquireLicensePage": "https://example.com/license-images",
  "creditText": "Example Labs",
  "creator": { "@type": "Organization", "name": "Example Labs" },
  "copyrightNotice": "Example Labs"
}
```

`contentUrl` plus at least one of `license`, `acquireLicensePage`, `creditText`, `creator`, or `copyrightNotice` is the minimum for the feature; fill the rest when true. Use one `ImageObject` per licensable image on the page.

## Image property on the main entity

Most rich results read images from the main entity, not from standalone `ImageObject` blocks:

```json
{
  "@context": "https://schema.org",
  "@type": "Product",
  "name": "CR2032",
  "image": [
    "https://example.com/images/cr2032-1x1.jpg",
    "https://example.com/images/cr2032-4x3.jpg",
    "https://example.com/images/cr2032-16x9.jpg"
  ]
}
```

Google's article and product guidance asks for high-resolution images (at least 50,000 pixels, width times height) and suggests 16:9, 4:3, and 1:1 versions.

## Robots directives for images

| Directive | Effect |
|-----------|--------|
| `max-image-preview:large` | Allows large previews (needed for large images in Discover) |
| `max-image-preview:standard` or `none` | Limits previews; use only when the owner wants it |
| `noimageindex` | Keeps images on the page out of Google Images; check it is not set by accident |
| `User-agent: Googlebot-Image` with `Disallow` in robots.txt | Blocks image crawling for those paths |

## Alt text patterns from data

| Image kind | Pattern | Example |
|------------|---------|---------|
| Product or entity shot | `<name>, <variant>, <view>` | "CR2032 lithium coin cell, back view showing the model code" |
| Step in a how-to | `<action> <object>` | "Prying the battery cover off a car key fob with a coin" |
| Chart | `<chart type> of <measure> by <dimension>, <key finding>` and a data table or summary below | "Bar chart of capacity by battery size; CR2477 holds the most" |
| Screenshot | `<screen> showing <the thing the text refers to>` | "Settings screen with the Battery saver toggle switched on" |
| Linked logo or icon button | What the link or button does | "Example Labs home", "Search" |
| Decorative | empty: `alt=""` | |

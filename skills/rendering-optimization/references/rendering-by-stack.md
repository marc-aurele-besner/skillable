# Rendering by stack

Google's JavaScript SEO basics: https://developers.google.com/search/docs/crawling-indexing/javascript/javascript-seo-basics. Dynamic rendering is described by Google as a workaround, not a recommended solution: https://developers.google.com/search/docs/crawling-indexing/javascript/dynamic-rendering.

What crawlers do with JavaScript, as far as vendors document it:

- Googlebot: crawls the HTML, queues the page for rendering in an evergreen Chromium, then indexes the rendered result. Rendering can lag; links and content only in the rendered DOM are found later. It does not click, scroll, or keep state between page loads.
- Bingbot: renders JavaScript, with less documented consistency. Server-rendered HTML is the safe path.
- AI crawlers and user-triggered fetchers (OpenAI, Anthropic, Perplexity, and others): assume they read the raw HTML only. Vendors do not commit to running JavaScript.

## Next.js

- App Router: components are server components by default. Fetch data in the page or layout (`async function Page() { const p = await getProduct(slug) }`). Move interactivity into small `'use client'` children that receive props.
- Static: `generateStaticParams` plus default caching; ISR with `export const revalidate = 3600`; on-demand with `revalidatePath` or `revalidateTag` from a CMS webhook.
- Avoid `dynamic(() => import(...), { ssr: false })` for content, and data fetching in `useEffect` for anything indexable.
- Pages Router: `getStaticProps` and `getStaticPaths` (with `fallback: 'blocking'` for large sets) or `getServerSideProps`.

## Nuxt

- SSR is on by default; check `ssr: false` in `nuxt.config` and `routeRules` (`{ '/app/**': { ssr: false } }` is fine for private areas only).
- Fetch with `useAsyncData` or `useFetch` (run on the server during SSR, payload reused on the client), not in `onMounted`.
- Static or cached: `nuxi generate`, or `routeRules` with `prerender: true`, `isr`, or `swr`.
- `<ClientOnly>` only for widgets with no indexable content.

## SvelteKit

- Load data in `+page.server.ts` or `+page.ts` `load`. Remove `export const ssr = false` from content routes.
- `export const prerender = true` for static content; `entries()` for dynamic parameters.

## Remix and React Router v7 (framework mode)

- `loader` runs on the server; render from `useLoaderData`. SPA mode (`ssr: false`) only renders the root; use `prerender` in `react-router.config.ts` for static paths.

## Astro

- Static by default. `client:only` components are not rendered on the server: use `client:load`, `client:idle`, or `client:visible` (which do render HTML on the server) or keep content in `.astro` components.
- SSR via an adapter with `output: 'server'`, or per page `export const prerender = false`.

## Angular

- `ng add @angular/ssr` adds server rendering and build-time prerendering (`prerender` routes in `angular.json` or `app.routes.server.ts` render modes in recent versions). Use `TransferState` or `HttpClient` caching to avoid double fetching.
- Use `Meta` and `Title` services; they work during SSR.

## Vue or React SPA (Vite, Create React App)

Options, lightest first:

1. Prerender public routes at build time with a Vite prerender plugin or `vite-ssg` (Vue), generating one HTML file per route with content and head tags. Works when content is known at build time.
2. Move to the meta-framework of the same library for the public part (Next.js or React Router framework mode for React, Nuxt for Vue), reusing components.
3. Split: public content as a static site (Astro, or the meta-framework), the logged-in app stays an SPA under `/app`.

`react-helmet` or `@unhead/vue` alone do not help crawlers that do not run JavaScript; they need SSR or prerendering to output the tags.

## Gatsby

SSG by default. Avoid client-only routes (`@reach/router` client paths, `gatsby-plugin-create-client-paths`) for indexable content; use `createPages` or File System Route API, and DSG or SSR (`getServerData`) for large or fresh sets.

## Hugo, Eleventy, Jekyll, Docusaurus

Static HTML by default. Problems usually come from embedded widgets (search, comments, product data from a client script). Fetch that data at build time (Hugo `resources.GetRemote`, Eleventy global data files, Docusaurus plugins with `loadContent`) and render it into the page.

## Backend-rendered sites (Django, Rails, Laravel, Express with templates)

Already server-rendered. Look for content loaded by front-end scripts after page load (Stimulus, Alpine, htmx `hx-trigger="load"`, React islands) and render the initial content in the template instead.

## Verifying without a browser

```bash
curl -s https://example.com/page | grep -c "a sentence that appears in the main content"
```

A headless browser (Playwright, Puppeteer) is useful only to compare with the rendered DOM; use it if the project already has it as a dev dependency.

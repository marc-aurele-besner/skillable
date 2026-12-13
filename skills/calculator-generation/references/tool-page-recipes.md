# Tool page recipes by stack

How to build a tool page that is useful without JavaScript, keeps its state in the URL, and sends the right indexing signals. Every recipe follows the same contract:

1. The clean URL (`/tools/<slug>`) is server-rendered or prerendered with the intro, the formula or rules, assumptions, a worked example, and related links. This is the indexable page.
2. The inputs live in a `<form method="get" action="/tools/<slug>">`. Without JavaScript, submitting the form loads `?a=..&b=..`; with JavaScript, the page computes in place and mirrors the inputs into the query with `history.replaceState`.
3. Any URL with a query string carries `<link rel="canonical" href="https://<site>/tools/<slug>">` (or `noindex`, never both), is not listed in the sitemap, and is not linked from navigation. Only promoted input sets get their own clean path and are indexable.
4. The computation is one pure module (`lib/tools/<slug>.ts`, `<slug>.py`) imported by the server render, the client island, and the tests, so the three can never disagree.

## Shared client snippet (any stack)

```js
// Read state from the URL, compute, write state back. No framework needed.
const form = document.querySelector('form[data-tool]');
const out = document.querySelector('[data-tool-result]');
function run() {
  const params = new URLSearchParams(new FormData(form));
  const result = compute(Object.fromEntries(params)); // the shared pure module
  out.textContent = result.ok ? result.text : result.error;
  history.replaceState(null, '', `${location.pathname}?${params}`);
}
for (const [k, v] of new URLSearchParams(location.search)) {
  if (form.elements[k]) form.elements[k].value = v;
}
form.addEventListener('input', run);
form.addEventListener('submit', (e) => { e.preventDefault(); run(); });
if (location.search) run();
```

Put the result in an element with `aria-live="polite"` so screen readers hear the update. Use `<output for="a b">` where it fits.

## Next.js (App Router)

- `app/tools/<slug>/page.tsx` is a server component that renders the explanation and worked example. Keep it static: do not read `searchParams` there unless you want the page to render dynamically on each request.
- The interactive form is a client component using `useSearchParams()` and `useRouter().replace()`. Wrap it in `<Suspense>` with the static form as the fallback, or the build bails out of static rendering above it.
- If you do want server-computed results for no-JS visitors, read `searchParams` in the page (a Promise in Next.js 15 and later: `const sp = await searchParams`), compute with the shared module, and accept that the route becomes dynamic.
- Metadata: `export const metadata = { alternates: { canonical: '/tools/<slug>' } }` with `metadataBase` set in the root layout. All query variants then canonicalize to the clean URL. For promoted pages under `app/tools/<slug>/[preset]/page.tsx`, use `generateStaticParams` from the curated list and a self canonical.
- Sitemap: add the tool and promoted pages in `app/sitemap.ts`.

## Astro

- `src/pages/tools/<slug>.astro` prerenders the full explanation. The calculator is an island (`client:visible` or `client:load`) or a plain `<script>` with the shared snippet.
- `Astro.url.searchParams` is empty during prerendering. For server-computed results, set `export const prerender = false` on that page (needs an adapter) and render the result from the query.
- Canonical: `<link rel="canonical" href={new URL('/tools/<slug>', Astro.site)} />` in the layout head. Promoted pages: `src/pages/tools/<slug>/[preset].astro` with `getStaticPaths()` from the curated list.
- Sitemap: `@astrojs/sitemap` picks up prerendered routes; filter out anything gated.

## SvelteKit

- `src/routes/tools/<slug>/+page.svelte` with `export const prerender = true` in `+page.ts`. Reading `url.searchParams` during prerendering throws, so read the query on the client (`page.url` from `$app/state`, or `$page` from `$app/stores` on older versions) inside the component.
- For server results, drop `prerender` and read `url.searchParams` in `+page.server.ts` `load`. A `<form method="GET">` is progressively enhanced by the router automatically.
- Canonical in `<svelte:head>`. Promoted pages: `src/routes/tools/<slug>/[preset]/+page.ts` with an `entries()` export listing the curated presets.

## Nuxt

- `pages/tools/<slug>.vue`; prerender with `routeRules: { '/tools/<slug>': { prerender: true } }` or render on the server.
- Read `useRoute().query` to prefill; write back with `router.replace({ query })`.
- `useHead({ link: [{ rel: 'canonical', href: 'https://<site>/tools/<slug>' }] })`; `useSeoMeta({ robots: 'noindex' })` only on gated pages.

## Remix and React Router v7 (framework mode)

- The route `loader` reads `new URL(request.url).searchParams`, computes with the shared module, and returns the result, so no-JS visitors get it server-rendered. `<Form method="get">` works with and without JavaScript.
- Emit the canonical to the clean URL from the route's `meta` (or `links`) export regardless of the query.

## Gatsby

- `src/pages/tools/<slug>.tsx` is statically built; read `location.search` on the client. Canonical through the `Head` export. Promoted pages through `createPages` in `gatsby-node`.

## Hugo, Eleventy, Docusaurus, Jekyll, plain HTML

- The page is a normal content file (Markdown or a template) holding the intro, formula, assumptions, worked example, and related links. Add the form and the shared snippet as a small inline or bundled script.
- Static hosts serve the same HTML for every query, so a static `<link rel="canonical">` to the clean URL already covers all variants.
- Promoted pages: a data file (`data/tools/<slug>-presets.yaml`, `_data/presets.json`) feeding a list template or pagination (`pagination` in Eleventy, content adapters or `.Site.Data` in Hugo).
- Docusaurus: a page in `src/pages/` or an MDX doc with a React component; canonical via `<Head>`.

## Backend-rendered sites (Django, Rails, Laravel, Express, Flask, Phoenix)

- A GET view reads the query, validates it with the same schema the API uses, computes with the shared module (or a server port of it with the same test vectors), and renders the template with the result.
- Set the canonical in the template from the route name, never from the request URL, so query variants cannot become self-canonical.

## Checks

```bash
# Clean page: content and worked example are in the raw HTML
curl -s https://<site>/tools/<slug> | grep -c 'Worked example'
# Query variant: canonical points at the clean URL (or robots says noindex)
curl -s 'https://<site>/tools/<slug>?a=1&b=2' | grep -Eo '<link[^>]+rel="canonical"[^>]*>|<meta[^>]+name="robots"[^>]*>'
```

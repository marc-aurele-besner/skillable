# Core Web Vitals: causes and fixes

Definitions and thresholds: https://web.dev/articles/vitals. Google Search and page experience: https://developers.google.com/search/docs/appearance/core-web-vitals. CrUX API: https://developer.chrome.com/docs/crux/api. web-vitals library: https://github.com/GoogleChrome/web-vitals.

| Metric | Good | Needs improvement | Poor | Measured at |
|--------|------|-------------------|------|-------------|
| LCP | at most 2.5 s | up to 4 s | over 4 s | p75 of page loads |
| INP | at most 200 ms | up to 500 ms | over 500 ms | p75 of page loads (replaced FID in March 2024) |
| CLS | at most 0.1 | up to 0.25 | over 0.25 | p75 of page loads |
| TTFB (diagnostic, not a Core Web Vital) | at most 0.8 s | up to 1.8 s | over 1.8 s | p75 |

CrUX data is a rolling 28-day window from opted-in Chrome users. URL-level data exists only for pages with enough traffic; otherwise use origin-level data or the site's own RUM.

## LCP

LCP breaks into four parts; fix the largest:

1. **TTFB**: server time, redirects, no edge cache. Fix: static generation or ISR for public pages, CDN caching of HTML, fewer redirect hops, faster data queries (indexes, caching).
2. **Resource load delay**: the LCP resource is found late (CSS background, set by JS, lazy-loaded, behind a client fetch). Fix: a real `<img>` in the server HTML, no `loading="lazy"`, `fetchpriority="high"`, `<link rel="preload" as="image" imagesrcset=... imagesizes=...>` when discovery is still late.
3. **Resource load duration**: too many bytes. Fix: correct `srcset` and `sizes`, AVIF or WebP, compression, a nearby CDN.
4. **Element render delay**: render-blocking CSS, fonts, synchronous scripts, or client rendering of the element. Fix: critical CSS, `defer` or `async` scripts, server rendering of the LCP text, preload of the font used by LCP text.

Stack notes:

- Next.js: `next/image` with `priority` (newer versions use `preload` or `fetchPriority`; check the installed version), `next/font` for self-hosted fonts with automatic fallback metrics, server components for LCP text, `revalidate` or static rendering for public templates.
- Astro: `<Image>` or `<Picture>` from `astro:assets` with `loading="eager"` and `fetchpriority="high"` on the hero; ship zero JS by default; islands only where needed.
- Nuxt: `<NuxtImg preload>` or `<NuxtPicture>`; `routeRules` with `swr` or `isr` for caching; `@nuxt/fonts` for font fallbacks.
- SvelteKit: `@sveltejs/enhanced-img`; `export const prerender = true` for static templates.
- Gatsby: `GatsbyImage` with `loading="eager"` for the hero.
- Hugo, Eleventy, plain HTML: image processing pipelines (`Resize`, `@11ty/eleventy-img`) and hand-set `fetchpriority`.

## INP

INP is input delay plus processing time plus presentation delay of the slowest interactions.

- Long tasks during load (hydration, third-party tags) make early clicks slow: reduce JavaScript on content templates (server components, islands, partial or lazy hydration), split code per route, defer third parties until idle or interaction.
- Heavy handlers: do the visible update first, then yield (`await scheduler.yield()` where supported, else `await new Promise(r => setTimeout(r, 0))`) before analytics, storage, or recomputation.
- Large DOM and re-renders: virtualize long lists, memoize expensive components, avoid layout thrashing (reading layout after writing styles in a loop), use `content-visibility: auto` for off-screen sections.
- Use the `web-vitals` attribution build (`onINP(cb)` with `attribution.interactionTarget`, `attribution.longAnimationFrameEntries`) to find the exact element and script.

## CLS

- Unsized media: `width` and `height` attributes or CSS `aspect-ratio` on `img`, `video`, `iframe`, embeds, and ad slots.
- Injected content: cookie banners, promos, and ads inserted above content. Reserve space, overlay them, or place them below the fold.
- Fonts: fallback fonts with `size-adjust`, `ascent-override`, `descent-override` to match the web font; `font-display: optional` for non-critical fonts.
- Client-rendered content swapping in: skeletons with the same dimensions as the final content, or render on the server.
- Animations: animate `transform` and `opacity`, not `top`, `left`, `width`, or `height`.
- Shifts within 500 ms of a user input do not count.

## Back and forward cache

Pages restored from bfcache report near-zero LCP and CLS for that navigation. Blockers: `unload` listeners, `Cache-Control: no-store` on the document, open connections. Chrome DevTools Application panel tests eligibility.

## Prerendering likely next pages

The Speculation Rules API (`<script type="speculationrules">`) lets Chromium browsers prefetch or prerender likely next pages, which makes those navigations near-instant. It is Chromium-only and costs server load; use moderate eagerness and only for public, cacheable pages.

## RUM snippet (adapt to the site's existing analytics endpoint)

```js
import { onLCP, onINP, onCLS } from 'web-vitals/attribution';
const send = (m) => navigator.sendBeacon('/api/vitals', JSON.stringify({
  name: m.name, value: m.value, rating: m.rating,
  template: document.documentElement.dataset.template, // set by the layout, e.g. "products/[slug]"
  target: m.attribution?.interactionTarget   // INP
    || m.attribution?.largestShiftTarget      // CLS
    || m.attribution?.target || m.attribution?.element, // LCP (name differs by library version)
}));
onLCP(send); onINP(send); onCLS(send);
```

Send the template label, not the full URL or any user identifier.

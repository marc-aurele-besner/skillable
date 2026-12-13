# Hreflang and locale recipes

Reference for `international-seo`. Check each recipe against the framework version in the repo.

## The rules in one place

- Each page in a set of translations lists **every** member of the set, **including itself**, plus one `x-default`.
- Return links are required: if A lists B, B must list A. One-way annotations are ignored.
- Codes: ISO 639-1 language (`fr`), optionally a hyphen and an ISO 3166-1 alpha-2 region (`fr-CA`). A script subtag is allowed (`zh-Hant`, `zh-Hans`). Region alone is invalid (`be`), and so are `en-UK` (use `en-GB`) and `jp` (use `ja`).
- URLs are absolute and fully qualified, return 200, are indexable, and canonicalize to themselves.
- Pick one method per page type: HTML `<link>` in the head, an HTTP `Link` header (useful for PDFs), or `xhtml:link` in the sitemap. If two are used, they must agree.
- `x-default` points to the page for users whose language matches none of the set: usually the language selector or the default locale.
- Open Graph uses underscores: `og:locale` is `fr_FR`, not `fr-FR`.
- Bing has said it leans on `<html lang>` and the `content-language` meta tag for language and gives hreflang less weight, so set `lang` correctly even when hreflang is complete.

```html
<link rel="alternate" hreflang="en" href="https://example.com/batteries/cr2032" />
<link rel="alternate" hreflang="fr" href="https://example.com/fr/piles/cr2032" />
<link rel="alternate" hreflang="de" href="https://example.com/de/batterien/cr2032" />
<link rel="alternate" hreflang="x-default" href="https://example.com/batteries/cr2032" />
<link rel="canonical" href="https://example.com/fr/piles/cr2032" />
```

Sitemap form (each `<url>` repeats the full set):

```xml
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
        xmlns:xhtml="http://www.w3.org/1999/xhtml">
  <url>
    <loc>https://example.com/fr/piles/cr2032</loc>
    <xhtml:link rel="alternate" hreflang="en" href="https://example.com/batteries/cr2032"/>
    <xhtml:link rel="alternate" hreflang="fr" href="https://example.com/fr/piles/cr2032"/>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://example.com/batteries/cr2032"/>
  </url>
</urlset>
```

## Per stack

| Stack | Hreflang and canonical | Redirect behavior to check |
|-------|------------------------|----------------------------|
| Next.js App Router | `generateMetadata` returns `alternates: { canonical, languages: { en: ..., fr: ..., 'x-default': ... } }`; `app/sitemap.ts` entries accept `alternates.languages` | `next-intl` middleware: `localeDetection: false`, or limit detection to `/`; custom middleware reading `Accept-Language` |
| Next.js Pages Router | `next.config.js` `i18n`, tags in `next/head` | `i18n.localeDetection: false` |
| Astro | `i18n` config (`locales`, `defaultLocale`, `routing.prefixDefaultLocale`), tags in the base layout using `getRelativeLocaleUrl`; `@astrojs/sitemap` `i18n: { defaultLocale, locales }` writes `xhtml:link` | `i18n.routing.redirectToDefaultLocale`, any middleware using `preferredLocale` |
| Nuxt | `@nuxtjs/i18n` with `baseUrl` set; `useLocaleHead()` (in `app.vue` or the layout) outputs `lang`, hreflang, `x-default`, and canonical; `@nuxtjs/sitemap` reads i18n | `detectBrowserLanguage: { redirectOn: 'root', useCookie: true }` or `false` |
| SvelteKit | Paraglide JS (`reroute` hook, `localizeHref`) or a `[lang]` param; tags in `+layout.svelte` `<svelte:head>`; `handle` hook sets `<html lang>` via `transformPageChunk` | `handle` hooks that redirect on `accept-language` |
| Gatsby | `gatsby-plugin-react-i18next` or `gatsby-theme-i18n` with tags in the `Head` export | client-side `navigator.language` redirects |
| Hugo | `languages` in config; head partial loops `.AllTranslations` for hreflang and `.Permalink` for canonical; Hugo writes a sitemap index per language | none built in |
| Eleventy | `EleventyI18nPlugin` (`locale_links` filter) for alternates in the layout | none built in |
| Docusaurus | Built-in `i18n`: hreflang and `x-default` are emitted for each locale; set `i18n.localeConfigs.<locale>.htmlLang` | none built in |
| Django | `i18n_patterns` in urls; `LocaleMiddleware` | `LocaleMiddleware` redirects `/` and unprefixed paths using `Accept-Language`; set `prefix_default_language=False` or keep it to the root |
| Rails | `scope "(:locale)"` routes; tags in the layout from `I18n.available_locales` | `before_action` that reads `request.env['HTTP_ACCEPT_LANGUAGE']` |
| Laravel | `mcamara/laravel-localization` (`getSupportedLocales`) | `localeSessionRedirect`, `localizationRedirect` middleware |

## Translation status

A page belongs in the hreflang set for a locale only if its main content exists in that locale. Derive this from data:

- Message catalogs: the page's keys exist in the locale file and differ from the default.
- CMS: a published localized entry exists (Contentful, Sanity, Strapi, Storyblok, and Payload all expose per-locale status).
- Markdown: a translated file exists (`content/fr/...`, `i18n/fr/docusaurus-plugin-content-docs/...`, `index.fr.md` in Hugo).

Pages that fall back to default-language text: not generated under the locale, or generated with `noindex`, excluded from hreflang sets and locale sitemaps.

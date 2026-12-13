# Quick checks for the nine areas

Each check takes a few minutes and uses only GET requests to the site's own host. Replace `https://example.com` and the sample paths with real ones: one URL per indexable template from the route map or `intents.json`. Keep the output: the report quotes it as evidence.

## 1. Crawlability (deep: `crawlability`)

```bash
curl -s https://example.com/ | grep -oE '<a [^>]*href="[^"#]+' | wc -l          # real links on the home page
curl -s https://example.com/products | grep -oE 'href="/products/[^"]+' | sort -u | wc -l
for ua in "Mozilla/5.0" "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"; do
  curl -s -o /dev/null -A "$ua" -w "%{http_code} %{time_total}s\n" https://example.com/products; done
grep -rnE 'onClick=.*(router\.push|navigate\()' --include=*.{tsx,jsx,vue,svelte} . | grep -v node_modules | wc -l
```

Pass: list pages link to detail pages with `<a href>`; bot user agents get the same 200 as a browser.

## 2. Rendering (deep: `rendering-optimization`)

Compare the checker's `words` per URL with what a browser shows. Pass: each indexable template's raw HTML contains its H1 and main text. Grep a distinctive sentence:

```bash
curl -s https://example.com/products/sample | grep -c "a sentence from the main content"
```

## 3. Indexability (deep: `indexability`)

```bash
curl -sI https://example.com/ | grep -i x-robots-tag
curl -s https://example.com/ | grep -io '<meta[^>]*name="robots"[^>]*>'
curl -s -o /dev/null -w "%{http_code}\n" https://example.com/products/zz-does-not-exist-123
grep -rniE "noindex" --include=*.{ts,tsx,js,mjs,astro,vue,svelte,html,toml,json} . | grep -v node_modules | head
```

Pass: no `noindex` on production indexable pages; made-up slugs return 404.

## 4. Robots (deep: `robots-optimization`)

```bash
curl -s -o /dev/null -w "%{http_code} %{content_type}\n" https://example.com/robots.txt
curl -s https://example.com/robots.txt
```

Pass: 200 `text/plain` (or 404 on purpose); no rule blocks a `live` intent URL or a CSS, JS, or image path used to render; `Sitemap:` line present; AI search bots (`OAI-SearchBot`, `Claude-SearchBot`, `PerplexityBot`) not blocked without a recorded reason.

## 5. Canonicals (deep: `canonical-optimization`)

```bash
for u in http://example.com https://www.example.com https://example.com/products/ "https://example.com/products?utm_source=x"; do
  printf '%s -> ' "$u"; curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' "$u"; done
```

Pass: variants redirect in one hop to the canonical form; the checker shows self canonicals.

## 6. Sitemap (deep: `sitemap-optimization`)

```bash
curl -s https://example.com/sitemap.xml | head -20
curl -s https://example.com/sitemap.xml | grep -c '<loc>'
curl -s https://example.com/sitemap.xml | grep -o '<lastmod>[^<]*' | sort -u | wc -l
```

Pass: exists and is generated; the checker finds no non-200 or `noindex` URLs in it; URL count is close to the number of indexable pages; `lastmod` values vary.

## 7. Metadata (deep: `metadata-optimization`)

From the checker: duplicate titles and descriptions, missing ones, H1 count. Pass: each indexable template produces unique titles that name the page's subject.

## 8. Structured data (deep: `structured-data`)

From the checker: `jsonld_blocks` and `jsonld_errors` per template. Open one block per template and compare its values with the visible page. Pass: blocks parse, types fit the content, no invisible ratings, prices, or reviews.

## 9. Core Web Vitals (deep: `core-web-vitals`)

Needs field data: an owner-supplied Chrome UX Report API key, a PageSpeed Insights run, or a Search Console Core Web Vitals export. Without any, mark the area "unknown" and note what is needed; do not grade it from a single lab run.

```bash
curl -s "https://www.googleapis.com/pagespeedonline/v5/runPagespeed?url=https%3A%2F%2Fexample.com%2Fproducts%2Fsample&strategy=mobile" \
  | python3 -c "import sys,json; d=json.load(sys.stdin).get('loadingExperience',{}); print({k:v.get('percentile') for k,v in d.get('metrics',{}).items()})"
```

Pass: LCP at most 2.5 s, INP at most 200 ms, CLS at most 0.1 at p75 on mobile for the top search templates.

# robots.txt rules and crawler names

Standard: RFC 9309 (https://www.rfc-editor.org/rfc/rfc9309). Google's implementation: https://developers.google.com/search/docs/crawling-indexing/robots/robots_txt. Bing: https://www.bing.com/webmasters/help/how-to-create-a-robots-txt-file-cb7c31ec.

## How crawlers read the file

- One file per scheme, host, and port: `https://example.com/robots.txt` does not cover `https://www.example.com` or `https://shop.example.com`.
- Groups: a crawler picks the group whose `User-agent` most specifically matches its product token, and ignores every other group, including `*`. Several groups naming the same token are merged. Matching on the token is case-insensitive.
- Rules: `Allow` and `Disallow` match the URL path plus query from its start. The most specific rule (the longest matching path, counted in characters) wins. On a tie between `Allow` and `Disallow`, Google applies `Allow` (the least restrictive).
- Wildcards: `*` matches any sequence of characters, `$` anchors the end. Nothing else is special. Paths are case-sensitive.
- `Disallow:` with an empty value allows everything. `Disallow: /` blocks everything.
- Google processes the first 500 KiB and ignores the rest.
- Google caches the file for up to 24 hours, so changes are not instant.
- Status codes (Google): 2xx: rules apply. 3xx: followed up to five hops. 4xx other than 429: treated as if there were no file (everything allowed). 5xx and 429: crawling of the whole site pauses; if the error lasts a long time (about 30 days) Google falls back to the last cached copy or to no restrictions.
- Unsupported by Google: `Noindex`, `Nofollow`, `Crawl-delay` (Bing and Yandex honor `Crawl-delay`). `Sitemap:` is supported by all major engines and is independent of groups.

## What robots.txt does not do

- It does not remove a page from the index. A disallowed URL linked from elsewhere can still be indexed and shown without a snippet. Use `noindex` (meta or `X-Robots-Tag`) and keep the URL crawlable until it drops out.
- It does not hide anything: the file is public and lists the paths you block. Protect private areas with authentication.
- A blocked page's canonical, `noindex`, hreflang, and links are invisible to crawlers.

## Search engine crawlers (tokens to use in User-agent)

Check vendor docs before relying on a token; lists change.

| Vendor | Token | Notes | Docs |
|--------|-------|-------|------|
| Google | `Googlebot` | Covers smartphone and desktop crawlers | https://developers.google.com/search/docs/crawling-indexing/google-common-crawlers |
| Google | `Googlebot-Image`, `Googlebot-Video`, `Googlebot-News` | Fall back to `Googlebot` rules if not named | same |
| Google | `Storebot-Google` | Shopping | same |
| Google | `AdsBot-Google`, `AdsBot-Google-Mobile` | Ignore the `*` group; must be named to be restricted | https://developers.google.com/search/docs/crawling-indexing/google-special-case-crawlers |
| Google | `Google-Extended` | A control token for Gemini training and grounding, not a crawler; does not affect Search | https://developers.google.com/search/docs/crawling-indexing/google-common-crawlers |
| Microsoft | `Bingbot` | Bing index, also used by Copilot and many AI products | https://www.bing.com/webmasters/help/which-crawlers-does-bing-use-8c184ec0 |
| Apple | `Applebot` | Spotlight, Siri, Safari suggestions; `Applebot-Extended` is a training control token | https://support.apple.com/en-us/119829 |
| DuckDuckGo | `DuckDuckBot` | | https://duckduckgo.com/duckduckgo-help-pages/results/duckduckbot |
| Yandex | `YandexBot` | Honors `Crawl-delay` and `Clean-param` | https://yandex.com/support/webmaster/controlling-robot/robots-txt.html |
| Baidu | `Baiduspider` | | |
| Naver | `Yeti` | | |
| Seznam | `SeznamBot` | | |

## AI search and user-triggered bots (keep working)

| Vendor | Search or index | User-triggered fetch | Training (owner's policy, see `ai-crawler-access`) |
|--------|-----------------|----------------------|------------------|
| OpenAI | `OAI-SearchBot` | `ChatGPT-User` | `GPTBot` |
| Anthropic | `Claude-SearchBot` | `Claude-User` | `ClaudeBot` |
| Perplexity | `PerplexityBot` | `Perplexity-User` | none listed |

User-triggered fetchers may not apply `robots.txt` the same way as crawlers (vendors document this differently). Do not rely on `robots.txt` alone to keep them out, and do not block them by accident.

## Verifying that a hit is really a search bot

User-agent strings are trivial to fake. Google and Bing document reverse DNS then forward DNS verification (`host <ip>` must end in `googlebot.com`, `google.com`, or `search.msn.com`, and resolve back to the same IP). Google also publishes IP range JSON files. Use this only on aggregated log data, never publish IPs.

## Common trap patterns

```text
User-agent: *
Disallow: /search
Disallow: /*?*q=
Disallow: /*?*sort=
Disallow: /*?*sessionid=
Disallow: /cart
Disallow: /checkout
Disallow: /account
Disallow: /api/
Allow: /api/og/

Sitemap: https://example.com/sitemap.xml
```

Adapt every line to the site's real routes; a pattern that matches nothing is noise, and one that matches real content is damage.

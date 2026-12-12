# AI crawlers, fetchers, and control tokens

Checked against vendor documentation in December 2026. Tokens change: before editing `robots.txt`, open the vendor page in the last column and prefer it over this table.

Three roles matter, because they have different consequences when blocked:

- **Training**: collects content that may be used to train models. Blocking it is a policy choice with no direct effect on being cited in AI search answers. The owner decides.
- **Search / retrieval**: builds the index an AI search product answers from. Blocking it removes the site from that product's answers and citations.
- **User-triggered**: fetches a page live because a user asked about it or pasted the link. Blocking it stops the assistant from reading the page when someone asks for it. Several vendors say these fetchers may not follow `robots.txt`, because a person initiated the request.

## Table

| Vendor | Token | Role | Own crawler? | Follows robots.txt | Docs |
|--------|-------|------|--------------|--------------------|------|
| OpenAI | `GPTBot` | Training | yes | yes | https://developers.openai.com/api/docs/bots |
| OpenAI | `OAI-SearchBot` | Search (ChatGPT search) | yes | yes | same |
| OpenAI | `ChatGPT-User` | User-triggered (ChatGPT, GPT Actions) | yes | "robots.txt rules may not apply" | same |
| Anthropic | `ClaudeBot` | Training | yes | yes, also `Crawl-delay` | https://support.claude.com/en/articles/8896518 |
| Anthropic | `Claude-SearchBot` | Search | yes | yes | same |
| Anthropic | `Claude-User` | User-triggered | yes | yes, per Anthropic | same |
| Perplexity | `PerplexityBot` | Search (not used for training, per Perplexity) | yes | yes | https://docs.perplexity.ai/guides/bots |
| Perplexity | `Perplexity-User` | User-triggered | yes | "generally ignores robots.txt" | same |
| Google | `Googlebot` | Search; AI Overviews and AI Mode use the Search index | yes | yes | https://developers.google.com/search/docs/crawling-indexing/google-common-crawlers |
| Google | `Google-Extended` | Control token: training of future Gemini models and grounding outside Search. Does not affect Search inclusion, ranking, or AI Overviews | **no**, Googlebot crawls | n/a (it is the robots.txt control) | https://developers.google.com/crawling/docs/google-extended |
| Google | `GoogleOther` | Generic R&D fetches, no product effect | yes | yes | common crawlers page |
| Google | `Google-CloudVertexBot` | Crawls requested by site owners for Vertex AI Agents | yes | yes | common crawlers page |
| Microsoft | `bingbot` | Search; Bing's index grounds Copilot and is used by other AI search products | yes | yes | https://www.bing.com/webmasters/help/which-crawlers-does-bing-use-8c184ec0 |
| Apple | `Applebot` | Search (Spotlight, Siri, Safari); may also be used for model training | yes | yes | https://support.apple.com/en-us/119829 |
| Apple | `Applebot-Extended` | Control token: Apple foundation-model training. Does not affect search | **no**, Applebot crawls | n/a | same |
| DuckDuckGo | `DuckAssistBot` | Real-time fetches for AI-assisted answers; not used for training, per DuckDuckGo | yes | yes (about 72 h to apply) | https://duckduckgo.com/duckduckgo-help-pages/results/duckassistbot |
| Amazon | `Amazonbot` | General; may be used to train Amazon models | yes | yes (no `Crawl-delay`) | https://developer.amazon.com/amazonbot |
| Amazon | `Amzn-SearchBot` | Search (Alexa and Amazon search); not training | yes | yes; falls back to rules for other search bots if not named | same |
| Amazon | `Amzn-User` | User-triggered (Alexa live answers) | yes | "may not follow all robots.txt directives" | same |
| Meta | `meta-externalagent` | Training of foundation models and direct indexing | yes | yes | https://developers.facebook.com/docs/sharing/webmasters/web-crawlers |
| Meta | `meta-webindexer` | AI search results and citations in Meta AI | yes | yes | same |
| Meta | `meta-externalfetcher` | User-triggered | yes | "may bypass robots.txt" | same |
| Meta | `facebookexternalhit` | Link previews when shared | yes | mostly | same |
| Common Crawl | `CCBot` | Open web archive, widely used as AI training data | yes | yes | https://commoncrawl.org/ccbot |

Other agents appear regularly (for example ByteDance's `Bytespider`, Mistral's `MistralAI-User`). Only add rules for an agent after reading its vendor's own page.

## Rules that catch people out

- **A named group replaces `*`.** A crawler that finds a `User-agent` group naming it ignores the `*` group entirely (RFC 9309). If you add `User-agent: OAI-SearchBot` with one `Disallow`, it no longer sees the `Disallow: /admin/` lines under `*`. Repeat shared rules in every named group.
- **Several `User-agent` lines can share one group**, and several groups for the same agent are merged.
- **Longest match wins**; on a tie, `Allow` wins. `*` and `$` are the only wildcards.
- **robots.txt is per host.** `docs.example.com` needs its own file.
- **An unreachable `robots.txt` (5xx, timeout) means "disallow everything"** for compliant crawlers; a 404 means "no restrictions".
- **robots.txt controls crawling, not indexing.** A disallowed URL can still appear as a bare link. To keep a page out of answers, it must be crawlable and carry `noindex`.
- **Blocking `Googlebot` or `bingbot` to "opt out of AI" also removes the site from search.** Never do it for that reason.
- **Google AI features:** a page must be indexed and eligible for a snippet. `nosnippet`, `max-snippet`, and `data-nosnippet` limit what can be shown, including in AI Overviews and AI Mode. Google Search Console has a "Search generative AI control" for grounding in Search AI features (https://support.google.com/webmasters/answer/16908024): that is an owner action in the console, not a repo change.
- **Bing:** Bing documents `noarchive` and `nocache` meta values as controls on how content is used in its AI answers; check Bing's current help before relying on them.
- **AI preference signals:** an IETF working group (AI Preferences, `aipref`) is drafting a shared vocabulary for training and usage preferences, and Google and Anthropic reference such a signal. Treat it as not final; do not rely on it alone.

## Below robots.txt: WAF, CDN, and host settings

`robots.txt` is a request; these are enforcement, and they do not show up in the repo:

- **Cloudflare**: AI crawler blocking (the "Block AI bots" setting, managed under AI Crawl Control) can return 403 to AI user agents and verified AI bots regardless of `robots.txt`. Cloudflare has enabled AI-crawler blocking by default for many new zones since mid-2025. Its "managed robots.txt" option can prepend AI rules to the served file, so the live file differs from the repo's. Bot Fight Mode and Super Bot Fight Mode can also challenge crawlers.
- **Vercel**: Firewall managed rules include an AI bots ruleset; Attack Challenge Mode challenges all bots except verified ones.
- **Others**: AWS WAF Bot Control, Akamai Bot Manager, Fastly bot management, Netlify and host-level rate limits, and server rules in Nginx or Apache that match user agents.

How to tell: compare the live `robots.txt` with the repo's, run `scripts/check_ai_access.py`, and ask the owner to check the CDN dashboard and its bot analytics. A spoofed user agent is not proof either way: CDNs verify real bots by IP range and reverse DNS.

## Example policies

Allow everything (the default for most sites that want to be found):

```text
User-agent: *
Disallow: /admin/
Disallow: /api/

Sitemap: https://example.com/sitemap.xml
```

Opt out of training, stay citable (write only when the owner asks for it):

```text
User-agent: GPTBot
User-agent: ClaudeBot
User-agent: Google-Extended
User-agent: Applebot-Extended
User-agent: CCBot
User-agent: meta-externalagent
Disallow: /

User-agent: *
Disallow: /admin/
Disallow: /api/

Sitemap: https://example.com/sitemap.xml
```

Note the trade-offs to state to the owner: `Amazonbot` and `Applebot` serve both search and training and have no separate training token except `Applebot-Extended`; blocking `meta-externalagent` may also affect Meta's indexing; blocking `CCBot` keeps the site out of Common Crawl, which some research and non-AI uses depend on.

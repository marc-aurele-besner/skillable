# Skill map: the 74 discoverability skills

For each skill: what it does, the evidence that it applies, the evidence that it does not, and what it depends on. Decide from the profile; do not run a skill to find out.

Legend for **Needs**: skills that should run (or already be satisfied) first.

## Shortcuts

One fact about the site settles many rows. Record the fact once as the evidence for all of them.

| If the site has | Not applicable without further checks |
|-----------------|----------------------------------------|
| No structured set of objects (brochure site, blog, single app) | `entity-pages`, `category-pages`, `attribute-pages`, `combination-pages`, `comparison-tools`, `original-research`, `statistics-pages` |
| Fewer than about 20 indexable pages | `keyword-cannibalization`, `content-consolidation`, `topic-clusters`, `pillar-pages`, `crawl-depth-optimization` |
| One language and market | `international-seo` |
| No video | `video-seo` |
| No public API | `api-discoverability` |
| No on-site search, filters, or 404 logs | `internal-search-mining`, `zero-result-analysis` |
| Nothing tied to a place | `location-pages` |
| A launch less than six months ago | `content-decay` |

| If this is true | Do it first, before sizing content work |
|-----------------|------------------------------------------|
| Key routes are empty without JavaScript | `rendering-optimization` |
| Production sends `noindex`, or robots.txt blocks valuable paths | `indexability`, `robots-optimization` |
| No technical audit in `reports/` | `technical-seo`, which says which other technical skills are needed |

## 1. Technical SEO: can it be found at all?

| Skill | Does | Applies when | Not when | Needs |
|-------|------|--------------|----------|-------|
| `technical-seo` | Fast audit across the technical group; fixes cheap blockers; routes deep work | Always worth a first pass on a site that has not had one | A recent audit report in `reports/` shows no P0 or P1 items | none |
| `crawlability` | Crawlers can reach every valuable URL | Links rendered by JS only, `onclick` navigation, infinite scroll without paginated URLs, faceted URLs trapping crawlers, login walls on public content, 4xx/5xx in crawl | All content reachable through plain `<a href>` links within a few clicks | none |
| `indexability` | Finds `noindex`, `X-Robots-Tag`, blocked or inaccessible pages | Pages missing from the index, stray `noindex` in layouts, staging config leaking to production, soft 404s | Indexed count matches the sitemap and the gate | none |
| `sitemap-optimization` | Dynamic, segmented sitemaps with real `lastmod` | No sitemap, a static or stale one, one sitemap near 50,000 URLs, `lastmod` equal to build time for every URL, non-canonical URLs listed | Generated from the route source, segmented, accurate | `indexability` |
| `robots-optimization` | robots.txt for search engines and AI crawlers | Missing robots.txt, `Disallow` on valuable paths, blocking CSS or JS, no `Sitemap:` line, crawl traps not disallowed | Clean and intentional | none |
| `canonical-optimization` | Resolves duplicate URLs | Trailing slash, case, `www`, protocol, query-parameter, or pagination duplicates; canonicals missing or pointing elsewhere | One URL per page, self canonicals everywhere | `indexability` |
| `metadata-optimization` | Titles, descriptions, page-specific metadata | Missing, duplicate, truncated, or templated-to-sameness titles and descriptions | Unique, descriptive metadata on every indexable route | none |
| `structured-data` | Schema.org JSON-LD for page types | Page types with matching Schema.org types and visible data (products, articles, organizations, events, software, datasets) without markup, or invalid markup | Valid markup on every eligible template | none |
| `core-web-vitals` | LCP, INP, CLS on templates that carry search traffic | Field data (CrUX or RUM) poor on key templates, heavy hero images, layout shift, long tasks | All key templates "good" at the 75th percentile | none |
| `rendering-optimization` | Important content without JavaScript | SPA or client-fetched content, empty HTML for key routes, content behind hydration | SSG or SSR already ships the content in HTML | none |

## 2. Content expansion and programmatic SEO: is every intent served?

| Skill | Does | Applies when | Not when | Needs |
|-------|------|--------------|----------|-------|
| `entity-pages` | A page per meaningful object | Named objects in the data without complete, indexable pages | No structured set of objects, or every one already has a full page | foundations |
| `faq-pages` | One page per real question | Real questions in support, docs, search logs, or data that need more than one sentence | Questions are trivial, or already answered by dedicated pages | `search-intent-mapping` at scale |
| `glossary-pages` | A dictionary with one page per term | The domain has jargon, units, acronyms, or terms visitors look up | Plain-language domain with no terminology | none |
| `comparison-pages` | X vs Y pages | Entities that people genuinely weigh against each other (same category, substitutes) with comparable attributes | No comparable entities, or too few attributes to compare | `entity-pages` |
| `alternative-pages` | Alternatives to a product, concept, or solution | The site can name and fairly describe real alternatives with data | No real substitutes, or claims cannot be grounded | `entity-pages` |
| `how-to-pages` | Step-by-step guides | Tasks users perform with the product or domain (replace, install, configure, choose) | No procedural knowledge on the site or in its data | none |
| `use-case-pages` | Pages per application or scenario | Distinct scenarios with different requirements and real substance for each | Use cases would differ only by name | none |
| `problem-solution-pages` | A stated problem and approaches to it | Users arrive with goals or pains the site's knowledge can solve | Nothing the site knows solves stated problems | none |
| `troubleshooting-pages` | Symptom or error, causes, diagnostics, fixes | Errors, symptoms, failure modes in docs, support, or data | No failure modes to describe | none |
| `category-pages` | Categories as standalone landing pages | Categories exist but are bare lists, client-filtered, or not indexable | Categories already have intros, guidance, and curation | `entity-pages` |
| `attribute-pages` | Pages for shared characteristics | Searchable attributes (voltage, size, material) with enough members per value | Attributes are internal or nobody searches by them | `entity-pages` |
| `combination-pages` | Intersections of attributes or categories | Two-facet sets with at least a few members and plausible demand | Few entities per combination; would bloat the index | `attribute-pages` |
| `listicle-pages` | Curated lists with stated criteria | Data supports ranking or curation by clear criteria ("best for", "smallest", "longest-lasting") | No defensible criteria in the data | `entity-pages` |
| `statistics-pages` | Statistics derived from the site's data | Aggregates, distributions, or trends worth citing, with enough data | Too little data, or numbers would expose individuals | none |
| `example-pages` | Real examples for concepts | Concepts that are easier to grasp with concrete examples the site can supply | No concepts, or no real examples | `glossary-pages` helps |
| `myth-busting-pages` | Misconceptions and confusions | Recurring misconceptions or confusable pairs in support, data, or the domain | No real misconceptions to address | none |
| `audience-pages` | Content for professions or experience levels | Audiences with genuinely different needs, vocabulary, or choices | The answer is the same for everyone | none |
| `location-pages` | Location-specific pages | The site has genuinely local data, inventory, service areas, or regulations | Content would be the same with a city name swapped (doorway pages) | none |
| `historical-pages` | Origins, timelines, changes | Entities or concepts with real history in the data or sources | Nothing to document | none |
| `long-tail-discovery` | Finds underserved intents and routes them | Query exports, internal search, support, or rich data with unexplored intents | Tiny site with every intent covered | `search-intent-mapping` |

## 3. AEO and GEO: can AI systems understand and cite it?

| Skill | Does | Applies when | Not when | Needs |
|-------|------|--------------|----------|-------|
| `answer-engine-optimization` | Concise, direct answers in existing pages | Pages answer questions slowly, bury the answer, or lack question-shaped headings | Answers already lead their sections | `rendering-optimization` |
| `generative-engine-optimization` | Better source for AI-generated answers | Content is vague, unsourced, undated, or lacks specific data | Content is specific, sourced, current | none |
| `conversational-search` | Natural-language and follow-up queries | Content uses only terse keywords; users ask full questions (support, chat logs) | Already conversational and complete | none |
| `content-extractability` | Sections stand alone when extracted | Sections depend on "as above", lack context, or split answers across tabs and accordions hidden from HTML | Sections are self-contained | none |
| `entity-disambiguation` | Concepts, aliases, relationships, distinctions | Ambiguous names, aliases, confusable entities, no `sameAs` | Entities are unambiguous and linked | `entity-pages` |
| `citation-optimization` | Claims easy to verify and attribute | Numbers and claims without sources, dates, or anchors | Already well sourced | none |
| `information-gain` | Original information unavailable elsewhere | The site holds proprietary data, tests, or experience it does not publish | Purely derivative content with no unique inputs | none |
| `ai-crawler-access` | Access for AI search, retrieval, and training crawlers | Unknown or accidental AI bot blocking (robots.txt, WAF, CDN), no policy | Intentional, documented policy verified live | `robots-optimization` |
| `machine-readable-content` | Markdown, JSON, and other representations | Docs or data that agents and tools would consume; entity data with no JSON | Nothing structured to expose | `entity-pages` |
| `llms-txt` | Curated llms.txt and related files | Docs-like or reference sites that want a curated map for LLM tools (experimental) | The owner prefers not to; tiny sites | none |

## 4. Information architecture: is it connected?

| Skill | Does | Applies when | Not when | Needs |
|-------|------|--------------|----------|-------|
| `internal-linking` | Contextual in-body links | Pages mention entities or topics with pages but do not link them | Links already dense and descriptive | new pages built |
| `topic-clusters` | Groups related content into clusters | Many pages on related subjects with no structure between them | Small site or clear structure already | content exists |
| `pillar-pages` | Hub pages for broad topics | Clusters without a comprehensive entry point | Hubs exist and are complete | `topic-clusters` |
| `orphan-page-detection` | Finds pages with no inbound links | Sitemap or generated URLs not linked from anywhere | Link graph shows none | new pages built |
| `breadcrumb-optimization` | Hierarchical navigation and `BreadcrumbList` | Deep hierarchies without breadcrumbs, or breadcrumbs that do not match URLs | Correct breadcrumbs everywhere | none |
| `related-content` | Recommendations between pages | Detail pages are dead ends | Good related blocks exist | `entity-pages` |
| `semantic-linking` | Links that express concept relationships | The data model or glossary holds relationships (is-a, part-of, alternative-to) not shown as links | No relationships to express | `glossary-pages` or `entity-pages` |
| `crawl-depth-optimization` | Fewer clicks to valuable content | Valuable pages more than three or four clicks from home, deep pagination | Shallow structure | new pages built |

## 5. Interactive and utility-driven discovery: is there a reason to visit?

| Skill | Does | Applies when | Not when | Needs |
|-------|------|--------------|----------|-------|
| `calculator-generation` | Calculators and estimators | The data implies formulas users need (life, cost, size, dose, capacity) | No quantitative relationships | `entity-pages` helps |
| `converter-generation` | Unit, format, or standard converters | The domain uses multiple units, sizes, or standards | Single unit system, nothing to convert | none |
| `interactive-tools` | Generators, validators, selectors | Users perform a repeatable task the site can automate | No such task | none |
| `decision-trees` | Questionnaires that recommend | Users must choose among options with clear criteria in the data | Choice is trivial or criteria are not in the data | `entity-pages` |
| `comparison-tools` | Dynamic N-way comparison with shareable URLs | Many comparable entities with shared attributes | Few entities or attributes | `entity-pages` |
| `reference-tables` | Lookup tables and cheat sheets | Data people look up in tables (sizes, equivalents, specs) | Nothing tabular | none |
| `data-visualization` | Charts and visual references | Datasets with trends, distributions, or relationships | Too little data | none |
| `downloadable-resources` | Templates, checklists, datasets, printables | Users need artifacts to take away; data worth downloading | Nothing to download | none |

## 6. Additional discovery channels

| Skill | Does | Applies when | Not when | Needs |
|-------|------|--------------|----------|-------|
| `image-seo` | Image discovery: filenames, alt, captions, context, image sitemaps | Images carry meaning (products, diagrams, charts) and are not optimized for discovery | Decorative images only | none |
| `video-seo` | Video pages, transcripts, thumbnails, `VideoObject` | The site hosts or embeds videos | No video | none |
| `international-seo` | Localized URLs, hreflang, per-locale sitemaps | The site serves several languages or regions | Single language and market | none |
| `feed-generation` | RSS, Atom, JSON Feed | Content updates over time (posts, changelog, new entities, releases) | Static content | none |

## 7. Continuous opportunity finding and protection

| Skill | Does | Applies when | Not when | Needs |
|-------|------|--------------|----------|-------|
| `content-gap-analysis` | Missing topics within the subject | Always once content exists; sharper with query exports | No content yet | none |
| `search-intent-mapping` | Maps intents to pages | Before any large content build; when intents are unclear | Tiny site | none |
| `keyword-cannibalization` | Pages competing for the same intent | Many pages on overlapping topics; GSC shows several URLs per query | Few pages | none |
| `content-decay` | Outdated or declining content refreshed | Content older than a year, or declining clicks in exports | New site | none |
| `content-consolidation` | Merges redundant pages | Near-duplicate or thin overlapping pages | No overlaps | `keyword-cannibalization` |
| `topical-authority` | Coverage of the subject | Site aims to be a reference on a subject | Single-purpose app pages | none |
| `internal-search-mining` | Unsuccessful internal searches into content | Site search exists and logs queries | No site search or no logs | none |
| `zero-result-analysis` | Empty filters, missing entities, unanswered queries | Faceted navigation, site search, or 404 logs | None of those | none |
| `semantic-coverage` | Synonyms, terminology, related concepts | Domain has aliases, abbreviations, regional terms | Uniform vocabulary | none |
| `trust-signals` | Authorship, sourcing, methodology, transparency | Advice, data, health, money, or safety content; anonymous or unsourced pages | Already transparent | none |
| `original-research` | Insights from proprietary data | The database holds aggregates nobody else can publish, above privacy thresholds | No proprietary data | none |
| `agent-readiness` | Functionality usable by autonomous agents | Forms, search, booking, checkout, or tools agents might operate | Brochure site with no actions | none |
| `api-discoverability` | Public API docs and OpenAPI discoverable | The site has a public API | No public API | none |
| `discoverability-regression` | CI guard against discoverability breakage | Any site with a build in CI, once foundations are fixed | No CI and no build | foundations |

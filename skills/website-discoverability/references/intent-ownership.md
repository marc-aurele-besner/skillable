# Which skill owns an intent

Several skills can plausibly build a page for the same search. Give each intent one owner before anything is built, and register it in `intents.json` under that skill. The others link to the page.

## Page types that collide

| The search looks like | Owner | Not |
|-----------------------|-------|-----|
| The name of one thing ("cr2032"), or "what is <thing>" when it has an entity page | `entity-pages` | `glossary-pages`, `faq-pages` |
| "what is <term>" for a concept, unit, or acronym with no entity page | `glossary-pages` | `faq-pages` |
| "how to <task>" | `how-to-pages` | `faq-pages`, `problem-solution-pages` |
| An error, a symptom, "<thing> not working" | `troubleshooting-pages` | `how-to-pages`, `faq-pages` |
| A goal or a pain with several possible approaches | `problem-solution-pages` | `how-to-pages` (one approach), `troubleshooting-pages` (something is broken) |
| "is it true", "can I use X instead", a common confusion | `myth-busting-pages` | `faq-pages`, `comparison-pages` |
| Any other question that needs more than a sentence | `faq-pages` | |
| "X vs Y", "difference between X and Y" | `comparison-pages` | `alternative-pages` |
| "X alternatives", "X equivalent", "replacement for X" | `alternative-pages` | `comparison-pages`, `listicle-pages` |
| "best", "top", "longest-lasting" with a ranking criterion | `listicle-pages` | `category-pages` |
| A class of things ("coin cell batteries") | `category-pages` | `attribute-pages`, `pillar-pages` |
| Things that share one attribute value ("3 volt batteries") | `attribute-pages` | `category-pages` |
| Two facets together ("rechargeable 3 volt batteries") | `combination-pages` | `attribute-pages` |
| "<thing> for <situation>" ("battery for a car key") | `use-case-pages` | `audience-pages` |
| "<thing> for <people>", where the people change the answer | `audience-pages` | `use-case-pages` |
| "<thing> chart", "size table" | `reference-tables` | `data-visualization` |
| "convert", "<unit> to <unit>" | `converter-generation` | `calculator-generation` |
| "calculate", "how much do I need" | `calculator-generation` | `faq-pages` |

When a thing is both a category and an attribute value ("lithium batteries"), keep the URL the site already has. If there is none, build the page with more useful content and do not build the other.

## Analysis skills that overlap

| Question | Run |
|----------|-----|
| What does each existing page target? | `search-intent-mapping` |
| Which pages compete with each other? | `keyword-cannibalization`, then `content-consolidation` to merge |
| What is missing overall? | `content-gap-analysis` |
| What is missing according to our own search box and filters? | `internal-search-mining` (failed searches), `zero-result-analysis` (empty states, 404s) |
| Which specific long queries can we serve? | `long-tail-discovery` |
| Is the subject covered in depth? | `topical-authority` |
| Do our pages use the words people use? | `semantic-coverage` |

Run at most two of the "what is missing" skills per round, starting with the one that has real data behind it. Without query exports or logs they reason from the same content and return the same list.

## Linking skills that overlap

| Links | Skill |
|-------|-------|
| Inside sentences, on a mention | `internal-linking` |
| A block of similar pages at the end of a page | `related-content` |
| Labelled with a relationship ("part of", "replaces") | `semantic-linking` |
| Between a hub and its group | `topic-clusters`, with `pillar-pages` for the hub itself |

`technical-seo` is the first pass over the technical group. Run it before the deep technical skills and take only the ones it routes to, instead of running all ten.

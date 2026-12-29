<div align="center">

# ⚡ Skillable: Agent Skills for Claude Code, Cursor, Codex & GitHub Copilot

**Teach your AI coding agent the workflows you're tired of repeating.**

Skillable is a free, open-source library of **161 Agent Skills**: plain-markdown `SKILL.md` playbooks that let AI coding agents such as Claude Code, Cursor, GitHub Copilot, OpenAI Codex, and Cline merge dependency PRs, fix failing CI, ship GitHub issues, review code like a senior specialist, test your product through user personas, prototype UI, and make a website discoverable by search engines and AI assistants, each with one slash command.

[![Skills](https://img.shields.io/badge/skills-161-blueviolet)](#available-skills)
[![skills.sh](https://img.shields.io/badge/skills.sh-install-black.svg)](https://skills.sh)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
[![Format: Agent Skills](https://img.shields.io/badge/format-open%20Agent%20Skills-black)](https://agentskills.io)

[Quick start](#-quick-start) · [What's inside](#-whats-inside) · [How to use](#-how-to-use-a-skill) · [All skills](#available-skills) · [FAQ](#-faq) · [Contributing](#-contributing)

</div>

---

```bash
npx skills add -g marc-aurele-besner/skillable
```

Your agent is smart. It just doesn't know *your* routines: how you triage Dependabot PRs, what "fix CI" actually means in your world, which steps a Node upgrade always forgets. Skills fix that. Each one is a self-contained folder of markdown instructions the agent discovers automatically. No prompt copy-pasting, no re-explaining, no drift between sessions.

## 🧩 What is Skillable?

- **What it is:** a curated collection of [Agent Skills](https://agentskills.io) for software developers, maintained on GitHub and installable with the [`skills` CLI](https://skills.sh).
- **Who it is for:** developers, maintainers, and small teams who use an AI coding agent and want it to run real, multi-step engineering workflows the same way every time.
- **What a skill is:** a folder with a `SKILL.md` file (YAML frontmatter with `name` and `description`, plus step-by-step instructions) and optional `scripts/`, `references/`, and `assets/`. The format is an open standard, so the same skill works in any [skills-capable agent](https://agentskills.io/clients).
- **How it works:** the agent keeps only each skill's short `description` in context. When your request matches one, or you type `/skill-name`, it loads the full playbook and follows it, running your tools (`git`, `gh`, your package manager, your test runner) in your repo.
- **What it costs:** nothing. MIT licensed, no account, no hosted service. Skills are text files your agent reads.

### Scope: what these skills do and don't

| ✅ In scope | 🚫 Out of scope |
|-------------|-----------------|
| Repeatable developer workflows across GitHub, CI, dependencies, testing, SEO, performance, security, and design | Generic prompt libraries or "act as" one-liners |
| Changes delivered as a branch and a pull request you review | Pushing straight to your default branch |
| Read-only reviews (`expert-*`, `persona-*`, `panel-*`) that report findings with exact locations and fixes | Silently editing code during a review |
| Fleet skills that fan out across every repo you own, with guardrails (only green PRs from verified bots get merged; `nudge-stale-prs` is a dry run until you confirm) | Hosted services, background daemons, or anything that runs without your agent |
| Working with the stack the repo already uses (pnpm, npm, Bun, Poetry, Next.js, Astro, Foundry, …) | Forcing a new framework or toolchain on your project |

## ☕ The morning routine, automated

The flagship demo: skills that call other skills. One command sweeps your entire GitHub account:

```text
you:    /sweep-all-dependency-prs

agent:  Listing every repo you own (and your orgs') …
        ├── repo-a → 3 bot PRs → /sweep-dependency-prs
        │     ├── #41 CI green ✅ → approved & merged
        │     ├── #42 CI green ✅ → approved & merged
        │     └── #43 CI red ❌ → /fix-renovate-pr → pushed fix → green → merged
        ├── repo-b → 1 bot PR → merged ✅
        └── report: 12 PRs merged, 2 fixed, 1 needs you
```

`sweep-all` fans out to `sweep`, which delegates red builds to `fix-renovate-pr` / `fix-dependabot-pr`. Composable playbooks, not one mega-prompt.

The repetitive part is scripted: listing repos, classifying PRs, approving, and merging run as two commands (Python standard library and `gh`), so the agent only spends time on the PRs that need judgment. The other fleet skills work the same way: one read-only scan finds the repos with alerts, stale or unclaimed PRs, workflows, or old Node pins, and subagents start only where there is work.

## 🚀 Quick start

Install with the [skills CLI](https://vercel.com/docs/agent-resources/skills). It detects which agents you have (Cursor, Claude Code, GitHub Copilot, Codex, Cline, and [many others](https://agentskills.io/clients)) and puts the skills where they look. You need Node.js for `npx`; skills that touch GitHub also expect an authenticated [GitHub CLI](https://cli.github.com/) (`gh auth login`).

**Every skill, on every project on this machine:**

```bash
npx skills add -g marc-aurele-besner/skillable
```

**This project only** (committed with the repo, shared with your team):

```bash
npx skills add marc-aurele-besner/skillable
```

**One skill:**

```bash
npx skills add marc-aurele-besner/skillable --skill sweep-dependency-prs
```

**Keep them current, or remove them:**

```bash
npx skills add marc-aurele-besner/skillable --list   # preview without installing
npx skills update                                    # update what's installed, without adding new skills
npx skills remove sweep-dependency-prs               # uninstall one skill
npx skills find skillable                            # search the public directory
```

**Or install and update everything in one go, without prompts:**

```bash
npx skills add -g marc-aurele-besner/skillable --skill "*" -y
```

Run it again later to refresh the skills you have and add the ones published since. Drop `-g` for this project only. It replaces installed files, so keep your own edits to a skill under a different name.

Start a **new agent session** after installing so the agent picks the skills up.

<details>
<summary>Manual install (clone and copy)</summary>

If you can't run the CLI, copy skill folders into your agent's skills directory:

```bash
git clone https://github.com/marc-aurele-besner/skillable.git
cp -r skillable/skills/* ~/.cursor/skills/   # Cursor
cp -r skillable/skills/* ~/.claude/skills/   # Claude Code
```

Share one skill with your team by dropping it into the project:

```bash
cp -r skillable/skills/<skill-name> .cursor/skills/   # or .claude/skills/, etc.
```

Using a different agent? Same idea: see the [client list](https://agentskills.io/clients) for its skills path.

</details>

## 🎯 How to use a skill

There are two ways to run one, and both work in every supported agent:

1. **Just ask.** Describe the job in plain words; the agent matches it to a skill's description and loads it on its own.
2. **Call it by name.** Type `/skill-name`, optionally followed by arguments: a URL, a repo, a count, or a focus.

| You want to… | Say or type |
|--------------|-------------|
| Merge every green Dependabot/Renovate PR in a repo | `/sweep-dependency-prs owner/repo` |
| Fix a red GitHub Actions build | `/fix-failing-ci https://github.com/owner/repo/actions/runs/123` |
| Ship a GitHub issue as a pull request | `/fix-issue 42` |
| Get a senior security review of your web app | "Review this app for OWASP Top 10 issues" → `expert-appsec` |
| See your site through a first-time, non-technical user | `/persona-grandma https://example.com` |
| Improve how Google and ChatGPT/Perplexity see your site | "Improve the SEO and AEO of this site" → `optimize-seo-aeo` |
| Plan and build every discovery channel your data supports | `/website-discoverability https://example.com plan` |
| Give every database item its own indexable page | `/entity-pages https://example.com` |
| Explore several UX directions before building a feature | `/wireframe-feature team invites with roles` |
| Understand an unfamiliar codebase | `/architecture-map` |

Skills that change code work on a new branch and open a pull request for you to review. Review skills (`expert-*`, `persona-*`, `panel-*`) are read-only and end with a ranked list of findings. Each skill's `SKILL.md` states exactly what it will and won't touch, so read it before you point a fleet skill at every repo you own.

## 📦 What's inside

161 skills in nine families. Each links to its folder; the [full catalog](#available-skills) below has a one-line summary of every skill.

- **🤖 Dependency autopilot (10)**: merge, fix, and secure dependency updates: [sweep-dependency-prs](skills/sweep-dependency-prs/), [sweep-all-dependency-prs](skills/sweep-all-dependency-prs/), [fix-renovate-pr](skills/fix-renovate-pr/), [fix-dependabot-pr](skills/fix-dependabot-pr/), [fix-dependabot-alert](skills/fix-dependabot-alert/), [sweep-all-dependabot-alerts](skills/sweep-all-dependabot-alerts/), [audit-vulnerabilities](skills/audit-vulnerabilities/), [dedupe-and-prune-deps](skills/dedupe-and-prune-deps/), [prune-deps-across-org](skills/prune-deps-across-org/), [align-minimum-release-age](skills/align-minimum-release-age/).
- **🚑 CI, issues & pull requests (10)**: keep the pipeline green and nothing stale: [fix-failing-ci](skills/fix-failing-ci/), [fix-flaky-tests](skills/fix-flaky-tests/), [fix-issue](skills/fix-issue/), [fix-all-issues](skills/fix-all-issues/), [review-pull-request](skills/review-pull-request/), [claim-unassigned-prs](skills/claim-unassigned-prs/), [claim-all-unassigned-prs](skills/claim-all-unassigned-prs/), [nudge-stale-prs](skills/nudge-stale-prs/), [optimize-github-actions](skills/optimize-github-actions/), [optimize-all-github-actions](skills/optimize-all-github-actions/).
- **🛠 Upgrades & building (13)**: ship improvements as one PR each: [optimize-seo-aeo](skills/optimize-seo-aeo/), [setup-seo](skills/setup-seo/), [optimize-pwa](skills/optimize-pwa/), [add-app-version-refresh](skills/add-app-version-refresh/), [optimize-images](skills/optimize-images/), [audit-web-vitals](skills/audit-web-vitals/), [add-i18n](skills/add-i18n/), [add-missing-tests](skills/add-missing-tests/), [prune-dead-code](skills/prune-dead-code/), [standardize-repo-hygiene](skills/standardize-repo-hygiene/), [upgrade-node-version](skills/upgrade-node-version/), [upgrade-node-across-org](skills/upgrade-node-across-org/), [build-landing-page](skills/build-landing-page/).
- **🎲 Ideation & prototyping (10)**: see ideas before you build them: [wireframe-feature](skills/wireframe-feature/), [wireframe-redesign](skills/wireframe-redesign/), [wireframe-logo-design](skills/wireframe-logo-design/), [wireframe-og-design](skills/wireframe-og-design/), [wireframe-social-profile-design](skills/wireframe-social-profile-design/), [wireframe-email-design](skills/wireframe-email-design/), [save-wireframe](skills/save-wireframe/), [extract-design-system](skills/extract-design-system/), [spike-variants](skills/spike-variants/), [drift](skills/drift/).
- **🧭 Visibility & understanding (4)**: map code, stacks, licenses, and repos: [architecture-map](skills/architecture-map/), [isometric-stack-map](skills/isometric-stack-map/), [fleet-health-dashboard](skills/fleet-health-dashboard/), [audit-licenses](skills/audit-licenses/).
- **🎓 Expert review (13)**: a read-only senior specialist on your code: [expert-appsec](skills/expert-appsec/), [expert-accessibility](skills/expert-accessibility/), [expert-backend](skills/expert-backend/), [expert-creator](skills/expert-creator/), [expert-frontend-performance](skills/expert-frontend-performance/), [expert-ui](skills/expert-ui/), [expert-ux](skills/expert-ux/), [expert-dx](skills/expert-dx/), [expert-qa](skills/expert-qa/), [expert-smart-contract-security](skills/expert-smart-contract-security/), [expert-gas-optimization](skills/expert-gas-optimization/), [expert-tokenomics](skills/expert-tokenomics/), [expert-web3-dapp](skills/expert-web3-dapp/).
- **👥 Persona review (13)**: a real-feeling user walks your product and reports in their own voice: [persona-grandma](skills/persona-grandma/), [persona-gen-z](skills/persona-gen-z/), [persona-mobile-commuter](skills/persona-mobile-commuter/), [persona-power-user](skills/persona-power-user/), [persona-accessibility-user](skills/persona-accessibility-user/), [persona-developer](skills/persona-developer/), [persona-designer](skills/persona-designer/), [persona-growth-hacker](skills/persona-growth-hacker/), [persona-investor](skills/persona-investor/), [persona-security-skeptic](skills/persona-security-skeptic/), [persona-crypto-newcomer](skills/persona-crypto-newcomer/), [persona-web3-degen](skills/persona-web3-degen/), [persona-creator](skills/persona-creator/).
- **🏛 Panel review (13)**: three experts review the same target, each through their own lens, then give one joint verdict (or [create-expert-panels](skills/create-expert-panels/) makes panels shaped to your project): [panel-ux-review](skills/panel-ux-review/), [panel-ui-design](skills/panel-ui-design/), [panel-accessibility](skills/panel-accessibility/), [panel-web-performance](skills/panel-web-performance/), [panel-developer-experience](skills/panel-developer-experience/), [panel-qa-release-readiness](skills/panel-qa-release-readiness/), [panel-web-app-security](skills/panel-web-app-security/), [panel-architecture-scalability](skills/panel-architecture-scalability/), [panel-smart-contract-security](skills/panel-smart-contract-security/), [panel-dapp-ux](skills/panel-dapp-ux/), [panel-web3-integration](skills/panel-web3-integration/), [panel-tokenomics](skills/panel-tokenomics/).
- **🔎 Website discoverability (75)**: everything a site can do on its own to be found by search engines, AI assistants, AI agents, and image search, one PR per skill, with a shared intent registry and a quality gate so no generated page is thin or duplicate. Start with [website-discoverability](skills/website-discoverability/), which reads the site and its data, picks the skills that apply, and runs them in order. Technical SEO: [technical-seo](skills/technical-seo/), [crawlability](skills/crawlability/), [indexability](skills/indexability/), [sitemap-optimization](skills/sitemap-optimization/), [robots-optimization](skills/robots-optimization/), [canonical-optimization](skills/canonical-optimization/), [metadata-optimization](skills/metadata-optimization/), [structured-data](skills/structured-data/), [core-web-vitals](skills/core-web-vitals/), [rendering-optimization](skills/rendering-optimization/). Content expansion and programmatic SEO: [entity-pages](skills/entity-pages/), [faq-pages](skills/faq-pages/), [glossary-pages](skills/glossary-pages/), [comparison-pages](skills/comparison-pages/), [alternative-pages](skills/alternative-pages/), [how-to-pages](skills/how-to-pages/), [use-case-pages](skills/use-case-pages/), [problem-solution-pages](skills/problem-solution-pages/), [troubleshooting-pages](skills/troubleshooting-pages/), [category-pages](skills/category-pages/), [attribute-pages](skills/attribute-pages/), [combination-pages](skills/combination-pages/), [listicle-pages](skills/listicle-pages/), [statistics-pages](skills/statistics-pages/), [example-pages](skills/example-pages/), [myth-busting-pages](skills/myth-busting-pages/), [audience-pages](skills/audience-pages/), [location-pages](skills/location-pages/), [historical-pages](skills/historical-pages/), [long-tail-discovery](skills/long-tail-discovery/). AEO and GEO: [answer-engine-optimization](skills/answer-engine-optimization/), [generative-engine-optimization](skills/generative-engine-optimization/), [conversational-search](skills/conversational-search/), [content-extractability](skills/content-extractability/), [entity-disambiguation](skills/entity-disambiguation/), [citation-optimization](skills/citation-optimization/), [information-gain](skills/information-gain/), [ai-crawler-access](skills/ai-crawler-access/), [machine-readable-content](skills/machine-readable-content/), [llms-txt](skills/llms-txt/). Information architecture: [internal-linking](skills/internal-linking/), [topic-clusters](skills/topic-clusters/), [pillar-pages](skills/pillar-pages/), [orphan-page-detection](skills/orphan-page-detection/), [breadcrumb-optimization](skills/breadcrumb-optimization/), [related-content](skills/related-content/), [semantic-linking](skills/semantic-linking/), [crawl-depth-optimization](skills/crawl-depth-optimization/). Interactive tools: [calculator-generation](skills/calculator-generation/), [converter-generation](skills/converter-generation/), [interactive-tools](skills/interactive-tools/), [decision-trees](skills/decision-trees/), [comparison-tools](skills/comparison-tools/), [reference-tables](skills/reference-tables/), [data-visualization](skills/data-visualization/), [downloadable-resources](skills/downloadable-resources/). More channels: [image-seo](skills/image-seo/), [video-seo](skills/video-seo/), [international-seo](skills/international-seo/), [feed-generation](skills/feed-generation/). Continuous opportunity finding: [content-gap-analysis](skills/content-gap-analysis/), [search-intent-mapping](skills/search-intent-mapping/), [keyword-cannibalization](skills/keyword-cannibalization/), [content-decay](skills/content-decay/), [content-consolidation](skills/content-consolidation/), [topical-authority](skills/topical-authority/), [internal-search-mining](skills/internal-search-mining/), [zero-result-analysis](skills/zero-result-analysis/), [semantic-coverage](skills/semantic-coverage/), [trust-signals](skills/trust-signals/), [original-research](skills/original-research/), [agent-readiness](skills/agent-readiness/), [api-discoverability](skills/api-discoverability/), [discoverability-regression](skills/discoverability-regression/).

## Available skills

Legend: 🤖 dependency autopilot · 🚑 CI & issues · 🛠 upgrades & building · 🎲 ideation & prototyping · 🧭 visibility & understanding · 🎓 expert review · 👥 persona review · 🏛 panel review · 🔎 website discoverability

| Skill | What it does |
|-------|--------------|
| [add-app-version-refresh](skills/add-app-version-refresh/) | 🛠 Make open tabs notice a new deploy and move to it safely in one PR: build identity and a no-store version endpoint, visibility-aware checks, an update banner with snooze, silent reload for long-hidden tabs, a full-screen updating page with an emergency force lever, ChunkLoadError and missing Server Action recovery, a loop guard, and drafts kept across the reload, for any stack |
| [add-i18n](skills/add-i18n/) | 🛠 Internationalize a site in one PR: locale routing and catalogs, per-locale metadata, reciprocal hreflang with `x-default`, RTL layouts, and `Intl` formatting, using your framework's own i18n tooling |
| [add-missing-tests](skills/add-missing-tests/) | 🛠 Find the code that has no real test coverage, write behavior-level tests for it with the repo's own framework, and open one PR with the coverage delta |
| [agent-readiness](skills/agent-readiness/) | 🔎 Make site functionality usable by AI browser agents: labelled semantic forms, stable URLs for states, clear errors, no CAPTCHA on read-only flows, machine-readable prices, and explicit rate limits. |
| [ai-crawler-access](skills/ai-crawler-access/) | 🔎 Audit whether AI training crawlers, search bots and user-triggered fetchers can reach the site through robots.txt, code rules and CDN or WAF blocking, and asks before changing training-bot policy. |
| [align-minimum-release-age](skills/align-minimum-release-age/) | 🤖 Sync the dependency cooldown between pnpm/npm/Poetry and Renovate to the most conservative value, for one repo or your whole fleet |
| [alternative-pages](skills/alternative-pages/) | 🔎 Build "alternatives to X" pages listing at least three grounded substitutes with trade-offs, sourced from data relations and shared attributes, and covers competitors only with owner approval. |
| [answer-engine-optimization](skills/answer-engine-optimization/) | 🔎 Rewrite existing pages and templates so each identifiable question gets a direct, grounded answer first, in the right shape, with FAQ or QA markup only for visible Q&As. |
| [api-discoverability](skills/api-discoverability/) | 🔎 Publish a public API findably: server-rendered indexable docs, OpenAPI at a stable URL, RFC 9727 api-catalog, service-desc links, examples, and a changelog, with internal endpoints filtered out. |
| [architecture-map](skills/architecture-map/) | 🧭 Parallel subagents map your codebase into an interactive explainer: module graph from real imports, key-flow sequence diagrams, guided tour with line permalinks, hotspots from git history |
| [attribute-pages](skills/attribute-pages/) | 🔎 Build one page per searchable attribute value (3-volt batteries) listing matching entities with computed summaries, keeping internal-only or thinly populated values out of the index. |
| [audience-pages](skills/audience-pages/) | 🔎 Build pages for professions, audiences, or experience levels from a reviewed audience map, only where the content truly differs, and blocks pages that just swap a name. |
| [audit-licenses](skills/audit-licenses/) | 🧭 Inventory every dependency license (direct and transitive), check it against a committed policy, generate the NOTICE / THIRD_PARTY_LICENSES artifacts the obligations require, and fail CI on a forbidden license |
| [audit-vulnerabilities](skills/audit-vulnerabilities/) | 🤖 Audit the **whole** dependency tree for known vulnerabilities, judge real reachability in your code, fix what is fixable, and open one PR with the residual risk stated |
| [audit-web-vitals](skills/audit-web-vitals/) | 🛠 Measure Core Web Vitals with field and lab data, turn them into a CI budget that blocks regressions, and fix the biggest offenders (LCP, INP, CLS, TTFB) in one PR |
| [breadcrumb-optimization](skills/breadcrumb-optimization/) | 🔎 Add or fixes visible, accessible, server-rendered breadcrumbs built from the site's real hierarchy, with matching BreadcrumbList JSON-LD and one primary path per page. |
| [build-landing-page](skills/build-landing-page/) | 🛠 Idea → scaffolded, designed, analytics-wired, **deployed** landing page with a live URL |
| [calculator-generation](skills/calculator-generation/) | 🔎 Find calculators the site's data implies and builds server-rendered tool pages with cited formulas, worked examples, shareable URL state, and unit tests using known values. |
| [canonical-optimization](skills/canonical-optimization/) | 🔎 Resolve duplicate URLs by choosing one canonical per page and aligning redirects, canonical tags, internal links, sitemap and hreflang, generated from the route layer. |
| [category-pages](skills/category-pages/) | 🔎 Turn existing categories and tags into data-driven landing pages with crawlable pagination, gates thin or duplicate archives, and brings faceted filter URLs under control. |
| [citation-optimization](skills/citation-optimization/) | 🔎 Make factual claims easy to verify and attribute with precise values, as-of dates, inline primary sources, stable anchors, cite-this-page blocks and matching citation and Dataset markup. |
| [claim-all-unassigned-prs](skills/claim-all-unassigned-prs/) | 🚑 Find unassigned PRs opened by others across **every repo you can write to** (orgs included) and fan out claim-unassigned-prs |
| [claim-unassigned-prs](skills/claim-unassigned-prs/) | 🚑 Request your review on every open PR in a repo that has no assignee, reviewer, or review yet and was opened by someone else |
| [combination-pages](skills/combination-pages/) | 🔎 Build pages only for two-facet intersections with enough entities and real demand, in one canonical facet order, noindexing and unlinking filter URLs that fail to stop index bloat. |
| [comparison-pages](skills/comparison-pages/) | 🔎 Build canonical X vs Y pages only for pairs people actually weigh against each other: substitutes with overlapping attributes, a real difference and demand evidence, never all N squared pairs. |
| [comparison-tools](skills/comparison-tools/) | 🔎 Build a shareable N-way entity comparison tool whose URLs canonicalize to the sorted set, publishing only curated popular comparisons as static indexable pages. |
| [content-consolidation](skills/content-consolidation/) | 🔎 Merge redundant or weakly differentiated pages into one stronger page, with 301 redirects, rewritten internal links, sitemap cleanup, and owner approval before every merge or deletion. |
| [content-decay](skills/content-decay/) | 🔎 Find outdated or declining content from Search Console exports or content staleness signals, works out the cause of each decline, and refreshes pages from the site's own data with honest dates. |
| [content-extractability](skills/content-extractability/) | 🔎 Restructure pages so every section stands alone when search engines or AI assistants lift it out, using clear headings, named subjects, real HTML lists and tables, and stable anchors. |
| [content-gap-analysis](skills/content-gap-analysis/) | 🔎 Build a topic map from the site's own data and content, finds missing topics backed by free exports, sizes each gap, and registers planned intents for the page-building skills. |
| [conversational-search](skills/conversational-search/) | 🔎 Map long natural-language questions and their follow-ups to the pages that own them, adding situational sections and next-question links instead of thin new pages. |
| [converter-generation](skills/converter-generation/) | 🔎 Build tested unit, format, and standard converters using exact cited constants, with static pages only for conversion pairs that carry real domain data. |
| [core-web-vitals](skills/core-web-vitals/) | 🔎 Improve LCP, INP and CLS on the page templates that carry search traffic, using per-template field data from CrUX, Search Console or RUM, fixed once per template. |
| [crawl-depth-optimization](skills/crawl-depth-optimization/) | 🔎 Measure click depth from the home page and flattens buried pages with numbered pagination, data-driven index and group pages, and links from shallow pages. |
| [crawlability](skills/crawlability/) | 🔎 Ensure crawlers reach every relevant page through real links, finite paginated and faceted URL spaces, honest status codes, one-hop redirects and responses that do not block bots. |
| [create-expert-panels](skills/create-expert-panels/) | 🏛 Read your project, work out who it serves and which fields matter to it, and create skillsCount (default 3) diverse panels of three named experts each, saved to `.panels/` to be reused later as reviewers (a 0 to 10 score and feedback per expert, plus a joint verdict), advisors on a decision, or engineers and workers on a task; writes only `.panels/` |
| [data-visualization](skills/data-visualization/) | 🔎 Turn the site's datasets into accessible static SVG charts with text summaries, data tables, image fallbacks, and accurate markup, placed on the pages that own their intent. |
| [decision-trees](skills/decision-trees/) | 🔎 Build "which X should I choose" questionnaires from a tree stored as data, tests every path, and lists all outcomes on a crawlable start page. |
| [dedupe-and-prune-deps](skills/dedupe-and-prune-deps/) | 🤖 Collapse duplicate versions, declare phantom imports, remove unused dependencies |
| [discoverability-regression](skills/discoverability-regression/) | 🔎 Add CI checks that fail a PR on noindex, robots Disallow, sitemap drops, canonical or title loss, JSON-LD errors, status changes, or JS-only content, compared to a committed baseline. |
| [downloadable-resources](skills/downloadable-resources/) | 🔎 Publish datasets, printable PDFs, checklists, and templates regenerated from site data, each with a licensed landing page, Dataset or DigitalDocument markup, and no email wall. |
| [drift](skills/drift/) | 🎲 One prompt, every possibility: k distinct answers with self-assessed probabilities, ranked from conventional to wild (verbalized sampling) |
| [entity-disambiguation](skills/entity-disambiguation/) | 🔎 Make clear which real-world things the site is about through defining sentences, aliases, "not to be confused with" notes, consistent naming, stable @id and verified sameAs links. |
| [entity-pages](skills/entity-pages/) | 🔎 Give every meaningful object in the site's database or content its own data-generated page with real attributes, related entities and JSON-LD, noindexing entities too thin to deserve one. |
| [example-pages](skills/example-pages/) | 🔎 Explain concepts through real examples from the site's own data, each with why it fits, and decides between a section and a separate page so they never compete. |
| [expert-accessibility](skills/expert-accessibility/) | 🎓 Audit a web app against WCAG 2.2 AA like an accessibility specialist: semantics and landmarks, keyboard and focus, ARIA misuse, forms and errors, contrast, alt text, motion, screen-reader announcements, and target size; every finding verified, ranked by severity, and tied to the success criterion it fails, with an exact location and a concrete fix; read-only |
| [expert-appsec](skills/expert-appsec/) | 🎓 Defensive web app security review against OWASP Top 10 and ASVS: auth and sessions, IDOR, injection, XSS/CSP, CSRF, SSRF, secrets in code or client bundles, headers, CORS, uploads, rate limits, sensitive logs; every finding traced source to sink, verified, CVSS-rated, with a failure scenario and a framework-native fix; says so when the app is sound |
| [expert-backend](skills/expert-backend/) | 🎓 Staff-level backend and API architecture review: detects the stack and ORM, then checks contracts, versioning, pagination, idempotency, migrations, N+1 and missing indexes, transactions, caching, queues, timeouts and retries, scale limits, observability, and failure modes; verified findings ranked by severity with file:line and a concrete fix, or a plain "sound" |
| [expert-creator](skills/expert-creator/) | 🎓 Read your project, work out who it is for, and create a diverse cast of named expert personas (`skillsCount=N`, default 3) with their own field, priorities, voice, blind spots, and scoring rubric; saved as a reusable roster to use as scored reviewers, advisors, or workers on your project; read-only apart from the roster file |
| [expert-dx](skills/expert-dx/) | 🎓 Review a repo, library, SDK, CLI, or API as a developer adopting it: walk the quickstart literally and time it, then judge setup and scripts, error messages, API naming, typing, examples, changelog and migration notes, and the local dev loop; read-only findings ranked by severity with file:line and a concrete fix |
| [expert-frontend-performance](skills/expert-frontend-performance/) | 🎓 Review frontend code like a senior performance engineer: bundle size and splitting, heavy or duplicate deps, re-renders, hydration and SSR, fetch waterfalls, caching headers, fonts, images, third-party scripts, memory leaks; framework-aware (Next, Nuxt, SvelteKit, Astro, Vite, webpack), backed by build output, analyzers, and traces, ranked by severity; says so when it is sound |
| [expert-gas-optimization](skills/expert-gas-optimization/) | 🎓 Review smart contracts for gas and onchain efficiency the measure-first way: baseline `forge snapshot`, prove every saving by re-measuring, rank by gas saved on real hot paths (storage packing, SLOAD/SSTORE, calldata, loops, events, custom errors, optimizer runs, L2 data costs) with trade-offs; security always wins, and sound code gets "no findings" |
| [expert-qa](skills/expert-qa/) | 🎓 A senior QA engineer on your PR, feature, or release: risk-based test plan, the edge cases that break real products (empty, huge, unicode, timezones, concurrency, offline, permissions), exploratory checks when the app runs, verified coverage gaps, and a ship / ship-with-conditions / do-not-ship call. Read-only |
| [expert-smart-contract-security](skills/expert-smart-contract-security/) | 🎓 Audit Solidity/EVM contracts like a professional auditor: scope and threat model, Slither/Aderyn/Foundry/Echidna/Medusa when installed, a manual pass over reentrancy, access control, precision, oracles, flash loans, MEV, signature replay, and upgradeability; every finding ranked Critical to Informational with an exploit scenario, a fix, and an optional local-fork Foundry PoC |
| [expert-tokenomics](skills/expert-tokenomics/) | 🎓 Review a token or protocol economy like a tokenomics auditor: reconcile whitepaper claims against what the contracts and on-chain state actually enforce, project circulating supply from the real vesting and emission schedule, and stress incentives, value accrual, treasury, governance capture, and economic attacks (sybil farming, mercenary liquidity, death spirals, oracle liquidations); read-only, severity-ranked, not financial advice |
| [expert-ui](skills/expert-ui/) | 🎓 Senior visual design review of a UI, page, or PR: hierarchy, spacing rhythm, type scale, computed contrast, token and component consistency, breakpoints, light/dark parity, icons, and motion; verified findings ranked by severity with exact references and fixes, read-only |
| [expert-ux](skills/expert-ux/) | 🎓 Senior UX designer review of a feature, flow, or whole app: journeys, dead ends, navigation, forms, loading/empty/error states, onboarding, feedback, and microcopy; ranked by severity with exact locations and concrete fixes; read-only, and says so when the experience is sound |
| [expert-web3-dapp](skills/expert-web3-dapp/) | 🎓 Review a dApp's frontend and wallet integration like a senior web3 engineer: connection and chain switching, the full transaction lifecycle (simulate, sign, pending, replaced, reverted), readable EIP-712 signing, revert decoding, token-amount precision and fees, RPC failover, reorg-safe events, nonces, safe approvals, and ERC-4337; verified against your installed wagmi/viem/ethers versions, read-only, ranked by severity |
| [extract-design-system](skills/extract-design-system/) | 🎲 Extract tokens, themes, typography, and components from source into a living design-system artifact, plus a drift report of hard-coded values, that wireframes reuse |
| [faq-pages](skills/faq-pages/) | 🔎 Turn real questions from support, search logs and data into standalone answer-first question pages, merges paraphrases, and is accurate about the 2023 limits on FAQ rich results. |
| [feed-generation](skills/feed-generation/) | 🔎 Generate RSS, Atom, and JSON Feed from the same data as the pages, with per-section feeds, autodiscovery links, correct content types, stable IDs, and optional WebSub. |
| [fix-all-issues](skills/fix-all-issues/) | 🚑 Fix a list of issues (or every open, unclaimed issue in the repo) with one subagent, one worktree, and one PR per issue, in parallel |
| [fix-dependabot-alert](skills/fix-dependabot-alert/) | 🤖 Remediate a Dependabot **security alert** end-to-end: bump/override, branch, PR |
| [fix-dependabot-pr](skills/fix-dependabot-pr/) | 🤖 Take over a Dependabot bump PR (grouped updates and major migrations included) and push commits until CI passes |
| [fix-failing-ci](skills/fix-failing-ci/) | 🚑 Paste a red Actions run URL; get diagnosis, a fix on the built branch, and a green build |
| [fix-flaky-tests](skills/fix-flaky-tests/) | 🚑 Prove a test is flaky, find the real cause (shared state, timing, environment, randomness, resource leaks, unmocked externals), fix it at the source, and open a PR; quarantine as a tracked last resort, never a blanket retry |
| [fix-issue](skills/fix-issue/) | 🚑 Pick an open GitHub issue, implement it on a fresh branch, open the PR |
| [fix-renovate-pr](skills/fix-renovate-pr/) | 🤖 Take over a Renovate bump PR and push commits until CI passes |
| [fleet-health-dashboard](skills/fleet-health-dashboard/) | 🧭 One live dashboard for **every repo you own** (orgs included): bot PRs, alerts, red CI, stale PRs, Node pins; each row names the skill that fixes it; refreshable on a schedule |
| [generative-engine-optimization](skills/generative-engine-optimization/) | 🔎 Make pages worth citing in AI-generated answers by replacing generic prose with grounded specifics, attributable quotes, primary sources and truthful freshness, without claiming any vendor ranking factor. |
| [glossary-pages](skills/glossary-pages/) | 🔎 Build a searchable A to Z glossary with DefinedTerm pages that show each term in use in the site's own data, keeping thin terms as index anchors. |
| [historical-pages](skills/historical-pages/) | 🔎 Build history pages, timelines, and "when was X introduced" answers from dated data, changelogs, and cited sources, with every date traceable and uncertain dates marked. |
| [how-to-pages](skills/how-to-pages/) | 🔎 Build one step-by-step guide per real task from verified procedures, with prerequisites, warnings and success checks, and notes that Google removed HowTo rich results in 2023. |
| [image-seo](skills/image-seo/) | 🔎 Make informative images discoverable with crawlable img elements, alt text generated from data, captions, ImageObject and licensing metadata, image sitemaps, max-image-preview, and OG images. |
| [indexability](skills/indexability/) | 🔎 Find and fixes stray noindex, leaked staging rules, soft 404s, hidden directives and empty shells so valuable pages can be indexed and the rest stay reliably out. |
| [information-gain](skills/information-gain/) | 🔎 Find pages that only repeat what everyone else says and adds information only this site has, from its own data, tests, media and documented experience. |
| [interactive-tools](skills/interactive-tools/) | 🔎 Build validators, decoders, selectors, compatibility checkers, and generators from the site's own rules and data, as server-rendered tool pages with private, shareable state. |
| [internal-linking](skills/internal-linking/) | 🔎 Add contextual in-body internal links with descriptive anchors from mentions to the page that owns each topic, using a capped rule-based auto-linker and reviewed edits. |
| [internal-search-mining](skills/internal-search-mining/) | 🔎 Turn failed and frequent on-site searches into content opportunities: scrubs personal data, clusters queries into intents, counts demand, and routes them to page-building skills. |
| [international-seo](skills/international-seo/) | 🔎 Audit and fixes multilingual search: locale URL structure, reciprocal hreflang with x-default, per-locale canonicals and sitemaps, no forced redirects, and alternates only for real translations. |
| [isometric-stack-map](skills/isometric-stack-map/) | 🧭 Turn a project into a single-file 3D isometric map of its network and tech stack, where components look like real hardware (servers, disk-stack DBs, chip caches, envelope queues). Staircase, tower, or flat-slate layouts; show, hide, and highlight any slice; play user actions to see what they trigger; switch parts off to see the blast radius; six themes plus custom |
| [keyword-cannibalization](skills/keyword-cannibalization/) | 🔎 Guard intents.json and the live site against pages competing for one intent, using Search Console overlap and duplicate titles, then retargets, relinks, canonicalizes, or hands off merges. |
| [listicle-pages](skills/listicle-pages/) | 🔎 Build ranked "best", "top", and "longest lasting" lists from the site's data, each stating its ranking method, population, and date, with no padded top-10 lists. |
| [llms-txt](skills/llms-txt/) | 🔎 Generate a curated, build-time /llms.txt from the site's navigation, following the experimental llmstxt.org proposal, as a low-cost addition that never replaces crawlable HTML. |
| [location-pages](skills/location-pages/) | 🔎 Build location pages only where the site has truly local data or services, refuses doorway pages with a near-duplicate check, and uses LocalBusiness markup only for real places. |
| [long-tail-discovery](skills/long-tail-discovery/) | 🔎 Mine Search Console exports, internal search, and support tickets for underserved intents, and routes each one to an existing page or the skill that should build it. |
| [machine-readable-content](skills/machine-readable-content/) | 🔎 Publish Markdown alternates for content pages and JSON for entities, discoverable through rel="alternate" and kept out of the index with canonical headers back to the HTML. |
| [metadata-optimization](skills/metadata-optimization/) | 🔎 Generate unique, intent-matched titles, meta descriptions, Open Graph tags and snippet controls from each page's real data, with one builder per page type and a duplicate check. |
| [myth-busting-pages](skills/myth-busting-pages/) | 🔎 Correct misconceptions people provably hold with verdict-first pages backed by site data or cited sources, keeping unreviewed or weakly supported verdicts out of the index. |
| [nudge-stale-prs](skills/nudge-stale-prs/) | 🚑 Find open PRs older than 2 days across every repo you can write to and have Cursor/Claude/Codex's GitHub user tag you to review/merge; self-mentions do not notify |
| [optimize-all-github-actions](skills/optimize-all-github-actions/) | 🚑 Find every repo you own with Actions (orgs included) and fan out optimize-github-actions, one PR per repo |
| [optimize-github-actions](skills/optimize-github-actions/) | 🚑 Analyze workflows, cut wasted Actions minutes (duplicate runs, redundant jobs, matrix bloat), open a PR, without weakening security |
| [optimize-images](skills/optimize-images/) | 🛠 Cut image weight and layout shift in one PR: responsive srcset, AVIF/WebP with a fallback, explicit dimensions, correct LCP priority, SVG for icons, and a byte budget enforced in CI, using the project's own image tooling |
| [optimize-pwa](skills/optimize-pwa/) | 🛠 Make your web app installable and native-feeling on phones in one PR: manifest with real-size and maskable icons, a safe service worker with offline fallback and update prompt, install UX for Android and iOS, plus mobile fixes for zoom, notches, `100dvh`, tap targets, and mobile keyboards, using your framework's own PWA tooling |
| [optimize-seo-aeo](skills/optimize-seo-aeo/) | 🛠 Audit what search engines and AI answer engines actually see, then ship one PR with the fixes that matter: titles, descriptions, canonicals, OG tags, sitemap, robots.txt (AI search bots included), JSON-LD, llms.txt, and server-rendered content, using your framework's own APIs |
| [original-research](skills/original-research/) | 🔎 Turn proprietary database aggregates into original research pages with privacy thresholds, a methodology section, downloadable data, Dataset JSON-LD, and scheduled regeneration from committed queries. |
| [orphan-page-detection](skills/orphan-page-detection/) | 🔎 Find indexable pages with no inbound internal links by comparing the link graph with the sitemap, routes, and data, then reconnects them or asks before retiring them. |
| [panel-accessibility](skills/panel-accessibility/) | 🏛 Seat three experts (a WCAG 2.2 and ARIA specialist, a screen-reader and keyboard power user, an inclusive designer) to judge whether people with disabilities can complete your core flows; each reviews alone, then the panel records its disagreements and gives one joint verdict with the blockers to fix before shipping, every finding tied to a location and its success criterion; read-only |
| [panel-architecture-scalability](skills/panel-architecture-scalability/) | 🏛 Three experts (staff backend engineer, site reliability engineer, cloud cost and FinOps engineer) review your backend and system design independently, then give one joint verdict on whether it survives 10x traffic without a rewrite or a runaway bill: findings tied to file:line with the arithmetic shown, disagreements recorded, fixes split into now and later; read-only |
| [panel-dapp-ux](skills/panel-dapp-ux/) | 🏛 Convene a wallet UX designer, a web2-to-web3 onboarding specialist, and an account-abstraction engineer to walk your dApp's on-chain flow (connect, chain switch, signing, pending, failure recovery); each reviews alone, then the panel gives one joint verdict on whether a normal user can finish without confusion or lost funds, with recorded disagreements and fixes ranked by impact; read-only, never signs |
| [panel-developer-experience](skills/panel-developer-experience/) | 🏛 Three experts (a developer advocate, an API designer, and a technical writer) review your SDK, API, CLI, or open-source repo and answer one question: can a new developer integrate this in under 15 minutes, and what stops them? Each reviews alone (time to hello world; naming, types, versioning, and errors; docs and examples), then the panel records its disagreements and gives one joint verdict with ranked fixes; read-only |
| [panel-qa-release-readiness](skills/panel-qa-release-readiness/) | 🏛 A QA lead, a test automation engineer, and an exploratory tester each review your PR, feature, or release on their own, then give one joint call on whether it is safe to ship: untested risk, what CI really proves, edge cases and failure modes, where they disagreed, and the smallest set of tests and checks that would make it ready. Read-only |
| [panel-smart-contract-security](skills/panel-smart-contract-security/) | 🏛 Seat three experts on your Solidity, Vyper, or Move contracts: an auditor (reentrancy, access control, storage layout, proxy upgrades, admin power), a DeFi exploit researcher (oracle manipulation, flash loans, vault inflation, MEV), and a protocol engineer (invariants, fuzzing, formal specs, gas as liveness); each reviews alone, then one joint verdict on whether the contracts are safe to deploy with real value, with disagreements recorded and fixes ranked, every finding tied to file:line; read-only |
| [panel-tokenomics](skills/panel-tokenomics/) | 🏛 Token Economics Panel: a crypto-economist, a DeFi mechanism designer, and a crypto compliance analyst each stress-test your token or incentive design alone (supply and emissions, value accrual, mercenary capital and governance games, securities-risk red flags and disclosure), then give one joint verdict on whether it holds up once incentives run out or markets turn, with disagreements recorded and fixes ranked; read-only, not financial or legal advice |
| [panel-ui-design](skills/panel-ui-design/) | 🏛 Three design experts (senior product designer, design-systems lead, brand designer) review your UI independently for hierarchy and type, token and component drift, dark mode parity, and generic templated look, then give one joint verdict on whether it looks polished and consistent enough to trust, with disagreements recorded and fixes ranked; read-only |
| [panel-ux-review](skills/panel-ux-review/) | 🏛 Product UX Panel: a UX researcher, an interaction designer, and a growth specialist each review your key user journeys alone, then give one joint verdict on whether users reach the core value quickly, with disagreements recorded and the three changes that would help most; exact locations, read-only |
| [panel-web-app-security](skills/panel-web-app-security/) | 🏛 Three security experts (application security, identity and auth, cloud and supply chain) each review the source and config of a web app you own against the OWASP Top 10, then give one joint verdict on whether an attacker could reach user data or accounts, with disagreements recorded and fixes ranked; every finding tied to a file:line; defensive and read-only, no exploitation or scanning |
| [panel-web-performance](skills/panel-web-performance/) | 🏛 Seat three experts (frontend performance engineer, bundle and build specialist, edge and caching engineer) to judge whether your app feels fast on a mid-range phone and slow network; each reviews alone across vitals, rendering, bundles, third-party scripts, caching, and images, then the panel gives one verdict, records its disagreements, and ranks the fixes by biggest win; read-only |
| [panel-web3-integration](skills/panel-web3-integration/) | 🏛 Three experts (an RPC and protocol infrastructure engineer, an indexing engineer, and a senior web3 frontend developer) review how your app talks to chains, each on their own, then give one joint verdict on whether the integration stays correct and fast through reorgs, RPC outages, and many chains: provider fallbacks, finality, subgraphs and caches, viem/wagmi/ethers patterns, and transaction state; disagreements recorded, fixes ranked, read-only |
| [persona-accessibility-user](skills/persona-accessibility-user/) | 👥 Walk your site as a screen reader and keyboard-only user at 200% zoom with reduced motion; it tries to finish the main flows, reports in their own voice what they heard, where focus went, and where they got stuck, each blocker tied to a step and its WCAG criterion; read-only |
| [persona-creator](skills/persona-creator/) | 👥 Reads your project, identifies who it is really for, invents `skillsCount` (default 3) diverse personas from those targets, and has each one review it through their own experience with a score out of 10 and feedback in their voice, merged into one ranked report; read-only |
| [persona-crypto-newcomer](skills/persona-crypto-newcomer/) | 👥 A crypto newcomer who has never used a self-custody wallet tries your dApp from scratch and reports in their own voice where they got stuck, which words lost them (gas, bridge, slippage, L2, seed phrase), how custody and recovery came across, and every moment they feared losing money, with the explanation that would have helped; read-only, never signs |
| [persona-designer](skills/persona-designer/) | 👥 A senior product designer critiques your site as a user with a trained eye: focal point, spacing rhythm, type, component one-offs, hover/focus/loading/empty/error states, dark mode, icons, motion, and whether it feels finished or generic, in their own voice, ranked by impact, read-only |
| [persona-developer](skills/persona-developer/) | 👥 Walk your docs, API, SDK, CLI, contracts, or widget as a developer racing to hello world: find the quickstart, copy-paste the examples, get a key or testnet, make the first call, and report in their voice every step on the clock, each point of friction and out-of-date doc, and whether they would ship on it; read-only |
| [persona-gen-z](skills/persona-gen-z/) | 👥 A 19-year-old who tapped your link on TikTok or X reviews it on a phone in the in-app browser: vibe, aesthetic, tone and copy, cool or cringe, time to the fun part, screenshot and group-chat worthiness, and the exact moment they'd have bounced, in casual voice, with a plain-English fix list, read-only |
| [persona-grandma](skills/persona-grandma/) | 👥 Walk your site as a non-technical grandmother on an iPad at 150% zoom and hear it in her voice: could she tell what it is and what to do first in 10 seconds, which words and icons lost her, what she couldn't read or press, what felt like it could break her computer or take her money, and whether she finished alone or called a grandchild; read-only |
| [persona-growth-hacker](skills/persona-growth-hacker/) | 👥 A growth marketer uses your product from a shared link on their phone and reports in their own voice on the hook above the fold, time to aha, signup and activation leaks, CTAs, social proof, share cards, referral and invite loops, waitlists, and retention hooks, plus what they would A/B test first and whether anyone would share it unprompted; flags dark patterns as risks, read-only |
| [persona-investor](skills/persona-investor/) | 👥 A busy angel or VC partner gives your site a five-minute first pass before a pitch meeting: can they say what it does, for whom, and why now; differentiation, traction and team quoted only from the site, business model or token clarity, roadmap, the questions they'd ask, and whether they'd take the meeting; not investment advice |
| [persona-mobile-commuter](skills/persona-mobile-commuter/) | 👥 See your product through a phone user on a bus (one thumb, patchy 4G, interrupted every couple of minutes), walked live at phone width on a throttled network with app switches and reloads mid-task, reporting in their voice on thumb reach, missed taps, slow loads, keyboards, lost progress, wallet deep links and in-app browsers, and where mobile felt like an afterthought; read-only |
| [persona-power-user](skills/persona-power-user/) | 👥 A keyboard-first power user with ten tabs open and no patience walks your app at speed and reports in their own voice: responsiveness, density, shortcuts and command palette, bulk actions, settings, URL state, undo, edge-case input, export and API, with a speed scorecard and what would make them switch to a competitor; read-only |
| [persona-security-skeptic](skills/persona-security-skeptic/) | 👥 A security engineer who assumes every site is phishing walks your site or dApp and reports in their voice: domain and certificate, who runs it and whether socials link back, audit claims, every permission and wallet prompt (unlimited approvals, blind signing), trackers before consent, data asked for vs. the privacy policy, with real red flags kept apart from things that only look suspicious |
| [persona-web3-degen](skills/persona-web3-degen/) | 👥 See your dApp through a crypto-native degen who has used every DeFi app and judges yours in seconds: wallet connect and network switching, what each signing prompt asks for, gas and fee clarity, pending/failed/speed-up states, contracts, explorers and audits, token and points mechanics, and whether it feels legit or like a rug; read-only, never signs, ends with "would I ape in and come back?" |
| [pillar-pages](skills/pillar-pages/) | 🔎 Build one comprehensive entry page per broad topic that answers the head question, summarizes and routes to subtopic pages, and shows overview tables from the site's data. |
| [problem-solution-pages](skills/problem-solution-pages/) | 🔎 Build pages that take one user-stated goal or pain and lay out its causes, several grounded approaches, their trade-offs and how to choose between them. |
| [prune-dead-code](skills/prune-dead-code/) | 🛠 Find and remove dead code in one reviewable PR: unused exports, orphan files, dead feature flags, unreachable routes, stale assets, proving each candidate is not referenced dynamically before deleting it |
| [prune-deps-across-org](skills/prune-deps-across-org/) | 🤖 Find every JS repo you own (orgs included) and fan out dedupe-and-prune-deps, one hygiene PR per repo |
| [reference-tables](skills/reference-tables/) | 🔎 Turn structured data into indexable HTML lookup tables and cheat sheets that are progressively sortable, printable, anchored per row, and marked up only where accurate. |
| [related-content](skills/related-content/) | 🔎 Add a capped, server-rendered related-content block scored from shared attributes, tags, co-occurrence, or existing embeddings, recommending only indexable pages that pass the quality gate. |
| [rendering-optimization](skills/rendering-optimization/) | 🔎 Move client-only content, links and head tags into server-rendered or prerendered HTML so search engines and AI crawlers that skip JavaScript can read every indexable page. |
| [review-pull-request](skills/review-pull-request/) | 🚑 Review a PR the way a careful senior reviewer would: read the repo's rules first, classify the risk, then verify every finding (correctness, tests, security, migrations, API contracts, performance) before reporting it, ranked by severity, optionally posted to GitHub |
| [robots-optimization](skills/robots-optimization/) | 🔎 Rewrite robots.txt per environment to block crawl traps without blocking indexable pages, render assets or AI search bots, tested against real URLs with RFC 9309 matching. |
| [save-wireframe](skills/save-wireframe/) | 🎲 Save a wireframe artifact into `.wireframe/<name>/` as a plain vanilla static site that opens from disk: a script splits it without changing order, protects hand edits, and compares the copy with the original pixel by pixel, with a manifest and an index of every saved wireframe |
| [search-intent-mapping](skills/search-intent-mapping/) | 🔎 Map every indexable page and the site's queries to one intent and intent type, fixes mismatches between page format and intent, and builds a complete intent registry. |
| [semantic-coverage](skills/semantic-coverage/) | 🔎 Find synonyms, aliases, abbreviations, and regional spellings missing from pages and site search, and fixes them with alias data, search synonym maps, alternateName, and natural wording. |
| [semantic-linking](skills/semantic-linking/) | 🔎 Turn typed relationships in the data model or glossary (is a, part of, replaces, used for) into labeled links on both pages, plus real Schema.org relation properties. |
| [setup-seo](skills/setup-seo/) | 🛠 Wire up search-indexing channels in one PR: an IndexNow key file at the site root, an automatic post-deploy ping for changed URLs (Bing, Yandex, Seznam, Naver, Yep, Amazonbot), plus the Google and Bing channels IndexNow does not cover: sitemap.xml, robots.txt, webmaster verification, and sitemap submission |
| [sitemap-optimization](skills/sitemap-optimization/) | 🔎 Generate segmented XML sitemaps under a sitemap index from page data, with only indexable URLs, real lastmod, the 50,000 URL and 50 MB limits, and media extensions. |
| [spike-variants](skills/spike-variants/) | 🎲 Build a feature N ways in parallel worktrees against one acceptance contract, compare them with real metrics, ship the winner as a PR |
| [standardize-repo-hygiene](skills/standardize-repo-hygiene/) | 🛠 Bring a repo up to professional standard for outside contributors and coding agents: LICENSE, README, CONTRIBUTING, CODE_OF_CONDUCT, SECURITY, CODEOWNERS, issue/PR templates, .editorconfig, .gitignore, .env.example, AGENTS.md, dependency bots; every file filled from the repo's real facts, never placeholders |
| [statistics-pages](skills/statistics-pages/) | 🔎 Publish statistics computed from the site's own data, each with method, sample size, and date, plus a CSV download and Dataset JSON-LD, and never a made-up number. |
| [structured-data](skills/structured-data/) | 🔎 Implement data-driven Schema.org JSON-LD per page type with linked @id entities, only visible properties, honest rich result eligibility and validation in CI. |
| [sweep-all-dependabot-alerts](skills/sweep-all-dependabot-alerts/) | 🤖 Find open Dependabot **security alerts** across every repo you own (orgs included) and fan out fix-dependabot-alert |
| [sweep-all-dependency-prs](skills/sweep-all-dependency-prs/) | 🤖 Fan out across **every repo you own** (orgs included) and sweep their bot PRs in parallel |
| [sweep-dependency-prs](skills/sweep-dependency-prs/) | 🤖 Approve & merge every green Dependabot/Renovate PR in a repo; dispatch fixes for the red ones |
| [technical-seo](skills/technical-seo/) | 🔎 Run a fast technical audit across nine areas, fixes cheap critical issues in one PR, and routes deeper work to the matching technical skill with sized backlog entries. |
| [topic-clusters](skills/topic-clusters/) | 🔎 Group existing pages into topic clusters with one hub and one primary cluster per page, and wires hub, back-link, and sibling links from a cluster map in the repo. |
| [topical-authority](skills/topical-authority/) | 🔎 Score how completely and coherently the site covers its subject (breadth, depth, cluster structure, visible expertise) and produces a sequenced roadmap routed to the page-building skills. |
| [troubleshooting-pages](skills/troubleshooting-pages/) | 🔎 Build one page per symptom or error code with ranked causes, diagnostics and verified fixes, generating error pages from the code's own error registry. |
| [trust-signals](skills/trust-signals/) | 🔎 Add true authorship, author pages, Person and Organization schema, editorial and contact pages, cited sources, and honest dates, aligned with Google's E-E-A-T guidance without fabricating credentials. |
| [upgrade-node-across-org](skills/upgrade-node-across-org/) | 🛠 Find every repo you own that pins Node (orgs included) and fan out upgrade-node-version, one PR per repo |
| [upgrade-node-version](skills/upgrade-node-version/) | 🛠 Bump Node across `.nvmrc`, `engines`, CI workflows, and Dockerfiles, then fix the fallout |
| [use-case-pages](skills/use-case-pages/) | 🔎 Build pages for specific applications that state their requirements and recommend matching items from data, kept separate from audience and category pages. |
| [video-seo](skills/video-seo/) | 🔎 Make videos discoverable through watch pages, VideoObject markup, video sitemaps, reviewed transcripts, Clip or SeekToAction key moments, and embeds crawlers can still find behind lazy-load facades. |
| [website-discoverability](skills/website-discoverability/) | 🔎 Orchestrate the discoverability family: profiles the site and its data, decides which of the 74 skills apply, sizes and ranks them by potential and effort, runs them in dependency order, and validates the result. |
| [wireframe-email-design](skills/wireframe-email-design/) | 🎲 Redesign the emails your product sends (welcome, receipt, password reset, digest) in several variants in your app's own colors, fonts, and voice, next to what you send today. Each is a real HTML email shown in the inbox list, on desktop and phone, in dark mode, and with images blocked, and is checked for what Gmail and Outlook break |
| [wireframe-feature](skills/wireframe-feature/) | 🎲 Turn a complex feature idea into several interactive, responsive wireframe variants, side by side in one artifact, that reuse your app's layout, tokens, and light/dark themes. Built from a working harness (forced states, roles, phone preview, compare) and checked in a real browser before you see it |
| [wireframe-logo-design](skills/wireframe-logo-design/) | 🎲 Turn a logo idea into several directions, each 8 logos shown as marks and lockups in your app's own colors and fonts, side by side in one artifact with a shortlist. Every mark is checked at 16 px, in one color, and on dark; pick by number and refine |
| [wireframe-og-design](skills/wireframe-og-design/) | 🎲 Find your current og:image / twitter:image and redesign the social card in several 1200 × 630 variants in your app's own colors, fonts, and layout, each shown in X, LinkedIn, Slack, Discord, and iMessage previews, side by side in one artifact. Audits your live tags first and exports exact-size PNGs |
| [wireframe-redesign](skills/wireframe-redesign/) | 🎲 Redesign your **whole** site or app (every route, feature, role, and state, with real content) in several directions inside one artifact: switch variant on any page, force loading/empty/error, jump anywhere from the sitemap, compare the same page across variants, with a coverage run that opens every page in every variant |
| [wireframe-social-profile-design](skills/wireframe-social-profile-design/) | 🎲 Design a social profile kit (LinkedIn, X, Instagram, YouTube and more, for a person or an org): avatars and banners at real sizes in your brand's colors and fonts, shown in mock profiles with crop and avatar-overlap safe zones, side by side in one artifact, with PNG export at exact sizes |
| [zero-result-analysis](skills/zero-result-analysis/) | 🔎 Find empty filter combinations, zero-result searches, links to missing entities, and unanswered questions, then decides per case to fill, redirect, or keep the empty URL out of the index. |

## 🔍 Anatomy of a skill

```text
skills/<skill-name>/
├── SKILL.md          # Required: frontmatter (name, description) + instructions
├── scripts/          # Optional: helper scripts the agent can run
├── references/       # Optional: longer docs loaded on demand
└── assets/           # Optional: templates and other static files
```

A good skill has four traits:

- **One specific purpose**: a clear workflow, not a catch-all prompt dump
- **A trigger-rich description**: tells the agent *when* to reach for it, unprompted
- **A concise body**: assume the agent is smart; only add what it wouldn't know
- **Progressive disclosure**: keep `SKILL.md` under 500 lines; push depth into `references/`

Authoring a new one? Copy [`templates/skill/`](templates/skill/) into `skills/<your-skill-name>/`. It lives outside `skills/` so the CLI does not install the placeholder. Persona skills start from [`templates/persona/`](templates/persona/), and panel skills from [`templates/panel/`](templates/panel/).

## ❓ FAQ

### What are Agent Skills?

Agent Skills are folders of instructions that an AI agent loads when a task needs them. Each one has a `SKILL.md` file with a `name`, a `description` that says when to use it, and the steps to follow. The format is an open standard documented at [agentskills.io](https://agentskills.io), so one skill works across many agents.

### Which AI agents does Skillable work with?

Any agent that supports the open `SKILL.md` format, including Claude Code, Cursor, GitHub Copilot, OpenAI Codex, and Cline. See the [client list](https://agentskills.io/clients) for the full set and where each one looks for skills. The `npx skills add` command detects the agents you have installed.

### How is a skill different from a prompt, a Cursor rule, or an MCP server?

A prompt is something you paste every time. A rule is always in context, whether it's relevant or not. An MCP server gives the agent new tools. A skill is a reusable *procedure*: it costs almost nothing until the agent needs it, then teaches the agent how to combine the tools it already has (`git`, `gh`, your package manager, MCP servers) into a complete workflow.

### Do the skills change my code or push to GitHub on their own?

Skills that change code create a branch, commit, and open a pull request. Merging is up to you, except in the dependency sweep skills, which only merge Dependabot/Renovate PRs from verified bots whose CI is green. Review skills (`expert-*`, `persona-*`, `panel-*`) are read-only. Your agent's own permission settings still apply to every command.

### What do I need installed?

Node.js to run `npx skills`, and Git. Skills that work with GitHub need the [GitHub CLI](https://cli.github.com/) signed in (`gh auth login`). Each skill's `SKILL.md` lists any other tools it uses, such as Foundry or Slither for smart contract audits, and says what to do when they're missing.

### Some skills publish interactive pages. Do I need Claude for those?

The wireframe, dashboard, and map skills publish an interactive page as an Artifact when the agent supports it. Without that, they write the same page as a local HTML file and open it in your browser. The wireframe skills also check their pages with Python 3 and an installed Chrome, Chromium, or Edge. Without a browser they check the source only and say so.

### How do I update or remove skills?

Run `npx skills update` to update the skills you have installed and `npx skills remove <skill-name>` to uninstall one. `update` doesn't add newly published skills; to get those too, you can run `npx skills add -g marc-aurele-besner/skillable --skill "*" -y` (drop `-g` for a project install). If you copied folders manually, `git pull` the clone and copy them again.

### Can I write my own skill or suggest one?

Yes. If you've explained a workflow to an agent more than twice, it's a skill waiting to be written. Start from [`templates/skill/`](templates/skill/), run `python3 scripts/validate_skills.py`, and open a PR. See [CONTRIBUTING.md](CONTRIBUTING.md).

### Is Skillable free?

Yes. Every skill is MIT licensed, with no account or paid tier.

## 🤝 Contributing

Got a workflow you've explained to an agent more than twice? That's a skill waiting to be written. Read [CONTRIBUTING.md](CONTRIBUTING.md) for naming conventions, review criteria, and the submission process, then open a PR. CI runs `python3 scripts/validate_skills.py` on every change to check structure, formatting, and this README's catalog.

## ⭐ Support the project

If a skill here just merged a week's worth of bot PRs while you drank your coffee, **star the repo**. It's how other people find it, and it keeps new skills coming.

## 📄 License

MIT. See [LICENSE](LICENSE).

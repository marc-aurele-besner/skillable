---
name: wireframe-redesign
description: >-
  Redesign an entire existing website or app as one clickable, multi-variant
  prototype published in a single artifact. Inventories every route, page,
  feature, role, and state of the current product, embeds its real content as
  sample data, then rebuilds the whole site in several distinct redesign
  directions that all share one hash router, so any page can be opened in any
  variant. A floating prototype toolbar switches variant, theme, signed-in role,
  and forced state (loading, empty, error), jumps to any page from a sitemap,
  and opens a side-by-side compare of the same page across variants. Use
  whenever the user wants to redesign, reskin, or rethink a whole site or app,
  explore several redesign directions for an existing product, or see every
  page and feature of their site reimagined before committing to a redesign.
  Also triggers on /wireframe-redesign with an optional site URL or path,
  variant count, and direction hints.
argument-hint: "[site-url-or-path] [variants=4] [direction hints]"
---

# Wireframe Redesign

Goal: show what the **whole** product could become. Not one feature: every page, in several competing directions the user can click through, switch between on any page, and compare side by side. The redesign keeps every feature the product has today; only presentation, information architecture, and interaction change. The output is throwaway exploration: one artifact, never commits to the project.

## When to use

- "Redesign our site / app", "give me a few redesign directions for <product>"
- "What could <site> look like if we rebuilt it? Keep every page and feature."
- "Reimagine the whole dashboard, not just one screen"
- `/wireframe-redesign [url-or-path] [variants=N] [hints]`
- Not for a single new feature (use `wireframe-feature`), a token or style audit (use `extract-design-system`), or shipping production UI.

## Inputs

| Input | Default | Notes |
| --- | --- | --- |
| Target | current project | A repo path, or a public URL when there is no source. With source, read the code; a URL alone means crawling (see the inventory reference). |
| Variants | 4 | First pass. Clamp 2 to 5. One is not a choice between directions. |
| Direction hints | none | "more editorial", "app-like", "keep the brand color". They shape the variants; do not collapse them into one. |
| Scope | entire product | Every public, auth, signed-in, and admin page. Narrow only if the user says so. |

Do not run a questionnaire. Assume, then list assumptions in the report.

## What ships with this skill

Paths are relative to this skill's folder. Work in a scratch directory outside the project.

- `assets/harness.html`: a working multi-variant prototype with a router, toolbar, forced states, roles, device sizes, compare view, and coverage run. [references/prototype-harness.md](references/prototype-harness.md) explains how to scale it to a whole product.
- `scripts/wireframe_check.py`: opens pages in headless Chrome and reports script errors, overflow, contrast, touch targets, and labels, with screenshots. Python 3, no install.

## 1. Inventory the product

This is what separates a redesign from a mood board: nothing the product does today may disappear. [references/site-inventory.md](references/site-inventory.md) says where to look per stack and how to crawl a URL. Write a **coverage matrix**, one row per route:

| Route | Page | Features on it | Roles that see it | States |
| --- | --- | --- | --- | --- |
| `/emoji/:slug` | Emoji detail | short answer, meanings, platform renders, warnings, related, copy, share, favorite | all | loading, 404 |

Cover at minimum:

1. **Routes**: static and dynamic (with one or two real slugs), redirects, 404, and pages only reachable by link.
2. **Features per page**: search, filters, sort, pagination, forms and their rules, uploads, copy and share, favorites, quotas, streaming results, shortcuts.
3. **Roles and gates**: guest, each signed-in tier, admin; what each sees or is blocked from.
4. **Global chrome**: header, nav labels and order, footer, mobile nav, theme switch, banners.
5. **States**: loading, empty, error, success, rate-limited, permission denied, long content.
6. **Content model**: entities, fields, counts, and where the real content lives.

The matrix becomes `ROUTES` (step 4) and the coverage check (step 5). Keep a page even when it cannot be reproduced (checkout, OAuth) and stub the hand-off with a clearly marked placeholder.

## 2. Diagnose before redesigning

Look at the current product (run it, screenshot it, or read its pages) and write down:

- **What works and must survive**: recognizable elements, habits, copy that earns its place.
- **The three to five real problems**, each with evidence from a page: a buried primary action, two navs that disagree, five card styles, a dead-end empty state. "Looks dated" is not a problem statement.
- **The primary job** of the product, and how many steps it takes today.

Every direction must answer these problems. The report says how.

Also capture the **design language** (token names, themes, fonts, breakpoints, icon set, copy tone; start from a published design system if one exists) and the **real content**, trimmed to a representative slice with true totals. A redesign may propose new values, but keeps the project's **token names** so the winner maps back onto the code. Mark changed values `/* proposed */`.

## 3. Diverge: distinct directions

Each variant is a whole-product concept, not a palette swap. Vary what matters here:

- **Shell and IA**: top nav, sidebar app with a command palette, editorial masthead, hub and spoke. What is first-class?
- **Primary job on the home page**: search, a tool, content, or a personal dashboard first.
- **Content presentation**: dense table, gallery, long-form reading, split view with detail beside the list.
- **Interaction model**: one smart input, guided steps, direct editing, keyboard first.
- **Visual voice**: type pairing, density, radius, color use, motion.

Name each variant and give it a one-sentence thesis that states a bet. Then test the set:

- **Blur test**: the home page and one deep page of any two variants must differ in layout, not only in color.
- **Depth test**: sketch the least glamorous page (settings, an admin table) in each. A direction that only works on the home page is not a direction.
- **Range**: include one evolution the team could ship in steps, and one that rethinks the shell.
- **No house style**: if a direction would look the same for any other company, tie it to this product's content, or replace it.

Every variant implements every route and feature. It may move a feature, never drop it.

## 4. Build one prototype

Copy `assets/harness.html` to the scratch directory as `redesign-<product>.html`, replace the parts marked `PRODUCT`, and leave the parts marked `HARNESS` alone. Follow [references/prototype-harness.md](references/prototype-harness.md). Build in this order, checking as you go:

1. `DATA`, `ROLES`, `STATES`, and **all** of `ROUTES` with plain shared pages. Run the coverage check now, while fixing is cheap.
2. Variant A's shell, tokens, home, and one deep page. Look at the screenshots.
3. The other variants, each with its own shell and its own version of the pages where its concept differs.
4. The remaining pages, forms, and states.

Requirements:

- **Any page in any variant**: switching variant keeps the page. Compare shows the same page in all of them.
- **Behaves like the product**: search with suggestions, working filters and sort, validated forms, disabled submit while saving, inline errors, auth that sets the role, dashboards that reflect what was done.
- **Every data section goes through `ctx.gate()`** and every save through `ctx.request()`, so forced states and "Next request fails" work everywhere.
- **Responsive per variant**: each shell has its own phone pattern. Write breakpoints as `@container screen (…)`, not `@media`.
- **Real content**: no lorem ipsum, customer data, secrets, or network calls. Aim for 3 MB or less; an artifact holds 16 MB.
- **Honest**: wrap anything the product lacks today in `<span class="wf-assume" title="…">` and add it to `ASSUMPTIONS`.

## 5. Verify coverage

```bash
# every variant × route × role × state renders, no broken links or missing actions
python3 scripts/wireframe_check.py check redesign-<product>.html --widths 1280 --themes light

# the pages that matter, at every width and theme
python3 scripts/wireframe_check.py check redesign-<product>.html --hash a--,b--,a--<deep-page>,b--<deep-page> --out shots/
```

Then walk the coverage matrix by hand: each **feature** in it is present in each variant. The script proves that pages render, not that the export button survived. Look at the screenshots for the home page, one deep page, and one dull page per variant, on phone and desktop. Repeat the blur test. Fix gaps before reporting, and list anything stubbed on purpose. If no browser is available, run `lint` and say the pages were not opened.

## 6. Publish, one artifact

- Publish the page as **one** artifact titled `<Product> redesign`. A design canvas is the wrong shape for a whole site.
- No artifact tool: leave the file in the scratch directory and open it locally.
- Never commit the prototype, create branches, or open PRs in the target project unless the user explicitly asks.

## 7. Report

```markdown
**<Product> redesign** · <N> variants · <R> pages each · themes: <list>

**Open:** <artifact URL or file path>

**What we fixed:** <the 3 to 5 problems from step 2, one line each>

| Variant | Bet | Answers best | Costs |
| --- | --- | --- | --- |
| A · Omnibox | … | <problem> | <effort, risk, habit it breaks> |

**My pick:** <letter>, because <reason>. **Smallest first step:** <what could ship alone>.
**Coverage:** <R> routes, <F> features, roles <list>, in every variant. Stubbed: <list or "none">.
**Try:** <2 or 3 pages where the variants differ most>, with **Compare all** on.
**Assumptions:** <bullets>

Pick one, mix ("C's typography with D's shell"), or ask for another round.
```

## 8. Iterate in the same artifact

- **"Go with C" / "refine C"**: improve C in place across every page. Leave the others untouched.
- **"Mix A and D"**: add a new letter that names what it took from each, with full route coverage.
- **"More ideas"**: new letters whose theses avoid the concepts already shown.
- **Page or feature feedback**: apply it to the chosen variant and list what changed.
- Run step 5 again after every round.
- **Handoff** when the user is happy: per route, the screens and states, the existing component each part maps to, new components, token changes, features that moved, an order to ship it in, and open questions. Implementation can start from it, e.g. via `spike-variants`. To keep the prototype in the repo use `save-wireframe`.

## Quality bar

- [ ] Coverage matrix built from the source (or a crawl), and every route is in the page list
- [ ] Every feature in the matrix is present in every variant
- [ ] Each variant answers the diagnosed problems, and the set passes the blur and depth tests
- [ ] Coverage run has no problems; `check` reports no errors; screenshots were looked at
- [ ] Real content; no lorem ipsum, network calls, secrets, or customer data
- [ ] Inventions marked; stubs listed; one artifact, under the size limit

---
name: wireframe-og-design
description: >-
  Redesign a project's social media card (the og:image and twitter:image shown
  when a link is shared) as several variants built from the project's own
  colors, fonts, layout, and light/dark themes. Finds the current Open Graph and
  Twitter Card tags and images, reads the site's design and page layout, then
  draws each variant as a 1200 × 630 card and shows it inside realistic share
  previews (X, LinkedIn, Slack, Discord, iMessage) next to the current card.
  Publishes every variant together in one Design canvas (one artboard per
  variant) or, without a canvas type, a single fallback page. Use whenever the
  user wants to design, redesign, improve, mock up, or compare an og:image,
  Open Graph image, Twitter card, link preview, social card, share image, or
  unfurl for their site. Also triggers on /wireframe-og-design with an optional
  variant count and focus.
argument-hint: "[variants=3] [focus or page]"
---

# Wireframe OG Design

Goal: show the user what their links could look like when shared. Read the current social card (if any), the project's look, and its page layout, then propose N card redesigns that clearly belong to this product. Each variant is one 1200 × 630 card, seen at full size and inside the share previews where people actually meet it. The cards are exploration: they live in the artifact, never as a commit in the project.

## When to use

- "Redesign our og:image", "make a better Twitter card for this site"
- "What does our link look like on Slack / LinkedIn? Propose something better"
- "Give me 4 variants of the social share image"
- Refining a variant into a template for every page (see step 7)
- `/wireframe-og-design [variants=N] [focus]`
- Not for shipping the image or meta tags to the repo (offer a handoff instead), and not for the logo itself (use `wireframe-logo-design`).

## Inputs

| Input | Default | Notes |
| --- | --- | --- |
| Variants | 3 | From `variants=N` (also accept `variant=N` or a bare number). Clamp 1–6. |
| Focus | site-wide default card | A page or template to design for ("blog posts", `/pricing`). Changes the card's content, not the process. |
| Brand name | project name | From `package.json` `name`, the README title, or the app's `<title>`. |
| Current card | auto-detected | Every `og:image` / `twitter:image` found. Shown once as "Current". |

Do not run a questionnaire. Fill gaps with sensible assumptions and list them in the report.

## What ships with this skill

Paths are relative to this skill's folder. Work in a scratch directory outside the project. The scripts are Python 3 with no install.

- `scripts/og_audit.py`: reads a page's tags and images and lists what is wrong.
- `assets/card-board.html`: a working board that draws the previews, feed size, square crop, and compare view from one template per variant.
- `scripts/wireframe_check.py`: checks the board in headless Chrome and exports each card as an exact 1200 × 630 PNG.

## 1. Find the current social card

Run the audit on what platforms really receive, then use [references/og-discovery.md](references/og-discovery.md) to find where the tags are set:

```bash
python3 scripts/og_audit.py https://<site> https://<site>/<deep-page>       # the live site
python3 scripts/og_audit.py <build>/index.html --public <project>/public    # or a local build
python3 scripts/og_audit.py --image <project>/public/og.png                 # or one image file
```

Fetch only public pages of the user's own site. Capture into a short working note:

1. **Tags**: every `og:*` and `twitter:*` tag, where it is set (file and line), and whether it is static, per-page, or generated (`opengraph-image.tsx`, `next/og`, Satori, a build script).
2. **Images**: size, format, and weight, plus the issues the audit lists.
3. **Content**: the title, description, and site name the tags carry. These are the card's real copy.
4. **Gaps**: no card at all, the favicon reused as the image, a screenshot crop, the same card on every page.

If the project ships no card, say so plainly. The "Current" slot then shows what a platform draws without an image.

## 2. Read the project's look and layout

If the project's agent instructions point to a published design system (from `extract-design-system`), start from it and confirm only what the card needs. Otherwise read the source of truth (Tailwind `@theme` or config, `:root` / `.dark` variables, theme objects, `next/font` or `@font-face`, logo and icon files). Capture:

- **Palette**: brand color, accent, and the ink and ground for each theme, with the project's token names.
- **Type**: the display family and weight for headings, the body family, and where they load from.
- **Shape**: the radius token and whether the UI reads sharp, rounded, or soft.
- **Logo**: the real mark and wordmark files (`logo.svg`, `icon.svg`, `Logo.tsx`), and `manifest` `theme_color`.
- **Layout signature**: how the hero is composed: alignment, column split, how much whitespace, the header with the logo, the background treatment (flat, grid, noise, image, gradient the site already uses).
- **Visual motifs**: illustrations, screenshots, code blocks, diagrams, or icons that recur on the site and could carry to the card.
- **Type scale**: the hero heading's size and weight relative to body, line height, letter spacing, case.
- **Themes**: whether the site leads in light or dark. The card picks one ground; record both so variants can differ.

If the project has no UI, derive a neutral system from its README and brand assets, and say so in the report.

## 3. Diverge: variants

A card has about one second in a feed. Before drawing, write one line: **who sees this link, where, and what should make them click?** Then pick N variants that answer it in different ways:

- **Hero echo**: the site's own hero, reframed at 1200 × 630
- **Big type**: the promise alone, set large in the display font
- **Product shot**: one framed piece of the product, close enough to read
- **Split**: a short line on one side, a visual on the other
- **Mark-led**: the logo large, with a tagline. Only for a brand people already know
- **Motif**: the site's pattern or illustration system as the stage
- **Proof**: a snippet, command, result, or real number that sums up the product

Two variants with the same layout and different backgrounds are one variant. Name each ("A · Hero echo"), give it a one-sentence thesis, and letter them `A` to `F`.

**The card should not repeat the title.** Most apps print the page title right under or over the image. Use the image for what the title cannot say. Keep copy true to the project: its real words or a tightened version, never invented claims or numbers.

## 4. Build each card

Copy `assets/card-board.html` to the scratch directory as `wireframe-og-<brand>.html`. Replace the parts marked `PRODUCT`: the tokens, `META` (the page's real tags), `CARDS`, the card styles, and one `<template id="card-x">` per variant. Follow [references/card-craft.md](references/card-craft.md). Put the current image in as a `data:` URI. The board then draws, for each card:

- the full card at 1200 × 630, with a safe-area overlay that also marks where X prints the title
- previews for X, LinkedIn, Slack, Discord, and iMessage, in light and dark apps
- the card at 300 px wide, and its square crop
- a compare view of the current card and every variant

Color and type come only from the project's tokens and fonts. Use the project's real logo; if none exists, set the brand name in the display font, never an invented mark.

Check it, then look at the screenshots:

```bash
python3 scripts/wireframe_check.py check wireframe-og-<brand>.html --hash a,b,c,compare --widths 390,1280 --out shots/
```

For each card ask: does the headline read at 300 px? Is there one focal point? Does it still work under X's title strip? Would it be recognized as this product with the logo covered? Redraw the ones that fail.

Test the winning layouts with the project's **longest** real title too. A card that only fits one headline cannot become a template.

## 5. Publish: every variant in one artifact

Publish all variants of a pass in **one** artifact, never one each.

- **Design canvas (preferred when available)**: ask the artifact tool for its design type and follow that type's instructions for its file format. Create one canvas titled `<Brand> social cards` with one row per variant: the card as its own artboard at exactly 1200 × 630, so the user can export it as a PNG at 1×, then an artboard with the previews. Start with a row for the current card, and put a title note above the grid. Artboards have their own format: redraw the cards in it, do not paste the board in.
- **Single page**: publish the board itself, titled `<Brand> social cards`.
- **No artifact tool**: leave the board in the scratch directory and open it locally (`open` / `xdg-open`).
- Never commit images, change meta tags, create branches, or open PRs unless the user asks.

## 6. Report the first pass

```markdown
**<Brand>** · <N> variants · 1200 × 630 · ground: <light/dark per variant> · fonts: <family>

**Open:** <the artifact URL or file path>

**Current card:** <one line: what exists, where it is set, the top issues>

| Variant | Thesis | Best for | Trade-off |
| --- | --- | --- | --- |
| A · Hero echo | … | … | … |

**My pick:** <letter>, because <what it does in a feed that the others do not>
**Assumptions:** <bullets: copy tightened, theme chosen, font fallback, focus page>
**Pick a variant by letter (e.g. "C"), mix (e.g. "A's layout with D's background"), or ask for another round.**
```

## 7. Iterate

Every change goes into the **same** artifact so its link stays stable.

- **"Refine C"** → add per-page versions (home, a docs or blog page with a long title, a short title), a dark and a light ground, and an `og:image:alt` text, as a new artboard titled "Iteration 2: C system". Do not touch the other variants.
- **"Mix A and D"** → a new variant `M1` that names what it took from each.
- **"More like B"** → N fresh variants in B's family that avoid layouts already shown.
- **Feedback on a detail** (headline size, logo position, background) → apply it to that variant and list the change in one line.
- When the user settles on a variant, offer a handoff that matches step 1's setup:
  - PNG files: `python3 scripts/wireframe_check.py export wireframe-og-<brand>.html --all --only 'c-*' --out exports/`. Run `og_audit.py --image` on the result.
  - The tags to set: `og:title`, `og:description`, `og:url`, `og:image` (absolute URL), `og:image:width`, `og:image:height`, `og:image:alt`, `twitter:card` as `summary_large_image`.
  - For per-page cards, a template for the stack in use, such as `app/opengraph-image.tsx` with `next/og`.
  - A reminder that platforms cache cards, so a new image needs a new file name or a re-scrape.

  Write any of it to the repo only if asked.

## Quality bar before reporting

- [ ] The current card (or its absence) is shown and its issues are named, with file references
- [ ] Every variant is exactly 1200 × 630 and differs from the others in layout and concept
- [ ] Headline reads at 300 px, and nothing important sits outside the safe area or under X's title strip
- [ ] The image adds something the page title does not already say
- [ ] Colors, fonts, and logo come from the project; copy comes from its real tags and README
- [ ] `check` reports no errors, and the screenshots were looked at
- [ ] One artifact, each variant labeled; nothing committed

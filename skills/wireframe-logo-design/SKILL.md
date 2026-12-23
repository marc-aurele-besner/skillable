---
name: wireframe-logo-design
description: >-
  Turn a logo idea into several logo directions, each a set of 8 logo concepts
  shown as a standalone mark and a horizontal lockup (mark plus wordmark), built
  from the current project's own colors, fonts, radii, and light/dark themes.
  Publishes every direction together in one Design canvas (one artboard per
  direction) or, without a canvas type, a single fallback page. Use whenever the
  user wants to design, sketch, explore, or mock up a logo, app icon, mark,
  wordmark, or lockup for their product, compare logo directions, or see a logo
  set in their app's look. Also triggers on /wireframe-logo-design with the idea
  and an optional direction count.
argument-hint: "<logo-idea> [directions=3]"
---

# Wireframe Logo Design

Goal: take a logo idea and produce comparable logo directions that look like they belong to this product. Each direction is a set of 8 logos; each logo is a mark and a lockup drawn in the project's own palette and type. Logo work here is exploration: it lives in the artifact, never as a commit in the project.

## When to use

- "Design a logo for this app", "sketch a few logo directions for X"
- "Make an app icon and wordmark that fit our theme"
- "Show me logo options in our colors and fonts"
- Refining a direction into final assets (see step 7)
- `/wireframe-logo-design <idea> [directions=N]`
- Not for shipping logo files to the repo, and not for a full brand guideline (use `extract-design-system` for the system itself).

## Inputs

| Input | Default | Notes |
| --- | --- | --- |
| Logo idea | required | From the arguments or the conversation. If absent, ask one short question. |
| Brand name | project name | From `package.json` `name`, the README title, or the app's `<title>`. |
| Directions | 3 | Clamp 1–4. Each direction always holds exactly 8 logos. |
| Current logo | auto-detected | If the project already ships a logo or app icon, show it once as a reference. |

Do not run a questionnaire. Fill gaps with sensible assumptions and list them in the report.

## What ships with this skill

Paths are relative to this skill's folder. Work in a scratch directory outside the project. The scripts are Python 3 with no install.

- `scripts/logo_board.py`: checks every mark against the craft rules and builds the comparison page: light, dark, one color, 48 / 32 / 16 px, lockups, app icon, and a shortlist.
- `scripts/wireframe_check.py`: screenshots the page in headless Chrome so you can look at the marks.

## 1. Read the project's look

Follow [references/brand-extraction.md](references/brand-extraction.md). If the project's agent instructions point to a published design system (from `extract-design-system`), start from it and confirm only what the logo needs. Capture into a short working note:

1. **Palette**: a primary color, an accent, and the ink and ground for each theme, with the project's token names.
2. **Type**: the display family and weight used for headings, and where it loads from. The wordmark uses this.
3. **Shape language**: corner radius, icon stroke weight, whether the UI is rounded, sharp, or soft.
4. **Existing marks**: favicon, app icon, logo files, and their colors.
5. **Voice**: the product's one-line description and tone.

If the project has no UI yet, derive a neutral system from its brand assets or the idea itself, and say so in the report.

## 2. Develop the idea

Write down, briefly:

- **Name**: the wordmark text, as the brand writes it. Note the letters with useful shapes (an `o` to fill, a pair that mirrors, a tall stem).
- **What it is and who it is for**, one sentence.
- **Where it is seen most**: a browser tab, a phone home screen, a README, a sign. The smallest common use sets how simple it must be.
- **Keywords**: 3 to 5 words that should be felt (e.g. "quick, precise, friendly").
- **What the product does, as verbs**: gather, split, route, watch. Verbs give better shapes than nouns.
- **Metaphors**: 10 or more objects, gestures, and symbols from this product's own world. The first few are the ones everybody draws, so look further down the list.
- **To avoid**: globes, rockets, lightbulbs, sparkles, speech bubbles, chain links, swooshes, hexagon networks, and anything a competitor already uses.

## 3. Diverge: directions and their eight logos

Pick N **directions** that differ in **form**:

- Monogram or letterform
- Geometric construction
- Negative space or counter-form
- Enclosed emblem or badge
- Pictogram from a metaphor in the idea
- Abstract glyph built from strokes
- Wordmark-led, where one altered letter is the mark

Name each direction and write a one-sentence thesis that says why this form suits this product.

Each direction gets **exactly 8 logos**, numbered `A1` to `A8`, `B1` to `B8`, so the user can refer to "B5". Give each a short name and a one-line rationale that names its idea. Within a direction:

- No two share a construction. Rotating, recoloring, or rounding a mark does not make a new one.
- Spread the risk: two or three quiet, two or three surprising, the rest between.
- **Memory test**: could someone draw it after one look? If describing it takes more than one sentence, simplify it.

## 4. Build each logo

```bash
python3 scripts/logo_board.py init logos/     # writes logos.json: brand, palette, wordmark, directions
```

Fill in `logos.json`, then draw one SVG per logo as `logos/marks/A1.svg` and so on, following [references/logo-craft.md](references/logo-craft.md). Draw each mark **once**, with `currentColor`, `var(--accent)`, and `var(--ground)`; the board recolors it for every tile. If the project has a logo, copy its SVG into the folder and set `"current"` to its file name.

```bash
python3 scripts/logo_board.py build logos/ --out logos/board.html
python3 scripts/wireframe_check.py check logos/board.html --hash a,b,c --widths 1280 --out shots/
```

`build` stops on a wrong count, a stray color, a hairline stroke, two identical marks, or weak palette contrast. It cannot judge whether a mark is any good. **Look at the screenshots** and, for every logo, check that:

- it still reads in the 16 px and one-color tiles
- it is optically centered and its weight matches the wordmark beside it
- it is not an accidental letter, face, symbol, or near-copy of a known brand
- the rationale is visible without reading it

Expect to redraw a third of them after the first look. Coordinates written blind rarely land the first time.

## 5. Publish: every direction in one artifact

Publish all directions of a pass in **one** artifact, never one each.

- **Design canvas (preferred when available)**: ask the artifact tool for its design type and follow that type's instructions for its file format. Create one canvas titled `<Brand> logo directions`, with one artboard per direction, titled `<letter> · <name>`, about 1440 px wide. Each holds the thesis, the palette, and a 4 × 2 grid of logo cards with the same tiles as the board. Reuse the SVG from `marks/` as it is, with the two color variables set per tile.
- **Single page**: publish `board.html`. Its shortlist lets the user mark favorites and see them side by side.
- **No artifact tool**: leave the page in the scratch directory and open it locally (`open` / `xdg-open`).
- Never commit logo files, create branches, or open PRs unless the user asks.

## 6. Report the first pass

```markdown
**<Brand>** · <N> directions × 8 logos · themes: light + dark · palette: <token names>

**Open:** <the artifact URL or file path>

| Direction | Thesis | Best for | Trade-off |
| --- | --- | --- | --- |
| A · Geometric monogram | … | … | … |

**My pick:** B5, because <reason>. **Also strong:** A3, C1 (one line each)
**Assumptions:** <bullets: palette and font guessed, brand name, wordmark case>
**Pick a logo by number (e.g. "B5"), mix (e.g. "A3's mark with C7's type"), or ask for another round.**
```

## 7. Iterate

Every change goes into the **same** artifact so its link stays stable.

- **"Refine B5"** → first draw 4 to 8 close variations of B5 (proportion, weight, gap, corner), since a mark is settled by its details. Then add a stacked lockup, a one-color version, a favicon redrawn for 16 px, and a 180 px app icon, as a new section titled "Iteration 2: B5 system". Do not touch the other logos.
- **"Mix A3 and C7"** → a new logo `M1` that names what it took from each, in a new row titled "Iteration 2: mix".
- **"More like B"** → 8 fresh logos in direction B that avoid constructions already shown, added as a new row.
- **Feedback on a detail** (a color, a letter, the wordmark weight) → apply it to that logo and list the change in one line.
- When the user settles on a logo, offer a short handoff: the mark and lockups as SVG files with real colors in place of the variables, the wordmark converted to outlines or the font to load, the token each color maps to, clear space, and minimum size. Say that a trademark search is still theirs to do.

## Quality bar before reporting

- [ ] `build` passed: 8 logos per direction, project colors only, no duplicates
- [ ] Every mark was looked at, at 16 px, in one color, and on dark
- [ ] Logos within a direction differ in construction, not only in size or color
- [ ] Each rationale names an idea that belongs to this product, not to any product
- [ ] The wordmark uses the project's display font; no stray fonts or hues
- [ ] All directions sit in one artifact, each labeled; nothing committed

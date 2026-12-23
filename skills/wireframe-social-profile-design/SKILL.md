---
name: wireframe-social-profile-design
description: >-
  Design a project's or person's social profile kit (avatars, logos, and
  banners) as several variants built from the project's own colors, fonts,
  logo, and light/dark themes. Covers LinkedIn (personal and company page),
  X, Instagram, YouTube, Facebook, GitHub, Discord, Twitch, TikTok, and Product
  Hunt, plus extras such as a Slack workspace icon, a newsletter header, and a
  link-in-bio card. Draws each asset at its real pixel size, shows it inside a
  mock profile with the platform's crop, overlap, and circle masks, and checks
  the mobile and desktop safe zones. Publishes every variant together in one
  Design canvas (one artboard per variant) or, without a canvas type, a single
  fallback page. Use whenever the user wants to design, redesign, or mock up a
  social banner, cover image, header, profile picture, avatar, or channel art
  for a user or an organization. Also triggers on /wireframe-social-profile-design
  with an optional variant count, platforms, and subject (user or org).
argument-hint: "[variants=3] [platforms=linkedin,x,instagram,youtube] [user|org]"
---

# Wireframe Social Profile Design

Goal: show the user what their social profiles could look like as one coherent kit. Read the project's (or person's) look, then propose N kit variants that clearly belong together across platforms. Each variant is a set of avatars and banners drawn at real pixel sizes and seen inside mock profiles, where the circle crop and the avatar overlap decide what survives. The assets are exploration: they live in the artifact, never as a commit in the project.

## When to use

- "Design a LinkedIn banner and logo for our company page"
- "I need an X banner and avatar", "YouTube channel art and profile picture"
- "Make my social profiles match the brand", "Give me 3 directions for our social kit"
- Refining a direction into every platform size (see step 7)
- `/wireframe-social-profile-design [variants=N] [platforms=...] [user|org]`
- Not for the link preview card (use `wireframe-og-design`), not for the logo itself (use `wireframe-logo-design`), and not for shipping files to the repo (offer a handoff instead).

## Inputs

| Input | Default | Notes |
| --- | --- | --- |
| Variants | 3 | From `variants=N` (also accept `variant=N` or a bare number). Clamp 1–6. |
| Platforms | core set | Core: LinkedIn, X, Instagram, YouTube. Add others by name, or `all`. Sizes in [references/platform-specs.md](references/platform-specs.md). |
| Subject | org | `user` (a person: photo or monogram avatar, name and role in the banner) or `org` (logo avatar, tagline in the banner). Infer from the project; a personal portfolio means `user`. |
| Brand name | project name | From `package.json` `name`, the README title, or the app's `<title>`. For `user`, the person's name as the project writes it. |
| Handles | none | Use real handles only if the project already shows them. Otherwise write `@brand` as a labelled placeholder. |

Do not run a questionnaire. Fill gaps with sensible assumptions and list them in the report.

## What ships with this skill

Paths are relative to this skill's folder. Work in a scratch directory outside the project.

- `assets/profile-board.html`: a working board. You draw one avatar and one banner per variant; it fits the banner to each platform's safe zone and draws the mock profiles, crops, small sizes, and compare view.
- `scripts/wireframe_check.py`: checks the board in headless Chrome and exports every asset as a PNG at its exact size. Python 3, no install.

## 1. Find the current profile assets

Follow [references/profile-discovery.md](references/profile-discovery.md). Capture into a short working note:

1. **Handles and links**, the social profile URLs the project already links (footer, README, `sameAs` JSON-LD, `package.json`), which platforms they cover.
2. **Existing art**, any avatar, banner, or cover files in the repo (`brand/`, `public/`, `.github/`, `docs/`), their sizes and formats.
3. **Copy**, the name, tagline, one-line description, and URL the profiles would carry.
4. **Gaps**, a logo that does not survive a circle crop, a banner that is a screenshot, mismatched assets across platforms.

If nothing exists, say so; the "Current" slot then shows the platform's plain default (initial in a gray circle, empty banner).

## 2. Read the project's look

If the project's agent instructions point to a published design system (from `extract-design-system`), start from it and confirm only what the kit needs. Otherwise read the source of truth (Tailwind `@theme` or config, `:root` / `.dark` variables, theme objects, `next/font` or `@font-face`, logo and icon files). Capture:

- **Palette**: brand color, accent, and the ink and ground for each theme, with the project's token names.
- **Type**: the display family and weight, the body family, and where they load from.
- **Shape**: the radius token and whether the UI reads sharp, rounded, or soft.
- **Logo**: the real mark and wordmark files, and whether the mark works alone inside a circle and a rounded square.
- **Motifs**: backgrounds, patterns, illustrations, or UI fragments the site already uses and a banner can carry.
- **Themes**: whether the brand leads in light or dark. A kit picks one ground per variant.

For a `user` subject with no brand system, derive a neutral one from the portfolio or README and say so. Never invent a photo: use the person's real photo file if the project ships it, otherwise a monogram in the display font.

## 3. Diverge: variants

A profile is read in this order: avatar (in every comment and list), name, then banner (only on a visit). So the avatar has to work alone, and the banner should say what the name does not. Pick N **kit variants** that differ in concept and layout:

- **Mark-led**: the logo carries the avatar and a quiet field carries the banner
- **Big type**: the promise set large in the banner, a simple monogram in the avatar
- **Motif**: the site's pattern or illustration system as the banner stage
- **Product shot**: a framed piece of the product in the banner, the mark in the avatar
- **Split**: copy on one side, visual on the other, with room for the avatar overlap
- **Photo-led** (`user` only): the real photo in the avatar, a typographic banner

Name each variant ("A · Mark-led"), write a one-sentence thesis, and letter them `A` to `F`. Two variants that swap ground colors are one variant. Within a variant every asset shares one ground, type, and mark treatment, so the kit reads as one identity on every platform.

The banner should not repeat the profile name in large type: the platform prints it right below. Say what the product does, or show it.

## 4. Build the kit

Copy `assets/profile-board.html` to the scratch directory as `wireframe-social-<brand>.html` and replace the parts marked `PRODUCT`:

1. The tokens and asset styles, `SUBJECT`, `PLATFORMS`, and `VARIANTS` (with alt text).
2. `<template id="avatar-x">`: one 800 × 800 artwork.
3. `<template id="banner-x">`: a `.ground` layer that fills the banner and a `.content` box sized in `em`. The board places that box in every platform's safe zone.
4. `<template id="banner-x-<platform>">` where one layout does not suit, usually the very thin LinkedIn company banner or a banner with a visual.

Follow [references/profile-craft.md](references/profile-craft.md), and [references/platform-specs.md](references/platform-specs.md) for sizes. If you change a size, change it in both the reference note and the board's `SPECS`. Color and type come only from the project's tokens and fonts. Use the project's real logo; if none exists, set the brand name in the display font, never an invented mark.

```bash
python3 scripts/wireframe_check.py check wireframe-social-<brand>.html --hash a,b,c,compare --widths 390,1280 --out shots/
```

Then look at the screenshots with **Safe zones** on. For each mock: does the avatar cover any text, on desktop or mobile? Does the banner line read in the mobile mock? Is the 32 px avatar still recognizable? Does the avatar stand out from the banner behind it? Fix what fails.

## 5. Publish: every variant in one artifact

Publish all variants of a pass in **one** artifact, never one each.

- **Design canvas (preferred when available)**: ask the artifact tool for its design type and follow that type's instructions for its file format. Create one canvas titled `<Brand> social profile kit` with one row per variant. Give each avatar and banner its own artboard at its exact pixel size, so the user can export it as a PNG at 1×, followed by an artboard with the mock profiles. Start with a row for the current assets and the issues from step 1. Artboards have their own format: redraw the assets in it, do not paste the board in.
- **Single page**: publish the board itself, titled `<Brand> social profile kit`.
- **No artifact tool**: leave the board in the scratch directory and open it locally (`open` / `xdg-open`).
- Never commit images, create branches, or open PRs unless the user asks.

## 6. Report the first pass

```markdown
**<Brand>** · <N> variants · <platforms> · subject: <user/org> · fonts: <family>

**Open:** <the artifact URL or file path>

**Current profiles:** <one line: what exists, where, the top issues>

| Variant | Thesis | Best for | Trade-off |
| --- | --- | --- | --- |
| A · Mark-led | … | … | … |

**My pick:** <letter>, because <one line>
**Assumptions:** <bullets: placeholder handles, monogram instead of photo, copy tightened, platform specs date>
**Pick a variant by letter (e.g. "C"), mix (e.g. "A's avatar with D's banner"), or ask for another round.**
```

## 7. Iterate

Every change goes into the **same** artifact so its link stays stable.

- **"Refine C"** → add the remaining platforms (see the extras in the specs), a dark and a light ground, and an event or launch banner variant, as a new artboard titled "Iteration 2: C system". Do not touch the other variants.
- **"Mix A and D"** → a new variant `M1` that names what it took from each.
- **"More like B"** → N fresh variants in B's family that avoid layouts already shown.
- **Feedback on a detail** (avatar crop, tagline size, banner color) → apply it to that variant and list the change in one line.
- When the user settles on a variant, export it: `python3 scripts/wireframe_check.py export wireframe-social-<brand>.html --all --only 'c-*' --out exports/`. Hand over the folder with a list of file, size, platform, and alt text, and the upload limits from the specs. Write to the repo only if asked.

## Quality bar before reporting

- [ ] Every asset is at its platform's real pixel size, and the size is labeled
- [ ] Nothing important sits under the avatar, the circle mask, or the mobile crop, checked in the mocks
- [ ] The avatar still reads at 48 px and 32 px, and stands apart from its banner
- [ ] Each variant is one coherent kit and differs from the others in concept or layout
- [ ] Colors, fonts, and logo come from the project; copy comes from its real tags and README
- [ ] Handles are real (from the project) or clearly placeholders; no fake follower counts or engagement
- [ ] `check` reports no errors, and the screenshots were looked at
- [ ] The report says when the platform sizes were checked
- [ ] One artifact, each variant labeled; nothing committed

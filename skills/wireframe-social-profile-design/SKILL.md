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

Pick N **kit variants** that differ in **concept and layout**, not just color. Good families:

- Mark-led: the logo carries the avatar and a quiet field carries the banner
- Big type: the name or tagline set large in the banner, the avatar a simple monogram
- Pattern / motif: the site's background or illustration system as the banner stage
- Product shot: a framed UI fragment in the banner, the mark in the avatar
- Split: copy on one side, visual on the other, with the empty zone kept for the avatar overlap
- Photo-led (`user` only): the real photo in the avatar, a typographic banner

Name each variant ("A · Mark-led"), write a one-sentence thesis, and number it `A`…`F`. Keep every asset in a variant on one system: the same ground, type, and mark treatment, so the kit reads as one identity on every platform.

## 4. Build each asset

Draw every asset as HTML/CSS with inline SVG, using the rules in [references/profile-craft.md](references/profile-craft.md) and the sizes in [references/platform-specs.md](references/platform-specs.md). For each variant produce:

- **Master avatar**: one 1:1 artwork (at least 800 × 800) shown with the circle mask and the rounded-square mask.
- **Banners**: one per requested platform at its real pixel size, with the real size labelled.
- **Mock profiles**: each platform's banner and avatar inside a generic profile layout, desktop and mobile, with the avatar overlap and the platform's crop drawn in. This is where the safe zones are judged.
- **Safe-zone overlay toggle**: shows the zone that survives every crop and the area the avatar and UI cover.
- **Small size**: the avatar at 48 px and 32 px to check it still reads in comments and lists.

Color and type come only from the project's tokens and fonts. Use the project's real logo; if none exists, use the brand name set in the display font, never an invented mark.

## 5. Publish: every variant in one artifact

Publish all variants of a pass together in **one** artifact so they sit side by side and collect comments in one place. Never publish one artifact per variant.

- **Design canvas (preferred)**: call the artifact tool's `quickstart` with intent `design` and follow the Design type's instructions for its file format. Create one canvas titled `<Brand> social profile kit`. Then:
  - a first artboard `Current` with the existing assets (or the platform defaults), the handles found, and the issues from step 1;
  - one artboard per variant, titled `<letter> · <name>`, about 1440 px wide, fluid height;
  - each artboard holds: the variant name and thesis, the palette and fonts used, the master avatar with both masks, every banner, the mock profiles, and the small-size check;
  - a canvas note above the first artboard: `Social kit: <Brand> · N variants · <platforms>`.
- **Single page (fallback)**: when no canvas type is available, publish one HTML page with a variant switcher (`#current`, `#a`, `#b`, …), a platform selector, a desktop/mobile toggle, and a compare view that shows every variant in the same mock profile. Title it `<Brand> social profile kit`.
- **No artifact tool**: write the same single page to a scratch directory outside the project as `wireframe-social-<brand>.html` and open it locally (`open` / `xdg-open`).
- Never commit images, create branches, or open PRs unless the user asks.

## 6. Report the first pass

```markdown
**<Brand>** · <N> variants · <platforms> · subject: <user/org> · fonts: <family>

**Open:** <the artifact URL or file path>

**Current profiles:** <one line: what exists, where, the top issues>

| Variant | Thesis | Best for | Trade-off |
| --- | --- | --- | --- |
| A · Mark-led | … | … | … |

**Strongest:** <letter> (one line why)
**Assumptions:** <bullets: placeholder handles, monogram instead of photo, copy tightened, platform specs date>
**Pick a variant by letter (e.g. "C"), mix (e.g. "A's avatar with D's banner"), or ask for another round.**
```

## 7. Iterate

Every change goes into the **same** artifact so its link stays stable.

- **"Refine C"** → add the remaining platforms (see the extras in the specs), a dark and a light ground, and an event or launch banner variant, as a new artboard titled "Iteration 2: C system". Do not touch the other variants.
- **"Mix A and D"** → a new variant `M1` that names what it took from each.
- **"More like B"** → N fresh variants in B's family that avoid layouts already shown.
- **Feedback on a detail** (avatar crop, tagline size, banner color) → apply it to that variant and list the change in one line.
- When the user settles on a variant, offer a handoff: a list of every file with its exact pixel size and format, and an export of each as SVG or PNG. Write to the repo only if asked.

## Quality bar before reporting

- [ ] Every asset is drawn at its platform's real pixel size, and the size is labelled
- [ ] Nothing important sits under the avatar overlap, the circle mask, or the mobile crop
- [ ] The avatar still reads at 48 px and 32 px
- [ ] Each variant is one coherent kit and differs from the others in concept or layout
- [ ] Colors, fonts, and logo come from the project; copy comes from its real tags and README
- [ ] Handles are real (from the project) or clearly placeholders; no fake follower counts or engagement
- [ ] Platform specs are the ones in the reference, and the report notes they change over time
- [ ] All variants sit in one artifact, each labelled and easy to compare
- [ ] Nothing committed, and no network access beyond the project's own font and image links

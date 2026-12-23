# Profile craft: avatars, banners, and HTML rules

Rules for drawing the kit so variants are comparable, legible at thumbnail size, and easy to export later. They apply to the artifact's HTML, CSS, and inline SVG.

## Avatars

- **One master**: draw a single square artwork and derive every platform avatar from it. Show it under the circle mask and the rounded-square mask.
- **Circle-safe**: the mark sits inside the inscribed circle with a margin of at least 12% of the side. A wide logo is reduced to its symbol, or stacked, never cropped.
- **Opaque ground**: a solid background from the project's tokens. No transparency, since platforms fill it differently.
- **Small size**: the avatar must read at 48 px and 32 px. If detail disappears, simplify the mark, thicken strokes, or use a monogram.
- **Org vs user**: an org uses its logo or mark. A user uses a real photo the project already ships, or a monogram in the display font; never an invented face or stock photo.
- **Contrast**: the mark against its ground at least 3:1. The avatar's ground should also differ from the banner behind it, or the avatar's edge disappears where they overlap.

## Banners

- **Real size**: draw each banner as a fixed-size element at its platform pixel size. Scale for display with `transform: scale()` inside a wrapper, and label the real size.
- **Safe zone first**: place all text, the logo, and key motifs in the zone that survives every crop for that platform (see [platform-specs.md](platform-specs.md)). Extend the ground and motif into the remaining area.
- **Avatar overlap**: keep the lower-left area the avatar covers empty on LinkedIn, X, Facebook, and similar layouts. The avatar takes a larger share of the width on mobile, so judge the overlap in the mobile mock too.
- **Content**: one short line (name, tagline, or URL) and at most one supporting element. Wide thin banners get one line only.
- **Type**: the project's display family at a size that still reads when the banner is shown at 375 px wide on mobile.
- **One system**: the banners in a variant share ground, type, and motif so they read as one kit. A shared motif scales by platform, it is not redrawn each time.
- **Empty space**: at least a third of the safe zone stays empty.

## Mock profiles

Each mock is a static, generic profile layout in neutral UI colors (not the project's tokens), so the assets stand out as they will on the platform.

- Show banner, avatar with its overlap and mask, and a name and handle line.
- Draw a desktop and a mobile version, with the mobile crop applied to the banner.
- Use the real name, tagline, and URL; handle as `@brand` if none is known, marked as placeholder.
- Draw generic UI shapes. Do not copy a platform's logo, icons, or trademarked artwork, and label each mock by platform name in plain text.
- No fake follower counts, likes, or posts.

## Copy

- Take the name, tagline, and URL from the project's real tags, README, or site. Tighten to fit and list rewrites under assumptions.
- No invented metrics, customers, awards, or claims.
- Spell the brand name exactly as the project writes it.

## Accessibility

- Text in a banner has at least 4.5:1 contrast against its ground; large display text at least 3:1.
- Give each avatar and banner a one-sentence alt text and show it under the asset, since most platforms ask for it.
- Meaning must not depend on color alone.

## Ready to export

- Absolute pixel sizes on each asset and its children; no viewport units inside an asset.
- Inline SVG for the logo and motifs; fonts referenced by family name.
- Flexbox layout, no CSS grid, filters, or blend modes inside an asset, so it can be rendered to PNG without redesign.

## What not to draw

- Another company's logo, a platform's trademarked UI, stock photos, or emoji as the main visual.
- Fake engagement or follower numbers.
- Gradient washes or glows the brand does not already use.

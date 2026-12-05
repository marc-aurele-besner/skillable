# Profile discovery: finding the current social presence

Read the files that exist; skip the rest. The goal is to know which profiles the project already has, what art they use, and what copy they carry.

## Where to look

- **Links to profiles**: site footer and header components, `README.md` badges and links, `package.json` (`author`, `homepage`, `funding`, `repository`), `sameAs` in JSON-LD, `<meta name="twitter:site">` and `twitter:creator`, `.github/FUNDING.yml`, `SECURITY.md`, `CONTRIBUTING.md`.
- **Existing art**: `brand/`, `assets/`, `public/`, `static/`, `docs/`, `.github/` (social preview image), and files named `avatar`, `banner`, `cover`, `header`, `profile`, `logo`, `social`.
- **Logo files**: `logo.svg`, `icon.svg`, `favicon.*`, `Logo.tsx`, and `manifest` icons. Check whether the mark is square-friendly and legible small.
- **Copy**: the site `<title>`, meta description, hero heading and subheading, README opening lines, `package.json` `description`.

## Capture

For each platform found, note the handle, where it is linked (file and line), and the art if known. For each art file, note its pixel size, format, and whether it matches the platform's spec in [platform-specs.md](platform-specs.md).

## Issues to flag

- Logo wider than tall, so the circle crop cuts it
- Banner text that sits where the avatar covers it, or outside the mobile crop
- Avatar with a transparent background (renders black or white depending on the platform)
- Different mark, color, or name on different platforms
- Raster art under the platform's size, so it will be upscaled and soft
- No banner at all, or a screenshot used as one

Do not fetch the live profiles over the network. Work from the repository only; if the user shares a screenshot, treat it as the "Current" slot.

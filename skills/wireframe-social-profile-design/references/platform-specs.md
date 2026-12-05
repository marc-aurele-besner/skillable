# Platform specs

Sizes the artifact draws. Platforms change these often; treat them as a starting point, state in the report that they were taken from this reference, and tell the user to confirm against the platform's current help page before exporting. Sizes are width × height in pixels.

## Core set

| Platform | Asset | Size | Mask and safe zone |
| --- | --- | --- | --- |
| LinkedIn (personal) | Profile photo | 400 × 400 | Circle. |
| LinkedIn (personal) | Banner | 1584 × 396 (4:1) | Avatar covers the lower left on desktop; keep text in the right two thirds, centered vertically. Mobile crops the sides slightly. |
| LinkedIn (company page) | Logo | 300 × 300 | Square on the page header, circle in feeds and comments. Keep the mark inside the circle. |
| LinkedIn (company page) | Banner | 1128 × 191 | Logo covers the lower left; very thin, so one short line at most. |
| X | Avatar | 400 × 400 | Circle; users can pick a rounded-square shape for organizations. |
| X | Header | 1500 × 500 (3:1) | Avatar covers the lower left. Keep content inside the middle band of about 1500 × 250; mobile crops the top and bottom. |
| Instagram | Avatar | 320 × 320 (upload 1:1, larger is fine) | Circle; the stories ring adds a border. |
| YouTube | Profile picture | 800 × 800 | Circle. |
| YouTube | Banner | 2560 × 1440 | Safe area for all devices: 1546 × 423 centered. TV shows the full image, desktop about 2560 × 423, tablet 1855 × 423, mobile 1546 × 423. |

## More useful profiles

| Platform | Asset | Size | Notes |
| --- | --- | --- | --- |
| Facebook page | Profile picture | 320 × 320 shown, upload 720 × 720 | Circle. |
| Facebook page | Cover | 820 × 312 desktop, 640 × 360 mobile | Design on 820 × 360 with text in the center. |
| GitHub | Org or user avatar | 500 × 500 | Square shown with a small radius. |
| GitHub | Repository social preview | 1280 × 640 | Same job as an OG card; see `wireframe-og-design`. |
| Discord | Server icon | 512 × 512 | Circle; server banner 960 × 540. |
| Twitch | Profile picture | 256 × 256 | Circle; banner 1200 × 480. |
| TikTok | Profile photo | 200 × 200 | Circle. |
| Product Hunt | Logo | 240 × 240 | Rounded square; gallery images 1270 × 760. |
| Slack | Workspace icon | 512 × 512 | Rounded square. |
| Newsletter / blog | Header | 1200 × 400 | Email clients crop width; keep content centered. |
| Link-in-bio | Avatar and card | 400 × 400 avatar, 1080 × 1920 story-ratio card | Optional extra. |
| Email signature | Logo | 200 × 200 | Small, so only the mark. |

## Rules of thumb

- Ship the master avatar at 1:1 and at least 800 × 800; every smaller size is a downscale of it.
- Export banners at 2× when the platform allows, and keep file weight under the platform's limit (commonly 5 MB for X, 8 MB for LinkedIn, 6 MB for YouTube).
- A banner only has to work in the platform's overlap-free zone. Draw the rest as a quiet extension of the ground.

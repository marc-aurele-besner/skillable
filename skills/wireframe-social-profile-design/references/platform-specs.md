# Platform specs

Sizes the artifact draws, width × height in pixels. Platforms change these often. The **Source** column says how far to trust each row, as of December 2026:

- **official**: read on the platform's own help page
- **secondary**: agreed on by several guides, not confirmed on an official page
- **unconfirmed**: common knowledge, not checked

Tell the user which rows are not official, and to confirm those before a launch. Safe zones and avatar positions are this skill's own cautious estimates unless noted. The same numbers live in `SPECS` in `assets/profile-board.html`.

## Core set

| Platform | Asset | Size | Source | Mask, crop, and safe zone |
| --- | --- | --- | --- | --- |
| LinkedIn (personal) | Profile photo | 400 × 400 | unconfirmed | Circle. |
| LinkedIn (personal) | Banner | 1584 × 396 | official | JPG or PNG under 8 MB. Avatar covers the lower left; keep text in the right two thirds. |
| LinkedIn (company page) | Logo | 400 × 400 (minimum 268 × 268) | official | Square on the page, PNG or JPEG, at most 3 MB. A transparent logo sits on white. |
| LinkedIn (company page) | Banner | 1512 × 256 | official | At most 3 MB. The logo covers the lower left, and LinkedIn says to keep details away from the edges, above all the lower right. One short line at most. Older guides say 1128 × 191. |
| X | Avatar | 400 × 400 | secondary | Circle; under 2 MB. |
| X | Header | 1500 × 500 | secondary | Avatar covers the lower left. About 60 px can be cropped from the top and bottom. |
| Instagram | Avatar | 320 × 320 or larger, 1:1 | unconfirmed | Circle; the stories ring adds a border. |
| YouTube | Profile picture | 800 × 800 | unconfirmed | Circle. YouTube only asks for a square or round image. |
| YouTube | Banner | 2560 × 1440 | official | Safe area for all devices, 1546 × 423 centered (secondary; the same zone is 1235 × 338 on the 2048 × 1152 minimum). TV shows the full image, desktop about 2560 × 423. At most 6 MB (secondary). |

## More profiles

| Platform | Asset | Size | Source | Notes |
| --- | --- | --- | --- | --- |
| Facebook page | Profile picture | 320 × 320 or larger | official | Circle. |
| Facebook page | Cover | 851 × 315, drawn at 1702 × 630 | official | Mobile shows about 2.4:1, so the sides are cropped, and the profile picture overlaps about 40 px. |
| GitHub | Org or user avatar | 500 × 500 | unconfirmed | Shown with a small radius (org) or a circle (user). |
| GitHub | Repository social preview | 1280 × 640 (minimum 640 × 320) | official | Under 1 MB. Same job as an OG card; see `wireframe-og-design`. |
| Discord | Server icon and banner | 512 × 512, 960 × 540 | unconfirmed | Icon is masked. The server name sits over the top of the banner. |
| Twitch | Profile picture and banner | 256 × 256, 1200 × 480 | unconfirmed | Circle. |
| TikTok | Profile photo | 200 × 200 or larger | unconfirmed | Circle. |
| Product Hunt | Logo | 240 × 240 | unconfirmed | Rounded square; gallery images 1270 × 760. |
| Slack | Workspace icon | 512 × 512 | unconfirmed | Rounded square. |
| Newsletter or blog | Header | 1200 × 400 | convention | Email clients crop width; keep content centered. |
| Link-in-bio | Avatar and card | 400 × 400, 1080 × 1920 | convention | Optional extra. |
| Email signature | Logo | 200 × 200 | convention | Small, so only the mark. |

The board covers the platforms in `SPECS`. For the others, add an entry there with the size and a safe zone.

## Rules of thumb

- Ship the master avatar at 1:1 and at least 800 × 800; every smaller size is a downscale of it.
- Export banners at the listed size. Use `--scale 2` only when the platform's file limit allows it.
- A banner only has to work in the zone that every device shows. Draw the rest as a quiet extension of the ground.

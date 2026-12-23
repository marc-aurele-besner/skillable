# Email craft

An email is drawn by dozens of apps with different rules. Design the plain version first, then add what better apps can show.

## What breaks

| Limit | What to do |
| --- | --- |
| Classic Outlook for Windows draws with Word and ignores flexbox, grid, `position`, and often `max-width` and `border-radius` | Tables for layout, `width` attributes on images, and a fixed-width table inside `<!--[if mso]>` comments. It is supported for years yet, so do not skip it for business products. |
| Gmail clips a message whose HTML passes about 102 KB | Stay well under it. Image files do not count, but link tracking does, and it is added on sending. |
| Gmail drops `<style>` blocks past 8192 characters in total, and ignores the block entirely for accounts from other providers | Put everything that matters inline. The block only holds dark colors and phone tweaks. |
| Gmail ignores `prefers-color-scheme` and may recolor the email itself | Dark styles are for Apple Mail and similar. Also test the "recolored" mode. |
| Many apps block images until the reader allows them | Real text for every message, useful `alt`, and a background color behind white text. |
| SVG, and often WebP, do not display | PNG or JPEG at twice the shown size. |
| Web fonts load in few apps | Choose the fallback on purpose and check line breaks with it. |
| `var()`, `rem`, `oklch()`, and CSS nesting are unreliable | Hex colors and px. |

These limits change. When one decides a design, check it on caniemail.com.

## Layout

- One column, 600 px at most, on a full-width table that carries the background. A single column needs no phone layout, only smaller side padding.
- Put padding on `<td>`. Margins and padding on `<div>` and `<p>` are unreliable in Outlook.
- Set `role="presentation"` on layout tables, and leave it off real data tables such as receipt rows.
- Body text 16 px with a line height near 1.5, headings 24 to 32 px, and nothing under 13 px.
- A button is a table cell with a background color, holding a link with its own padding. At least 44 px tall. Never an image.
- Real headings (`<h1>`) with their margin reset, `lang` on `<html>`, and links that make sense alone.

## Inbox line

- **Sender**: the product's name, or "Mara at Fieldnote" when a person really answers.
- **Subject**: the fact or the action in the first 40 characters. No "Welcome to", no exclamation marks, no fake "Re:".
- **Preheader**: hidden text at the top of the body that continues the subject. Follow it with invisible filler, as in the starter, or the inbox adds the next words of the email.
- Keep one-time codes and private details out of the subject and preheader when a lock screen would show them, unless that is a deliberate choice for speed.

## Dark mode

- Add `<meta name="color-scheme" content="light dark">` and dark colors under `@media (prefers-color-scheme: dark)` with `!important`, since they must beat inline styles.
- Avoid pure white grounds and pure black text. Recoloring apps change those the most.
- Give a dark logo a light outline or its own tile, so it survives a ground you did not choose.
- Never put text in an image to stop it from being recolored.

## Content

- One job per email. A second action is a text link, not a second button.
- Transactional mail states the fact first (what happened, how much, when), then what to do if it is wrong.
- Security mail says what was asked, how long the link lives, and what to do if it was not them. It has no marketing.
- The footer says why the reader got this. Marketing mail also needs an unsubscribe link that works without signing in, and a postal address.
- Avoid `noreply@` when the text invites an answer.

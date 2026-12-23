---
name: wireframe-email-design
description: >-
  Redesign the emails a product sends (welcome, receipt, password reset,
  invite, digest, newsletter) as several variants built from the project's own
  colors, fonts, logo, and voice. Finds the current templates and what triggers
  them, then writes each variant as a real HTML email and shows it next to
  today's version in one board: the inbox list, desktop and phone, dark mode,
  images blocked, and no style block. A script checks each email for what Gmail
  and Outlook break. Use whenever the user wants to design, redesign, improve,
  mock up, or compare an email template, a transactional or lifecycle email, a
  newsletter layout, a subject line and preview text, or asks why their emails
  look bad in dark mode or Outlook. Also triggers on /wireframe-email-design
  with optional emails and a variant count.
argument-hint: "[emails] [variants=3]"
---

# Wireframe Email Design

Goal: show the user what their product's emails could be. Read what is sent today, then propose N directions, each applied to the same few emails and seen the way people meet them: a line in an inbox first, then a small screen, often dark, sometimes without images. Every variant is a real email file, so the chosen one can move into the project. Until then it stays out of the repo.

## When to use

- "Our emails look terrible, propose something better"
- "Give me 3 directions for our welcome and receipt emails"
- "What would a weekly digest from our app look like?"
- "Why does our email look broken in dark mode / Outlook?"
- `/wireframe-email-design [emails] [variants=N]`
- Not for screens inside the app (use `wireframe-feature`), a newsletter header image alone (use `wireframe-social-profile-design`), or sending mail and fixing deliverability.

## Inputs

| Input | Default | Notes |
| --- | --- | --- |
| Emails | the 2 or 3 that matter most | By name ("welcome, receipt") or `all`. Otherwise pick per step 1. More than 5 in a first pass spreads the ideas thin. |
| Variants | 3 | From `variants=N` (also accept a bare number). Clamp 1 to 5. |
| Direction hints | none | "plainer", "more like a letter", "keep the header". |

Do not run a questionnaire. Fill gaps with sensible assumptions and list them in the report.

## What ships with this skill

Paths are relative to this skill's folder. Work in a scratch directory outside the project. The scripts are Python 3 with no install.

- `assets/starter/`: a working folder with two emails, two variants, and a current version. Copy it and replace the content.
- `scripts/email_board.py`: checks the emails and builds the board from them with `assets/email-board.html`.
- `scripts/wireframe_check.py`: opens pages in headless Chrome and reports contrast, overflow, and touch targets, with screenshots.

## 1. Find what is sent today

Follow [references/email-discovery.md](references/email-discovery.md). Capture into a short working note:

1. **Every email**: its trigger, its subject, its template file, and whether it is transactional or marketing.
2. **How it is built and sent**: React Email, MJML, a template language, or a provider's dashboard. This decides the handoff.
3. **The real data** each one receives. A variant may only show what the sender has, or mark the rest as an assumption.
4. **Gaps**: emails that are missing, plain library defaults, or sent with no text version.

Choose the emails to design: prefer the first one a user gets, the one sent most, and the one with the most at stake (a payment, a reset). They should differ in shape, so each direction is tested.

**Never send an email, trigger a real one, or sign in to an email provider.** Never use a real customer's message or address. Sample people live at `example.com`.

## 2. Read the project's look

If the project's agent instructions point to a published design system (from `extract-design-system`), start from it. Otherwise read the tokens, fonts, and logo files. Capture:

- **Palette** for light and dark, converted to hex. Emails cannot use CSS variables or `oklch()`.
- **Type**: the families and the closest web-safe fallback. Most apps show the fallback, so design with it.
- **Logo** as a PNG at twice its shown size, with a version that survives a dark ground. SVG does not display.
- **Shape and voice**: radius, button style, how the product talks, who signs.

## 3. Diverge: variants

For each email write one line first: **what does the reader want to know or do, and can they do it from the inbox?** Then list six candidate directions and keep N:

- **Letter**: plain text from a person, one link
- **One action**: a short line and a button, nothing else
- **The object itself**: the receipt, invite, or report drawn as the thing it is
- **Answer first**: the fact large at the top (amount, code, date), details below
- **Show the product**: one framed piece of the app, then the step that leads to it
- **Digest**: a scannable list where each row stands alone
- **Editorial**: the brand's display type and one strong image, for newsletters

A direction must hold for **every** chosen email. If it works for the welcome but not the receipt, it is a one-off. Two variants with the same order of content and different colors are one variant. Keep one that is plainer than what is sent today. Give each a letter, a name, and a one-sentence thesis that states a bet.

Write the **subject and preheader per variant**. They are part of the design, and often all that is read.

## 4. Build the emails

```bash
cp -R assets/starter <scratch>/emails
```

- `board.json`: `brand`, `sender`, `emails` (`id`, `name`, `trigger`, `kind` as `transactional` or `marketing`), `variants` (`id` as `a`, `b`…, `name`, `thesis`), and `current` (issues you noticed, per email id).
- `<variant>/<email>.html`: one real email per file. The `<title>` is the subject line.
- `current/<email>.html`: today's email rendered to HTML with sample data. Leave the file out if there is none, and delete the starter's.
- `images/`: PNG or JPEG files, linked with relative paths.

Follow [references/email-craft.md](references/email-craft.md): table layout, inline styles, dark colors in the style block, and a plain fallback for everything. Copy stays true to the project. Never invent discounts, numbers, quotes, or legal text. Mark a missing postal address as a placeholder.

## 5. Check and critique

```bash
python3 scripts/email_board.py build <scratch>/emails --out <scratch>/emails-<brand>.html
for f in <scratch>/emails/[a-e]/*.html; do
  python3 scripts/wireframe_check.py check "$f" --widths 375,700 --out "<scratch>/shots/$(basename "$(dirname "$f")")-$(basename "$f" .html)"
done
python3 scripts/wireframe_check.py check <scratch>/emails-<brand>.html --widths 390,1280 --themes light --out <scratch>/shots \
  --hash inbox,compare--<email>,a--<email>--dark,a--<email>--forced,a--<email>--noimages,a--<email>--nostyles
```

The second command checks each email by itself, because the board shows them in frames that the browser check does not look into. Run all three again after every change. `build` stops on an error in a variant. Problems in `current/` are printed as notes and listed on the board. Without a browser, use `lint` in place of `check` and say in the report that the emails were not opened.

Board links are `<view>--<email>`, where the view is `compare`, `current`, `inbox`, or a variant letter, and can end in `--dark`, `--forced`, `--noimages`, or `--nostyles`.

Then **look at the screenshots** for every variant and ask:

- **Inbox**: from the sender, subject, and preview alone, is it clear what this is and whether to open it?
- **Phone**: is the point and the action visible before scrolling?
- **Images blocked**: does the message still work, with the action in reach?
- **Dark, both kinds**: is the logo visible, and does the button still look like one? "Recolored by the app" is an approximation; each app has its own rules.
- **No style block**: does the inline version hold?
- **Trust**: would a careful person believe this email is really from this product?

## 6. Publish: every variant in one artifact

- **Single page**: publish the board as one artifact titled `<Brand> emails`. This is the usual surface, since the modes and frames need a page.
- **Design canvas**: only if the user wants to edit artboards. Redraw the emails in that format, and keep the files as the source.
- **No artifact tool**: leave the board in the scratch directory and open it locally (`open` / `xdg-open`).
- Never commit templates, create branches, or open PRs unless the user asks.

## 7. Report the first pass

```markdown
**<Brand> emails** · <N> variants × <M> emails · checked: desktop, phone, dark, images off

**Open:** <the artifact URL or file path>

**Today:** <one line: how many emails exist, how they are built, the top issues>

| Variant | Bet | Best for | Costs |
| --- | --- | --- | --- |
| A · Letter | … | … | … |

**My pick:** <letter>, because <what it does for the reader>
**Assumptions:** <copy, data the sender may not have, font fallback, addresses>
**Not tested:** real mail apps. Send a test to Gmail, Outlook, and Apple Mail before shipping.

Pick a letter, mix ("A's copy in B's layout"), or name more emails to add.
```

## 8. Iterate

Rebuild the board and republish to the **same** artifact so the link stays.

- **"Go with B"** → apply B to the other emails from step 1, then to the awkward cases: a long name, twenty line items, a missing field, right-to-left text if the product supports it.
- **"Mix A and B"** → a new letter that names what it took from each.
- **"More ideas"** → fresh variants that avoid the directions already shown.
- **Feedback on a detail** → apply it to that variant in every email, and list the change in one line.
- When the user settles, offer a handoff that matches step 1:
  - the chosen files, or the same design as React Email, MJML, or the project's template language, with merge tags in place of the sample data
  - images at public `https` URLs, then `python3 scripts/email_board.py check <folder> --final`
  - a plain-text version of each email
  - for marketing mail, a visible unsubscribe link, the sender's postal address, and the `List-Unsubscribe` and `List-Unsubscribe-Post` headers

  Write any of it to the repo only if asked.

## Quality bar before reporting

- [ ] Today's emails are listed with their triggers and files, and shown where a copy exists
- [ ] Every variant covers every chosen email, and differs in concept
- [ ] Subject and preheader are written per variant and read well in the inbox view
- [ ] `build` reports no errors, and each email passes the browser check in light and dark
- [ ] Screenshots were looked at: inbox, phone, both dark modes, images off
- [ ] Colors, fonts, logo, and voice are the project's; nothing is invented without a note
- [ ] No email was sent, no real customer data used, nothing committed

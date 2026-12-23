---
name: wireframe-feature
description: >-
  Turn a complex feature idea into one or more interactive, responsive wireframes
  published together in a single artifact (one artboard or tab per variant) that reuse the current
  project's layout shell, design tokens, typography, and light/dark themes, and
  behave like the real app, working navigation, forms, modals, and loading,
  empty, and error states. Generates several distinct variants on the first pass
  so ideas can be compared, then iterates on the chosen one. Use whenever the
  user wants to wireframe, mock up, prototype, or visualize a feature before
  building it, explore several UX directions for an idea, or see how a feature
  would look and feel inside their app. Also triggers on /wireframe-feature with
  the feature idea and an optional variant count.
argument-hint: "<feature-idea> [variants=3]"
---

# Wireframe Feature

Goal: take a feature idea that is too complex to judge from a description and make it clickable, inside a faithful copy of the project's own app shell, in every theme and at every width the app supports. Wireframes are throwaway exploration: they live as artifacts, never as commits in the project.

## When to use

- "Wireframe / mock up / prototype this feature before we build it"
- "Show me 3 different ways the onboarding / billing / bulk-edit flow could work"
- "What would X look like in our app?" for a multi-screen or stateful feature
- `/wireframe-feature <idea> [variants=N]`
- Not for shipping production UI (implement the feature instead), a standalone marketing page (use `build-landing-page`), or a whole-product redesign (use `wireframe-redesign`).

## Inputs

| Input | Default | Notes |
| --- | --- | --- |
| Feature idea | required | From the arguments or the conversation. If absent, ask one short question. |
| Variants | 3 | First pass only. Clamp 1 to 5. "one", "a few", "5 ideas" all parse. |
| Target screen | inferred | Where the feature lives (new route, panel in an existing page, modal). |

Do not run a questionnaire. Fill gaps with sensible assumptions, record each one, and list them in the report so the user can correct them.

## What ships with this skill

Paths are relative to this skill's folder. Work in a scratch directory outside the project.

- `assets/harness.html`: a working single-page prototype with two variants. It has the router, theme, role, forced states, device sizes, a side-by-side compare, and a coverage run. Start from it instead of writing your own.
- `scripts/wireframe_check.py`: opens the page in headless Chrome and reports script errors, sideways overflow, low contrast, small touch targets, and unlabeled controls, with screenshots. Python 3, no install.

## 1. Read the project's design language

If the project's agent instructions (`CLAUDE.md`, `AGENTS.md`, `.cursor/rules`) point to a published design system (e.g. from `extract-design-system`), start from it and read source only to fill gaps. Otherwise follow [references/design-extraction.md](references/design-extraction.md). Capture into a short working note:

1. **Tokens**: colors under the project's own names, radii, spacing, borders, shadows.
2. **Themes**: which exist, their values, and the switch mechanism. If the app has one theme, ship one.
3. **Typography**: families, where they load from, sizes, weights, heading style.
4. **Layout shell**: nav position, header height, content width, page padding, real nav labels and icons.
5. **Breakpoints**: the values, and what changes at each.
6. **Component idioms**: buttons, inputs, tables, dialogs, toasts, empty states, skeletons, icon set.
7. **Domain vocabulary**: entity names, sample data shapes, copy tone.

Open the page nearest to the feature and read it closely. The wireframe should look like its sibling. If the project has no UI yet, say so and derive a neutral system from its framework defaults or brand assets.

## 2. Model the feature

Write this down before designing. It is what the variants are judged against.

- **The job**: who does this, how often, what they know when they start, and what "done" is.
- **The hard part**: the one thing that makes this feature difficult to use (too many choices, a scary action, waiting, a decision without enough information). If you cannot name it, read more code or ask.
- **The primary flow**, step by step, with **entry points** from the app and exit points.
- **The objects**: their fields, limits, and realistic extremes (no items, one, hundreds, a very long name).
- **Screens and states**: default, empty, loading, error, success, permission denied, partial failure, whichever the feature really has.
- **What already exists**: capabilities to reuse, and anything the feature needs that the code cannot do today. Those are assumptions.

## 3. Diverge: distinct variants

Variants differ in **concept**. The project's look is the constant; the idea is the variable. First list six to eight candidate concepts in one line each, by answering the hard part differently:

- **Where it lives**: own page, side panel, dialog, inline in the existing list, command palette.
- **Who does the work**: the user fills a form, picks from suggestions, edits a proposed result, or manipulates the object directly.
- **When decisions happen**: all up front, one step at a time, or after the fact with undo.
- **What is shown first**: the object, the action, or the consequence.

Then keep N of them:

- Drop any two that would have the same layout sketch or the same first click. Keep the better one.
- Drop any that ignores the hard part.
- Keep one **safe** variant that follows the app's existing patterns most closely, and at least one that challenges them.

Give each a letter, a short name ("Inline drawer"), and a one-sentence thesis that states a bet ("Inviting is rare, so it should never leave the list"). If a thesis would fit another variant, the two are not distinct yet.

## 4. Choose the surface

All variants of a pass ship in **one** artifact, never one each.

| Use | When |
| --- | --- |
| **Single page from the harness** | The feature has a flow: several screens, forced states, roles, or data that changes as you click. This is the usual case. |
| **Design canvas** | The variants are one screen each and mostly about layout, or the user wants to edit and comment on artboards. Needs an artifact tool that offers a design canvas type. |

For a canvas, ask the artifact tool for its design type (its guide or quickstart, or its list of types), then follow that type's instructions exactly. Artboards have their own file format, so do not paste the harness into one. Give each variant one interactive artboard titled `<letter> · <name>`, about 1440 px wide with fluid width, in a row, with a title note above. Put theses in the report, not on artboards.

## 5. Build

Copy `assets/harness.html` to the scratch directory as `wireframe-<feature>.html`. Replace the parts marked `PRODUCT` and leave the parts marked `HARNESS` alone:

1. **Tokens and components**: the project's names and values, per theme. Colors appear only in the token blocks. Write responsive rules as `@container screen (max-width: …)` with the project's breakpoints; `@media` would ignore the device preview and the compare view.
2. **`DATA`**: realistic sample records in the project's shapes, including the extremes from step 2. Addresses at `example.com`, no real people.
3. **`ROUTES`**: every screen, with a `sample` for each `:param`.
4. **`VARIANTS`**: a `shell`, an optional `overlay` for dialogs, and `pages` for routes the variant draws differently.
5. **`ACTIONS`, `FORMS`, `ROLES`, `STATES`, `ASSUMPTIONS`**: what controls do, who can see what, which states exist, and what you invented.

Requirements:

- **Reads as this app plus the feature.** Recreate the shell with real nav labels. Neighboring pages are present but may be stubs.
- **Works like the app.** Forms validate on submit, keep what was typed on failure, disable while saving, and land on a success state. Esc closes dialogs and focus returns to what opened them (the harness does this for elements with `role="dialog"`).
- **Every data section goes through `ctx.gate()`** with its own loading, empty, and error version. An empty state says what goes here and offers the first action. An error says what happened and what to do.
- **Every simulated save goes through `ctx.request()`**, so "Next request fails" reaches its error state.
- **Phone layouts are designed, not squeezed**: follow the project's own pattern (drawer, tab bar, cards instead of tables). Touch targets are at least 40 px.
- **Honest**: wrap anything invented in `<span class="wf-assume" title="…">` and add it to `ASSUMPTIONS`.
- **Plain and offline**: vanilla HTML, CSS, and JS. No network calls. Fonts from Google Fonts are fine; otherwise pick the closest match and say so.

## 6. Check and critique

```bash
python3 scripts/wireframe_check.py check wireframe-<feature>.html --hash a--<path>,b--<path>,c--<path> --out shots/
```

Hashes are `<variant>--<path segments joined by -->`, e.g. `b--members--invite`. Fix every error. Fix each warning or know why it is wrong. If no browser is available, run `lint` instead and say in the report that the page was not opened.

Then **look at the screenshots**, phone and desktop, and answer:

- Put side by side, could someone tell the variants apart with the text blurred? If not, go back to step 3.
- Beside a real page of the app, does each look native?
- Is the primary action obvious within a second on every screen?
- Does each variant handle the hard part from step 2, or only the happy path?

Click through one full flow per variant, including one failure. Fix what you find before publishing.

## 7. Publish

- Publish the page as one artifact titled `<Feature> wireframes`. An artifact page blocks other hosts and browser dialogs, and only a plain `#name` survives in its shared link; `lint` checks for all three.
- **No artifact tool**: leave the file in the scratch directory and open it locally (`open` / `xdg-open`).
- Never commit wireframes, create branches, or open PRs for them unless the user explicitly asks.

## 8. Report

```markdown
**<Feature>** · <N> variants · themes: <list> · checked at: <widths>

**Open:** <the one artifact URL or file path>

| Variant | Bet | Best when | Costs |
| --- | --- | --- | --- |
| A · Inline drawer | … | … | … |

**My pick:** <letter>, because <reason tied to the hard part>.
**Try:** <the 2 or 3 interactions that best show the difference>
**Assumptions:** <what was guessed about the feature or the design system>
**Not checked:** <only if something was not>

Pick one, mix ("A's layout with C's shortcuts"), or ask for another round.
```

## 9. Iterate

Republish to the **same** artifact, so the link and the history of ideas stay. Read its current version first if someone else may have changed it.

- **"Go with B" / "refine B"**: improve B in place. Leave the others untouched.
- **"Mix A and C"**: add a new letter that names what it took from each, and say what had to give.
- **"More ideas"**: N fresh variants that avoid the concepts already shown.
- **Feedback on a detail**: apply it and list what changed in a line or two.
- Run step 6 again after every round.
- When the user is happy, offer a **handoff note**: screens and states, the existing component each part maps to, new components, data or endpoints that do not exist yet, and open questions. To keep the wireframe in the repo use `save-wireframe`; to try several implementations use `spike-variants`.

## Quality bar

- [ ] Shell, tokens, fonts, and nav are recognizably the project's, in every theme it supports
- [ ] The hard part is named, and every variant answers it differently
- [ ] `check` reports no errors, and its coverage run has no problems
- [ ] Screenshots were looked at, on phone and desktop
- [ ] Every state from step 2 is reachable, including one failed save
- [ ] Everything invented is marked and listed
- [ ] One artifact, no network calls, no real user data

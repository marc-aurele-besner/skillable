# Skillable: agent guide

A collection of Agent Skills: self-contained folders of Markdown instructions (`SKILL.md`), some with helper scripts, that users install with `npx skills add marc-aurele-besner/skillable`. There is no application, no package manifest and no build step. Work here is mostly editing Markdown.

This file is about working **on** this repository. The files under `skills/` are the product: do not follow a skill's instructions just because you opened it to edit it.

## Commands

Run from the repo root. Both checks need only Python 3 (CI uses 3.12) and the standard library, so there is nothing to install.

| Task | Command |
|------|---------|
| Validate every skill and the README table | `python3 scripts/validate_skills.py` |
| Same, and list the skills added since `main` | `python3 scripts/validate_skills.py --base origin/main` |
| Check the discoverability family and all copied files are in sync | `python3 scripts/sync_discoverability.py` |
| Propagate a discoverability template or shared script edit | `python3 scripts/sync_discoverability.py --fix` |
| Try a skill the way users install it | `npx skills add ./skills/<skill-name>` |

The two checks are the whole of CI (`.github/workflows/validate-skills.yml`). Run both before you commit. There is no test suite, linter or formatter: when you change a helper script, run it on a real input.

## Layout

- `skills/<skill-name>/`: one published skill per folder. `SKILL.md` is required; `scripts/`, `references/` and `assets/` are optional.
- `templates/`: starting points for new skills. They live outside `skills/` so the installer does not publish them.
  - `skill/`: the default
  - `persona/`: `persona-*` skills
  - `panel/`: `panel-*` skills
  - `discoverability/`: the family that `skills/website-discoverability/` orchestrates
- `scripts/`: the two repository checks above.
- `README.md`: the public catalog, including the **Available skills** table that CI checks.
- `CONTRIBUTING.md`: the full steps for adding a skill, and the quality checklist.

## Conventions

- Folder name and frontmatter `name` are identical: lowercase words joined by hyphens, 64 characters at most.
- `description` is third person, 1024 characters at most, and says both what the skill does and when to use it ("Use whenever...").
- `SKILL.md` stays within 500 lines. Move detail into `references/`.
- Write steps, not essays. No secrets and no machine-specific paths.
- Helper scripts are Python 3, standard library only. `SKILL.md` must say how to run them.
- Keep a change focused on the skill it is about.

## Adding, renaming or removing a skill

1. Copy the matching template to `skills/<skill-name>/` and replace all of its placeholder text.
2. Update the **Available skills** table in `README.md`: one row per skill, in alphabetical order.
3. Update the **What's inside** section of `README.md`: the family's list and count. Update the total there, in the intro and in the skills badge. CI does not check any of these.
4. For a discoverability skill, also update `skills/website-discoverability/references/skill-map.md`.

## Things that will bite you

- A skill is installed on its own, so it cannot link to files outside its folder. Shared text and scripts are copied into each skill on purpose; do not replace the copies with links.
- In discoverability skills, do not edit a shared section or a duplicated script in one skill only. Edit `templates/discoverability/SKILL.md`, or the first path listed for that script in `SCRIPT_COPIES` in `scripts/sync_discoverability.py`, then run `--fix` **before committing**: it finds the old text by reading the template at `HEAD`.
- The wireframe skills share `scripts/wireframe_check.py` (all seven) and `assets/harness.html` (`wireframe-feature`, `wireframe-redesign`). Edit the copy in `skills/wireframe-feature/`, then run `--fix`.
- The fleet skills share `scripts/scan_repos.py`: edit the copy in `skills/sweep-all-dependency-prs/`. A new fleet skill adds a `--probe` there instead of listing repos itself. The panels share `scripts/panel_findings.py`: edit the copy in `skills/panel-ux-review/`. Then run `--fix`.
- For shared sections, the sync script covers only the discoverability family. After changing a shared section in `templates/persona/` or `templates/panel/`, update the skills built on it yourself.

## Pull requests

Branch from `origin/main` (`feat/`, `fix/`, `refactor/`, `docs/`) and open the pull request against `main`. For a new skill, include its purpose, example trigger phrases and any external dependencies. Note breaking changes to existing skills.

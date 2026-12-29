#!/usr/bin/env python3
"""Keep the website-discoverability family, and other copied files, in sync.

A skill is installed on its own, so it cannot link to files in another skill:
shared text and helper scripts are copied. This script makes the copies safe.

    python3 scripts/sync_discoverability.py          # check (CI runs this)
    python3 scripts/sync_discoverability.py --fix    # propagate template edits

Checks:
  - Each skill's shared sections open with the text of the matching (SHARED)
    section in templates/discoverability/SKILL.md. Extra text may follow it.
  - references/skill-map.md lists exactly the skills built on that template,
    and every "N discoverability skills" count matches.
  - Duplicated files are identical, including those of the wireframe family.

--fix replaces the old shared text (read from the template at --old-ref,
default HEAD) with the current one and keeps what each skill added after it.
Run it before committing the template edit. Duplicated files are copied from the
first path in SCRIPT_COPIES to the others.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
TEMPLATE = "templates/discoverability/SKILL.md"
ORCHESTRATOR = SKILLS / "website-discoverability"
SKILL_MAP = ORCHESTRATOR / "references" / "skill-map.md"
MARKER = " (SHARED)"
ADAPTED = {"7. Register, PR, report"}  # only the heading is shared
FAMILY_MARK = "Part of the website-discoverability family."
FOCUS_RE = re.compile(r"(a production URL, a mode, and a focus)( \(here: .*?\))(?=\. Modes:)")
COUNT_RE = re.compile(r"\b(\d+)\s+(?:discoverability\s+)?skills\b")
SCRIPT_COPIES = (
    ("internal-linking/scripts/link_graph.py",
     "orphan-page-detection/scripts/link_graph.py",
     "crawl-depth-optimization/scripts/link_graph.py"),
    ("keyword-cannibalization/scripts/search_data.py",
     "content-decay/scripts/search_data.py"),
    # The wireframe family shares no template, only these two files.
    ("wireframe-feature/scripts/wireframe_check.py",
     "wireframe-redesign/scripts/wireframe_check.py",
     "wireframe-logo-design/scripts/wireframe_check.py",
     "wireframe-og-design/scripts/wireframe_check.py",
     "wireframe-social-profile-design/scripts/wireframe_check.py",
     "wireframe-email-design/scripts/wireframe_check.py",
     "save-wireframe/scripts/wireframe_check.py"),
    ("wireframe-feature/assets/harness.html",
     "wireframe-redesign/assets/harness.html"),
    # Fleet skills: the same repo listing, each with its own --probe.
    ("sweep-all-dependency-prs/scripts/scan_repos.py",
     "sweep-all-dependabot-alerts/scripts/scan_repos.py",
     "claim-all-unassigned-prs/scripts/scan_repos.py",
     "claim-unassigned-prs/scripts/scan_repos.py",
     "nudge-stale-prs/scripts/scan_repos.py",
     "optimize-all-github-actions/scripts/scan_repos.py",
     "prune-deps-across-org/scripts/scan_repos.py",
     "upgrade-node-across-org/scripts/scan_repos.py",
     "align-minimum-release-age/scripts/scan_repos.py",
     "fleet-health-dashboard/scripts/scan_repos.py"),
    ("panel-ux-review/scripts/panel_findings.py",
     "panel-accessibility/scripts/panel_findings.py",
     "panel-architecture-scalability/scripts/panel_findings.py",
     "panel-dapp-ux/scripts/panel_findings.py",
     "panel-developer-experience/scripts/panel_findings.py",
     "panel-qa-release-readiness/scripts/panel_findings.py",
     "panel-smart-contract-security/scripts/panel_findings.py",
     "panel-tokenomics/scripts/panel_findings.py",
     "panel-ui-design/scripts/panel_findings.py",
     "panel-web-app-security/scripts/panel_findings.py",
     "panel-web-performance/scripts/panel_findings.py",
     "panel-web3-integration/scripts/panel_findings.py"),
    ("architecture-map/scripts/check_cites.py",
     "isometric-stack-map/scripts/check_cites.py"),
    ("expert-ui/scripts/ui_scan.py",
     "extract-design-system/scripts/ui_scan.py"),
)


def shared_sections(template: str) -> dict[str, str]:
    """Heading (without the marker) -> body, for each (SHARED) section."""
    out = {}
    for part in re.split(r"^## ", template, flags=re.M)[1:]:
        heading, body = part.split("\n", 1)
        if heading.endswith(MARKER):
            out[heading[: -len(MARKER)]] = body.strip()
    return out


def find_section(text: str, heading: str) -> tuple[int, int] | None:
    """Span of a section's body, up to the next H2."""
    m = re.search(rf"^## {re.escape(heading)}(?:{re.escape(MARKER)})?\n", text, flags=re.M)
    if not m:
        return None
    end = re.search(r"^## ", text[m.end():], flags=re.M)
    return m.end(), m.end() + end.start() if end else len(text)


def split_focus(body: str) -> tuple[str, str]:
    m = FOCUS_RE.search(body)
    return (FOCUS_RE.sub(r"\1", body, count=1), m[2]) if m else (body, "")


def opens_with(body: str, shared: str) -> bool:
    return body == shared or body.startswith(shared + "\n")


def sync_skill(text: str, new: dict[str, str], old: dict[str, str] | None) -> tuple[str, list[str]]:
    problems = []
    if old is not None:
        for heading in new:
            text = text.replace(f"\n## {heading}{MARKER}\n", f"\n## {heading}\n")
    if MARKER in text:
        problems.append('drop the "(SHARED)" marker from the headings')
    for heading, shared in new.items():
        span = find_section(text, heading)
        if span is None:
            problems.append(f'missing section "## {heading}"')
            continue
        if heading in ADAPTED:
            continue
        body, focus = split_focus(text[slice(*span)].strip())
        if opens_with(body, shared):
            continue
        before = (old or {}).get(heading)
        if before is None or not opens_with(body, before):
            problems.append(f'"## {heading}" does not open with the shared text of {TEMPLATE}')
            continue
        body = shared + body[len(before):]
        body = body.replace("a mode, and a focus. Modes:", f"a mode, and a focus{focus}. Modes:", 1)
        text = f"{text[:span[0]]}\n{body}\n\n{text[span[1]:]}"
    return text, problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fix", action="store_true", help="propagate the template and script copies")
    ap.add_argument("--old-ref", default="HEAD", help="Git ref with the shared text the skills have now")
    args = ap.parse_args()

    new = shared_sections((ROOT / TEMPLATE).read_text(encoding="utf-8"))
    old = None
    if args.fix:
        shown = subprocess.run(["git", "show", f"{args.old_ref}:{TEMPLATE}"], cwd=ROOT,
                               capture_output=True, text=True, check=True)
        old = shared_sections(shown.stdout)

    problems: list[str] = []
    changed = 0
    family = set()
    for path in sorted(SKILLS.glob("*/SKILL.md")):
        text = path.read_text(encoding="utf-8")
        if path.parent == ORCHESTRATOR or FAMILY_MARK not in " ".join(text.split("---", 2)[1].split()):
            continue
        family.add(path.parent.name)
        fixed, found = sync_skill(text, new, old)
        if fixed != text:
            path.write_text(fixed, encoding="utf-8")
            changed += 1
        problems += [f"{path.relative_to(ROOT)}: {p}" for p in found]

    mapped = re.findall(r"^\| `([a-z0-9-]+)` \|", SKILL_MAP.read_text(encoding="utf-8"), flags=re.M)
    where = SKILL_MAP.relative_to(ROOT)
    problems += [f"{where}: {n} is listed twice" for n in sorted({n for n in mapped if mapped.count(n) > 1})]
    problems += [f"{where}: {n} is missing" for n in sorted(family - set(mapped))]
    problems += [f"{where}: {n} is not a skill of the family" for n in sorted(set(mapped) - family)]
    for path in (SKILL_MAP, ORCHESTRATOR / "SKILL.md"):
        for count in COUNT_RE.findall(path.read_text(encoding="utf-8")):
            if int(count) != len(family):
                problems.append(f"{path.relative_to(ROOT)}: says {count} skills, the family has {len(family)}")

    for first, *copies in SCRIPT_COPIES:
        source = (SKILLS / first).read_bytes()
        for copy in copies:
            target = SKILLS / copy
            if target.is_file() and target.read_bytes() == source:
                continue
            if args.fix:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(source)
                changed += 1
            else:
                problems.append(f"skills/{copy}: differs from skills/{first}")

    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    if args.fix:
        print(f"Updated {changed} file(s).")
    if problems:
        print(f"{len(problems)} problem(s). See the docstring of scripts/sync_discoverability.py.", file=sys.stderr)
        return 1
    print(f"OK: {len(family)} discoverability skills match the template.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Check and merge the notes of a panel's seats.

Stdlib-only and read-only. Each seat writes one JSON file:

    {"seat": "Name", "lens": "what the seat owns", "answer": "yes|fixes|no",
     "summary": "one line in the seat's voice",
     "findings": [{"title": "...", "severity": "blocker|major|minor|note",
                   "where": "src/a.ts:42", "quote": "text on that line",
                   "impact": "...", "fix": "..."}],
     "unjudged": ["..."]}

"where" is path:line, path:start-end, a path, or an http(s) URL. "quote" is a
short exact copy of the code or text at that place.

    python3 -I panel_findings.py seat-1.json seat-2.json seat-3.json --root <repo>

It confirms that every cited file and line exists and still holds the quote,
corrects a line number that is off, groups findings of different seats that
point at the same place, and prints the draft tables of the report, worst
first. It cannot tell whether a finding is right: that stays with the panel.

Exit codes: 0 every location holds, 1 unreadable notes, 2 some location failed.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SEVERITIES = ("blocker", "major", "minor", "note")
ANSWERS = {"yes": "Yes", "fixes": "With fixes", "no": "No"}
WHERE_RE = re.compile(r"^(.+?)(?::(\d+)(?:-(\d+))?)?$")
NEAR = 10  # lines apart that still count as the same place


def squash(text: str) -> str:
    return "".join(text.split())


def locate(finding: dict, root: Path) -> None:
    """Set status (ok, moved, by hand, failed), why, and the corrected place."""
    where = finding["where"].strip()
    finding["status"] = "failed"
    if re.match(r"https?://", where):
        finding.update(status="by hand", why="URL: reopen it", file=where, line=None)
        return
    match = WHERE_RE.match(where)
    if not match:
        finding.update(why="no location", file="", line=None)
        return
    start = int(match[2]) if match[2] else None
    finding.update(file=match[1], line=start)
    path = (root / match[1]).resolve()
    if not path.is_relative_to(root):
        finding["why"] = "path is outside the project"
        return
    if not path.is_file():
        finding["why"] = "no such file"
        return
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    end = int(match[3]) if match[3] else start
    if start is not None and not 1 <= start <= end <= len(lines):
        finding["why"] = f"the file has {len(lines)} lines"
        return
    quote = squash(finding.get("quote") or "")
    if not quote:
        finding.update(status="by hand", why="no quote to compare")
        return
    if start is not None and quote in squash("\n".join(lines[start - 1:end])):
        finding.update(status="ok", why="")
        return
    # Find every line where the quote starts, and take the closest one.
    text, offsets = "", []
    for number, line in enumerate(lines, 1):
        text += squash(line)
        offsets.append((len(text), number))
    hits, at = [], text.find(quote)
    while at >= 0:
        hits.append(next(number for stop, number in offsets if at < stop))
        at = text.find(quote, at + 1)
    if not hits:
        finding["why"] = "the quote is not in the file"
        return
    line = min(hits, key=lambda n: abs(n - (start or n)))
    finding.update(status="ok" if start is None else "moved", line=line,
                   why="" if start is None else f"quote found at line {line}, not {start}")


def load(path: str) -> dict:
    seat = json.loads(Path(path).read_text(encoding="utf-8"))
    if seat["answer"] not in ANSWERS:
        raise ValueError(f'answer must be one of {", ".join(ANSWERS)}')
    for finding in seat["findings"]:
        for key in ("title", "severity", "where", "fix"):
            if not isinstance(finding.get(key), str) or not finding[key].strip():
                raise ValueError(f'finding {finding.get("title", "?")!r} has no {key}')
        finding["severity"] = finding["severity"].lower()
        if finding["severity"] not in SEVERITIES:
            raise ValueError(f'severity must be one of {", ".join(SEVERITIES)}')
        finding["seat"] = seat["seat"]
    return seat


def cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("notes", nargs="+", help="one JSON file per seat")
    parser.add_argument("--root", default=".", help="folder the cited paths start from")
    parser.add_argument("--out", metavar="FILE", help="also write the checked findings as JSON")
    args = parser.parse_args()

    seats, bad = [], False
    for path in args.notes:
        try:
            seats.append(load(path))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            reason = f"missing {exc}" if isinstance(exc, KeyError) else exc
            print(f"error: {path}: {reason}", file=sys.stderr)
            bad = True
    if bad:
        return 1

    root = Path(args.root).resolve()
    findings = [finding for seat in seats for finding in seat["findings"]]
    for finding in findings:
        locate(finding, root)
    findings.sort(key=lambda f: (SEVERITIES.index(f["severity"]), f["file"], f["line"] or 0))
    for number, finding in enumerate(findings, 1):
        finding["id"] = number

    print("## Where each expert landed\n| Seat | Answer | In one line |\n|------|--------|-------------|")
    for seat in seats:
        print(f"| {cell(seat['seat'])}, {cell(seat.get('lens', ''))} | {ANSWERS[seat['answer']]} "
              f"| \"{cell(seat.get('summary', ''))}\" |")
    print("\n## Findings\n| # | Severity | Finding | Where | Raised by | Fix | Location check |\n"
          "|---|----------|---------|-------|-----------|-----|----------------|")
    for f in findings:
        where = f["file"] + (f":{f['line']}" if f["line"] else "")
        impact = f". {cell(f['impact'])}" if f.get("impact") else ""
        check = f["status"] + (f": {f['why']}" if f["why"] else "")
        print(f"| {f['id']} | {f['severity'].capitalize()} | {cell(f['title'])}{impact} | `{cell(where)}` "
              f"| {cell(f['seat'])} | {cell(f['fix'])} | {cell(check)} |")

    print("\n## Same place, different seats (consensus or split: read both)")
    pairs = [(a, b) for i, a in enumerate(findings) for b in findings[i + 1:]
             if a["seat"] != b["seat"] and a["file"] and a["file"] == b["file"]
             and (a["line"] is None or b["line"] is None or abs(a["line"] - b["line"]) <= NEAR)]
    for a, b in pairs:
        print(f"- #{a['id']} ({a['seat']}, {a['severity']}) and #{b['id']} ({b['seat']}, {b['severity']}): {a['file']}")
    if not pairs:
        print("- none by location; compare the titles for the same problem seen in two places")

    unjudged = [(seat["seat"], item) for seat in seats for item in seat.get("unjudged", [])]
    if unjudged:
        print("\n## Not judged")
        for name, item in unjudged:
            print(f"- {name}: {cell(item)}")

    failed = [f for f in findings if f["status"] == "failed"]
    print(f"\nLocations: {len(findings) - len(failed)} of {len(findings)} hold. Fix or drop: "
          + (", ".join(f"#{f['id']}" for f in failed) or "none"))
    if args.out:
        Path(args.out).write_text(json.dumps({"seats": seats, "findings": findings}, indent=2), encoding="utf-8")
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

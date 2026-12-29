#!/usr/bin/env python3
"""Check that every code citation in a file points at a line that exists.

Stdlib-only and read-only. Works on any text: Markdown notes from subagents, a
JSON scene, or the finished HTML page. It reads two citation forms:

    src/server/app.ts:42   or  src/server/app.ts:42-60
    https://github.com/<owner>/<repo>/blob/<sha>/src/server/app.ts#L42-L60

    python3 -I check_cites.py notes.md page.html --root <repo>
    python3 -I check_cites.py page.html --root <repo> --sample 12

GitHub links are read at their own commit when the clone has it. --sample N
prints the text of N cited lines spread over the file: read them to check that
they say what the page claims, which a script cannot judge.

Exit codes: 0 all citations hold, 1 bad input, 2 some citation is broken.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote

LINK_RE = re.compile(
    r"https://github\.com/[\w.-]+/[\w.-]+/blob/([\w.-]+)/([^\s\"'<>)#?\\]+)(?:#L(\d+)(?:-L?(\d+))?)?")
PLAIN_RE = re.compile(r"(?<![\w/.:@-])((?:[\w.@()\[\]+-]+/)*[\w.@()\[\]+-]*\.?[A-Za-z][\w-]*):(\d+)(?:-(\d+))?(?![\w:.]*\d)")


def git(root: Path, *args: str) -> str | None:
    proc = subprocess.run(["git", *args], cwd=root, capture_output=True)
    return proc.stdout.decode("utf-8", "replace") if proc.returncode == 0 else None


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("files", nargs="+")
    parser.add_argument("--root", default=".", help="the repo the citations are about")
    parser.add_argument("--sample", type=int, default=0, metavar="N", help="print N cited lines")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    known = set((git(root, "ls-files") or "").splitlines())
    if not known:
        print(f"error: {root} is not a git repo with tracked files", file=sys.stderr)
        return 1
    names = {path.rsplit("/", 1)[-1] for path in known}

    @lru_cache(maxsize=None)
    def lines_of(ref: str | None, path: str) -> list[str] | None:
        if ref:
            text = git(root, "show", f"{ref}:{path}")
            if text is not None:
                return text.splitlines()
            if git(root, "cat-file", "-e", f"{ref}^{{commit}}") is not None:
                return None  # the commit is here and the file is not in it
        if path not in known or not (root / path).is_file():
            return None
        return (root / path).read_text(encoding="utf-8", errors="replace").splitlines()

    cites: dict[tuple, None] = {}
    for name in args.files:
        try:
            text = Path(name).read_text(encoding="utf-8")
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        for m in LINK_RE.finditer(text):
            cites[(m[1], unquote(m[2]), int(m[3] or 0), int(m[4] or m[3] or 0))] = None
        for m in PLAIN_RE.finditer(LINK_RE.sub(" ", text)):
            # Without a slash, only a known file name is a citation: "note:3" is not.
            if "/" in m[1] or m[1] in names:
                cites[(None, m[1], int(m[2]), int(m[3] or m[2]))] = None

    broken, good = [], []
    for ref, path, start, end in cites:
        lines = lines_of(ref, path)
        label = path + (f":{start}" if start else "") + (f"-{end}" if end != start else "")
        if lines is None:
            matches = [p for p in known if p.endswith("/" + path)]
            hint = f", did you mean {matches[0]}?" if len(matches) == 1 else ""
            broken.append(f"{label}: no such file{hint}")
        elif start and not 1 <= start <= end <= len(lines):
            broken.append(f"{label}: the file has {len(lines)} lines")
        elif start and not "".join(lines[start - 1:end]).strip():
            broken.append(f"{label}: the cited lines are blank")
        else:
            good.append((label, lines[start - 1].strip()[:140] if start else "(whole file)"))

    print(f"{len(cites)} citations: {len(good)} hold, {len(broken)} broken")
    for item in broken:
        print(f"  BROKEN {item}")
    if args.sample > 0 and good:
        step = max(1, len(good) // args.sample)
        print("Sample, compare each with the claim it supports:")
        for label, text in good[::step][:args.sample]:
            print(f"  {label}  {text}")
    return 2 if broken else 0


if __name__ == "__main__":
    sys.exit(main())

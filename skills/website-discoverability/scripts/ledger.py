#!/usr/bin/env python3
"""Check, search, and tidy .discoverability/intents.json. Stdlib only.

    python3 -I ledger.py check                      # exit 1 when something is wrong
    python3 -I ledger.py find "how long does a cr2032 last"
    python3 -I ledger.py stats
    python3 -I ledger.py format                     # rewrite: one entry per line, sorted by URL

Every command takes --file PATH (default .discoverability/intents.json). Only
format writes, and only to that file.

check reports missing or unknown field values, URLs listed twice, and intents
owned by more than one planned or live page. Word order, plurals, and articles
are ignored when intents are compared; question words are not, because "what is
a cr2032" and "how to replace a cr2032" are different searches. Rewordings with
other words ("battery life" and "how long it lasts") need a human read: use find.

Exit codes: 0 fine, 1 problems found by check, 2 the file cannot be read.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

FIELDS = ("url", "intent", "intentType", "pageType", "skill", "sources", "status")
REQUIRED = ("url", "intent", "intentType", "pageType", "status")
INTENT_TYPES = {"informational", "commercial", "navigational", "transactional"}
STATUSES = {"planned", "live", "noindex", "merged"}
COMPETING = {"planned", "live"}
FILLER = set("a an the of for to in on at by with and or is are was be do does did my your our i it its".split())


def tokens(text: str) -> frozenset[str]:
    out = set()
    for word in re.findall(r"[^\W_]+", text.lower()):
        if word in FILLER:
            continue
        if len(word) > 4 and word.endswith("ies"):
            word = word[:-3] + "y"
        elif len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
            word = word[:-1]
        out.add(word)
    return frozenset(out)


def load(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"error: cannot read {path}: {exc}", file=sys.stderr)
        raise SystemExit(2)
    if not isinstance(data, list) or not all(isinstance(e, dict) for e in data):
        print(f"error: {path} must be a JSON array of objects", file=sys.stderr)
        raise SystemExit(2)
    return data


def check(entries: list[dict]) -> list[str]:
    problems = []
    urls: Counter[str] = Counter()
    owners: dict[frozenset[str], list[dict]] = defaultdict(list)
    for i, e in enumerate(entries, 1):
        name = str(e.get("url") or f"entry {i}")
        missing = [f for f in REQUIRED if not e.get(f)]
        if missing:
            problems.append(f"{name}: missing {', '.join(missing)}")
        if e.get("intentType") and e["intentType"] not in INTENT_TYPES:
            problems.append(f"{name}: unknown intentType {e['intentType']!r}")
        if e.get("status") and e["status"] not in STATUSES:
            problems.append(f"{name}: unknown status {e['status']!r}")
        if e.get("url"):
            urls[name.rstrip("/") or "/"] += 1
        key = tokens(str(e.get("intent") or ""))
        if key and e.get("status") in COMPETING:
            owners[key].append(e)
    problems += [f"{url}: listed {n} times" for url, n in urls.items() if n > 1]
    for group in owners.values():
        distinct = sorted({str(e.get("url")) for e in group})
        if len(distinct) > 1:
            problems.append(f"same intent {group[0]['intent']!r}: {', '.join(distinct)}")
    return problems


def find(entries: list[dict], query: str, top: int) -> list[tuple[float, dict]]:
    want = tokens(query)
    scored = []
    for e in entries:
        have = tokens(str(e.get("intent") or ""))
        if want & have:
            scored.append((len(want & have) / len(want | have), e))
    return sorted(scored, key=lambda s: (-s[0], str(s[1].get("url"))))[:top]


def dump(entries: list[dict]) -> str:
    lines = []
    for e in sorted(entries, key=lambda e: str(e.get("url"))):
        ordered = {k: e[k] for k in FIELDS if k in e} | {k: v for k, v in e.items() if k not in FIELDS}
        lines.append("  " + json.dumps(ordered, ensure_ascii=False))
    return "[\n" + ",\n".join(lines) + "\n]\n" if lines else "[]\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--file", type=Path, default=Path(".discoverability/intents.json"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "stats", "format"):
        sub.add_parser(name, parents=[common])
    p = sub.add_parser("find", parents=[common])
    p.add_argument("query")
    p.add_argument("--top", type=int, default=10)
    args = ap.parse_args()
    entries = load(args.file)

    if args.cmd == "check":
        problems = check(entries)
        for problem in problems:
            print(problem)
        print(f"{len(entries)} entries, {len(problems)} problem(s)")
        return 1 if problems else 0
    if args.cmd == "find":
        hits = find(entries, args.query, args.top)
        for score, e in hits:
            print(f"{score:.2f}  {e.get('status')}  {e.get('url')}  {e.get('intent')}")
        if not hits:
            print("no entry shares a word with this intent")
    elif args.cmd == "stats":
        for field in ("status", "pageType", "skill"):
            print(f"{field}: " + ", ".join(f"{k} {n}" for k, n in Counter(str(e.get(field)) for e in entries).most_common()))
    else:
        args.file.write_text(dump(entries), encoding="utf-8")
        print(f"wrote {len(entries)} entries to {args.file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

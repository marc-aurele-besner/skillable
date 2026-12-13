#!/usr/bin/env python3
"""Split a page's main content at its H2/H3 headings and flag sections that
would not make sense when extracted on their own.

Read-only. Standard library only. Fetches a URL with a single GET, or reads a
local HTML file (for example a built page in dist/ or out/).

Usage:
  python3 -I scripts/section_audit.py <url-or-file> [--max-words 400] [--json]

Flags (prompts for a human read, not verdicts):
  skipped-level     a heading in or opening the section jumps a level (H2 to H4)
  vague-heading     heading text is generic ("Overview", "More", "Details")
  no-id             heading has no id attribute, so it cannot be deep-linked
  back-reference    section opens with a pronoun or "as mentioned above"
  long              section body is over --max-words words
  empty             section has no text
  image-only        section has images but no text
  table-without-th  section has a table with no header cells
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from html.parser import HTMLParser

VAGUE = {
    "overview", "details", "more", "more info", "more information", "info",
    "introduction", "intro", "background", "misc", "miscellaneous", "other",
    "notes", "summary", "general", "part 1", "part 2", "part 3", "section",
}
BACK_REF = re.compile(
    r"^(it|its|it's|this|that|these|those|they|them|their|he|she|"
    r"as mentioned|as noted|as discussed|as described|as shown|see above|"
    r"see below|above|below|also|additionally|furthermore|moreover|however)\b",
    re.IGNORECASE,
)
SKIP_TAGS = {"script", "style", "noscript", "template", "svg", "nav", "header", "footer", "aside"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class Section:
    def __init__(self, level: int, heading: str, hid: str | None) -> None:
        self.level = level
        self.heading = heading
        self.id = hid
        self.text: list[str] = []
        self.images = 0
        self.tables = 0
        self.tables_with_th = 0
        self.skipped = False


class Parser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root_seen = {"main": False, "article": False}
        self.depth_in = {"main": 0, "article": 0}
        self.skip = 0
        self.sections: dict[str, list[Section]] = {"main": [], "article": [], "body": []}
        self.current: dict[str, Section | None] = {"main": None, "article": None, "body": None}
        self.heading_level = 0
        self.heading_id: str | None = None
        self.heading_buf: list[str] = []
        self.last_level = 0

    def _scopes(self) -> list[str]:
        scopes = ["body"]
        for name in ("main", "article"):
            if self.depth_in[name] > 0:
                scopes.append(name)
        return scopes

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("main", "article"):
            self.depth_in[tag] += 1
            self.root_seen[tag] = True
        if tag in SKIP_TAGS:
            self.skip += 1
            return
        if self.skip:
            return
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.heading_level = int(tag[1])
            self.heading_id = a.get("id")
            self.heading_buf = []
        elif tag == "img":
            for s in self._scopes():
                if self.current[s]:
                    self.current[s].images += 1
        elif tag == "table":
            for s in self._scopes():
                if self.current[s]:
                    self.current[s].tables += 1
        elif tag == "th":
            for s in self._scopes():
                if self.current[s] and self.current[s].tables_with_th < self.current[s].tables:
                    self.current[s].tables_with_th += 1

    def handle_endtag(self, tag):
        if tag in ("main", "article") and self.depth_in[tag] > 0:
            self.depth_in[tag] -= 1
        if tag in SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if self.heading_level and tag == f"h{self.heading_level}":
            text = " ".join("".join(self.heading_buf).split())
            jumped = self.last_level and self.heading_level - self.last_level > 1
            self.last_level = self.heading_level
            if self.heading_level in (2, 3):
                for s in self._scopes():
                    sec = Section(self.heading_level, text, self.heading_id)
                    self.sections[s].append(sec)
                    self.current[s] = sec
            if jumped:
                for s in self._scopes():
                    if self.current[s]:
                        self.current[s].skipped = True
            self.heading_level = 0

    def handle_data(self, data):
        if self.skip:
            return
        if self.heading_level:
            self.heading_buf.append(data)
            return
        for s in self._scopes():
            if self.current[s] is None:
                self.current[s] = Section(1, "(before first H2)", None)
                self.sections[s].append(self.current[s])
            self.current[s].text.append(data)


def load(src: str) -> str:
    if re.match(r"^https?://", src):
        req = urllib.request.Request(src, headers={"User-Agent": "section-audit/1.0"}, method="GET")
        with urllib.request.urlopen(req, timeout=30) as resp:
            charset = resp.headers.get_content_charset() or "utf-8"
            return resp.read().decode(charset, errors="replace")
    with open(src, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def audit(html: str, max_words: int) -> tuple[str, list[dict]]:
    p = Parser()
    p.feed(html)
    scope = "main" if p.root_seen["main"] else "article" if p.root_seen["article"] else "body"
    rows = []
    for sec in p.sections[scope]:
        body = " ".join(" ".join(sec.text).split())
        words = len(body.split())
        flags = []
        if sec.skipped:
            flags.append("skipped-level")
        if sec.level > 1:
            if sec.heading.lower().strip(" :") in VAGUE:
                flags.append("vague-heading")
            if not sec.id:
                flags.append("no-id")
        if BACK_REF.match(body):
            flags.append("back-reference")
        if words > max_words:
            flags.append("long")
        if words == 0 and sec.images:
            flags.append("image-only")
        elif words == 0:
            flags.append("empty")
        if sec.tables > sec.tables_with_th:
            flags.append("table-without-th")
        rows.append({
            "level": sec.level, "heading": sec.heading, "id": sec.id or "",
            "words": words, "opening": " ".join(body.split()[:12]), "flags": flags,
        })
    return scope, rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="URL (GET) or path to an HTML file")
    ap.add_argument("--max-words", type=int, default=400)
    ap.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = ap.parse_args()
    try:
        html = load(args.source)
    except Exception as exc:  # noqa: BLE001
        print(f"error: could not read {args.source}: {exc}", file=sys.stderr)
        return 1
    scope, rows = audit(html, args.max_words)
    if args.json:
        print(json.dumps({"source": args.source, "scope": scope, "sections": rows}, indent=2))
        return 0
    print(f"# Section audit: {args.source} (scope: <{scope}>)\n")
    print("| H | Heading | id | Words | Opening | Flags |")
    print("|---|---------|----|-------|---------|-------|")
    for r in rows:
        heading = r["heading"].replace("|", "/")
        opening = r["opening"].replace("|", "/")
        print(f"| {r['level']} | {heading} | {r['id']} | {r['words']} | {opening} | {', '.join(r['flags'])} |")
    flagged = sum(1 for r in rows if r["flags"])
    print(f"\n{len(rows)} sections, {flagged} flagged.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

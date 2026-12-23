#!/usr/bin/env python3
"""Flag location pages that differ only by the place name (doorway risk).

Read-only. Standard library only.

Input is a tab-separated manifest, one page per line:

    <url or path to a rendered HTML file>\t<place names to mask, comma-separated>

Example:

    https://example.com/stores/austin\tAustin, Austin TX, Texas
    dist/stores/dallas/index.html\tDallas, Dallas TX, Texas

For each page the script extracts the visible text, replaces the page's own
place names with a placeholder, splits the text into overlapping 5-word
shingles, and reports:

  - pairs of pages whose masked text is more similar than the threshold
    (Jaccard similarity of shingles, default 0.8)
  - per page, the share of its shingles that appear on no other page
    ("unique share"); a low share means the page says little of its own

URLs are fetched with a plain GET. Pass only the project's own public URLs.

Usage:
    python3 -I scripts/near_duplicate_check.py manifest.tsv [--threshold 0.8] [--shingle 5]
"""

from __future__ import annotations

import argparse
import re
import sys
import urllib.request
from html.parser import HTMLParser
from itertools import combinations
from pathlib import Path

# Site chrome is the same on every page and would hide what is unique in the content.
SKIP_TAGS = {"script", "style", "noscript", "template", "svg", "head", "nav", "footer"}
MAX_BYTES = 5_000_000


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.depth += 1

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if not self.depth:
            self.parts.append(data)


def load(source: str) -> str:
    if source.startswith(("http://", "https://")):
        req = urllib.request.Request(source, headers={"User-Agent": "near-duplicate-check/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (GET of a user-supplied URL)
            return resp.read(MAX_BYTES).decode("utf-8", errors="replace")
    return Path(source).read_text(encoding="utf-8", errors="replace")


def visible_text(html: str) -> str:
    parser = TextExtractor()
    parser.feed(html)
    return " ".join(parser.parts)


def mask(text: str, terms: list[str]) -> str:
    for term in sorted((t for t in terms if t), key=len, reverse=True):
        text = re.sub(r"(?<!\w)" + re.escape(term) + r"(?!\w)", " PLACE ", text, flags=re.IGNORECASE)
    return text


def shingles(text: str, size: int) -> set[tuple[str, ...]]:
    words = re.findall(r"[^\W_]+", text.lower())
    if len(words) < size:
        return {tuple(words)} if words else set()
    return {tuple(words[i : i + size]) for i in range(len(words) - size + 1)}


def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("manifest", help="TSV file: source<TAB>place names")
    ap.add_argument("--threshold", type=float, default=0.8, help="similarity that flags a pair (default 0.8)")
    ap.add_argument("--shingle", type=int, default=5, help="words per shingle (default 5)")
    args = ap.parse_args()

    pages: list[tuple[str, set]] = []
    for line_no, line in enumerate(Path(args.manifest).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        source, _, names = line.partition("\t")
        terms = [t.strip() for t in names.split(",")]
        try:
            text = mask(visible_text(load(source.strip())), terms)
        except Exception as exc:  # report and continue
            print(f"line {line_no}: could not read {source.strip()}: {exc}", file=sys.stderr)
            continue
        pages.append((source.strip(), shingles(text, args.shingle)))

    if len(pages) < 2:
        print("Need at least two readable pages.", file=sys.stderr)
        return 1

    flagged = []
    for (sa, a), (sb, b) in combinations(pages, 2):
        score = jaccard(a, b)
        if score >= args.threshold:
            flagged.append((score, sa, sb))

    print(f"Pages: {len(pages)}  threshold: {args.threshold}  shingle: {args.shingle} words\n")
    print("## Pairs at or above the threshold (likely name-swapped)\n")
    if flagged:
        print("| Similarity | Page A | Page B |\n|-----------:|--------|--------|")
        for score, sa, sb in sorted(flagged, reverse=True):
            print(f"| {score:.2f} | {sa} | {sb} |")
    else:
        print("None.")

    print("\n## Unique share per page (shingles found on no other page)\n")
    print("| Unique share | Shingles | Page |\n|-------------:|---------:|------|")
    rows = []
    for i, (src, sh) in enumerate(pages):
        others: set = set()
        for j, (_, osh) in enumerate(pages):
            if j != i:
                others |= osh
        unique = len(sh - others) / len(sh) if sh else 0.0
        rows.append((unique, len(sh), src))
    for unique, n, src in sorted(rows):
        print(f"| {unique:.0%} | {n} | {src} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())

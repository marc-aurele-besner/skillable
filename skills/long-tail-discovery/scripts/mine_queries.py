#!/usr/bin/env python3
"""Mine long-tail intents from the site's own query exports and route them.

Read-only. Standard library only. Reads local CSV files; never fetches anything.

Inputs (CSV with a header row, any number of files):
  - Search Console Performance export (Queries.csv: "Top queries", "Clicks",
    "Impressions", "CTR", "Position")
  - internal search logs (a query/term/keyword column, optional count column)
  - support ticket subjects, chat first messages, product Q&A (a subject or
    question column)

What it does:
  1. Normalizes each query, drops ones that look like personal data (emails,
     phone or order numbers, URLs).
  2. Optionally masks known entity names (--entities) into {entity} so that
     repeated patterns across many entities show up as one template, which is
     the site's own "autocomplete" for long-tail page types.
  3. Clusters queries by their bag of meaningful words.
  4. Tags each cluster with an intent pattern and the discoverability skill
     that would build its page.
  5. Matches clusters to existing intents in .discoverability/intents.json
     (--intents) so covered intents route to the existing URL instead.

Usage:
  python3 -I scripts/mine_queries.py [--intents .discoverability/intents.json]
      [--entities entities.txt] [--top 100] [--json out.json] file1.csv [file2.csv ...]

entities.txt: one entity per line, aliases separated by commas
  (CR2032, DL2032, ECR2032).
Column detection can be overridden: --query-col NAME --weight-col NAME.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

QUERY_COLS = ("top queries", "query", "queries", "search term", "search_term", "term",
              "keyword", "q", "subject", "question", "search")
WEIGHT_COLS = ("impressions", "count", "searches", "total", "hits", "clicks")

PERSONAL = re.compile(
    r"[\w.+-]+@[\w-]+\.[\w.]+"          # email
    r"|\+?\d[\d\s().-]{7,}\d"            # phone-like or long numbers
    r"|https?://|www\."                  # pasted URLs
    r"|\b(order|invoice|ticket|account)\s*#?\s*\d{4,}",
    re.IGNORECASE,
)

STOPWORDS = set("""a an the of for to in on at by with and or is are was were be do does did
can could should would my your our i me it its this that these those what which who how
why when where there vs versus""".split())

# Ordered: first match wins. (pattern name, regex, suggested skill)
RULES = [
    ("versus", r"\b(vs\.?|versus|compared? to|difference between)\b", "comparison-pages"),
    ("alternative", r"\b(alternatives?|instead of|equivalent|replacement|substitute|similar to)\b", "alternative-pages"),
    ("misconception", r"^(is it true|can i use|is it safe|does it matter|are all|do all|is .+ the same as)\b", "myth-busting-pages"),
    ("troubleshooting", r"\b(not working|doesn'?t work|won'?t|error|fails?|failed|broken|dead|stopped|problem|issue|fix)\b", "troubleshooting-pages"),
    ("how-to", r"^(how to|how do i|how can i|steps to|guide to)\b", "how-to-pages"),
    ("definition", r"^(what is|what are|what does|meaning of|define)\b|\b(meaning|definition|stands for)$", "glossary-pages"),
    ("statistics", r"\b(statistics|stats|how many|average|percentage|most common|market share)\b", "statistics-pages"),
    ("history", r"\b(history|invented|when was|first|origin|evolution|discontinued)\b", "historical-pages"),
    ("examples", r"\b(examples?|samples?|templates?|ideas)\b", "example-pages"),
    ("list", r"\b(best|top|most popular|longest|smallest|cheapest|strongest|ranked)\b", "listicle-pages"),
    ("calculator", r"\b(calculator|calculate|estimate|how long (will|does|do))\b", "calculator-generation"),
    ("converter", r"\b(convert|conversion|to (mm|inches|cm|mah|volts?))\b", "converter-generation"),
    ("reference", r"\b(chart|table|size guide|cheat ?sheet|list of)\b", "reference-tables"),
    ("location", r"\b(near me|in [a-z]+ (city|county|state)|nearby)\b", "location-pages"),
    ("audience", r"\bfor (beginners|professionals|kids|seniors|students|[a-z]+(ers|ists|ians))\b", "audience-pages"),
    ("use-case", r"\bfor (a |an |my )?[a-z]+", "use-case-pages"),
    ("question", r"^(can|does|do|is|are|should|will|why)\b", "faq-pages"),
]
COMPILED = [(n, re.compile(r, re.IGNORECASE), s) for n, r, s in RULES]


def normalize(q: str) -> str:
    q = q.lower().strip()
    q = re.sub(r"[^\w\s'.-]", " ", q)
    return re.sub(r"\s+", " ", q).strip(" .-")


def load_entities(path: str | None) -> list[tuple[re.Pattern, str]]:
    if not path:
        return []
    names = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        for alias in line.split(","):
            alias = normalize(alias)
            if len(alias) >= 2:
                names.append(alias)
    names.sort(key=len, reverse=True)
    return [(re.compile(r"(?<!\w)" + re.escape(n) + r"(?!\w)"), n) for n in names]


def mask_entities(q: str, entities) -> tuple[str, list[str]]:
    found = []
    for rx, name in entities:
        if rx.search(q):
            found.append(name)
            q = rx.sub("{entity}", q)
    return q, found


def classify(q: str, has_entity: bool) -> tuple[str, str]:
    for name, rx, skill in COMPILED:
        if rx.search(q):
            if name == "definition" and has_entity:
                return name, "entity-pages"  # "what is a CR2032" belongs to that entity's own page
            return name, skill
    if has_entity and q.strip() == "{entity}":
        return "entity", "entity-pages"
    if has_entity:
        return "entity-modifier", "entity-pages"
    words = [w for w in q.split() if w not in STOPWORDS]
    if 1 <= len(words) <= 4:
        return "attribute-or-category", "attribute-pages"
    return "unclassified", "review manually"


def key_of(q: str) -> str:
    words = sorted({w for w in re.findall(r"[\w{}']+", q) if w not in STOPWORDS})
    return " ".join(words)


def tokens(s: str) -> set[str]:
    return {w for w in re.findall(r"\w+", s.lower()) if w not in STOPWORDS}


def pick(header: list[str], wanted: tuple[str, ...], override: str | None) -> int | None:
    low = [h.strip().lower() for h in header]
    if override:
        return low.index(override.lower()) if override.lower() in low else None
    for w in wanted:
        if w in low:
            return low.index(w)
    return None


def to_number(v: str) -> float:
    v = (v or "").replace(",", "").replace("%", "").strip()
    try:
        return float(v)
    except ValueError:
        return 0.0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--intents")
    ap.add_argument("--entities")
    ap.add_argument("--query-col")
    ap.add_argument("--weight-col")
    ap.add_argument("--top", type=int, default=100)
    ap.add_argument("--match", type=float, default=0.6, help="token overlap to call an intent covered (default 0.6)")
    ap.add_argument("--json")
    args = ap.parse_args()

    entities = load_entities(args.entities)
    intents = []
    if args.intents and Path(args.intents).exists():
        for item in json.loads(Path(args.intents).read_text(encoding="utf-8")):
            if item.get("status") != "merged":
                intents.append((tokens(item.get("intent", "")), item.get("url", ""), item.get("intent", "")))

    templates: dict[str, dict] = defaultdict(lambda: {"weight": 0.0, "entities": set()})
    clusters: dict[str, dict] = defaultdict(lambda: {
        "weight": 0.0, "rows": 0, "variants": defaultdict(float), "sources": set(),
        "entities": set(), "pos_sum": 0.0, "pos_w": 0.0})
    dropped = 0
    for f in args.files:
        with open(f, newline="", encoding="utf-8-sig") as fh:
            reader = csv.reader(fh)
            header = next(reader, None)
            if not header:
                continue
            qi = pick(header, QUERY_COLS, args.query_col)
            wi = pick(header, WEIGHT_COLS, args.weight_col)
            pi = pick(header, ("position", "avg. position", "average position"), None)
            if qi is None:
                print(f"{f}: no query column found in {header}; use --query-col", file=sys.stderr)
                continue
            for row in reader:
                if qi >= len(row) or not row[qi].strip():
                    continue
                raw = row[qi]
                if PERSONAL.search(raw):
                    dropped += 1
                    continue
                q = normalize(raw)
                masked, found = mask_entities(q, entities)
                w = to_number(row[wi]) if wi is not None and wi < len(row) else 1.0
                w = w or 1.0
                if found:
                    t = templates[masked]
                    t["weight"] += w
                    t["entities"].update(found)
                c = clusters[key_of(q)]
                c["weight"] += w
                c["rows"] += 1
                c["variants"][q] += w
                c["sources"].add(Path(f).name)
                c["entities"].update(found)
                if pi is not None and pi < len(row) and to_number(row[pi]):
                    c["pos_sum"] += to_number(row[pi]) * w
                    c["pos_w"] += w

    out = []
    for key, c in clusters.items():
        example = max(c["variants"], key=c["variants"].get)
        masked_example = mask_entities(example, entities)[0]
        pattern, skill = classify(masked_example, "{entity}" in masked_example)
        best, url, intent = 0.0, "", ""
        qt = tokens(example)
        for it, u, text in intents:
            if not it or not qt:
                continue
            score = len(qt & it) / len(qt | it)
            if score > best:
                best, url, intent = score, u, text
        out.append({
            "example": example,
            "weight": round(c["weight"], 1),
            "variants": len(c["variants"]),
            "distinctEntities": len(c["entities"]),
            "sources": sorted(c["sources"]),
            "avgPosition": round(c["pos_sum"] / c["pos_w"], 1) if c["pos_w"] else None,
            "pattern": pattern,
            "route": url if best >= args.match else skill,
            "covered": best >= args.match,
            "matchedIntent": intent if best >= args.match else "",
        })
    out.sort(key=lambda r: (r["weight"], r["distinctEntities"]), reverse=True)

    print(f"Clusters: {len(out)}  dropped as possible personal data: {dropped}\n")
    print("## Intent clusters\n")
    print("| Weight | Variants | Entities | Avg pos | Pattern | Example | Route to |")
    print("|-------:|---------:|---------:|--------:|---------|---------|----------|")
    for r in out[: args.top]:
        route = ("existing: " + r["route"]) if r["covered"] else r["route"]
        pos = "" if r["avgPosition"] is None else r["avgPosition"]
        print(f"| {r['weight']:g} | {r['variants']} | {r['distinctEntities']} | {pos} | {r['pattern']} | {r['example']} | {route} |")

    by_skill: dict[str, float] = defaultdict(float)
    for r in out:
        if not r["covered"]:
            by_skill[r["route"]] += r["weight"]
    print("\n## Uncovered weight by skill\n")
    for skill, w in sorted(by_skill.items(), key=lambda x: -x[1]):
        print(f"- {skill}: {w:g}")

    tpl = []
    for masked, t in templates.items():
        if len(t["entities"]) >= 2:
            pattern, skill = classify(masked, True)
            tpl.append({"template": masked, "weight": round(t["weight"], 1),
                        "distinctEntities": len(t["entities"]), "pattern": pattern, "skill": skill})
    tpl.sort(key=lambda r: (r["distinctEntities"], r["weight"]), reverse=True)
    print("\n## Templates repeated across entities (candidate page types)\n")
    if tpl:
        print("| Entities | Weight | Template | Pattern | Skill |")
        print("|---------:|-------:|----------|---------|-------|")
        for r in tpl[: args.top]:
            print(f"| {r['distinctEntities']} | {r['weight']:g} | {r['template']} | {r['pattern']} | {r['skill']} |")
    else:
        print("None (pass --entities to detect them).")

    if args.json:
        Path(args.json).write_text(json.dumps({"clusters": out, "templates": tpl}, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Read Search Console exports and the site's own ledger for overlap and decay.

Read-only and stdlib-only. It never calls an API; it only reads files the
owner exported or the repo already holds.

    python3 -I search_data.py summary  export.csv
    python3 -I search_data.py overlap  queries_pages.csv [--min-impressions 20] [--min-share 0.1]
    python3 -I search_data.py decay    pages.csv                      # UI export in compare mode
    python3 -I search_data.py decay    current.csv --before previous.csv
    python3 -I search_data.py decay    by_date.csv --split-date 2026-09-01
    python3 -I search_data.py intents  .discoverability/intents.json [--threshold 0.8]
    python3 -I search_data.py titles   dist/ [--threshold 0.8]

Accepted CSV shapes (header names are matched case-insensitively):
  - Search Console UI export: Queries.csv ("Top queries") or Pages.csv
    ("Top pages") with Clicks, Impressions, CTR, Position, including the
    compare-mode columns ("Last 3 months Clicks", "Previous 3 months Clicks").
  - Search Analytics API, Looker Studio, or "Search Analytics for Sheets"
    exports with query, page (or url / landing page), clicks, impressions,
    ctr, position, and optionally date.
  - BigQuery bulk export rows with sum_position or sum_top_position instead
    of position (average position = sum / impressions + 1).

Every subcommand accepts --json. Exit code is 0 even when issues are found.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from html.parser import HTMLParser
from itertools import combinations
from pathlib import Path
from urllib.parse import unquote, urlsplit

QUERY_KEYS = ("query", "top queries", "queries", "search query", "keyword")
PAGE_KEYS = ("page", "top pages", "pages", "url", "landing page", "address")
DATE_KEYS = ("date", "day")
METRICS = ("clicks", "impressions", "ctr", "position")
# Kept apart from STOPWORDS: these words carry the intent. "what is X", "how to use X",
# and "why X" are different searches, so the intents command must not merge them.
INTENT_WORDS = set("how what when where which who why vs can do does".split())
STOPWORDS = set(
    "a an and are as at be by can do does for from how i in is it of on or "
    "the to vs what when where which who why with your you my our".split()
)


# ---------------------------------------------------------------- CSV input


def _num(value: str) -> float:
    value = (value or "").strip().replace(",", "").replace("%", "")
    if not value or value in {"-", "--"}:
        return 0.0
    try:
        return float(value)
    except ValueError:
        return 0.0


def _find(headers: dict[str, str], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        if key in headers:
            return headers[key]
    return None


def read_rows(path: str) -> tuple[list[dict], dict]:
    """Return normalized rows and a description of what was detected.

    Each row has: query, page, date (may be empty), clicks, impressions,
    pos_weight (position * impressions), and for compare-mode exports the
    same metrics with a prev_ prefix.
    """
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            sys.exit(f"{path}: no header row")
        headers = {name.strip().lower(): name for name in reader.fieldnames}
        query_col = _find(headers, QUERY_KEYS)
        page_col = _find(headers, PAGE_KEYS)
        date_col = _find(headers, DATE_KEYS)

        current: dict[str, str] = {}
        previous: dict[str, str] = {}
        for metric in METRICS:
            for low, orig in headers.items():
                if low == metric or low == f"average {metric}":
                    current[metric] = orig
                elif low.endswith(" " + metric) and low.startswith(("last ", "current ")):
                    current[metric] = orig
                elif low.endswith(" " + metric) and low.startswith(("previous ", "prior ")):
                    previous[metric] = orig
        sum_pos = headers.get("sum_position") or headers.get("sum_top_position")
        bigquery_pos = sum_pos is not None and "position" not in current

        if "clicks" not in current or "impressions" not in current:
            sys.exit(
                f"{path}: could not find Clicks and Impressions columns in "
                f"{list(reader.fieldnames)}"
            )

        rows = []
        for raw in reader:
            row = {
                "query": (raw.get(query_col) or "").strip() if query_col else "",
                "page": (raw.get(page_col) or "").strip() if page_col else "",
                "date": (raw.get(date_col) or "").strip() if date_col else "",
                "clicks": _num(raw.get(current["clicks"], "")),
                "impressions": _num(raw.get(current["impressions"], "")),
            }
            if bigquery_pos:
                total = _num(raw.get(sum_pos, ""))
                row["pos_weight"] = total + row["impressions"]  # (sum/impr + 1) * impr
            else:
                position = _num(raw.get(current.get("position", ""), ""))
                row["pos_weight"] = position * row["impressions"]
            if previous.get("clicks") and previous.get("impressions"):
                row["prev_clicks"] = _num(raw.get(previous["clicks"], ""))
                row["prev_impressions"] = _num(raw.get(previous["impressions"], ""))
                prev_pos = _num(raw.get(previous.get("position", ""), ""))
                row["prev_pos_weight"] = prev_pos * row["prev_impressions"]
            rows.append(row)

    info = {
        "file": path,
        "rows": len(rows),
        "query_column": query_col,
        "page_column": page_col,
        "date_column": date_col,
        "compare_mode": bool(previous.get("clicks") and previous.get("impressions")),
        "position_source": "bigquery sum" if bigquery_pos else current.get("position"),
    }
    return rows, info


def aggregate(rows: list[dict], key: str, prefix: str = "") -> dict[str, dict]:
    """Sum clicks and impressions per key; position is impression-weighted."""
    out: dict[str, dict] = defaultdict(lambda: {"clicks": 0.0, "impressions": 0.0, "pos_weight": 0.0})
    for row in rows:
        k = row[key] if isinstance(key, str) else key(row)
        if not k:
            continue
        bucket = out[k]
        bucket["clicks"] += row.get(prefix + "clicks", 0.0)
        bucket["impressions"] += row.get(prefix + "impressions", 0.0)
        bucket["pos_weight"] += row.get(prefix + "pos_weight", 0.0)
    for bucket in out.values():
        impr = bucket["impressions"]
        bucket["position"] = round(bucket["pos_weight"] / impr, 1) if impr else None
        bucket["ctr"] = round(100 * bucket["clicks"] / impr, 2) if impr else 0.0
        del bucket["pos_weight"]
    return dict(out)


def url_variant_key(url: str) -> str:
    """Collapse scheme, www, case, trailing slash, query string, and fragment."""
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")
    path = parts.path.lower().rstrip("/") or "/"
    return f"{host}{path}"


# ------------------------------------------------------------- text helpers


def tokens(text: str, keep: set[str] = frozenset()) -> set[str]:
    words = re.findall(r"[^\W_]+", text.lower())
    out = set()
    for word in words:
        if word in STOPWORDS and word not in keep:
            continue
        if len(word) > 4 and word.endswith("ies"):
            word = word[:-3] + "y"
        elif len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us")):
            word = word[:-1]
        out.add(word)
    return out


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def near_duplicates(items: list[tuple[str, str]], threshold: float, keep: set[str] = frozenset()) -> list[dict]:
    """items: (id, text). Returns pairs with token Jaccard >= threshold.

    Uses an inverted index so only items sharing a reasonably rare token are
    compared; very common tokens (in more than 200 items) are not used as keys.
    """
    toks = [(ident, text, tokens(text, keep)) for ident, text in items]
    index: dict[str, list[int]] = defaultdict(list)
    for i, (_, _, t) in enumerate(toks):
        for word in t:
            index[word].append(i)
    seen: set[tuple[int, int]] = set()
    pairs = []
    for members in index.values():
        if len(members) > 200:
            continue
        for i, j in combinations(members, 2):
            if (i, j) in seen:
                continue
            seen.add((i, j))
            score = jaccard(toks[i][2], toks[j][2])
            if score >= threshold:
                pairs.append(
                    {
                        "score": round(score, 2),
                        "a": toks[i][0],
                        "a_text": toks[i][1],
                        "b": toks[j][0],
                        "b_text": toks[j][1],
                    }
                )
    pairs.sort(key=lambda p: (-p["score"], p["a"]))
    return pairs


# -------------------------------------------------------------- subcommands


def cmd_summary(args) -> dict:
    rows, info = read_rows(args.file)
    info["clicks"] = sum(r["clicks"] for r in rows)
    info["impressions"] = sum(r["impressions"] for r in rows)
    if info["query_column"]:
        info["distinct_queries"] = len({r["query"] for r in rows if r["query"]})
    if info["page_column"]:
        info["distinct_pages"] = len({r["page"] for r in rows if r["page"]})
    if info["date_column"]:
        dates = sorted({r["date"] for r in rows if r["date"]})
        info["date_range"] = [dates[0], dates[-1]] if dates else None
    info["supports"] = {
        "overlap": bool(info["query_column"] and info["page_column"]),
        "decay": bool(info["compare_mode"] or info["date_column"]) or "needs --before",
    }
    return info


def cmd_overlap(args) -> dict:
    rows, info = read_rows(args.file)
    if not (info["query_column"] and info["page_column"]):
        sys.exit(
            "overlap needs query and page in the same file. The Search Console UI "
            "exports them separately; use the Search Analytics API, Looker Studio, "
            "the BigQuery bulk export, or one filtered UI export per page."
        )
    per_pair = aggregate(rows, lambda r: f"{r['query']}\t{r['page']}" if r["query"] and r["page"] else "")
    by_query: dict[str, list[dict]] = defaultdict(list)
    for key, metrics in per_pair.items():
        query, page = key.split("\t", 1)
        by_query[query.lower().strip()].append({"page": page, **metrics})

    findings = []
    for query, pages in by_query.items():
        total = sum(p["impressions"] for p in pages)
        if total < args.min_impressions:
            continue
        strong = [p for p in pages if total and p["impressions"] / total >= args.min_share]
        if len(strong) < 2:
            continue
        strong.sort(key=lambda p: -p["impressions"])
        variants = defaultdict(list)
        for p in pages:
            variants[url_variant_key(p["page"])].append(p["page"])
        findings.append(
            {
                "query": query,
                "impressions": total,
                "clicks": sum(p["clicks"] for p in pages),
                "pages": [
                    {**p, "share": round(p["impressions"] / total, 2)} for p in strong
                ],
                "url_variants": [v for v in variants.values() if len(v) > 1],
            }
        )
    findings.sort(key=lambda f: -f["impressions"])
    by_pair: dict[tuple[str, str], list[str]] = defaultdict(list)
    for f in findings:
        urls = sorted(p["page"] for p in f["pages"])
        for a, b in combinations(urls, 2):
            by_pair[(a, b)].append(f["query"])
    page_pairs = [
        {"pages": list(pair), "shared_queries": len(qs), "examples": qs[:5]}
        for pair, qs in sorted(by_pair.items(), key=lambda kv: -len(kv[1]))
    ]
    return {
        "source": info,
        "queries_with_overlap": len(findings),
        "findings": findings[: args.top],
        "page_pairs": page_pairs[: args.top],
    }


def _decay_rows(args) -> tuple[list[dict], str]:
    rows, info = read_rows(args.file)
    key = "page" if info["page_column"] else "query"
    if args.before:
        prev_rows, prev_info = read_rows(args.before)
        if (prev_info["page_column"] is None) != (info["page_column"] is None):
            sys.exit("--before must have the same key column (page or query) as the current file")
        return [("current", rows), ("previous", prev_rows)], key
    if args.split_date:
        if not info["date_column"]:
            sys.exit("--split-date needs a date column")
        after = [r for r in rows if r["date"] >= args.split_date]
        before = [r for r in rows if r["date"] < args.split_date]
        return [("current", after), ("previous", before)], key
    if info["compare_mode"]:
        return [("compare", rows)], key
    sys.exit(
        "decay needs two periods: a compare-mode UI export, --before <file>, "
        "or a date column with --split-date YYYY-MM-DD"
    )


def cmd_decay(args) -> dict:
    periods, key = _decay_rows(args)
    if periods[0][0] == "compare":
        now = aggregate(periods[0][1], key)
        then = aggregate(periods[0][1], key, prefix="prev_")
    else:
        now = aggregate(periods[0][1], key)
        then = aggregate(periods[1][1], key)

    out = []
    for k in set(now) | set(then):
        a = then.get(k, {"clicks": 0.0, "impressions": 0.0, "position": None, "ctr": 0.0})
        b = now.get(k, {"clicks": 0.0, "impressions": 0.0, "position": None, "ctr": 0.0})
        if a["clicks"] < args.min_clicks:
            continue
        delta = b["clicks"] - a["clicks"]
        if delta >= 0:
            continue
        pct = round(100 * delta / a["clicks"], 1) if a["clicks"] else None
        if pct is not None and pct > -args.min_drop:
            continue
        impr_pct = round(100 * (b["impressions"] - a["impressions"]) / a["impressions"], 1) if a["impressions"] else None
        pos_change = (
            round(b["position"] - a["position"], 1)
            if a["position"] is not None and b["position"] is not None
            else None
        )
        out.append(
            {
                key: k,
                "clicks_before": a["clicks"],
                "clicks_after": b["clicks"],
                "clicks_change_pct": pct,
                "impressions_change_pct": impr_pct,
                "position_before": a["position"],
                "position_after": b["position"],
                "position_change": pos_change,
                "ctr_before": a["ctr"],
                "ctr_after": b["ctr"],
                "likely_cause": _decay_cause(a, b, impr_pct, pos_change),
            }
        )
    out.sort(key=lambda r: r["clicks_after"] - r["clicks_before"])
    return {"key": key, "declining": len(out), "rows": out[: args.top]}


def _decay_cause(a: dict, b: dict, impr_pct, pos_change) -> str:
    if b["impressions"] == 0:
        return "gone: no impressions now (check indexing, redirects, noindex)"
    if pos_change is not None and pos_change >= 3:
        return "ranking loss: position worsened"
    if impr_pct is not None and impr_pct <= -30 and (pos_change is None or abs(pos_change) < 2):
        return "demand loss or seasonality: impressions fell, position held"
    if a["ctr"] and b["ctr"] < a["ctr"] * 0.7:
        return "CTR loss: same visibility, fewer clicks (snippet, SERP features)"
    return "mixed: inspect queries for this page"


def cmd_intents(args) -> dict:
    data = json.loads(Path(args.file).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        sys.exit("intents.json must be an array")
    active = [e for e in data if isinstance(e, dict) and e.get("status") != "merged"]
    exact: dict[str, list[str]] = defaultdict(list)
    for entry in active:
        norm = " ".join(sorted(tokens(str(entry.get("intent", "")), INTENT_WORDS)))
        if norm:
            exact[norm].append(entry.get("url", "?"))
    url_count: dict[str, int] = defaultdict(int)
    variant: dict[str, list[str]] = defaultdict(list)
    for entry in active:
        url = str(entry.get("url", ""))
        url_count[url] += 1
        variant[url_variant_key(url)].append(url)
    near = near_duplicates(
        [(str(e.get("url", "?")), str(e.get("intent", ""))) for e in active], args.threshold, INTENT_WORDS
    )
    near = [p for p in near if p["a"] != p["b"] and p["score"] < 1.0]
    return {
        "entries": len(data),
        "active": len(active),
        "same_intent_many_urls": [
            {"intent_tokens": k, "urls": v} for k, v in exact.items() if len(set(v)) > 1
        ],
        "url_listed_twice": [u for u, n in url_count.items() if n > 1],
        "url_variants": [sorted(set(v)) for v in variant.values() if len(set(v)) > 1],
        "near_duplicate_intents": near[: args.top],
    }


class _TitleParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self.h1: list[str] = []
        self._in: str | None = None
        self.noindex = False
        self.canonical = ""

    def handle_starttag(self, tag, attrs):
        attrs = {k: (v or "") for k, v in attrs}
        if tag in ("title", "h1"):
            self._in = tag
            if tag == "h1":
                self.h1.append("")
        elif tag == "meta" and attrs.get("name", "").lower() == "robots":
            self.noindex = "noindex" in attrs.get("content", "").lower()
        elif tag == "link" and "canonical" in attrs.get("rel", "").lower().split():
            self.canonical = attrs.get("href", "")

    def handle_endtag(self, tag):
        if tag == self._in:
            self._in = None

    def handle_data(self, data):
        if self._in == "title":
            self.title += data
        elif self._in == "h1" and self.h1:
            self.h1[-1] += data


def _strip_brand(titles: list[str]) -> list[str]:
    """Drop a trailing ' | Brand' style segment shared by many titles."""
    tails: dict[str, int] = defaultdict(int)
    split = re.compile(r"\s+[|\-\u2013\u2014\u00b7:]\s+")
    for t in titles:
        parts = split.split(t)
        if len(parts) > 1:
            tails[parts[-1].strip().lower()] += 1
    common = {t for t, n in tails.items() if n >= max(3, 0.3 * len(titles))}
    out = []
    for t in titles:
        parts = split.split(t)
        if len(parts) > 1 and parts[-1].strip().lower() in common:
            out.append(" ".join(parts[:-1]))
        else:
            out.append(t)
    return out


def _same_page_key(url: str) -> str:
    """/about.html on disk is usually served, and canonicalized, as /about."""
    path = unquote(urlsplit(url).path)
    return re.sub(r"(/index)?\.html?$", "", path).rstrip("/")


def cmd_titles(args) -> dict:
    root = Path(args.dir)
    pages = []
    for path in sorted(root.rglob("*.html")):
        parser = _TitleParser()
        try:
            parser.feed(path.read_text(encoding="utf-8", errors="replace"))
        except Exception:  # malformed HTML: skip, the build is the source of truth
            continue
        if parser.noindex:
            continue
        rel = "/" + str(path.relative_to(root)).replace("\\", "/")
        rel = re.sub(r"(^|/)index\.html$", r"\1", rel) or "/"
        if parser.canonical and _same_page_key(parser.canonical) != _same_page_key(rel):
            continue  # canonicalized to another URL: not a competing page
        pages.append((rel, " ".join(parser.title.split()), [" ".join(h.split()) for h in parser.h1]))

    stripped = _strip_brand([t for _, t, _ in pages])
    titles = [(p[0], s) for p, s in zip(pages, stripped) if s]
    h1s = [(p[0], p[2][0]) for p in pages if p[2] and p[2][0]]

    def exact_dupes(items):
        groups: dict[str, list[str]] = defaultdict(list)
        for ident, text in items:
            groups[text.lower()].append(ident)
        return [{"text": k, "urls": v} for k, v in groups.items() if len(v) > 1]

    def distinct(pairs):  # exact duplicates are already reported above
        return [p for p in pairs if p["a_text"].lower() != p["b_text"].lower()]

    return {
        "pages_scanned": len(pages),
        "duplicate_titles": exact_dupes(titles),
        "duplicate_h1": exact_dupes(h1s),
        "near_duplicate_titles": distinct(near_duplicates(titles, args.threshold))[: args.top],
        "near_duplicate_h1": distinct(near_duplicates(h1s, args.threshold))[: args.top],
    }


# ------------------------------------------------------------------- output


def print_text(name: str, result: dict) -> None:
    if name == "summary":
        for k, v in result.items():
            print(f"{k}: {v}")
        return
    if name == "overlap":
        print(f"Queries where 2+ pages each get a real share of impressions: {result['queries_with_overlap']}\n")
        for f in result["findings"]:
            print(f"{f['query']}  (impr {f['impressions']:.0f}, clicks {f['clicks']:.0f})")
            for p in f["pages"]:
                print(f"    {p['share']:>5.0%}  pos {p['position']}  clicks {p['clicks']:.0f}  {p['page']}")
            for v in f["url_variants"]:
                print(f"    URL variants of one page (canonical issue): {', '.join(v)}")
        if result["page_pairs"]:
            print("\nPage pairs by number of shared queries:")
            for pair in result["page_pairs"]:
                print(f"  {pair['shared_queries']:>4}  {pair['pages'][0]}  <>  {pair['pages'][1]}")
        return
    if name == "decay":
        key = result["key"]
        print(f"Declining {key}s: {result['declining']}\n")
        print(f"{'clicks':>15} {'chg':>7} {'impr':>7} {'pos':>11}  {key} / likely cause")
        for r in result["rows"]:
            pos = f"{r['position_before']}->{r['position_after']}"
            impr = r["impressions_change_pct"]
            impr_s = f"{impr:+.0f}%" if impr is not None else "n/a"
            print(
                f"{r['clicks_before']:>7.0f}->{r['clicks_after']:<7.0f} {r['clicks_change_pct']:>+6.0f}% "
                f"{impr_s:>7} {pos:>11}  {r[key]}\n{'':>40}{r['likely_cause']}"
            )
        return
    if name == "intents":
        print(f"Entries: {result['entries']} (active {result['active']})")
        for g in result["same_intent_many_urls"]:
            print(f"  SAME INTENT: {g['intent_tokens']!r} -> {', '.join(g['urls'])}")
        for u in result["url_listed_twice"]:
            print(f"  URL LISTED TWICE: {u}")
        for v in result["url_variants"]:
            print(f"  URL VARIANTS: {', '.join(v)}")
        for p in result["near_duplicate_intents"]:
            print(f"  NEAR ({p['score']}): {p['a']} [{p['a_text']}]  <>  {p['b']} [{p['b_text']}]")
        return
    if name == "titles":
        print(f"Indexable pages scanned: {result['pages_scanned']}")
        for label in ("duplicate_titles", "duplicate_h1"):
            for g in result[label]:
                print(f"  {label.upper()}: {g['text']!r} -> {', '.join(g['urls'])}")
        for label in ("near_duplicate_titles", "near_duplicate_h1"):
            for p in result[label]:
                print(f"  {label.upper()} ({p['score']}): {p['a']} [{p['a_text']}]  <>  {p['b']} [{p['b_text']}]")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    def add(name, help_text):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--json", action="store_true", help="print JSON instead of text")
        p.add_argument("--top", type=int, default=50, help="max rows to print (default 50)")
        return p

    p = add("summary", "detect columns, periods, and totals")
    p.add_argument("file")
    p = add("overlap", "queries where several pages share impressions")
    p.add_argument("file")
    p.add_argument("--min-impressions", type=float, default=20)
    p.add_argument("--min-share", type=float, default=0.1, help="min share of the query's impressions per page")
    p = add("decay", "pages or queries that lost clicks between two periods")
    p.add_argument("file", help="current period, or a compare-mode export")
    p.add_argument("--before", help="previous period export")
    p.add_argument("--split-date", help="YYYY-MM-DD: rows on or after are current")
    p.add_argument("--min-clicks", type=float, default=10, help="min clicks in the previous period")
    p.add_argument("--min-drop", type=float, default=20, help="min percent drop in clicks")
    p = add("intents", "duplicate and near-duplicate intents in intents.json")
    p.add_argument("file")
    p.add_argument("--threshold", type=float, default=0.8)
    p = add("titles", "duplicate and near-duplicate titles and H1s in built HTML")
    p.add_argument("dir")
    p.add_argument("--threshold", type=float, default=0.8)

    args = parser.parse_args()
    result = {
        "summary": cmd_summary,
        "overlap": cmd_overlap,
        "decay": cmd_decay,
        "intents": cmd_intents,
        "titles": cmd_titles,
    }[args.cmd](args)
    if args.json:
        json.dump(result, sys.stdout, indent=2, default=str)
        print()
    else:
        print_text(args.cmd, result)


if __name__ == "__main__":
    main()

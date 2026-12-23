#!/usr/bin/env python3
"""Select meaningful comparison pairs from an entity export (read-only).

Never proposes all N^2 pairs. A pair is a candidate only when both entities
share a group (same category or substitute class), both fill enough of the
compared attributes, overlap on some of them (or have outside evidence), and
differ on at least one of them. Each entity
keeps only its top-K neighbours, ranked by outside evidence (comparison tool
usage, "x vs y" queries, explicit relations) and then by attribute overlap.
Pairs are emitted in canonical order (lower slug first) so /a-vs-b and
/b-vs-a never both exist.

Usage:
  python3 -I scripts/pair_candidates.py entities.json --id slug \
      --group category --attrs voltage,diameter_mm,height_mm,chemistry \
      [--evidence pairs.csv] [--top-k 5] [--min-filled 3] [--min-shared 2] \
      [--min-diff 1] \
      [--format tsv|json]

entities: a JSON array of objects or a CSV with a header row.
evidence: optional CSV with header a,b,weight (slugs; weight is a number such
          as query impressions, tool uses, or 100 for an explicit relation).
Only reads the files given; writes to stdout.
"""
import argparse
import csv
import json
import sys
from collections import defaultdict
from itertools import combinations


def load_rows(path):
    with open(path, encoding="utf-8", newline="") as fh:
        if path.lower().endswith(".json"):
            data = json.load(fh)
            if not isinstance(data, list):
                sys.exit("JSON input must be an array of objects")
            return data
        return list(csv.DictReader(fh))


def filled(value):
    return value is not None and str(value).strip() not in ("", "null", "None")


def value_key(value):
    """Compare 3, 3.0, and "3.0" as equal."""
    text = str(value).strip().lower()
    try:
        return float(text)
    except ValueError:
        return text


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("entities")
    ap.add_argument("--id", required=True, help="slug field")
    ap.add_argument("--group", required=True, help="field that defines substitutes (category, size class)")
    ap.add_argument("--attrs", required=True, help="comma-separated attributes to compare")
    ap.add_argument("--evidence", help="CSV a,b,weight of real comparison demand")
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument("--min-filled", type=int, default=3, help="attributes both entities must fill")
    ap.add_argument("--min-shared", type=int, default=2, help="attributes that must be equal (overlap)")
    ap.add_argument("--min-diff", type=int, default=1, help="attributes that must differ")
    ap.add_argument("--format", choices=("tsv", "json"), default="tsv")
    args = ap.parse_args()

    attrs = [a.strip() for a in args.attrs.split(",") if a.strip()]
    rows = load_rows(args.entities)
    by_id = {}
    for r in rows:
        key = str(r.get(args.id, "")).strip().lower()
        if key:
            by_id[key] = r

    evidence = defaultdict(float)
    if args.evidence:
        for e in load_rows(args.evidence):
            a, b = str(e.get("a", "")).strip().lower(), str(e.get("b", "")).strip().lower()
            if a and b and a != b:
                try:
                    evidence[tuple(sorted((a, b)))] += float(e.get("weight") or 1)
                except ValueError:
                    evidence[tuple(sorted((a, b)))] += 1

    groups = defaultdict(list)
    for key, r in by_id.items():
        g = str(r.get(args.group, "")).strip().lower()
        if g:
            groups[g].append(key)

    stats = {"entities": len(by_id), "all_pairs": len(by_id) * (len(by_id) - 1) // 2,
             "same_group_pairs": 0, "too_sparse": 0, "too_different": 0, "identical": 0}
    identical = []
    scored = defaultdict(list)
    pair_info = {}
    for members in groups.values():
        for a, b in combinations(sorted(members), 2):
            stats["same_group_pairs"] += 1
            ra, rb = by_id[a], by_id[b]
            both = [x for x in attrs if filled(ra.get(x)) and filled(rb.get(x))]
            if len(both) < args.min_filled:
                stats["too_sparse"] += 1
                continue
            same = [x for x in both if value_key(ra[x]) == value_key(rb[x])]
            diff = [x for x in both if x not in same]
            if len(diff) < args.min_diff:
                stats["identical"] += 1
                identical.append((a, b))
                continue
            if len(same) < args.min_shared and (a, b) not in evidence:
                stats["too_different"] += 1
                continue
            ev = evidence.get((a, b), 0.0)
            score = (ev, len(same))
            pair_info[(a, b)] = {"a": a, "b": b, "evidence": ev, "shared": same, "differs": diff}
            scored[a].append((score, (a, b)))
            scored[b].append((score, (a, b)))

    keep = set()
    for key, items in scored.items():
        items.sort(key=lambda s: (-s[0][0], -s[0][1], s[1]))
        for _, pair in items[: args.top_k]:
            keep.add(pair)
    # Pairs with outside evidence that were not scored (other group, or too sparse) are reported, not dropped silently.
    cross = sorted(p for p in evidence if p not in pair_info and p not in identical and p[0] in by_id and p[1] in by_id)

    selected = [pair_info[p] for p in sorted(keep)]
    stats["selected"] = len(selected)
    stats["cross_group_with_evidence"] = len(cross)
    if args.format == "json":
        json.dump({"stats": stats, "pairs": selected, "identical": [list(p) for p in identical],
                   "cross_group_with_evidence": [list(p) for p in cross]}, sys.stdout, indent=2)
        print()
        return
    for k, v in stats.items():
        print(f"# {k}: {v}")
    print("url\tevidence\tshared\tdiffers")
    for p in selected:
        print(f"/compare/{p['a']}-vs-{p['b']}\t{p['evidence']:g}\t{','.join(p['shared'])}\t{','.join(p['differs'])}")
    for a, b in identical:
        print(f"# identical on compared attributes (alias or equivalence, not a page): {a} = {b}")
    for a, b in cross:
        print(f"# review (different groups or too few shared attributes, has evidence): {a} vs {b}")


if __name__ == "__main__":
    main()

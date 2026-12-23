#!/usr/bin/env python3
"""Check URLs against a robots.txt the way Google reads it (RFC 9309).

Read-only and stdlib-only. Reads robots.txt from a local file or an http(s)
URL (GET only) and URLs or paths from a file or stdin, one per line, then
prints, for each user agent, whether each URL is allowed and which line
decided it.

Usage:
  python3 -I robots_check.py ROBOTS (file or URL) URLS_FILE|- [-a AGENT ...] [--json]

Default agents: Googlebot Bingbot OAI-SearchBot Claude-SearchBot PerplexityBot
Exit code 1 when any URL is disallowed for any agent, so it can run in CI.
"""
import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_AGENTS = ["Googlebot", "Bingbot", "OAI-SearchBot", "Claude-SearchBot", "PerplexityBot"]
MAX_BYTES = 500 * 1024


def load(source):
    if source.startswith(("http://", "https://")):
        req = urllib.request.Request(source, headers={"User-Agent": "robots-check/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.read(MAX_BYTES).decode("utf-8", "replace")
        except urllib.error.HTTPError as err:
            if 400 <= err.code < 500 and err.code != 429:
                print(f"note: {source} returned {err.code}: crawlers treat it as no rules", file=sys.stderr)
                return ""
            sys.exit(f"error: {source} returned {err.code}: crawlers may treat the whole site as disallowed")
        except OSError as err:
            sys.exit(f"error: could not fetch {source}: {err}")
    with open(source, "rb") as fh:
        return fh.read(MAX_BYTES).decode("utf-8", "replace")


def parse(text):
    """Return list of groups: {"agents": [...], "rules": [(allow, path, lineno)]}."""
    groups, current, last_was_agent = [], None, False
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if not last_was_agent or current is None:
                current = {"agents": [], "rules": []}
                groups.append(current)
            current["agents"].append(value.lower())
            last_was_agent = True
        elif key in ("allow", "disallow"):
            last_was_agent = False
            if current is not None:
                current["rules"].append((key == "allow", value, lineno))
        else:
            last_was_agent = False
    return groups


def rules_for(groups, agent):
    token = agent.lower()
    named = [g for g in groups if token in g["agents"]]
    chosen = named or [g for g in groups if "*" in g["agents"]]
    rules = []
    for g in chosen:
        rules.extend(g["rules"])
    return rules


def to_regex(path):
    anchored = path.endswith("$")
    if anchored:
        path = path[:-1]
    pattern = "".join(".*" if ch == "*" else re.escape(ch) for ch in path)
    return re.compile("^" + pattern + ("$" if anchored else ""))


def decide(rules, target):
    best = None  # (length, allow, lineno, path)
    for allow, path, lineno in rules:
        if path == "":
            continue
        if to_regex(path).match(target):
            cand = (len(path), allow, lineno, path)
            if best is None or cand[0] > best[0] or (cand[0] == best[0] and allow and not best[1]):
                best = cand
    if best is None:
        return True, None
    return best[1], best


def target_of(url):
    if url.startswith(("http://", "https://")):
        parts = urllib.parse.urlsplit(url)
        path = parts.path or "/"
        return path + ("?" + parts.query if parts.query else "")
    return url if url.startswith("/") else "/" + url


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("robots")
    ap.add_argument("urls")
    ap.add_argument("-a", "--agent", action="append")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    groups = parse(load(args.robots))
    agents = args.agent or DEFAULT_AGENTS
    stream = sys.stdin if args.urls == "-" else open(args.urls, encoding="utf-8")
    urls = [u.strip() for u in stream if u.strip() and not u.startswith("#")]

    results, blocked = [], 0
    for agent in agents:
        rules = rules_for(groups, agent)
        for url in urls:
            allowed, rule = decide(rules, target_of(url))
            blocked += 0 if allowed else 1
            results.append({
                "agent": agent, "url": url, "allowed": allowed,
                "rule": None if rule is None else ("Allow: " if rule[1] else "Disallow: ") + rule[3],
                "line": None if rule is None else rule[2],
            })

    if args.json:
        json.dump(results, sys.stdout, indent=2)
        print()
    else:
        for r in results:
            if not r["allowed"]:
                print(f"BLOCKED  {r['agent']:<18} {r['url']}  (line {r['line']}: {r['rule']})")
        print(f"{len(urls)} URLs x {len(agents)} agents: {blocked} blocked")
    return 1 if blocked else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Check what AI crawlers and fetchers are allowed to read on a site, and what
the live server actually returns to their user-agent strings.

Read-only. Standard library only. Only GET requests, only to the site given.

Usage:
  python3 -I scripts/check_ai_access.py https://example.com [/path ...]
      [--robots FILE] [--delay 1.0] [--json]

What it does:
  1. Fetches /robots.txt (or reads --robots FILE, for example the repo's
     public/robots.txt to compare with what is served) and evaluates each
     token below with RFC 9309 rules: the group whose user-agent matches the
     token (case-insensitive), else the "*" group; longest matching path wins;
     Allow wins a tie; "*" and "$" wildcards.
  2. Requests each path once with a browser-like user agent (the baseline) and
     once per crawler with a user-agent string containing that crawler's token,
     and records status code, final URL, and visible word count.

Limits, state them in the report:
  - A spoofed user-agent string is not the real crawler. Many WAFs and CDNs
    verify bots by IP range or reverse DNS, so a 200 here does not prove the
    real crawler gets 200, and a 403 here may be a spoofing defence that the
    real, verified crawler passes. Server logs and the CDN's bot analytics are
    the ground truth.
  - Some tokens (Google-Extended, Applebot-Extended) are robots.txt control
    tokens with no crawler of their own: they get a robots.txt verdict only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# (token, role, sends its own requests?)
AGENTS = [
    ("GPTBot", "training", True),
    ("OAI-SearchBot", "search", True),
    ("ChatGPT-User", "user-triggered", True),
    ("ClaudeBot", "training", True),
    ("Claude-SearchBot", "search", True),
    ("Claude-User", "user-triggered", True),
    ("PerplexityBot", "search", True),
    ("Perplexity-User", "user-triggered", True),
    ("Googlebot", "search (feeds AI Overviews, AI Mode)", True),
    ("Google-Extended", "control token: Google model training, non-Search grounding", False),
    ("bingbot", "search (feeds Copilot)", True),
    ("Applebot", "search (may also train)", True),
    ("Applebot-Extended", "control token: Apple model training", False),
    ("DuckAssistBot", "AI answers (not training)", True),
    ("Amazonbot", "general (may train)", True),
    ("Amzn-SearchBot", "search (Alexa, Amazon search)", True),
    ("Amzn-User", "user-triggered", True),
    ("meta-externalagent", "training and indexing", True),
    ("meta-webindexer", "AI search and citations", True),
    ("meta-externalfetcher", "user-triggered", True),
    ("CCBot", "Common Crawl dataset (widely used for training)", True),
]
BASELINE_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def get(url: str, ua: str, timeout: int = 30) -> tuple[int, str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "text/html,*/*"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            charset = resp.headers.get_content_charset() or "utf-8"
            return resp.status, resp.geturl(), resp.read(2_000_000).decode(charset, errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read(200_000).decode("utf-8", errors="replace") if exc.fp else ""
        return exc.code, url, body
    except Exception as exc:  # noqa: BLE001
        return 0, url, f"error: {exc}"


def words(html: str) -> int:
    html = re.sub(r"(?is)<(script|style|noscript|template)\b.*?</\1>", " ", html)
    return len(re.sub(r"<[^>]+>", " ", html).split())


def parse_robots(text: str) -> list[tuple[list[str], list[tuple[str, str]]]]:
    groups: list[tuple[list[str], list[tuple[str, str]]]] = []
    agents: list[str] = []
    rules: list[tuple[str, str]] = []
    last_was_agent = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = (part.strip() for part in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            if not last_was_agent and (agents or rules):
                groups.append((agents, rules))
                agents, rules = [], []
            agents.append(value.lower())
            last_was_agent = True
        elif key in ("allow", "disallow"):
            rules.append((key, value))
            last_was_agent = False
        else:
            last_was_agent = False
    if agents or rules:
        groups.append((agents, rules))
    return groups


def rules_for(groups, token: str) -> tuple[str, list[tuple[str, str]]]:
    token = token.lower()
    matched = [r for a, r in groups if token in a]
    if matched:
        return token, [rule for rs in matched for rule in rs]
    star = [r for a, r in groups if "*" in a]
    if star:
        return "*", [rule for rs in star for rule in rs]
    return "(none)", []


def pattern_match(pattern: str, path: str) -> int:
    if pattern == "":
        return -1
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    regex = "^" + ".*".join(re.escape(p) for p in body.split("*")) + ("$" if anchored else "")
    return len(pattern) if re.match(regex, path) else -1


def allowed(rules, path: str) -> tuple[bool, str]:
    best_len, best = -1, ("allow", "")
    for kind, pattern in rules:
        n = pattern_match(pattern, path)
        if n > best_len or (n == best_len and n >= 0 and kind == "allow"):
            best_len, best = n, (kind, pattern)
    if best_len < 0:
        return True, "no matching rule"
    return best[0] == "allow", f"{best[0].capitalize()}: {best[1]}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("site", help="site origin, e.g. https://example.com")
    ap.add_argument("paths", nargs="*", default=["/"], help="paths to test (default: /)")
    ap.add_argument("--robots", help="evaluate this local robots.txt instead of the served one")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between requests (default 1.0)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    origin = args.site.rstrip("/")
    if not re.match(r"^https?://", origin):
        print("error: site must start with http:// or https://", file=sys.stderr)
        return 1

    if args.robots:
        with open(args.robots, encoding="utf-8", errors="replace") as fh:
            robots_text, robots_status = fh.read(), "local file"
    else:
        status, _, robots_text = get(origin + "/robots.txt", BASELINE_UA)
        robots_status = str(status)
        if 500 <= status < 600 or status == 0:
            # RFC 9309: an unreachable robots.txt means crawlers assume full disallow
            robots_status += " (unreachable: crawlers treat the site as fully disallowed)"
            robots_text = "User-agent: *\nDisallow: /\n"
        elif status != 200:
            robots_text = ""  # 4xx: no restrictions under RFC 9309
    groups = parse_robots(robots_text)

    report = {"site": origin, "robots_status": robots_status, "paths": {}}
    for path in args.paths:
        path = path if path.startswith("/") else "/" + path
        url = origin + path
        b_status, b_final, b_html = get(url, BASELINE_UA)
        baseline = {"status": b_status, "final_url": b_final, "words": words(b_html)}
        rows = []
        for token, role, fetches in AGENTS:
            group, rules = rules_for(groups, token)
            ok, rule = allowed(rules, urllib.parse.urlsplit(url).path or "/")
            row = {"token": token, "role": role, "robots_group": group, "robots_allowed": ok, "rule": rule}
            if fetches:
                time.sleep(args.delay)
                status, final, html = get(url, f"Mozilla/5.0 (compatible; {token}/1.0; check-ai-access)")
                row.update({"status": status, "final_url": final, "words": words(html)})
            rows.append(row)
        report["paths"][path] = {"baseline": baseline, "agents": rows}

    if args.json:
        print(json.dumps(report, indent=2))
        return 0
    print(f"# AI crawler access: {origin}\n")
    print(f"robots.txt: {robots_status}" + ("" if robots_text else " (treated as no rules)"))
    for path, data in report["paths"].items():
        b = data["baseline"]
        print(f"\n## {path}\n\nBaseline browser UA: {b['status']}, {b['words']} words\n")
        print("| Token | Role | robots.txt group | Allowed | Rule | Status | Words |")
        print("|-------|------|------------------|---------|------|--------|-------|")
        for r in data["agents"]:
            status = r.get("status", "n/a (token only)")
            w = r.get("words", "")
            note = " (!)" if isinstance(status, int) and (status != b["status"] or (b["words"] and w < b["words"] * 0.5)) else ""
            print(f"| {r['token']} | {r['role']} | {r['robots_group']} | {'yes' if r['robots_allowed'] else 'NO'} | {r['rule']} | {status}{note} | {w} |")
    print("\n(!) = differs from the baseline: a WAF, CDN, or server rule may treat this user agent differently.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

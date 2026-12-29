#!/usr/bin/env python3
"""Request a review from one user on every PR a scan found unassigned.

Stdlib-only. Reads the JSON written by `scan_repos.py --probe unassigned` and,
for each PR in it, re-reads the PR, skips it when it gained an owner since the
scan, then requests the review. Only the scan's own `me` login is ever added.
PR titles are only printed, escaped, in the report.

    python3 -I claim_prs.py --scan scan.json --dry-run
    python3 -I claim_prs.py --scan scan.json --out claims.json
    python3 -I claim_prs.py --scan scan.json --also-assign

PRs of one repo are handled one at a time, --jobs repos at once. Running it
again is safe: a claimed PR has a requested reviewer, so it is skipped.

Exit codes: 0 done, 1 bad input or gh not usable, 2 some PR failed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9_-]*)$")
THROTTLE_WAIT = 60


class GhError(Exception):
    """A gh call failed; the message is what gh printed."""


def gh(*args: str) -> str:
    env = {**os.environ, "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1"}
    for attempt in range(3):
        try:
            proc = subprocess.run(["gh", *args], capture_output=True, text=True, env=env)
        except OSError as exc:
            raise GhError(f"cannot run gh: {exc}") from exc
        if proc.returncode == 0:
            return proc.stdout
        # On an API error the reason is in the JSON body, on stdout.
        message = " ".join(f"{proc.stderr} {proc.stdout}".split()) or f"exit {proc.returncode}"
        if "secondary rate limit" in message.lower() and attempt < 2:
            print(f"rate limited, waiting {THROTTLE_WAIT}s", file=sys.stderr, flush=True)
            time.sleep(THROTTLE_WAIT)
            continue
        raise GhError(message[:400])
    raise GhError("rate limited")


def current_owner(repo: str, number: int) -> str | None:
    """Why the PR can no longer be claimed, or None."""
    pr = json.loads(gh("pr", "view", str(number), "--repo", repo, "--json",
                       "state,author,assignees,reviewRequests,latestReviews"))
    author = (pr.get("author") or {}).get("login")
    if pr["state"] != "OPEN":
        return "no longer open"
    if pr["assignees"] or pr["reviewRequests"]:
        return "already owned"
    if any((r.get("author") or {}).get("login") != author for r in pr["latestReviews"]):
        return "already reviewed"
    return None


def add(repo: str, path: str, field: str, me: str) -> bool:
    out = gh("api", "-X", "POST", f"repos/{repo}/{path}", "-f", f"{field}[]={me}",
             "--jq", f"[.{field if field == 'assignees' else 'requested_reviewers'}[].login]")
    return me.lower() in (login.lower() for login in json.loads(out))


def claim(repo: str, number: int, me: str, args: argparse.Namespace) -> tuple[str, bool]:
    """(result, whether to stop with this repo)."""
    try:
        reason = current_owner(repo, number)
        if reason:
            return f"Skipped, {reason}", False
        if args.dry_run:
            return "Planned", False
        if not add(repo, f"pulls/{number}/requested_reviewers", "reviewers", me):
            return "Failed, GitHub did not add the reviewer", False
        if not args.also_assign:
            return "Review requested", False
        if add(repo, f"issues/{number}/assignees", "assignees", me):
            return "Review requested + assigned", False
        return "Review requested, assign dropped", False
    except GhError as exc:
        text = str(exc)
        if "from pull request author" in text:
            return "Skipped, own PR", False
        if "only be requested from collaborators" in text:
            return "Failed, not a collaborator (422)", True
        no_access = "HTTP 403" in text or "HTTP 404" in text
        return f"Failed, {'no access: ' if no_access else ''}{text[:200]}", no_access


def do_repo(row: dict, me: str, args: argparse.Namespace) -> dict:
    results, stop = [], False
    for pr in row["prs"]:
        if stop:
            result = "Not tried, no access to this repo"
        else:
            result, stop = claim(row["repo"], pr["number"], me, args)
        print(f"{row['repo']}#{pr['number']}: {result}", file=sys.stderr, flush=True)
        results.append({**pr, "result": result})
    return {"repo": row["repo"], "prs": results}


def cell(text: str) -> str:
    return re.sub(r"([\[\]`<>|\\])", r"\\\1", " ".join(text.split()))


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--scan", required=True, metavar="FILE")
    parser.add_argument("--also-assign", action="store_true", help="add the user as assignee too")
    parser.add_argument("--dry-run", action="store_true", help="re-check and print, write nothing")
    parser.add_argument("--jobs", type=int, default=4, help="repos handled at once (default 4)")
    parser.add_argument("--out", metavar="FILE", help="also write the results as JSON")
    args = parser.parse_args()

    try:
        with open(args.scan, encoding="utf-8") as handle:
            scan = json.load(handle)
        if scan.get("probe") != "unassigned":
            raise ValueError("the scan was not made with --probe unassigned")
        me = scan["options"]["me"]
        if not LOGIN_RE.match(me) or me.lower().startswith("app/"):
            raise ValueError(f"{me!r} is not a human login, scan again with --me <login>")
        rows = [r for r in scan["repos"] if r["bucket"] == "unassigned"]
        for row in rows:
            if not REPO_RE.match(row["repo"]) or not all(type(p["number"]) is int for p in row["prs"]):
                raise ValueError(f"invalid entry in the scan: {row['repo']!r}")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    with ThreadPoolExecutor(max(1, args.jobs)) as pool:
        done = list(pool.map(lambda row: do_repo(row, me, args), rows))
    done.sort(key=lambda r: -sum(p["result"].startswith("Review") for p in r["prs"]))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump({"me": me, "repos": done}, handle, indent=2)

    prs = [pr for row in done for pr in row["prs"]]
    claimed = sum(pr["result"].startswith("Review") for pr in prs)
    failed = sum(pr["result"].startswith(("Failed", "Not tried")) for pr in prs)
    print(f"Me: @{me}. PRs claimed: {claimed} of {len(prs)}, failed: {failed}")
    for row in done:
        print(f"\n### {row['repo']}\n| PR | Author | Age | Result |\n|----|--------|-----|--------|")
        for pr in row["prs"]:
            print(f"| [#{pr['number']} {cell(pr['title'])}]({pr['url']}) | @{cell(pr['author'])} "
                  f"| {pr['days']}d | {cell(pr['result'])} |")
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

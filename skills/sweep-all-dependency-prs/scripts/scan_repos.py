#!/usr/bin/env python3
"""List every repo the authenticated user owns or controls and probe its open PRs.

Stdlib-only and read-only: every call is a `gh` read. The repo list is the
union of three sources, because GET /user/repos alone misses org repos:

  A. personal repos (gh repo list <user>)
  B. every repo in orgs where the membership is active and role is admin
  C. other repos where the user has admin or maintain (add --include-write
     for push access too)

Usage:
    python3 -I scan_repos.py --out scan.json
    python3 -I scan_repos.py --owner my-org --visibility public
    python3 -I scan_repos.py --exclude work-org --exclude me/old-repo
    python3 -I scan_repos.py --no-probe          # repo list only

Prints a short summary. --out writes the full JSON, --json prints it.
Exit codes: 0 success, 1 the listing failed (auth, missing scope, API error).
A repo whose probe fails is recorded in its bucket and never stops the scan.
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
BOT_LOGIN_RE = re.compile(r"dependabot|renovate", re.IGNORECASE)
BOT_BRANCH_PREFIXES = ("dependabot/", "renovate/")
LIST_LIMIT = "10000"  # gh paginates up to this, so nothing is cut at 100 or 1000
THROTTLE_WAIT = 60

BUCKETS = (
    ("bot_prs", "Has bot PRs (sweep these)"),
    ("draft_bots_only", "Draft bot PRs only"),
    ("human_only", "Human PRs only"),
    ("no_prs", "No open PRs"),
    ("failed", "Probe failed"),
)


class GhError(Exception):
    """A gh call failed; the message is the last useful line gh printed."""


def gh(*args: str) -> str:
    env = {**os.environ, "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1"}
    for attempt in range(3):
        try:
            proc = subprocess.run(["gh", *args], capture_output=True, text=True, env=env)
        except OSError as exc:
            raise GhError(f"cannot run gh: {exc}") from exc
        if proc.returncode == 0:
            return proc.stdout
        message = (proc.stderr or proc.stdout).strip() or f"exit code {proc.returncode}"
        if "secondary rate limit" in message.lower() and attempt < 2:
            time.sleep(THROTTLE_WAIT)
            continue
        raise GhError(message.splitlines()[-1][:300])
    raise GhError("rate limited")


def json_lines(text: str) -> list:
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def owned_repos(owner: str) -> list[dict]:
    fields = "nameWithOwner,isFork,isArchived,visibility"
    rows = json.loads(gh("repo", "list", owner, "--limit", LIST_LIMIT, "--json", fields))
    return [
        {
            "repo": row["nameWithOwner"],
            "fork": row["isFork"],
            "archived": row["isArchived"],
            "visibility": row["visibility"].lower(),
        }
        for row in rows
    ]


def owned_orgs() -> list[str]:
    try:
        out = gh(
            "api", "--paginate", "/user/memberships/orgs?per_page=100", "--jq",
            '.[] | select(.state == "active" and .role == "admin") | .organization.login',
        )
    except GhError as exc:
        if "403" in str(exc):
            raise GhError(
                "the token cannot list org memberships. Run: gh auth refresh -s read:org"
            ) from exc
        raise
    return out.split()


def controlled_repos(include_write: bool) -> list[dict]:
    access = ".permissions.admin or .permissions.maintain"
    if include_write:
        access += " or .permissions.push"
    return json_lines(
        gh(
            "api", "--paginate",
            "/user/repos?affiliation=collaborator,organization_member&per_page=100", "--jq",
            f".[] | select(({access}) and .disabled != true) | "
            "{repo: .full_name, fork, archived, visibility}",
        )
    )


def probe(repo: str) -> dict:
    try:
        prs = json.loads(
            gh("pr", "list", "--repo", repo, "--state", "open", "--limit", LIST_LIMIT,
               "--json", "number,author,headRefName,isDraft")
        )
    except (GhError, json.JSONDecodeError) as exc:
        return {"bucket": "failed", "error": str(exc)}
    bots, drafts, humans = [], [], 0
    for pr in prs:
        login = (pr.get("author") or {}).get("login") or ""
        if BOT_LOGIN_RE.search(login) or pr["headRefName"].startswith(BOT_BRANCH_PREFIXES):
            (drafts if pr["isDraft"] else bots).append(pr["number"])
        else:
            humans += 1
    if bots:
        bucket = "bot_prs"
    elif drafts:
        bucket = "draft_bots_only"
    else:
        bucket = "human_only" if humans else "no_prs"
    return {"bucket": bucket, "bot_prs": sorted(bots), "draft_bot_prs": sorted(drafts),
            "human_prs": humans}


def matches(repo: str, patterns: list[str]) -> bool:
    """True when a pattern names this repo (owner/name) or its owner."""
    owner = repo.split("/", 1)[0].lower()
    return any(p.lower() in (repo.lower(), owner) for p in patterns)


def scan(args: argparse.Namespace) -> dict:
    user = gh("api", "user", "--jq", ".login").strip()
    orgs = owned_orgs()

    found: dict[str, dict] = {}
    failed_owners = {}
    sources = [("personal", user)] + [("owned_org", org) for org in orgs]
    with ThreadPoolExecutor(8) as pool:
        listings = [(kind, name, pool.submit(owned_repos, name)) for kind, name in sources]
        others = pool.submit(controlled_repos, args.include_write)
        for kind, name, future in listings:
            try:
                rows = future.result()
            except GhError as exc:
                failed_owners[name] = str(exc)
                continue
            for row in rows:
                found.setdefault(row["repo"].lower(), {**row, "source": kind})
        for row in others.result():
            found.setdefault(row["repo"].lower(), {**row, "source": "controlled"})

    skipped = {"forks": 0, "archived": 0, "filtered": 0, "invalid": 0}
    repos = []
    for row in sorted(found.values(), key=lambda r: r["repo"].lower()):
        name = row["repo"]
        if not REPO_RE.match(name):
            skipped["invalid"] += 1
        elif (
            (args.owner and not matches(name, args.owner))
            or matches(name, args.exclude)
            or (args.visibility and row["visibility"] != args.visibility)
        ):
            skipped["filtered"] += 1
        elif row["archived"] and not args.include_archived:
            skipped["archived"] += 1
        elif row["fork"] and not args.include_forks:
            skipped["forks"] += 1
        else:
            repos.append(row)

    if not args.no_probe:
        with ThreadPoolExecutor(12) as pool:
            for row, result in zip(repos, pool.map(probe, [r["repo"] for r in repos])):
                row.update(result)

    return {
        "user": user,
        "owned_orgs": {
            org: sum(r["repo"].lower().startswith(org.lower() + "/") for r in repos)
            for org in orgs
        },
        "failed_owners": failed_owners,
        "counts": {
            "repos": len(repos),
            **{kind: sum(r["source"] == kind for r in repos)
               for kind in ("personal", "owned_org", "controlled")},
        },
        "skipped": skipped,
        "repos": repos,
    }


def print_summary(result: dict, probed: bool) -> None:
    counts, skipped = result["counts"], result["skipped"]
    print(f"User: {result['user']}")
    orgs = ", ".join(f"{org} ({n})" for org, n in result["owned_orgs"].items())
    print(f"Owned orgs: {orgs or 'none'}")
    print(
        f"Repos: {counts['repos']} (personal {counts['personal']}, owned orgs "
        f"{counts['owned_org']}, other controlled {counts['controlled']}); skipped "
        + ", ".join(f"{key} {n}" for key, n in skipped.items())
    )
    for owner, error in result["failed_owners"].items():
        print(f"WARNING: could not list {owner}: {error}")
    if not probed:
        for row in result["repos"]:
            print(row["repo"])
        return
    for bucket, title in BUCKETS:
        rows = [r for r in result["repos"] if r["bucket"] == bucket]
        print(f"\n{title}: {len(rows)}")
        if bucket == "no_prs":
            continue
        for row in rows:
            if bucket == "failed":
                detail = row["error"]
            else:
                numbers = row["bot_prs"] or row["draft_bot_prs"]
                detail = " ".join(f"#{n}" for n in numbers) or f"{row['human_prs']} open"
            print(f"  {row['repo']}: {detail}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--owner", action="append", default=[], metavar="OWNER[/REPO]",
                        help="only this user, org, or repo (repeatable)")
    parser.add_argument("--exclude", action="append", default=[], metavar="OWNER[/REPO]",
                        help="skip this user, org, or repo (repeatable)")
    parser.add_argument("--visibility", choices=("public", "private", "internal"))
    parser.add_argument("--include-forks", action="store_true")
    parser.add_argument("--include-archived", action="store_true")
    parser.add_argument("--include-write", action="store_true",
                        help="source C also accepts write (push) access")
    parser.add_argument("--no-probe", action="store_true", help="list repos, skip the PR probe")
    parser.add_argument("--json", action="store_true", help="print JSON instead of the summary")
    parser.add_argument("--out", metavar="FILE", help="also write the JSON to FILE")
    args = parser.parse_args()

    try:
        result = scan(args)
    except GhError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print_summary(result, not args.no_probe)
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Post the review reminder on the stale PRs a human confirmed.

Stdlib-only. Reads the JSON written by `scan_repos.py --probe stale`. Without
--post it only prints the plan. The comment text is fixed: a login, a mention
from a fixed table, and a number of days are the only values put into it.

    python3 -I post_nudges.py --scan scan.json --agent claude --app-on my-org
    python3 -I post_nudges.py --scan scan.json --agent claude --app-on my-org \\
        --skip my-org/web#12 --post --confirmed 4

When `gh` is logged in as the agent's bot, the bot comments directly. When it is
logged in as the human, a self-mention would notify nobody, so the script posts
a trigger that asks the agent's GitHub App to comment. That needs the App on the
repo: name each owner (or owner/repo) that has it with --app-on.

--confirmed is the number of PRs the human said yes to. The script refuses to
post when it differs from the number of PRs it would comment on.

Exit codes: 0 done, 1 refused (bad input, count mismatch), 2 some post failed.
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
LOGIN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
MARK = "<!-- skillable-nudge-stale-prs -->"
TRIGGER_MARK = "<!-- skillable-nudge-stale-prs-trigger -->"
# agent -> (bot login without "[bot]", mention)
AGENTS = {
    "cursor": ("cursor", "cursor"),
    "claude": ("claude", "claude"),
    "codex": ("chatgpt-codex-connector", "codex"),
}
THROTTLE_WAIT = 60


class GhError(Exception):
    """A gh call failed; the message is what gh printed."""


def gh(*args: str, stdin: str = "") -> str:
    env = {**os.environ, "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1"}
    for attempt in range(3):
        try:
            proc = subprocess.run(["gh", *args], capture_output=True, text=True, input=stdin, env=env)
        except OSError as exc:
            raise GhError(f"cannot run gh: {exc}") from exc
        if proc.returncode == 0:
            return proc.stdout
        message = " ".join((proc.stderr or proc.stdout).split()) or f"exit {proc.returncode}"
        if "secondary rate limit" in message.lower() and attempt < 2:
            print(f"rate limited, waiting {THROTTLE_WAIT}s", file=sys.stderr, flush=True)
            time.sleep(THROTTLE_WAIT)
            continue
        raise GhError(message[:300])
    raise GhError("rate limited")


def body(human: str, days: int, mention: str | None) -> str:
    nudge = (f"{MARK}\n@{human} this PR is over {days} days old and may not have shown up in your "
             "GitHub notifications. Please review/merge it when you can.")
    if mention is None:
        return nudge
    return (f"{TRIGGER_MARK}\n@{mention} Reply as yourself with exactly one top-level comment, then "
            "stop. Do not push, review, approve, or change code. The comment body must be exactly:"
            f"\n\n{nudge}")


def already(repo: str, number: int) -> str | None:
    """Why this PR must not get a comment now, or None. Bodies never leave jq."""
    if gh("api", f"repos/{repo}/pulls/{number}", "--jq", ".state").strip() != "open":
        return "Skipped, no longer open"
    marks = gh("api", "--paginate", f"repos/{repo}/issues/{number}/comments?per_page=100", "--jq",
               f'.[] | select(.body | contains("{MARK}")) | .id')
    return "Already nudged" if marks.strip() else None


def post(repo: str, pr: dict, human: str, mention: str | None, renudge: bool) -> str:
    try:
        reason = None if renudge else already(repo, pr["number"])
        if reason:
            return reason
        gh("api", f"repos/{repo}/issues/{pr['number']}/comments", "--input", "-",
           stdin=json.dumps({"body": body(human, pr["days"], mention)}))
    except GhError as exc:
        return f"Failed, {exc}"
    return "Commented as the bot" if mention is None else "Trigger posted, waiting on the bot"


def named(repo: str, patterns: list[str]) -> bool:
    return any(p.lower() in (repo.lower(), repo.split("/")[0].lower()) for p in patterns)


def cell(text: str) -> str:
    return re.sub(r"([\[\]`<>|\\])", r"\\\1", " ".join(text.split()))


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--scan", required=True, metavar="FILE")
    parser.add_argument("--agent", required=True, choices=AGENTS, help="the agent running this")
    parser.add_argument("--app-on", action="append", default=[], metavar="OWNER[/REPO]",
                        help="the agent's GitHub App is installed here (repeatable)")
    parser.add_argument("--skip", action="append", default=[], metavar="OWNER/REPO[#N]",
                        help="leave out a repo or a PR (repeatable)")
    parser.add_argument("--renudge", action="store_true", help="comment even if already nudged")
    parser.add_argument("--post", action="store_true", help="post the comments")
    parser.add_argument("--confirmed", type=int, metavar="N", help="PRs the human said yes to")
    parser.add_argument("--jobs", type=int, default=4, help="repos handled at once (default 4)")
    args = parser.parse_args()

    bot, mention = AGENTS[args.agent]
    try:
        with open(args.scan, encoding="utf-8") as handle:
            scan = json.load(handle)
        if scan.get("probe") != "stale":
            raise ValueError("the scan was not made with --probe stale")
        human = scan["options"]["me"]
        if not LOGIN_RE.match(human) or human.lower() in {name for name, _ in AGENTS.values()}:
            raise ValueError(f"{human!r} is not a human login, scan again with --me <login>")
        login = gh("api", "user", "--jq", ".login").strip().removesuffix("[bot]")
        direct = login.lower() == bot
        skip = [text.lower() for text in args.skip]
        rows = []
        for row in scan["repos"]:
            if row["bucket"] != "stale":
                continue
            if not REPO_RE.match(row["repo"]):
                raise ValueError(f"invalid repo in the scan: {row['repo']!r}")
            for pr in row["prs"]:
                if type(pr["number"]) is not int or type(pr["days"]) is not int:
                    raise ValueError(f"invalid PR in the scan: {row['repo']}")
                if row["repo"].lower() in skip or f"{row['repo']}#{pr['number']}".lower() in skip:
                    result = "Not confirmed"
                elif not direct and not named(row["repo"], args.app_on):
                    result = "Skipped (App not confirmed here)"
                else:
                    result = "Planned"
                rows.append({"repo": row["repo"], "pr": pr, "result": result})
        planned = [r for r in rows if r["result"] == "Planned"]
        if args.post and args.confirmed != len(planned):
            raise ValueError(f"{len(planned)} PRs would get a comment, --confirmed says "
                             f"{args.confirmed}. Show the human the plan again.")
    except (OSError, ValueError, KeyError, TypeError, GhError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.post:
        def do_repo(repo: str) -> None:
            for row in planned:
                if row["repo"] == repo:
                    row["result"] = post(repo, row["pr"], human, None if direct else mention,
                                         args.renudge)
        with ThreadPoolExecutor(max(1, args.jobs)) as pool:
            list(pool.map(do_repo, dict.fromkeys(r["repo"] for r in planned)))

    print(f"Human tagged: @{human}. Path: "
          + (f"direct, as {bot}[bot]" if direct else f"delegated, through @{mention}")
          + f". {'Posted run' if args.post else 'Dry run'}: {len(planned)} of {len(rows)} candidates")
    print("\n| Repo | PR | Age | Author | Result |\n|------|----|-----|--------|--------|")
    for row in rows:
        pr = row["pr"]
        mine = " (you)" if pr["author"].lower() == human.lower() else ""
        print(f"| {row['repo']} | [#{pr['number']} {cell(pr['title'])}]({pr['url']}) | {pr['days']}d "
              f"| @{cell(pr['author'])}{mine} | {cell(row['result'])} |")
    return 2 if any(r["result"].startswith("Failed") for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())

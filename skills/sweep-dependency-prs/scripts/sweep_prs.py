#!/usr/bin/env python3
"""Classify, approve, and merge Dependabot and Renovate PRs through `gh`.

Stdlib-only. Decisions use structured GitHub fields only; PR titles and bodies
are never interpreted and never reach a command line.

    python3 -I sweep_prs.py plan <owner/repo>...            # read-only
    python3 -I sweep_prs.py land <owner/repo>... --out r.json
    python3 -I sweep_prs.py land --scan scan.json --out r.json

`plan` prints the bucket of every open bot PR. `land` also acts on them:

  ready     approve, then merge (squash first), one PR at a time per repo
  pending   approve, then turn on auto-merge when branch protection holds the PR
  red       approve, then leave it for fix-renovate-pr / fix-dependabot-pr
  conflict  ask the bot to rebase, only while every commit is the bot's own
  behind    same as conflict (protection requires an up-to-date branch)
  review, unverified, blocked, draft, error    never touched

It never uses --admin, never force-pushes, and pins every approval, merge, and
auto-merge to the head SHA it inspected. It is safe to run again: finished
work is detected and skipped.

Exit codes: 0 done, 1 bad input or gh not usable, 2 some repo or PR errored.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import PurePosixPath

REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
VERIFIED = {
    "dependabot[bot]": "dependabot",
    "app/dependabot": "dependabot",
    "renovate[bot]": "renovate",
    "app/renovate": "renovate",
}
BOT_LOGIN_RE = re.compile(r"dependabot|renovate", re.IGNORECASE)
BOT_BRANCH_PREFIXES = ("dependabot/", "renovate/")
FIX_SKILL = {"dependabot": "fix-dependabot-pr", "renovate": "fix-renovate-pr"}
MERGEABLE_NOW = {"CLEAN", "UNSTABLE", "HAS_HOOKS"}
VIEW_FIELDS = (
    "id,number,title,url,state,author,headRefName,headRefOid,isDraft,isCrossRepository,"
    "mergeable,mergeStateStatus,reviewDecision,reviews,autoMergeRequest"
)
AUTO_MERGE = (
    "mutation($id:ID!,$method:PullRequestMergeMethod!,$oid:GitObjectID!){"
    "enablePullRequestAutoMerge(input:{pullRequestId:$id,mergeMethod:$method,"
    "expectedHeadOid:$oid}){clientMutationId}}"
)
RENOVATE_BOX = re.compile(r"- \[( |x)\] <!-- rebase-check -->", re.IGNORECASE)
THROTTLE_WAIT = 60
CI_START_GRACE = 600

LOCKFILES = {
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock",
    "bun.lockb", "deno.lock", "poetry.lock", "pdm.lock", "uv.lock", "pipfile.lock",
    "cargo.lock", "gemfile.lock", "composer.lock", "go.sum", "go.work.sum", "mix.lock",
    "pubspec.lock", "packages.lock.json", "gradle.lockfile", "package.resolved",
    "podfile.lock", "flake.lock", ".terraform.lock.hcl",
}
MANIFESTS = {
    "pnpm-workspace.yaml", "deno.json", "deno.jsonc", "pyproject.toml", "pipfile",
    "cargo.toml", "gemfile", "composer.json", "go.mod", "go.work", "mix.exs", "pubspec.yaml",
    "pom.xml", "build.gradle", "build.gradle.kts", "libs.versions.toml",
    "gradle-wrapper.properties", "directory.packages.props", "package.swift", "podfile",
    ".nvmrc", ".node-version", ".python-version", ".ruby-version", ".tool-versions",
    ".pre-commit-config.yaml", "rust-toolchain", "rust-toolchain.toml",
}
HASH = re.compile(r"\b[0-9a-f]{40,128}\b")
VERSION = re.compile(r"(?<![A-Za-z0-9])v?\d[\w.+-]*")
# In these files only certain lines are version pins; any other change needs eyes.
WORKFLOW_LINE = re.compile(r"^(?:- )?(?:uses|image|[\w-]*version):\s*\S+(?:\s+#.*)?$", re.I)
DOCKER_LINE = re.compile(r"^(?:FROM\s|ARG\s+\w*VERSION\w*=|COPY\s+--from=)", re.I)
PACKAGE_JSON_LINE = re.compile(
    r'^"[^"]+":\s*"(?:workspace:|npm:[@\w./-]+@|[\w-]+@)?[\^~<>=v\s]*\d[\w.+\-\s|<>=~^]*",?$'
)


class GhError(Exception):
    """A gh call failed; the message is what gh printed."""


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def gh(*args: str, stdin: str | None = None) -> str:
    env = {**os.environ, "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1"}
    for attempt in range(3):
        try:
            proc = subprocess.run(
                ["gh", *args], capture_output=True, text=True, input=stdin or "", env=env
            )
        except OSError as exc:
            raise GhError(f"cannot run gh: {exc}") from exc
        if proc.returncode == 0:
            return proc.stdout
        message = " ".join((proc.stderr or proc.stdout).split()) or f"exit {proc.returncode}"
        if "secondary rate limit" in message.lower() and attempt < 2:
            log(f"rate limited, waiting {THROTTLE_WAIT}s")
            time.sleep(THROTTLE_WAIT)
            continue
        raise GhError(message[:400])
    raise GhError("rate limited")


def api_lines(path: str, jq: str) -> list:
    out = gh("api", "--paginate", path, "--jq", jq)
    return [json.loads(line) for line in out.splitlines() if line.strip()]


# --- inspection -------------------------------------------------------------


def skeleton(line: str) -> str:
    """The line with versions and hashes masked, so a pure bump compares equal."""
    masked = VERSION.sub("V", HASH.sub("V", line))
    return re.sub(r"[\^~<>=\s]", "", masked).rstrip(",")


def file_problem(item: dict) -> str | None:
    """Why this changed file is not a plain version bump, or None when it is."""
    path = item["filename"]
    parts = PurePosixPath(path.lower())
    name = parts.name
    if name in LOCKFILES:
        return None
    if name == "package.json":
        allowed = PACKAGE_JSON_LINE
    elif path.startswith(".github/workflows/") or name in ("action.yml", "action.yaml"):
        allowed = WORKFLOW_LINE
    elif name.startswith(("dockerfile", "containerfile")) or name.endswith(".dockerfile"):
        allowed = DOCKER_LINE
    elif re.fullmatch(r"(docker-)?compose[\w.-]*\.ya?ml", name):
        allowed = WORKFLOW_LINE
    elif name in MANIFESTS or name.endswith((".csproj", ".tf", ".gemspec")) or (
        name.endswith((".txt", ".in")) and "requirements" in str(parts)
    ):
        allowed = None
    else:
        return f"{path}: not a dependency file"
    if item["status"] != "modified" or not item["patch"]:
        return f"{path}: {item['status']}, no readable diff"

    removed, added = Counter(), Counter()
    for raw in item["patch"].splitlines():
        if raw[:1] not in "+-" or not raw[1:].strip():
            continue
        line = raw[1:].strip()
        if line.startswith("--hash=sha256:"):
            continue
        if allowed and not allowed.match(line):
            return f"{path}: changes more than a version"
        (added if raw[0] == "+" else removed)[skeleton(line)] += 1
    return None if removed == added else f"{path}: changes more than a version"


def read_checks(repo: str, number: int) -> dict:
    """Latest run of each check, as gh groups them (pass, fail, pending, ...)."""
    env = {**os.environ, "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1"}
    proc = subprocess.run(
        ["gh", "pr", "checks", str(number), "--repo", repo, "--json", "name,bucket,link"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, env=env,
    )
    # A failing or pending check may set a non-zero exit code; stdout still has the data.
    if proc.stdout.strip():
        rows = json.loads(proc.stdout)
    elif "no checks reported" in proc.stderr:
        rows = []
    else:
        raise GhError(f"cannot read checks: {' '.join(proc.stderr.split())[:300]}")
    known = {"pass", "skipping", "pending"}
    return {
        "total": len(rows),
        "pending": [r["name"] for r in rows if r["bucket"] == "pending"],
        "failed": [
            {"name": r["name"], "link": r["link"]} for r in rows if r["bucket"] not in known
        ],
    }


def view(repo: str, number: int) -> dict:
    """PR fields, retried while GitHub is still computing mergeability."""
    for attempt in range(5):
        pr = json.loads(gh("pr", "view", str(number), "--repo", repo, "--json", VIEW_FIELDS))
        if pr["state"] != "OPEN" or "UNKNOWN" not in (pr["mergeable"], pr["mergeStateStatus"]):
            break
        if attempt < 4:
            time.sleep(3)
    return pr


def approved_by(viewer: str, pr: dict) -> bool:
    """True when the viewer's latest verdict approves the current head commit."""
    mine = [
        r for r in pr["reviews"]
        if (r.get("author") or {}).get("login", "").lower() == viewer.lower()
        and r["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED")
    ]
    if not mine:
        return False
    last = max(mine, key=lambda r: r.get("submittedAt") or "")
    return last["state"] == "APPROVED" and (last.get("commit") or {}).get("oid") == pr["headRefOid"]


def is_recent(stamp: str) -> bool:
    """True when CI may simply not have registered yet for this commit."""
    pushed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return (datetime.now(timezone.utc) - pushed).total_seconds() < CI_START_GRACE


def classify(pr: dict, checks: dict, problems: list[str], approved: bool) -> tuple[str, str]:
    state, decision = pr["mergeStateStatus"], pr["reviewDecision"]
    if problems:
        return "review", "; ".join(problems[:5])
    if decision == "CHANGES_REQUESTED":
        return "blocked", "changes requested"
    if pr["mergeable"] == "CONFLICTING" or state == "DIRTY":
        return "conflict", "does not merge cleanly"
    if checks["failed"]:
        return "red", "failed: " + ", ".join(c["name"] for c in checks["failed"][:5])
    if checks["pending"]:
        return "pending", "running: " + ", ".join(checks["pending"][:5])
    if "UNKNOWN" in (pr["mergeable"], state):
        return "pending", "GitHub has not computed mergeability yet"
    if state == "BEHIND":
        return "behind", "branch protection requires an up-to-date branch"
    if state == "BLOCKED" and (approved or decision != "REVIEW_REQUIRED"):
        return "blocked", "branch protection: missing required check, review, or rule"
    if state not in MERGEABLE_NOW | {"BLOCKED"}:
        return "blocked", f"merge state {state}"
    return "ready", "checks green" if checks["total"] else "no checks on this PR"


class Sweep:
    def __init__(self, args: argparse.Namespace, viewer: str) -> None:
        self.args = args
        self.viewer = viewer
        self.confirmed = {login.lower() for login in args.confirm_author}
        self.dry_run = args.command == "plan"

    def bot_of(self, pr: dict) -> tuple[str, bool]:
        """(bot name, verified) from the author login; the branch is only a hint."""
        login = ((pr.get("author") or {}).get("login") or "").lower()
        if login in VERIFIED:
            return VERIFIED[login], True
        hint = login + " " + pr["headRefName"]
        return ("dependabot" if "dependabot" in hint else "renovate"), login in self.confirmed

    def inspect(self, repo: str, listed: dict) -> dict:
        number = listed["number"]
        bot, verified = self.bot_of(listed)
        entry = {
            "number": number, "url": listed["url"], "title": listed["title"], "bot": bot,
            "author": (listed.get("author") or {}).get("login"), "actions": [],
        }
        if listed["isDraft"]:
            return {**entry, "bucket": "draft", "reason": "draft PR"}
        if not verified:
            return {**entry, "bucket": "unverified",
                    "reason": f"author {entry['author']} is not a known bot account"}
        try:
            pr = view(repo, number)
            if pr["state"] != "OPEN":
                return {**entry, "bucket": "closed", "reason": f"already {pr['state'].lower()}"}
            checks = read_checks(repo, number)
            files = api_lines(
                f"repos/{repo}/pulls/{number}/files?per_page=100",
                '.[] | {filename, status, patch: (.patch // "")}',
            )
            authors = api_lines(
                f"repos/{repo}/pulls/{number}/commits?per_page=100",
                ".[] | {login: .author.login, date: .commit.committer.date}",
            )
        except (GhError, OSError, json.JSONDecodeError) as exc:
            return {**entry, "bucket": "error", "reason": str(exc)}

        bot_logins = {login for login, name in VERIFIED.items() if name == bot} | self.confirmed
        foreign = sorted(
            {a["login"] or "unknown" for a in authors
             if (a["login"] or "").lower() not in bot_logins}
        )
        problems = [p for p in map(file_problem, files) if p]
        # The viewer's own commits (an earlier fix) are fine as long as the diff is a pure bump.
        others = [login for login in foreign if login.lower() != self.viewer.lower()]
        if others:
            problems.insert(0, "commits by " + ", ".join(others))
        if pr["isCrossRepository"]:
            problems.insert(0, "opened from a fork")
        if not checks["total"] and authors and is_recent(authors[-1]["date"]):
            checks["pending"] = ["no check has reported yet on a commit this new"]
        head = pr["headRefOid"]
        reviewed = self.args.reviewed.get(number)
        if reviewed and head.startswith(reviewed):
            problems = []
        approved = approved_by(self.viewer, pr)
        bucket, reason = classify(pr, checks, problems, approved)
        entry.update(
            head=head, bucket=bucket, reason=reason, approved=approved, foreign_commits=foreign,
            failed_checks=checks["failed"], auto_merge=bool(pr["autoMergeRequest"]),
            merge_state=pr["mergeStateStatus"], node_id=pr["id"],
        )
        if bucket == "red":
            entry["next"] = FIX_SKILL[bot]
        return entry

    # --- writes -------------------------------------------------------------

    def approve(self, repo: str, entry: dict) -> None:
        if entry["approved"]:
            return
        body = json.dumps({"event": "APPROVE", "commit_id": entry["head"]})
        gh("api", "-X", "POST", f"repos/{repo}/pulls/{entry['number']}/reviews", "--input", "-",
           stdin=body)
        entry["approved"] = True
        entry["actions"].append("approved")

    def merge(self, repo: str, entry: dict, methods: list[str]) -> None:
        number, error = str(entry["number"]), "no merge method is allowed"
        for method in methods:
            try:
                gh("pr", "merge", number, "--repo", repo, f"--{method}",
                   "--match-head-commit", entry["head"])
            except GhError as exc:
                error = str(exc)
                if "not allowed" in error.lower():
                    continue
                break
            state = json.loads(gh("pr", "view", number, "--repo", repo, "--json", "state"))
            if state["state"] == "MERGED":
                entry.update(bucket="merged", reason=f"{method}, {entry['reason']}")
                entry["actions"].append(f"merged ({method})")
            else:
                entry.update(bucket="queued", reason="added to the merge queue")
                entry["actions"].append("queued")
            return
        entry.update(bucket="blocked", reason=f"merge refused: {error}")

    def auto_merge(self, repo: str, entry: dict, methods: list[str]) -> None:
        """Enable auto-merge through the API.

        `gh pr merge --auto` merges at once when no required check holds the PR,
        even with CI still running. This mutation refuses instead.
        """
        if entry["auto_merge"]:
            entry.update(bucket="auto_merge", reason="auto-merge already on; " + entry["reason"])
            return
        if entry["merge_state"] != "BLOCKED" or not methods:
            entry["reason"] += " (nothing holds the merge, so auto-merge is off: run land again)"
            return
        try:
            gh("api", "graphql", "-f", f"query={AUTO_MERGE}", "-f", f"id={entry['node_id']}",
               "-f", f"method={methods[0].upper()}", "-f", f"oid={entry['head']}")
        except GhError as exc:
            entry["reason"] += f" (auto-merge unavailable: {exc})"
            return
        entry["actions"].append("auto-merge on")
        entry.update(bucket="auto_merge", reason="auto-merge on; " + entry["reason"])

    def rebase(self, repo: str, entry: dict) -> None:
        number = entry["number"]
        if entry["foreign_commits"]:
            entry["reason"] += "; not rebased, it would wipe commits by others"
            return
        if entry["bot"] == "dependabot":
            data = json.loads(
                gh("pr", "view", str(number), "--repo", repo, "--json", "comments,commits")
            )
            asked = [c["createdAt"] for c in data["comments"]
                     if c["body"].strip() == "@dependabot rebase"]
            pushed = max((c["committedDate"] for c in data["commits"]), default="")
            if asked and max(asked) > pushed:
                entry["reason"] += "; rebase already requested"
                return
            gh("pr", "comment", str(number), "--repo", repo, "--body", "@dependabot rebase")
        else:
            body = json.loads(gh("api", f"repos/{repo}/pulls/{number}"))["body"] or ""
            box = RENOVATE_BOX.search(body)
            if not box:
                entry["reason"] += "; no Renovate rebase checkbox in the description"
                return
            if box.group(1) != " ":
                entry["reason"] += "; rebase already requested"
                return
            body = body[: box.start(1)] + "x" + body[box.end(1):]
            gh("api", "-X", "PATCH", f"repos/{repo}/pulls/{number}", "--input", "-",
               stdin=json.dumps({"body": body}))
        entry["actions"].append("rebase requested")
        entry["reason"] += "; rebase requested"

    def settle(self, repo: str, listed: dict, actions: list[str]) -> dict:
        """Inspect again after an approval, giving GitHub time to unblock the PR."""
        for attempt in range(4):
            entry = self.inspect(repo, listed)
            entry["actions"] = actions
            if entry["bucket"] != "blocked" or attempt == 3:
                return entry
            time.sleep(3)
        return entry

    def land_one(self, repo: str, listed: dict, entry: dict, methods: list[str]) -> dict:
        if entry["bucket"] in ("ready", "pending", "red", "behind"):
            self.approve(repo, entry)
        if entry["bucket"] in ("ready", "pending"):
            # Earlier merges in this repo and our approval both change the merge state.
            entry = self.settle(repo, listed, entry["actions"])
        if entry["bucket"] == "ready":
            if entry["merge_state"] in MERGEABLE_NOW:
                self.merge(repo, entry, methods)
            else:
                entry.update(bucket="blocked", reason="branch protection still blocks it")
        elif entry["bucket"] == "pending":
            self.auto_merge(repo, entry, methods)
        if entry["bucket"] in ("conflict", "behind"):
            self.rebase(repo, entry)
        return entry

    def run_repo(self, repo: str) -> dict:
        result = {"repo": repo, "prs": [], "human_prs": 0}
        try:
            listed = json.loads(
                gh("pr", "list", "--repo", repo, "--state", "open", "--limit", "10000",
                   "--json", "number,title,url,author,headRefName,isDraft")
            )
            bots = []
            for pr in listed:
                login = ((pr.get("author") or {}).get("login") or "")
                if (BOT_LOGIN_RE.search(login) or login.lower() in self.confirmed
                        or pr["headRefName"].startswith(BOT_BRANCH_PREFIXES)):
                    bots.append(pr)
                else:
                    result["human_prs"] += 1
            if self.args.pr:
                bots = [pr for pr in bots if pr["number"] in self.args.pr]
            bots.sort(key=lambda pr: pr["number"])
            with ThreadPoolExecutor(6) as pool:
                entries = list(pool.map(lambda pr: self.inspect(repo, pr), bots))
            methods: list[str] = []
            if not self.dry_run and entries:
                allowed = json.loads(
                    gh("repo", "view", repo, "--json",
                       "squashMergeAllowed,mergeCommitAllowed,rebaseMergeAllowed")
                )
                methods = [
                    method for method, key in (("squash", "squashMergeAllowed"),
                                               ("merge", "mergeCommitAllowed"),
                                               ("rebase", "rebaseMergeAllowed")) if allowed[key]
                ]
        except (GhError, json.JSONDecodeError) as exc:
            return {**result, "error": str(exc)}

        for pr, entry in zip(bots, entries):
            if not self.dry_run:
                before = entry
                try:
                    entry = self.land_one(repo, pr, entry, methods)
                except (GhError, json.JSONDecodeError) as exc:
                    entry = {**before, "bucket": "error", "reason": str(exc)}
                log(f"{repo}#{entry['number']}: {entry['bucket']} ({entry['reason']})")
            entry.pop("node_id", None)
            result["prs"].append(entry)
        return result


# --- command line -----------------------------------------------------------


def cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def print_results(results: list[dict]) -> None:
    for result in results:
        tally = Counter(pr["bucket"] for pr in result["prs"])
        summary = ", ".join(f"{n} {bucket}" for bucket, n in tally.most_common())
        print(f"### {result['repo']}: {result.get('error') or summary or 'no bot PRs'}")
        if result["prs"]:
            print("| PR | Result | Detail |\n|----|--------|--------|")
        for pr in result["prs"]:
            detail = pr["reason"]
            if pr["actions"]:
                detail += f" [{', '.join(pr['actions'])}]"
            if pr.get("next"):
                detail += f" -> {pr['next']}"
            if pr["bucket"] == "review":
                detail += f" (head {pr['head'][:12]})"
            title = cell(pr["title"]).replace("[", "(").replace("]", ")")
            print(f"| [#{pr['number']} {title}]({pr['url']}) | {pr['bucket']} | {cell(detail)} |")
        if result["human_prs"]:
            print(f"Human PRs left alone: {result['human_prs']}")
        print()


def parse_reviewed(values: list[str]) -> dict[int, str]:
    reviewed = {}
    for value in values:
        match = re.fullmatch(r"(\d+)@([0-9a-f]{7,40})", value)
        if not match:
            raise ValueError(f"--reviewed expects NUMBER@HEAD_SHA, got {value!r}")
        reviewed[int(match.group(1))] = match.group(2)
    return reviewed


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=("plan", "land"))
    parser.add_argument("repos", nargs="*", metavar="owner/repo")
    parser.add_argument("--scan", metavar="FILE",
                        help="add every repo with bot PRs from a scan_repos.py JSON file")
    parser.add_argument("--pr", action="append", type=int, default=[], metavar="N",
                        help="only this PR (repeatable, one repo)")
    parser.add_argument("--reviewed", action="append", default=[], metavar="N@SHA",
                        help="accept the files and commits of PR N at this exact head, after "
                             "they were read (repeatable, one repo)")
    parser.add_argument("--confirm-author", action="append", default=[], metavar="LOGIN",
                        help="treat this login as a verified bot, after the user confirmed it")
    parser.add_argument("--jobs", type=int, default=4, help="repos in parallel (default 4)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of the tables")
    parser.add_argument("--out", metavar="FILE", help="write JSON, updated after each repo")
    args = parser.parse_args()

    try:
        args.reviewed = parse_reviewed(args.reviewed)
        repos = list(args.repos)
        if args.scan:
            with open(args.scan, encoding="utf-8") as handle:
                scan = json.load(handle)
            repos += [r["repo"] for r in scan["repos"] if r.get("bucket") == "bot_prs"]
        repos = list(dict.fromkeys(repos))
        for repo in repos:
            if not REPO_RE.match(repo):
                raise ValueError(f"not an owner/repo: {repo!r}")
        if not repos and not args.scan:
            raise ValueError("name at least one owner/repo, or pass --scan")
        if (args.pr or args.reviewed) and len(repos) != 1:
            raise ValueError("--pr and --reviewed need exactly one repo")
        viewer = gh("api", "user", "--jq", ".login").strip()
    except (GhError, ValueError, OSError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    sweep = Sweep(args, viewer)
    done: dict[str, dict] = {}
    lock = threading.Lock()

    def work(repo: str) -> None:
        result = sweep.run_repo(repo)
        with lock:
            done[repo] = result
            if args.out:
                with open(args.out, "w", encoding="utf-8") as handle:
                    json.dump([done[r] for r in repos if r in done], handle, indent=2)

    with ThreadPoolExecutor(max(1, args.jobs)) as pool:
        list(pool.map(work, repos))
    results = [done[repo] for repo in repos]
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        print_results(results)
    failed = any(
        r.get("error") or any(pr["bucket"] == "error" for pr in r["prs"]) for r in results
    )
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

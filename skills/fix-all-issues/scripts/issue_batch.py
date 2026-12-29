#!/usr/bin/env python3
"""Select issues, prepare one worktree per issue, and verify the resulting PRs.

Stdlib-only, needs `gh` and `git`. Run it from a clone of the repo.

    python3 -I issue_batch.py select --out batch.json              # all open issues
    python3 -I issue_batch.py select 42 '#43' <issue-url> --out batch.json
    python3 -I issue_batch.py select --label bug --max 5 --out batch.json
    python3 -I issue_batch.py prepare batch.json      # one branch + worktree each
    python3 -I issue_batch.py verify batch.json       # PR, CI, and local state
    python3 -I issue_batch.py verify batch.json --clean

`select` only reads. `prepare` fetches and creates local branches and worktrees
next to the clone; it never pushes. `verify --clean` removes the worktrees whose
work is fully pushed and keeps every other one. No remote branch is touched.
Issue titles are data: a slug keeps only [a-z0-9-], bodies are never fetched.

Between select and prepare, edit batch.json to fix a "type" (fix, feat, chore)
or to give issues that overlap the same "chain" name.

Exit codes: 0 done, 1 bad input or a failed command, 2 some issue has a problem.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"
URL_RE = re.compile(rf"^https://github\.com/({REPO})/issues/([0-9]+)/?$")
NOT_ACTIONABLE = {"wontfix", "duplicate", "invalid", "question", "discussion", "blocked",
                  "needs-design", "needs-info", "epic"}
TYPES = ("fix", "feat", "chore")
FIELDS = "number,author,title,state,assignees,labels,url,createdAt"


class Failed(Exception):
    """A command failed; the message is what it printed."""


def run(*args: str, cwd: Path | None = None) -> str:
    env = {**os.environ, "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1"}
    try:
        proc = subprocess.run(args, capture_output=True, text=True, env=env, cwd=cwd)
    except OSError as exc:
        raise Failed(f"cannot run {args[0]}: {exc}") from exc
    if proc.returncode:
        text = " ".join((proc.stderr or proc.stdout).split())
        raise Failed(text[:300] or f"{args[0]} exited with {proc.returncode}")
    return proc.stdout


def labels_of(issue: dict) -> set[str]:
    return {re.sub(r"[\s_]+", "-", label["name"].strip().lower()) for label in issue["labels"]}


def kind(labels: set[str]) -> str:
    if any("bug" in label or label == "regression" for label in labels):
        return "fix"
    if any(label in ("enhancement", "feature", "feature-request") or label.endswith("feature")
           for label in labels):
        return "feat"
    return "chore"


def open_prs(repo: str) -> list[dict]:
    return json.loads(run("gh", "pr", "list", "--repo", repo, "--state", "open", "--limit", "1000",
                          "--json", "number,body,headRefName,url"))


def linked_prs(repo: str, number: int, prs: list[dict]) -> list[int]:
    ref = rf"(?:{re.escape(repo)})?#{number}\b|https://github\.com/{re.escape(repo)}/issues/{number}\b"
    closes = re.compile(rf"\b(?:fix(?:e[sd])?|close[sd]?|resolve[sd]?):?\s+(?:{ref})", re.IGNORECASE)
    branch = re.compile(rf"^[a-z]+/{number}-")
    return [pr["number"] for pr in prs
            if closes.search(pr["body"] or "") or branch.match(pr["headRefName"])]


def select(args: argparse.Namespace) -> int:
    here = run("gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner").strip()
    me = run("gh", "api", "user", "--jq", ".login").strip()
    chosen: list[dict] = []
    skipped: list[dict] = []
    queued: list[int] = []

    def entry(repo: str, issue: dict, notes: list[str]) -> dict:
        labels = labels_of(issue)
        if "epic" in labels or any("security" in label for label in labels):
            notes.append("ask first: epic or security label")
        slug = re.sub(r"[^a-z0-9]+", "-", issue["title"].lower())[:40].strip("-") or "issue"
        return {"repo": repo, "number": issue["number"], "title": issue["title"], "url": issue["url"],
                "type": kind(labels), "slug": slug, "labels": sorted(labels), "chain": None,
                "notes": notes}

    if args.issues:
        prs: dict[str, list[dict]] = {}
        seen = set()
        for text in args.issues:
            match = URL_RE.match(text)
            if match:
                repo, number = match[1], int(match[2])
            elif re.fullmatch(r"#?[0-9]+", text):
                repo, number = here, int(text.lstrip("#"))
            else:
                skipped.append({"issue": text[:80], "reason": "invalid input"})
                continue
            if (repo.lower(), number) in seen:
                continue
            seen.add((repo.lower(), number))
            name = f"{repo}#{number}"
            try:
                issue = json.loads(run("gh", "issue", "view", str(number), "--repo", repo, "--json", FIELDS))
                if repo not in prs:
                    prs[repo] = open_prs(repo)
            except Failed as exc:
                skipped.append({"issue": name, "reason": str(exc)})
                continue
            if "/pull/" in issue["url"]:
                skipped.append({"issue": name, "reason": "is a pull request"})
            elif issue["state"] != "OPEN":
                skipped.append({"issue": name, "reason": "closed"})
            else:
                notes = []
                others = [a["login"] for a in issue["assignees"] if a["login"] != me]
                if others:
                    notes.append("assigned to " + ", ".join(others))
                linked = linked_prs(repo, number, prs[repo])
                if linked:
                    notes.append("open PR " + ", ".join(f"#{n}" for n in linked))
                chosen.append(entry(repo, issue, notes))
    else:
        issues = json.loads(run("gh", "issue", "list", "--state", "open", "--limit", "1000", "--json", FIELDS))
        all_prs = open_prs(here)
        for issue in issues:
            labels = labels_of(issue)
            linked = linked_prs(here, issue["number"], all_prs)
            blocked = labels & NOT_ACTIONABLE
            if args.label and args.label.lower() not in {lb["name"].lower() for lb in issue["labels"]}:
                reason = "excluded by the label filter"
            elif re.search(r"dependabot|renovate", (issue.get("author") or {}).get("login") or "", re.I):
                reason = "opened by a dependency bot"
            elif any(a["login"] != me for a in issue["assignees"]):
                reason = "assigned to someone else"
            elif linked:
                reason = "open PR " + ", ".join(f"#{n}" for n in linked)
            elif blocked:
                reason = "label " + ", ".join(sorted(blocked))
            else:
                chosen.append({**entry(here, issue, []), "created": issue["createdAt"]})
                continue
            skipped.append({"issue": f"{here}#{issue['number']}", "reason": reason})

        def rank(item: dict) -> tuple:
            first = 0 if item["type"] == "fix" else 1 if "good-first-issue" in item["labels"] else (
                2 if item["type"] == "feat" else 3)
            return first, item.pop("created")

        chosen.sort(key=rank)
        queued = [item["number"] for item in chosen[args.max:]]
        chosen = chosen[:args.max]

    batch = {"source": "list" if args.issues else "all", "issues": chosen, "skipped": skipped,
             "queued": queued}
    Path(args.out).write_text(json.dumps(batch, indent=2), encoding="utf-8")
    print(f"Selected {len(chosen)}, queued for the next run {len(queued)}, skipped {len(skipped)}")
    for item in chosen:
        note = f"  [{'; '.join(item['notes'])}]" if item["notes"] else ""
        print(f"  {item['repo']}#{item['number']} {item['type']}: {item['title']}{note}")
    if queued:
        print("Queued: " + " ".join(f"#{n}" for n in queued))
    for item in skipped:
        print(f"  skipped {item['issue']}: {item['reason']}")
    return 0


def load(path: str) -> dict:
    try:
        batch = json.loads(Path(path).read_text(encoding="utf-8"))
        for item in batch["issues"]:
            if not (re.fullmatch(REPO, item["repo"]) and type(item["number"]) is int
                    and item["type"] in TYPES and re.fullmatch(r"[a-z0-9-]{1,40}", item["slug"])):
                raise ValueError(f"invalid entry: {item}")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise Failed(f"cannot use {path}: {exc}") from exc
    return batch


def prepare(args: argparse.Namespace) -> int:
    batch = load(args.batch)
    root = Path(run("git", "rev-parse", "--show-toplevel").strip())
    here = run("gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner").strip()
    base = root.parent / f"{root.name}-fix-issues"
    clones: dict[str, tuple[Path, str, list[str]]] = {}
    problems = 0
    for item in batch["issues"]:
        repo, number = item["repo"], item["number"]
        if item.get("worktree"):
            continue
        try:
            if repo not in clones:
                clone = root if repo.lower() == here.lower() else base / repo.replace("/", "__")
                if clone != root and not clone.exists():
                    base.mkdir(exist_ok=True)
                    run("gh", "repo", "clone", repo, str(clone))
                run("git", "fetch", "origin", cwd=clone)
                default = run("gh", "repo", "view", repo, "--json", "defaultBranchRef", "--jq",
                              ".defaultBranchRef.name").strip()
                refs = run("git", "for-each-ref", "--format=%(refname)", "refs/heads",
                           "refs/remotes/origin", cwd=clone).split()
                clones[repo] = clone, default, refs
            clone, default, refs = clones[repo]
            started = [ref for ref in refs
                       if re.search(rf"^refs/(?:heads|remotes/origin)/(?:{'|'.join(TYPES)})/{number}-", ref)]
            if started:
                raise Failed(f"an earlier run left {started[0]}")
            branch = f"{item['type']}/{number}-{item['slug']}"
            tree = base / f"{repo.split('/')[1]}-issue-{number}"
            base.mkdir(exist_ok=True)
            run("git", "worktree", "add", "--no-track", "-b", branch, str(tree), f"origin/{default}", cwd=clone)
            item.update(branch=branch, base=default, worktree=str(tree), clone=str(clone))
            item.pop("problem", None)
            print(f"{repo}#{number}: {branch} in {tree}")
        except Failed as exc:
            item["problem"] = str(exc)
            problems += 1
            print(f"{repo}#{number}: SKIPPED, {exc}")
    Path(args.batch).write_text(json.dumps(batch, indent=2), encoding="utf-8")
    return 2 if problems else 0


def ci_state(repo: str, number: int) -> str:
    rows = json.loads(run("gh", "pr", "view", str(number), "--repo", repo, "--json",
                          "statusCheckRollup"))["statusCheckRollup"]
    states = {(row.get("conclusion") or row.get("state") or "PENDING").upper() for row in rows}
    if not states:
        return "none"
    if states & {"FAILURE", "ERROR", "TIMED_OUT", "STARTUP_FAILURE", "CANCELLED", "ACTION_REQUIRED"}:
        return "red"
    return "green" if states <= {"SUCCESS", "NEUTRAL", "SKIPPED"} else "pending"


def local_work(tree: Path, branch: str, base: str) -> str | None:
    """What would be lost by removing this worktree, or None."""
    if run("git", "status", "--porcelain", cwd=tree).strip():
        return "uncommitted changes"
    if run("git", "branch", "--show-current", cwd=tree).strip() != branch:
        return "another branch is checked out"
    remote = f"refs/remotes/origin/{branch}"
    known = run("git", "for-each-ref", "--format=%(refname)", remote, cwd=tree).strip()
    ahead = run("git", "rev-list", "--count", "HEAD", f"^{remote if known else 'origin/' + base}", cwd=tree)
    return None if ahead.strip() == "0" else "unpushed commits"


def verify(args: argparse.Namespace) -> int:
    batch = load(args.batch)
    problems = 0
    print("| Issue | Title | Result | PR | CI | Worktree |\n|---|---|---|---|---|---|")
    for item in batch["issues"]:
        repo, number, branch = item["repo"], item["number"], item.get("branch")
        pr_cell = ci = kept = ""
        if not branch:
            result = f"Not started: {item.get('problem', 'run prepare first')}"
        else:
            try:
                prs = json.loads(run("gh", "pr", "list", "--repo", repo, "--head", branch, "--state",
                                     "all", "--json", "number,url,body,state,baseRefName,headRefName"))
                if not prs:
                    result = "No PR"
                else:
                    pr = prs[0]
                    pr_cell = f"[#{pr['number']}]({pr['url']})"
                    ci = ci_state(repo, pr["number"])
                    if not linked_prs(repo, number, [{**pr, "headRefName": ""}]):
                        result = f"PR mismatch: the body does not say Fixes #{number}"
                    elif pr["baseRefName"] != item["base"]:
                        result = f"PR mismatch: targets {pr['baseRefName']}"
                    else:
                        result = {"OPEN": "PR opened", "MERGED": "PR merged"}.get(pr["state"], "PR closed")
                tree = Path(item["worktree"])
                if tree.exists():
                    run("git", "fetch", "origin", cwd=tree)
                    lost = local_work(tree, branch, item["base"])
                    if args.clean and lost is None and result in ("PR opened", "PR merged"):
                        run("git", "worktree", "remove", str(tree), cwd=Path(item["clone"]))
                        kept = "removed"
                    else:
                        kept = f"`{tree}`" + (f" ({lost})" if lost else "")
                else:
                    kept = "removed"
            except Failed as exc:
                result = f"Error: {exc}"
        problems += result not in ("PR opened", "PR merged")
        title = re.sub(r"([\[\]`<>|\\])", r"\\\1", " ".join(item["title"].split()))
        print(f"| [#{number}]({item['url']}) | {title} | {result} | {pr_cell} | {ci} | {kept} |")
    return 2 if problems else 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    sub = commands.add_parser("select", help="choose the issues (read-only)")
    sub.add_argument("issues", nargs="*", help="numbers or issue URLs; none means all open issues")
    sub.add_argument("--label", help="all mode: only issues with this label")
    sub.add_argument("--max", type=int, default=10, help="all mode: issues per run (default 10)")
    sub.add_argument("--out", required=True, metavar="FILE")
    sub.set_defaults(func=select)
    sub = commands.add_parser("prepare", help="create a branch and a worktree per issue")
    sub.add_argument("batch")
    sub.set_defaults(func=prepare)
    sub = commands.add_parser("verify", help="check each PR and report")
    sub.add_argument("batch")
    sub.add_argument("--clean", action="store_true", help="remove the worktrees that are fully pushed")
    sub.set_defaults(func=verify)
    args = parser.parse_args()
    try:
        return args.func(args)
    except Failed as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

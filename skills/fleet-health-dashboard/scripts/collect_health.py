#!/usr/bin/env python3
"""Collect every document of the fleet health dashboard in one command.

Stdlib-only and read-only: every call is a `gh` read. It lists the repos with
scan_repos.py (same folder), then collects per repo: open PRs with their check
status and last activity, Dependabot alerts, default-branch CI, Node pins, and
repo fields. It computes status, reasons, and next actions, and builds the
`repos`, `runs`, and `meta` documents of references/data-model.md.

Usage:
    python3 -I collect_health.py --out health.json
    python3 -I collect_health.py --out health.json --out-dir docs
    python3 -I collect_health.py --previous old.json --out health.json
    python3 -I collect_health.py --owner my-org --visibility public --out health.json
    python3 -I collect_health.py --repo owner/name --json      # no listing

--out writes {"repos": {id: doc}, "runs": {id: doc}, "meta": {"config": doc},
"changes", "fleetActions", "gaps", "failedOwners"}. --out-dir writes one file
per document: repos/<id>.json, run.json, and config.json. --previous takes an
earlier --out file, or the stored `repos` documents as a JSON array or JSON
lines (bare, or as {"id", "data"} rows), and fills "changes".

A failing probe leaves its cell null (ci: "unknown") with a note and never stops
the run. No PR title, body, branch name, or advisory text is stored.
Exit codes: 0 success, 1 nothing usable was collected (auth, missing scope, or
every repo failed); no file is written then.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

# python3 -I leaves the script's own folder out of the import path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan_repos  # noqa: E402
from scan_repos import GhError, denied, gh, json_lines  # noqa: E402

BATCH = 10  # repos per GraphQL request
PR_PAGE = 50
RED = {"failure", "timed_out", "startup_failure"}
NO_VERDICT = {"cancelled", "skipped", "stale", "neutral", "action_required", None}
PROBE_ERRORS = (GhError, ValueError, KeyError, TypeError, AttributeError)

PR_FIELDS = """
  pageInfo { hasNextPage endCursor }
  nodes {
    number isDraft updatedAt headRefName mergeable
    author { __typename login }
    assignees { totalCount }
    reviewRequests { totalCount }
    latestReviews(first: 10) { nodes { author { login } } }
    commits(last: 1) { nodes { commit { statusCheckRollup { state } } } }
  }"""
REPO_FIELDS = f"""
  isPrivate pushedAt
  primaryLanguage {{ name }}
  defaultBranchRef {{ name }}
  issues(states: OPEN) {{ totalCount }}
  workflows: object(expression: "HEAD:.github/workflows") {{ ... on Tree {{ entries {{ name }} }} }}
  pullRequests(states: OPEN, first: {PR_PAGE}) {{ {PR_FIELDS} }}"""


def failure(exc: Exception) -> str:
    """A short note. Raw messages carry request ids and may quote repo text."""
    text = str(exc)
    if "rate limit" in text.lower():
        return "failed: rate limited"
    status = re.search(r"HTTP \d{3}", text)
    if status:
        return f"failed: {status[0]}"
    return "failed: gh error" if isinstance(exc, GhError) else "failed: unexpected response"


def graphql(query: str, **variables: str) -> dict:
    args = [part for key, value in variables.items() for part in ("-f", f"{key}={value}")]
    return json.loads(gh("api", "graphql", "-f", f"query={query}", *args))["data"]


def fetch_health(repos: list[str]) -> dict[str, dict]:
    """GraphQL fields per repo, or {"error"}. A failing batch is split until
    only the repos that really fail are left."""
    parts = []
    for i, repo in enumerate(repos):
        owner, name = repo.split("/", 1)
        parts.append(f"r{i}: repository(owner: {json.dumps(owner)}, name: {json.dumps(name)}) "
                     f"{{ {REPO_FIELDS} }}")
    try:
        data = graphql("query { " + "\n".join(parts) + " }")
        result = {repo: data[f"r{i}"] or {"error": "failed: repository not found"}
                  for i, repo in enumerate(repos)}
    except PROBE_ERRORS as exc:
        # Splitting a throttled batch would only send more requests.
        if len(repos) == 1 or "rate limit" in str(exc).lower():
            return {repo: {"error": failure(exc)} for repo in repos}
        half = len(repos) // 2
        return {**fetch_health(repos[:half]), **fetch_health(repos[half:])}
    for repo, row in result.items():
        if "error" in row:
            continue
        try:
            row["prs"] = all_prs(repo, row["pullRequests"])
        except PROBE_ERRORS as exc:
            result[repo] = {"error": failure(exc)}
    return result


def all_prs(repo: str, page: dict) -> list[dict]:
    owner, name = repo.split("/", 1)
    query = ("query($owner: String!, $name: String!, $after: String!) { "
             "repository(owner: $owner, name: $name) { pullRequests(states: OPEN, "
             f"first: {PR_PAGE}, after: $after) {{ {PR_FIELDS} }} }} }}")
    prs = list(page["nodes"])
    while page["pageInfo"]["hasNextPage"]:
        page = graphql(query, owner=owner, name=name,
                       after=page["pageInfo"]["endCursor"])["repository"]["pullRequests"]
        prs += page["nodes"]
    return prs


def check_state(pr: dict) -> str:
    commits = pr["commits"]["nodes"]
    rollup = commits[0]["commit"]["statusCheckRollup"] if commits else None
    state = (rollup or {}).get("state")
    return {"SUCCESS": "green", "FAILURE": "red", "ERROR": "red"}.get(state, "pending")


def pr_signals(repo: str, prs: list[dict], me: str, cutoff: datetime) -> dict:
    bots = {"total": 0, "green": 0, "red": 0, "pending": 0, "conflicting": 0}
    apps = set()
    unassigned = stale = stale_humans = 0
    for pr in prs:
        author = pr["author"] or {}
        login = (author.get("login") or "").lower()
        bot = scan_repos.is_bot_pr(pr)
        if bot:
            bots["total"] += 1
            bots[check_state(pr)] += 1
            bots["conflicting"] += pr["mergeable"] == "CONFLICTING"
            apps.add(login.replace("[bot]", ""))
        if pr["isDraft"]:
            continue
        reviewers = {((r["author"] or {}).get("login") or "").lower()
                     for r in pr["latestReviews"]["nodes"]}
        if not (bot or author.get("__typename") == "Bot" or login == me.lower()
                or pr["assignees"]["totalCount"] or pr["reviewRequests"]["totalCount"]
                or reviewers - {login}):
            unassigned += 1
        if datetime.fromisoformat(pr["updatedAt"].replace("Z", "+00:00")) < cutoff:
            stale += 1
            stale_humans += not bot
    url = f"https://github.com/{repo}/pulls"
    if len(apps) == 1 and apps <= {"dependabot", "renovate"}:
        url += f"?q=is%3Apr+is%3Aopen+author%3Aapp%2F{apps.pop()}"
    return {"botPrs": {**bots, "url": url}, "unassignedPrs": unassigned, "stalePrs": stale,
            "stale_humans": stale_humans}


def alert_signals(repo: str) -> tuple[dict | None, str | None, str | None]:
    """(counts by severity, why they are missing, URL of the worst alert)."""
    try:
        found = scan_repos.probe_alerts(repo, argparse.Namespace(severity="low"))
    except PROBE_ERRORS as exc:
        return None, failure(exc), None
    if found["bucket"] in ("disabled", "no_access"):
        return None, "disabled" if found["bucket"] == "disabled" else "no access", None
    counts = dict.fromkeys(reversed(scan_repos.SEVERITIES), 0)
    for group in found["alerts"]:
        for alert in (group, *group["also"]):
            counts[alert["severity"]] += 1
    worst = found["alerts"][0]["number"] if found["alerts"] else None
    url = f"https://github.com/{repo}/security/dependabot/{int(worst)}" if worst else None
    return counts, None, url


def ci_signals(repo: str, health: dict) -> tuple[dict, str | None]:
    """State of the default branch from the latest verdict of each workflow."""
    none = {"state": "none", "url": None, "since": None}
    unknown = {**none, "state": "unknown"}
    if "error" in health:
        return unknown, "failed: default branch unknown"
    if not health["defaultBranchRef"]:
        return none, None  # empty repo
    branch = quote(health["defaultBranchRef"]["name"], safe="")
    try:
        runs = json_lines(gh(
            "api", f"repos/{repo}/actions/runs?branch={branch}&status=completed&per_page=100",
            "--jq", ".workflow_runs[] | {id, path, event, conclusion, created_at}",
        ))
    except PROBE_ERRORS as exc:
        return unknown, "no access" if isinstance(exc, GhError) and denied(exc) else failure(exc)
    present = {f".github/workflows/{entry['name']}"
               for entry in (health["workflows"] or {}).get("entries") or []}
    by_workflow: dict[str, list[dict]] = {}
    for run in runs:  # newest first
        path = (run["path"] or "").split("@")[0]
        # A fork's PR branch can share the default branch's name. A deleted
        # workflow can never turn green again. Dependabot's own update jobs say
        # nothing about the branch.
        if (run["event"] in ("pull_request", "pull_request_target")
                or (path.startswith(".github/workflows/") and path not in present)
                or path.startswith("dynamic/dependabot")):
            continue
        by_workflow.setdefault(path, []).append(run)
    if not by_workflow:
        return none, None
    red = []
    for history in by_workflow.values():
        streak = []
        for run in history:
            if run["conclusion"] in RED:
                streak.append(run)
            elif run["conclusion"] not in NO_VERDICT:
                break
        if streak:
            red.append((streak[0], streak[-1]["created_at"]))
    if not red:
        return {**none, "state": "green"}, None
    latest = max((run for run, _ in red), key=lambda run: run["created_at"])
    return {"state": "red", "url": f"https://github.com/{repo}/actions/runs/{int(latest['id'])}",
            "since": min(since for _, since in red)}, None


def version_text(value: str) -> str:
    """Only the version part of a pin: the rest is text from the repo."""
    if re.fullmatch(r"[\dvxX.*^~<>=|, -]+", value):
        return value.strip()
    match = (re.search(r"node(?:js)?[\s:=\"'v]*(\d+(?:\.\d+)*)", value, re.IGNORECASE)
             or re.search(r"(\d+(?:\.\d+)*)", value))
    return match[1] if match else "unreadable"


def node_signals(repo: str, lts: int | None) -> tuple[dict | None, str | None]:
    if lts is None:
        return None, "failed: current LTS unknown, pass --lts"
    try:
        found = scan_repos.probe_node(repo, argparse.Namespace(target=lts))
    except PROBE_ERRORS as exc:
        return None, failure(exc)
    if found["bucket"] in ("no_pin", "not_node"):
        return None, None
    behind = found["bucket"] in ("eligible", "engines_forbid")
    pins = found["pins"]
    if found["bucket"] == "engines_forbid" or not pins:
        value = found["engines"]
    else:
        value = next((p["value"] for p in pins if p["behind"]), pins[0]["value"])
    return {"pinned": version_text(value), "lts": str(lts), "behind": behind}, None


def current_lts() -> int | None:
    """Newest Node major that has entered LTS, from the Node.js release schedule."""
    try:
        schedule = json.loads(gh("api", "repos/nodejs/Release/contents/schedule.json",
                                 "-H", "Accept: application/vnd.github.raw"))
        today = date.today().isoformat()
        return max(int(name[1:]) for name, row in schedule.items()
                   if re.fullmatch(r"v\d+", name) and row.get("lts", "9") <= today)
    except PROBE_ERRORS:
        return None


def plural(count: int, noun: str) -> str:
    return f"{count} {noun}" + ("" if count == 1 else "s")


def judge(doc: dict, stale_humans: int, alert_url: str | None) -> None:
    """Fill status, reasons, and actions from the collected signals."""
    repo, alerts, bots = doc["repo"], doc["alerts"] or {}, doc["botPrs"] or {}
    red, yellow, actions = [], [], []
    for level in ("critical", "high"):
        if alerts.get(level):
            red.append(plural(alerts[level], f"{level} alert"))
    if red:
        actions.append(f"/fix-dependabot-alert {alert_url}")
    if doc["ci"]["state"] == "red":
        red.append("default branch red")
        actions.append(f"/fix-failing-ci {doc['ci']['url']}")
    if bots.get("red"):
        red.append(plural(bots["red"], "red bot PR"))
    if bots.get("total"):
        actions.append(f"/sweep-dependency-prs {repo}")
    if doc["unassignedPrs"]:
        yellow.append(plural(doc["unassignedPrs"], "unassigned PR"))
        actions.append(f"/claim-unassigned-prs {repo}")
    if doc["stalePrs"]:
        yellow.append(plural(doc["stalePrs"], "stale PR"))
        if stale_humans:  # the nudge skill leaves bot PRs out
            actions.append("/nudge-stale-prs")
    if alerts.get("medium"):
        yellow.append(plural(alerts["medium"], "moderate alert"))
    if (doc["node"] or {}).get("behind"):
        yellow.append(f"Node behind {doc['node']['lts']}")
        actions.append("/upgrade-node-version")
    # A repo that could not be checked must not read as healthy.
    failed = [label for label, key in (("PRs", "prsNote"), ("alerts", "alertsNote"),
                                       ("CI", "ciNote"), ("Node", "nodeNote"))
              if (doc[key] or "").startswith("failed")]
    if failed:
        yellow.append("could not check " + ", ".join(failed))
    doc["status"] = "red" if red else "yellow" if yellow else "green"
    doc["reasons"] = red + yellow
    doc["actions"] = actions


def build_doc(row: dict, health: dict, lts: int | None, me: str, cutoff: datetime, at: str) -> dict:
    repo = row["repo"]
    alerts, alerts_note, alert_url = alert_signals(repo)
    ci, ci_note = ci_signals(repo, health)
    node, node_note = node_signals(repo, lts)
    error = health.get("error")
    prs = {"botPrs": None, "unassignedPrs": None, "stalePrs": None, "stale_humans": 0}
    if not error:
        prs = pr_signals(repo, health["prs"], me, cutoff)
    stale_humans = prs.pop("stale_humans")
    doc = {
        "repo": repo,
        "org": repo.split("/", 1)[0],
        "source": row["source"].replace("_", "-"),
        "private": row["visibility"] != "public",
        "language": (health.get("primaryLanguage") or {}).get("name"),
        "pushedAt": health.get("pushedAt"),
        "openIssues": None if error else health["issues"]["totalCount"],
        **prs,
        "prsNote": error,
        "alerts": alerts, "alertsNote": alerts_note,
        "ci": ci, "ciNote": ci_note,
        "node": node, "nodeNote": node_note,
    }
    judge(doc, stale_humans, alert_url)
    doc["updatedAt"] = at
    return doc


def load_previous(path: str) -> dict[str, dict]:
    """Repo documents of an earlier run, keyed by lowercase owner/repo."""
    text = Path(path).read_text(encoding="utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = json_lines(text)
    if isinstance(data, dict):
        data = list(data["repos"].values()) if isinstance(data.get("repos"), dict) else [data]
    rows = [row.get("data", row) for row in data]
    if not all(isinstance(row.get("repo"), str) for row in rows):
        raise ValueError("expected an earlier --out file or `repos` documents")
    return {row["repo"].lower(): row for row in rows}


def compare(old: dict[str, dict], docs: list[dict], args: argparse.Namespace,
            failed_owners: dict) -> dict:
    new = {doc["repo"].lower(): doc for doc in docs}
    unlisted = {owner.lower() for owner in failed_owners}

    def in_scope(row: dict) -> bool:
        # Missing from a filtered or failed listing is not the same as gone.
        repo = row["repo"]
        if args.repo or repo.split("/", 1)[0].lower() in unlisted:
            return False
        if (args.owner and not scan_repos.matches(repo, args.owner)) or scan_repos.matches(
                repo, args.exclude):
            return False
        return not args.visibility or row.get("private") == (args.visibility != "public")

    def turned(status: str) -> list[str]:
        return [doc["repo"] for key, doc in new.items()
                if doc["status"] == status and key in old and old[key].get("status") != status]

    opened = closed = 0
    for key, doc in new.items():
        before = old.get(key, {}).get("alerts")
        if before is None or doc["alerts"] is None:
            continue
        for level, count in doc["alerts"].items():
            delta = count - before.get(level, 0)
            opened += max(delta, 0)
            closed += max(-delta, 0)
    return {
        "newlyRed": turned("red"), "newlyGreen": turned("green"),
        "added": [doc["repo"] for key, doc in new.items() if key not in old],
        "removed": [row["repo"].replace("/", "__") for key, row in old.items()
                    if key not in new and in_scope(row)],
        "alertsUp": opened, "alertsDown": closed,
    }


def fleet_actions(docs: list[dict]) -> list[str]:
    conditions = (
        ("/sweep-all-dependency-prs", lambda d: (d["botPrs"] or {}).get("total")),
        ("/sweep-all-dependabot-alerts",
         lambda d: d["alerts"] and d["alerts"]["critical"] + d["alerts"]["high"]),
        ("/upgrade-node-across-org", lambda d: (d["node"] or {}).get("behind")),
    )
    return [skill for skill, test in conditions if sum(bool(test(d)) for d in docs) > 1]


def collect(args: argparse.Namespace) -> dict:
    started = time.monotonic()
    now = datetime.now(timezone.utc)
    at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    listing = scan_repos.scan(argparse.Namespace(
        owner=args.owner, exclude=args.exclude, visibility=args.visibility, repo=args.repo,
        include_forks=args.include_forks, include_archived=args.include_archived,
        include_write=False, probe="none", me=args.me, severity=None, days=args.days,
        target=None, include_drafts=False, include_bots=False, skip_bots=False,
    ))
    rows = listing["repos"]
    names = [row["repo"] for row in rows]
    lts = args.lts or current_lts()
    health: dict[str, dict] = {}
    with ThreadPoolExecutor(4) as pool:
        for part in pool.map(fetch_health, (names[i:i + BATCH] for i in range(0, len(names), BATCH))):
            health.update(part)
    cutoff = now - timedelta(days=args.days)
    me = listing["options"]["me"]
    with ThreadPoolExecutor(10) as pool:
        docs = list(pool.map(
            lambda row: build_doc(row, health[row["repo"]], lts, me, cutoff, at), rows))
    if docs and all("error" in row for row in health.values()):
        raise GhError(f"no repo could be read ({health[names[0]]['error']})")

    gaps: dict[str, list[str]] = {}
    for doc in docs:
        for label, key in (("PRs", "prsNote"), ("alerts", "alertsNote"), ("CI", "ciNote"),
                           ("Node", "nodeNote")):
            if doc[key]:
                gaps.setdefault(f"{label}: {doc[key]}", []).append(doc["repo"])
    filters = [f"{key}={value}" for key in ("owner", "exclude", "visibility", "repo")
               for value in ([getattr(args, key)] if isinstance(getattr(args, key), str)
                             else getattr(args, key) or [])]
    filters += [f"include-{kind}" for kind in ("forks", "archived") if getattr(args, f"include_{kind}")]
    run = {
        "at": at, "repos": len(docs),
        **{status: sum(doc["status"] == status for doc in docs)
           for status in ("red", "yellow", "green")},
        "alerts": {level: sum((doc["alerts"] or {}).get(level, 0) for doc in docs)
                   for level in reversed(scan_repos.SEVERITIES)},
        "botPrs": sum((doc["botPrs"] or {}).get("total", 0) for doc in docs),
        "durationSec": round(time.monotonic() - started),
    }
    return {
        "repos": {doc["repo"].replace("/", "__"): doc for doc in docs},
        "runs": {at: run},
        "meta": {"config": {"user": listing["user"], "orgs": list(listing["owned_orgs"]),
                            "filters": ", ".join(filters) or "none", "lastRefresh": at}},
        "changes": (compare(args.previous, docs, args, listing["failed_owners"])
                    if args.previous is not None else None),
        "fleetActions": fleet_actions(docs),
        "gaps": gaps,
        "failedOwners": listing["failed_owners"],
    }


def write_docs(result: dict, folder: Path) -> None:
    repos = folder / "repos"
    repos.mkdir(parents=True, exist_ok=True)
    # Rows of an earlier run would look like repos that still exist.
    for old in repos.glob("*__*.json"):
        if old.stem not in result["repos"]:
            old.unlink()
    files = {repos / f"{key}.json": doc for key, doc in result["repos"].items()}
    files[folder / "run.json"] = next(iter(result["runs"].values()))
    files[folder / "config.json"] = result["meta"]["config"]
    for path, doc in files.items():
        path.write_text(json.dumps(doc, indent=2), encoding="utf-8")


def print_summary(result: dict) -> None:
    run = next(iter(result["runs"].values()))
    docs = list(result["repos"].values())
    kinds = ", ".join(f"{kind} {sum(d['source'] == kind for d in docs)}"
                      for kind in ("personal", "owned-org", "controlled", "named")
                      if any(d["source"] == kind for d in docs))
    print(f"Repos: {run['repos']} ({kinds or 'none'}); red {run['red']}, yellow {run['yellow']}, "
          f"green {run['green']}; {run['durationSec']}s")
    print("Open alerts: " + ", ".join(f"{level} {n}" for level, n in run["alerts"].items())
          + f"; open bot PRs: {run['botPrs']}")
    for owner, error in result["failedOwners"].items():
        print(f"WARNING: could not list {owner}: {error}")
    changes = result["changes"]
    if changes:
        print(f"\nSince the previous run: alerts +{changes['alertsUp']} -{changes['alertsDown']}")
        for key in ("newlyRed", "newlyGreen", "added", "removed"):
            print(f"  {key}: {', '.join(changes[key]) or 'none'}")
    for status, title in (("red", "Needs you"), ("yellow", "Attention")):
        rows = [doc for doc in docs if doc["status"] == status]
        print(f"\n{title}: {len(rows)}")
        for doc in rows:
            print(f"  {doc['repo']}: {', '.join(doc['reasons'])}"
                  + (f" -> {' · '.join(doc['actions'])}" if doc["actions"] else ""))
    if result["fleetActions"]:
        print(f"\nAcross repos: {' · '.join(result['fleetActions'])}")
    if result["gaps"]:
        print("\nProbe gaps:")
        for reason, repos in result["gaps"].items():
            more = f" and {len(repos) - 5} more" if len(repos) > 5 else ""
            print(f"  {reason}: {len(repos)} ({', '.join(repos[:5])}{more})")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--owner", action="append", default=[], metavar="OWNER[/REPO]",
                        help="only this user, org, or repo (repeatable)")
    parser.add_argument("--exclude", action="append", default=[], metavar="OWNER[/REPO]",
                        help="skip this user, org, or repo (repeatable)")
    parser.add_argument("--visibility", choices=("public", "private", "internal"))
    parser.add_argument("--include-forks", action="store_true")
    parser.add_argument("--include-archived", action="store_true")
    parser.add_argument("--repo", action="append", default=[], type=scan_repos.repo_name,
                        metavar="OWNER/REPO", help="only this repo, without listing any (repeatable)")
    parser.add_argument("--days", type=int, default=2,
                        help="a PR is stale after this many days without activity (default: 2)")
    parser.add_argument("--lts", type=scan_repos.major, metavar="VERSION",
                        help="Node LTS to compare with (default: the newest LTS)")
    parser.add_argument("--me", metavar="LOGIN", help="whose PRs never count as unassigned")
    parser.add_argument("--previous", metavar="FILE", help="earlier documents to compare with")
    parser.add_argument("--out", metavar="FILE", help="write all documents to FILE")
    parser.add_argument("--out-dir", metavar="DIR", help="write one JSON file per document")
    parser.add_argument("--json", action="store_true", help="print JSON instead of the summary")
    args = parser.parse_args()
    try:
        # Read first: --previous and --out may be the same file.
        args.previous = load_previous(args.previous) if args.previous else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(f"--previous: {exc}")
    try:
        result = collect(args)
    except GhError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=2), encoding="utf-8")
    if args.out_dir:
        write_docs(result, Path(args.out_dir))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print_summary(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())

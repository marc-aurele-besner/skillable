#!/usr/bin/env python3
"""List every repo the authenticated user owns or controls and probe each one.

Stdlib-only and read-only: every call is a `gh` read. The repo list is the
union of three sources, because GET /user/repos alone misses org repos:

  A. personal repos (gh repo list <user>)
  B. every repo in orgs where the membership is active and role is admin
  C. other repos where the user has admin or maintain (add --include-write
     for push and triage access too)

--probe picks what to look for in every repo. Each probe sorts the repos into
buckets; the first bucket is the one that needs work:

  prs         open Dependabot/Renovate PRs (default)
  alerts      open Dependabot alerts at or above --severity, one row per package
  unassigned  open PRs by others with no assignee, reviewer, or review
  stale       open PRs created more than --days ago and not nudged yet
  actions     GitHub Actions workflow files
  js          package.json and JS lockfiles
  node        Node.js pins behind --target
  cooldown    minimum-release-age settings and dependency bot configs
  none        list the repos only (same as --no-probe)

Usage:
    python3 -I scan_repos.py --out scan.json
    python3 -I scan_repos.py --probe alerts --severity high --out scan.json
    python3 -I scan_repos.py --probe node --target 24 --owner my-org
    python3 -I scan_repos.py --probe stale --days 7 --exclude work-org
    python3 -I scan_repos.py --probe js --repo owner/name   # no listing

Prints a short summary. --out writes the full JSON, --json prints it.
Exit codes: 0 success, 1 the listing failed (auth, missing scope, API error).
A repo whose probe fails is recorded in its bucket and never stops the scan.

Several skills ship a copy of this file. In the Skillable repository, edit the
one in skills/sweep-all-dependency-prs/ and run sync_discoverability.py --fix.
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
from datetime import datetime, timedelta, timezone

REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
BOT_LOGIN_RE = re.compile(r"dependabot|renovate", re.IGNORECASE)
BOT_BRANCH_PREFIXES = ("dependabot/", "renovate/")
LIST_LIMIT = "10000"  # gh paginates up to this, so nothing is cut at 100 or 1000
THROTTLE_WAIT = 60

NUDGE_MARK = "<!-- skillable-nudge-stale-prs -->"
TRIGGER_MARK = "<!-- skillable-nudge-stale-prs-trigger -->"
SEVERITIES = ("low", "medium", "high", "critical")
JS_LOCKFILES = ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb")
RENOVATE_FILES = (
    "renovate.json", "renovate.json5", ".renovaterc", ".renovaterc.json", "renovate-config.js",
    ".github/renovate.json", ".github/renovate.json5",
)
DEPENDABOT_FILES = (".github/dependabot.yml", ".github/dependabot.yaml")
# file -> (tool, key, minutes per unit). Each tool counts in its own unit.
COOLDOWN_KEYS = (
    ("pnpm-workspace.yaml", "pnpm", "minimumReleaseAge", 1),
    (".npmrc", "pnpm", "minimum-release-age", 1),
    (".npmrc", "npm", "min-release-age", 1440),
    (".yarnrc.yml", "yarn", "npmMinimalAgeGate", 1),
    ("bunfig.toml", "bun", "minimumReleaseAge", 1 / 60),
    ("poetry.toml", "poetry", "min-release-age", 1440),
)
DURATION_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*([a-z]*)$", re.IGNORECASE)
UNIT_MINUTES = {"s": 1 / 60, "sec": 1 / 60, "second": 1 / 60, "m": 1, "min": 1, "minute": 1,
                "h": 60, "hour": 60, "d": 1440, "day": 1440, "w": 10080, "week": 10080,
                "month": 43200}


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
        lines = message.splitlines()
        # gh may add a hint after the line that holds the HTTP status.
        raise GhError(next((ln for ln in lines if "(HTTP " in ln), lines[-1])[:300])
    raise GhError("rate limited")


def denied(exc: GhError) -> bool:
    """True for a real 403/404, false for throttling and network errors."""
    text = str(exc)
    return "rate limit" not in text.lower() and ("HTTP 403" in text or "HTTP 404" in text)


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
        access += " or .permissions.push or .permissions.triage"
    return json_lines(
        gh(
            "api", "--paginate",
            "/user/repos?affiliation=collaborator,organization_member&per_page=100", "--jq",
            f".[] | select(({access}) and .disabled != true) | "
            "{repo: .full_name, fork, archived, visibility}",
        )
    )


def one_repo(repo: str) -> dict:
    row = json.loads(gh("api", f"repos/{repo}", "--jq",
                        "{repo: .full_name, fork, archived, visibility}"))
    return {**row, "source": "named"}


# --- probes -----------------------------------------------------------------
# Each probe returns {"bucket": ..., details} for one repo. Text from a repo is
# only matched against fixed patterns, never run.


def is_bot_pr(pr: dict) -> bool:
    login = (pr.get("author") or {}).get("login") or ""
    return bool(BOT_LOGIN_RE.search(login)) or pr["headRefName"].startswith(BOT_BRANCH_PREFIXES)


def open_prs(repo: str, fields: str) -> list[dict]:
    return json.loads(gh("pr", "list", "--repo", repo, "--state", "open",
                         "--limit", LIST_LIMIT, "--json", fields))


def probe_prs(repo: str, args: argparse.Namespace) -> dict:
    bots, drafts, humans = [], [], 0
    for pr in open_prs(repo, "number,author,headRefName,isDraft"):
        if is_bot_pr(pr):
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


def probe_alerts(repo: str, args: argparse.Namespace) -> dict:
    query = (
        ".[] | {number, url: .html_url, severity: .security_advisory.severity, "
        "ghsa: .security_advisory.ghsa_id, cve: .security_advisory.cve_id, "
        "package: .dependency.package.name, ecosystem: .dependency.package.ecosystem, "
        "manifest: .dependency.manifest_path, scope: .dependency.scope, "
        "patched: .security_vulnerability.first_patched_version.identifier}"
    )
    try:
        alerts = json_lines(gh(
            "api", "--paginate", f"repos/{repo}/dependabot/alerts?state=open&per_page=100",
            "--jq", query,
        ))
    except GhError as exc:
        if denied(exc):
            off = "disabled" in str(exc).lower()
            return {"bucket": "disabled" if off else "no_access", "error": str(exc)}
        raise
    floor = SEVERITIES.index(args.severity)
    groups: dict[tuple, list[dict]] = {}
    below = dict.fromkeys(SEVERITIES[:floor], 0)
    for alert in alerts:
        if SEVERITIES.index(alert["severity"]) < floor:
            below[alert["severity"]] += 1
        else:
            key = (alert["ecosystem"], alert["package"], alert["manifest"])
            groups.setdefault(key, []).append(alert)
    work = []
    for same in groups.values():
        same.sort(key=lambda a: (-SEVERITIES.index(a["severity"]), a["number"]))
        work.append({**same[0], "also": [
            {key: a[key] for key in ("number", "url", "ghsa", "cve", "severity", "patched")}
            for a in same[1:]
        ]})
    work.sort(key=lambda a: (-SEVERITIES.index(a["severity"]), a["number"]))
    bucket = "in_scope" if work else "below_floor" if alerts else "no_alerts"
    return {"bucket": bucket, "alerts": work, "below_floor": below}


def pr_row(pr: dict) -> dict:
    created = datetime.fromisoformat(pr["createdAt"].replace("Z", "+00:00"))
    return {
        "number": pr["number"], "url": pr["url"], "title": pr["title"],
        "author": (pr.get("author") or {}).get("login") or "ghost",
        "days": (datetime.now(timezone.utc) - created).days,
    }


def why_not_claimable(pr: dict, args: argparse.Namespace) -> str | None:
    author = ((pr.get("author") or {}).get("login") or "").lower()
    reviewers = {((r.get("author") or {}).get("login") or "").lower() for r in pr["latestReviews"]}
    if author == args.me.lower():
        return "mine"
    if pr["assignees"] or pr["reviewRequests"] or reviewers - {author}:
        return "already_owned"
    if pr["isDraft"] and not args.include_drafts:
        return "drafts"
    is_bot = (pr.get("author") or {}).get("is_bot") or author.endswith("[bot]")
    if args.skip_bots and (is_bot or author.startswith("app/") or is_bot_pr(pr)):
        return "bots"
    return None


def probe_unassigned(repo: str, args: argparse.Namespace) -> dict:
    prs = open_prs(repo, "number,title,url,author,headRefName,isDraft,createdAt,assignees,"
                         "reviewRequests,latestReviews")
    skipped = {"mine": 0, "already_owned": 0, "drafts": 0, "bots": 0}
    work = []
    for pr in prs:
        reason = why_not_claimable(pr, args)
        if reason:
            skipped[reason] += 1
        else:
            work.append(pr_row(pr))
    bucket = "unassigned" if work else "nothing_to_claim" if prs else "no_prs"
    return {"bucket": bucket, "prs": work, "skipped_prs": skipped}


def nudge_state(repo: str, number: int) -> str | None:
    """Read the nudge markers only: comment bodies never leave jq."""
    rows = json_lines(gh(
        "api", "--paginate", f"repos/{repo}/issues/{number}/comments?per_page=100", "--jq",
        f'.[] | {{nudge: (.body | contains("{NUDGE_MARK}")), '
        f'trigger: (.body | contains("{TRIGGER_MARK}"))}} | select(.nudge or .trigger)',
    ))
    if any(row["nudge"] and not row["trigger"] for row in rows):
        return "already_nudged"
    return "waiting_on_bot" if rows else None


def probe_stale(repo: str, args: argparse.Namespace) -> dict:
    prs = open_prs(repo, "number,title,url,author,headRefName,isDraft,createdAt")
    cutoff = datetime.now(timezone.utc) - timedelta(days=args.days)
    skipped = {"drafts": 0, "bots": 0, "too_new": 0, "already_nudged": 0, "waiting_on_bot": 0}
    work = []
    for pr in prs:
        created = datetime.fromisoformat(pr["createdAt"].replace("Z", "+00:00"))
        if pr["isDraft"] and not args.include_drafts:
            reason = "drafts"
        elif is_bot_pr(pr) and not args.include_bots:
            reason = "bots"
        elif created >= cutoff:
            reason = "too_new"
        else:
            reason = None if args.renudge else nudge_state(repo, pr["number"])
        if reason:
            skipped[reason] += 1
        else:
            work.append({**pr_row(pr), "mine": pr_row(pr)["author"].lower() == args.me.lower()})
    bucket = "stale" if work else "none_stale" if prs else "no_prs"
    return {"bucket": bucket, "prs": work, "skipped_prs": skipped}


def read_files(repo: str, paths: tuple[str, ...], folder: str | None = None) -> dict:
    """Text of each path that exists on the default branch, in one GraphQL call.

    A path that exists without readable text (binary, too large) maps to "".
    With folder, its files are added too.
    """
    blob = "... on Blob { text }"
    parts = [f"f{i}: object(expression: {json.dumps('HEAD:' + path)}) {{ __typename {blob} }}"
             for i, path in enumerate(paths)]
    if folder:
        parts.append(f"dir: object(expression: {json.dumps('HEAD:' + folder)}) "
                     f"{{ ... on Tree {{ entries {{ name type object {{ {blob} }} }} }} }}")
    owner, name = repo.split("/", 1)
    query = ("query($owner: String!, $name: String!) { repository(owner: $owner, name: $name) { "
             + " ".join(parts) + " } }")
    data = json.loads(gh("api", "graphql", "-f", f"query={query}", "-f", f"owner={owner}",
                         "-f", f"name={name}"))["data"]["repository"]
    found = {path: data[f"f{i}"].get("text") or "" for i, path in enumerate(paths)
             if data[f"f{i}"]}
    for entry in (data.get("dir") or {}).get("entries") or []:
        if entry["type"] == "blob":
            found[f"{folder}/{entry['name']}"] = (entry["object"] or {}).get("text") or ""
    return found


def package_json(files: dict) -> dict:
    try:
        data = json.loads(files.get("package.json") or "{}")
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def probe_actions(repo: str, args: argparse.Namespace) -> dict:
    files = read_files(repo, (), ".github/workflows")
    names = sorted(path for path in files if path.endswith((".yml", ".yaml")))
    return {"bucket": "has_workflows" if names else "no_workflows", "workflows": names}


def probe_js(repo: str, args: argparse.Namespace) -> dict:
    files = read_files(repo, ("package.json", *JS_LOCKFILES))
    locks = [name for name in JS_LOCKFILES if name in files]
    if not files:
        return {"bucket": "not_js"}
    manifest = package_json(files)
    uses = ("workspaces", "dependencies", "devDependencies", "optionalDependencies",
            "peerDependencies")
    if not locks and manifest.get("private") is True and not any(manifest.get(k) for k in uses):
        return {"bucket": "empty_package"}
    return {"bucket": "eligible", "lockfiles": locks, "workspaces": bool(manifest.get("workspaces"))}


def version_tuple(text: str) -> tuple[tuple[int, int, int], int]:
    """(version padded with zeros, how many parts were given)."""
    parts = []
    for part in text.lstrip("vV=").split("-")[0].split("+")[0].split("."):
        if not part.isdigit():
            break
        parts.append(int(part))
    return tuple((parts + [0, 0, 0])[:3]), min(len(parts), 3)


def comparator(text: str) -> tuple[tuple, tuple]:
    """A single semver comparator as [low, high)."""
    top = (10**9, 0, 0)
    match = re.fullmatch(r"(>=|<=|>|<|\^|~>?|=)?\s*(v?\d[\w.+*-]*|[xX*])", text)
    if not match:
        raise ValueError(text)
    op, raw = match[1] or "", match[2]
    low, given = version_tuple(raw)
    if not given:
        return (0, 0, 0), top
    after = {1: (low[0] + 1, 0, 0), 2: (low[0], low[1] + 1, 0), 3: (low[0], low[1], low[2] + 1)}
    if op == ">=":
        return low, top
    if op == ">":
        return after[given], top
    if op == "<":
        return (0, 0, 0), low
    if op == "<=":
        return (0, 0, 0), after[given]
    if op == "^":
        if low[0] or given == 1:
            return low, after[1]
        return low, after[2] if low[1] or given == 2 else after[3]
    if op.startswith("~"):
        return low, after[min(given, 2)]
    return low, after[given]


def range_spans(text: str) -> list[tuple[tuple, tuple]]:
    """A semver range as a list of [low, high) spans. ValueError when unreadable."""
    spans = []
    for option in text.split("||"):
        option = re.sub(r"(>=|<=|>|<|\^|~>?|=)\s+", r"\1", option.strip())
        hyphen = re.fullmatch(r"(\S+)\s+-\s+(\S+)", option)
        parts = [f">={hyphen[1]}", f"<={hyphen[2]}"] if hyphen else option.split() or ["*"]
        bounds = [comparator(part) for part in parts]
        spans.append((max(b[0] for b in bounds), min(b[1] for b in bounds)))
    return spans


def yaml_versions(text: str) -> list[int]:
    """Node majors named by node-version keys and matrix lists in a workflow."""
    majors = []
    lines = text.splitlines()
    key = re.compile(r"^(\s*)(?:- )?[\"']?node(?:[-_]?versions?)?[\"']?\s*:\s*(.*)$", re.IGNORECASE)
    for i, line in enumerate(lines):
        match = key.match(line)
        if not match:
            continue
        value = match[2].split(" #")[0]
        if not value.strip():
            items = []
            for follow in lines[i + 1:]:
                item = re.match(r"^\s*- (.+)$", follow)
                if not item:
                    break
                items.append(item[1].split(" #")[0])
            value = ",".join(items)
        majors += [int(m) for m in re.findall(r"(?:^|[\[,\s\"'v^~>=])(\d{1,2})(?=[.\],\s\"'x]|$)", value)]
    return majors


def probe_node(repo: str, args: argparse.Namespace) -> dict:
    files = read_files(
        repo, ("package.json", ".nvmrc", ".node-version", ".tool-versions", "mise.toml", "Dockerfile"),
        ".github/workflows",
    )
    target = args.target
    pins: list[dict] = []

    def pin(where: str, value: str, majors: list[int]) -> None:
        # Several majors in one place are a test matrix: it is behind only when
        # the newest one is.
        if majors:
            pins.append({"where": where, "value": value[:60], "behind": max(majors) < target})

    for name in (".nvmrc", ".node-version"):
        value = files.get(name, "").strip()
        match = re.match(r"v?(\d+)", value)
        if match:
            pin(name, value.split()[0], [int(match[1])])
    for name, pattern in ((".tool-versions", r"^node(?:js)?\s+v?(\d+)\S*"),
                          ("mise.toml", r"^\s*node\s*=\s*[\"']?v?(\d+)\S*"),
                          ("Dockerfile", r"^FROM\s+(?:--\S+\s+)?(?:\S+/)?node:(\d+)\S*")):
        for match in re.finditer(pattern, files.get(name, ""), re.MULTILINE | re.IGNORECASE):
            pin(name, match[0].strip(), [int(match[1])])
    for name, text in files.items():
        if name.startswith(".github/workflows/"):
            majors = yaml_versions(text)
            pin(name, ", ".join(map(str, sorted(set(majors)))), majors)

    manifest = package_json(files)
    volta = (manifest.get("volta") or {}).get("node") if isinstance(manifest.get("volta"), dict) else None
    if isinstance(volta, str) and version_tuple(volta)[1]:
        pin("package.json volta.node", volta, [version_tuple(volta)[0][0]])
    engines = manifest.get("engines")
    wanted = engines.get("node") if isinstance(engines, dict) else None
    result: dict = {"pins": pins}
    if isinstance(wanted, str) and wanted.strip():
        result["engines"] = wanted[:60]
        try:
            spans = range_spans(wanted)
        except ValueError:
            result["note"] = "engines.node could not be read, check it by hand"
        else:
            if not any(low < (target + 1, 0, 0) and high > (target, 0, 0) and low < high
                       for low, high in spans):
                if all(low >= (target + 1, 0, 0) for low, _ in spans):
                    return {"bucket": "on_target", **result, "note": "engines.node is ahead of the target"}
                return {"bucket": "engines_forbid", **result}
            # An open range is a support floor, not a pin: it only decides when
            # nothing else in the repo names a version.
            pins.append({"where": "package.json engines.node", "value": wanted[:60],
                         "behind": not pins and min(low for low, _ in spans)[0] < target})
    if any(p["behind"] for p in pins):
        return {"bucket": "eligible", **result}
    if pins:
        return {"bucket": "on_target", **result}
    return {"bucket": "no_pin" if "package.json" in files else "not_node", **result}


def minutes(value: str, unit: float) -> float | None:
    """A duration in minutes: a bare number counts in the tool's own unit."""
    match = DURATION_RE.match(value.strip().strip("\"'"))
    if not match:
        return None
    word = match[2].lower()
    factor = unit if not word else UNIT_MINUTES.get(word) or UNIT_MINUTES.get(word.rstrip("s"))
    return float(match[1]) * factor if factor else None


def probe_cooldown(repo: str, args: argparse.Namespace) -> dict:
    files = read_files(repo, (
        "package.json", *JS_LOCKFILES, "poetry.lock", "pyproject.toml",
        *dict.fromkeys(row[0] for row in COOLDOWN_KEYS), *RENOVATE_FILES, *DEPENDABOT_FILES,
    ))
    found = []

    def add(where: str, side: str, key: str, value: str, unit: float) -> None:
        total = minutes(value, unit)
        found.append({"where": where, "side": side, "key": key, "value": value.strip()[:60],
                      "days": None if total is None else round(total / 1440, 2)})

    for name, tool, key, unit in COOLDOWN_KEYS:
        for match in re.finditer(rf"^\s*{re.escape(key)}\s*[:=]\s*([^#\n]+)", files.get(name, ""),
                                 re.MULTILINE):
            add(name, tool, key, match[1], unit)
    pnpm = package_json(files).get("pnpm")
    if isinstance(pnpm, dict) and "minimumReleaseAge" in pnpm:
        add("package.json", "pnpm", "minimumReleaseAge", str(pnpm["minimumReleaseAge"]), 1)

    renovate = [name for name in RENOVATE_FILES if name in files]
    texts = {name: files[name] for name in renovate}
    if "renovate" in package_json(files):
        renovate.append("package.json")
        texts["package.json"] = json.dumps(package_json(files)["renovate"])
    for name, text in texts.items():
        for match in re.finditer(r"[\"']?(minimumReleaseAge|stabilityDays)[\"']?\s*:\s*([\"'][^\"']*[\"']|\d+)", text):
            add(name, "renovate", match[1], match[2], 1440)
    dependabot = [name for name in DEPENDABOT_FILES if name in files]
    for name in dependabot:
        for match in re.finditer(r"^\s*((?:default|semver-(?:major|minor|patch))-days)\s*:\s*(\d+)",
                                 files[name], re.MULTILINE):
            add(name, "dependabot", match[1], match[2], 1440)
    locks = [name for name in (*JS_LOCKFILES, "poetry.lock") if name in files]
    details = {"cooldowns": found, "renovate": renovate, "dependabot": dependabot, "lockfiles": locks}
    if not found and not renovate:
        return {"bucket": "no_cooldown" if locks or dependabot else "not_applicable", **details}
    lock_tools = {"package-lock.json": "npm", "yarn.lock": "yarn", "pnpm-lock.yaml": "pnpm",
                  "bun.lock": "bun", "bun.lockb": "bun", "poetry.lock": "poetry"}
    # Aligned only when every tool in use states a value and all values agree.
    in_use = {lock_tools[name] for name in locks}
    in_use |= {name for name, configs in (("renovate", renovate), ("dependabot", dependabot)) if configs}
    aligned = (locks and (renovate or dependabot) and in_use <= {c["side"] for c in found}
               and len({c["days"] for c in found}) == 1 and found[0]["days"] is not None)
    if aligned:
        return {"bucket": "aligned", **details}
    return {"bucket": "eligible", **details}


def show_prs(row: dict) -> str:
    return " ".join(f"#{pr['number']} ({pr['days']}d)" for pr in row["prs"])


def show_pins(row: dict) -> str:
    pins = [f"{p['where']} {p['value']}" for p in row["pins"]]
    return "; ".join(pins or [f"engines.node {row['engines']}"] if "engines" in row else pins)


# probe -> (function, buckets as (key, title, detail)). The first bucket is the
# work; one without a detail prints as a count.
PROBES = {
    "prs": (probe_prs, (
        ("bot_prs", "Has bot PRs (sweep these)", lambda r: " ".join(f"#{n}" for n in r["bot_prs"])),
        ("draft_bots_only", "Draft bot PRs only",
         lambda r: " ".join(f"#{n}" for n in r["draft_bot_prs"])),
        ("human_only", "Human PRs only", lambda r: f"{r['human_prs']} open"),
        ("no_prs", "No open PRs", None),
    )),
    "alerts": (probe_alerts, (
        ("in_scope", "Has alerts at or above the floor (fix these)", lambda r: ", ".join(
            f"#{a['number']} {a['severity']} {a['package']}"
            + (f" (+{len(a['also'])})" if a["also"] else "") for a in r["alerts"])),
        ("below_floor", "Only alerts below the floor", lambda r: ", ".join(
            f"{n} {level}" for level, n in r["below_floor"].items() if n)),
        ("no_alerts", "No open alerts", None),
        ("disabled", "Dependabot alerts disabled", None),
        ("no_access", "No access to alerts", lambda r: r["error"]),
    )),
    "unassigned": (probe_unassigned, (
        ("unassigned", "Has unassigned PRs (claim these)", show_prs),
        ("nothing_to_claim", "Open PRs, none to claim", None),
        ("no_prs", "No open PRs", None),
    )),
    "stale": (probe_stale, (
        ("stale", "Has stale PRs (nudge these)", show_prs),
        ("none_stale", "Open PRs, none to nudge", None),
        ("no_prs", "No open PRs", None),
    )),
    "actions": (probe_actions, (
        ("has_workflows", "Has workflows (optimize these)",
         lambda r: " ".join(path.rsplit("/", 1)[1] for path in r["workflows"])),
        ("no_workflows", "No workflow files", None),
    )),
    "js": (probe_js, (
        ("eligible", "JS repos (prune these)",
         lambda r: " ".join(r["lockfiles"]) or "no lockfile, package.json only"),
        ("empty_package", "Private package with no dependencies", lambda r: "nothing to prune"),
        ("not_js", "Not a JS repo", None),
    )),
    "node": (probe_node, (
        ("eligible", "Pins behind the target (upgrade these)", show_pins),
        ("engines_forbid", "Blocked: engines.node excludes the target",
         lambda r: f"engines.node {r['engines']}"),
        ("no_pin", "package.json but no pin found", lambda r: r.get("note", "no root or workflow pin")),
        ("on_target", "Already on target", show_pins),
        ("not_node", "Not a Node repo", None),
    )),
    "cooldown": (probe_cooldown, (
        ("eligible", "Has a cooldown or a Renovate config (align these)", lambda r: "; ".join(
            f"{c['where']} {c['key']}={c['value']}" for c in r["cooldowns"])
            or f"{r['renovate'][0]}, no local value: resolve its extends"),
        ("aligned", "Already aligned", lambda r: f"{r['cooldowns'][0]['days']:g} days on every side"),
        ("no_cooldown", "Lockfile or Dependabot, no explicit cooldown", None),
        ("not_applicable", "Not applicable", None),
    )),
}
FAILED = ("failed", "Probe failed", lambda r: r["error"])


def probe(repo: str, args: argparse.Namespace) -> dict:
    try:
        return PROBES[args.probe][0](repo, args)
    except (GhError, ValueError, KeyError, TypeError, AttributeError) as exc:
        return {"bucket": "failed", "error": str(exc) or type(exc).__name__}


def matches(repo: str, patterns: list[str]) -> bool:
    """True when a pattern names this repo (owner/name) or its owner."""
    owner = repo.split("/", 1)[0].lower()
    return any(p.lower() in (repo.lower(), owner) for p in patterns)


def scan(args: argparse.Namespace) -> dict:
    user = gh("api", "user", "--jq", ".login").strip()
    args.me = args.me or user
    orgs = [] if args.repo else owned_orgs()

    found: dict[str, dict] = {}
    failed_owners = {}
    for name in args.repo:
        row = one_repo(name)
        found[row["repo"].lower()] = row
    sources = [] if args.repo else [("personal", user)] + [("owned_org", org) for org in orgs]
    with ThreadPoolExecutor(8) as pool:
        listings = [(kind, name, pool.submit(owned_repos, name)) for kind, name in sources]
        others = None if args.repo else pool.submit(controlled_repos, args.include_write)
        for kind, name, future in listings:
            try:
                rows = future.result()
            except GhError as exc:
                failed_owners[name] = str(exc)
                continue
            for row in rows:
                found.setdefault(row["repo"].lower(), {**row, "source": kind})
        for row in others.result() if others else []:
            found.setdefault(row["repo"].lower(), {**row, "source": "controlled"})

    skipped = {"forks": 0, "archived": 0, "filtered": 0, "invalid": 0}
    repos = []
    for row in sorted(found.values(), key=lambda r: r["repo"].lower()):
        name = row["repo"]
        if not REPO_RE.match(name):
            skipped["invalid"] += 1
        elif row["source"] == "named":
            repos.append(row)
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

    if args.probe != "none":
        with ThreadPoolExecutor(12) as pool:
            for row, result in zip(repos, pool.map(lambda r: probe(r["repo"], args), repos)):
                row.update(result)

    return {
        "user": user,
        "probe": args.probe,
        "options": {"severity": args.severity, "days": args.days, "target": args.target,
                    "me": args.me, "include_drafts": args.include_drafts,
                    "include_bots": args.include_bots, "skip_bots": args.skip_bots},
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
        "buckets": {
            key: sum(r["bucket"] == key for r in repos)
            for key, *_ in ((*PROBES[args.probe][1], FAILED) if args.probe != "none" else ())
        },
        "repos": repos,
    }


def print_summary(result: dict) -> None:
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
    if result["probe"] == "none":
        for row in result["repos"]:
            print(row["repo"])
        return
    for bucket, title, detail in (*PROBES[result["probe"]][1], FAILED):
        rows = [r for r in result["repos"] if r["bucket"] == bucket]
        print(f"\n{title}: {len(rows)}")
        for row in rows if detail else []:
            print(f"  {row['repo']}: {detail(row)}")


def repo_name(text: str) -> str:
    if not REPO_RE.match(text):
        raise argparse.ArgumentTypeError("expected owner/repo")
    return text


def severity(text: str) -> str:
    level = {"moderate": "medium"}.get(text.lower(), text.lower())
    if level not in SEVERITIES:
        raise argparse.ArgumentTypeError("expected critical, high, moderate, or low")
    return level


def major(text: str) -> int:
    match = re.fullmatch(r"v?(\d+)(\.\S*)?", text)
    if not match:
        raise argparse.ArgumentTypeError("expected a Node version such as 24 or 24.1.0")
    return int(match[1])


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
                        help="source C also accepts write (push) and triage access")
    parser.add_argument("--repo", action="append", default=[], type=repo_name, metavar="OWNER/REPO",
                        help="probe only this repo, without listing any (repeatable)")
    parser.add_argument("--probe", choices=(*PROBES, "none"), default="prs")
    parser.add_argument("--no-probe", action="store_const", const="none", dest="probe",
                        help="list the repos only")
    parser.add_argument("--severity", type=severity, default="high",
                        help="alerts: lowest severity in scope (default: high)")
    parser.add_argument("--target", type=major, metavar="VERSION",
                        help="node: the version to upgrade to (required)")
    parser.add_argument("--days", type=int, default=2,
                        help="stale: a PR is stale when created more than this many days ago")
    parser.add_argument("--me", metavar="LOGIN", help="unassigned, stale: act for this login")
    parser.add_argument("--include-drafts", action="store_true", help="unassigned, stale")
    parser.add_argument("--include-bots", action="store_true",
                        help="stale: include Dependabot and Renovate PRs")
    parser.add_argument("--skip-bots", action="store_true", help="unassigned: leave out bot PRs")
    parser.add_argument("--renudge", action="store_true",
                        help="stale: include PRs that were already nudged")
    parser.add_argument("--json", action="store_true", help="print JSON instead of the summary")
    parser.add_argument("--out", metavar="FILE", help="also write the JSON to FILE")
    args = parser.parse_args()
    if args.probe == "node" and args.target is None:
        parser.error("--probe node needs --target")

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
        print_summary(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())

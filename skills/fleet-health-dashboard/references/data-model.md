# Fleet health: collection rules and data model

## Collection

`scripts/collect_health.py` does all of this. The rules are here to explain a value or to change one.

### PRs and repo fields (GraphQL, 10 repos per request)

- **Bot PR**: the author is Dependabot or Renovate, or the head branch starts with `dependabot/` or `renovate/`. Green = status rollup `SUCCESS`; red = `FAILURE`/`ERROR`; pending otherwise (also without any checks); conflicting = `mergeable == CONFLICTING`, counted on top of the check state.
- **Unassigned**: not a draft, not authored by the user or a bot, and no assignee, no requested reviewer, and no review by someone other than the author.
- **Stale**: not a draft and `updatedAt` older than `--days` (2). Bot PRs count, but `/nudge-stale-prs` is suggested only when a PR by a person is stale, because that skill leaves bots out.

A batch that fails is split until only the failing repos are left; their PR and repo fields are null with a `prsNote`.

### Dependabot alerts (REST)

Counts of open alerts by severity (GitHub's `medium` is shown as "moderate"). 403/404 → `alerts: null` with `alertsNote` `disabled` or `no access`.

### Default-branch CI (REST)

The last 100 completed runs on the default branch, grouped by workflow. Left out: runs triggered by a pull request (a fork's branch can have the same name), workflows whose file no longer exists, and Dependabot's own update jobs. Cancelled, skipped, neutral, stale, and action-required runs give no verdict, so the one before counts.

The branch is red if the latest verdict of any workflow is `failure`, `timed_out`, or `startup_failure`. `url` is the newest of those runs, `since` the first run of the oldest current red streak within those 100 runs. No runs left → `none`; the call failed → `unknown` with a `ciNote`.

### Node version

The pins `scan_repos.py --probe node` finds: `.nvmrc`, `.node-version`, `.tool-versions`, `mise.toml`, `Dockerfile`, `volta.node`, workflow `node-version`, and `engines.node`. `pinned` is the first pin behind the LTS, otherwise the first pin. Several versions in one workflow are a test matrix, behind only when the newest is. An open `engines` range counts only when nothing else names a version. The LTS is the newest major that has entered LTS in the release schedule of the `nodejs/Release` repo. No pin → `node: null`.

### Notes

`prsNote`, `alertsNote`, `ciNote`, and `nodeNote` are null when the probe worked. A note starting with `failed` is a temporary or unexpected error: it makes an otherwise green repo yellow, with the reason "could not check ...". The other notes do not change the status.

## Output of the script

`--out FILE` writes one JSON object:

| Key | Content |
| --- | --- |
| `repos`, `runs`, `meta` | the documents below, keyed by document id |
| `changes` | with `--previous`: `newlyRed`, `newlyGreen`, `added` (repo names), `removed` (document ids to delete), `alertsUp`, `alertsDown` (net change per repo and severity, summed); otherwise null |
| `fleetActions` | fleet skills for conditions that two or more repos share |
| `gaps` | reason → repos with that n/a cell |
| `failedOwners` | owner → error, for listings that failed |

`--out-dir DIR` writes the same documents as single files: `repos/<id>.json`, `run.json` (its id is the `at` field), and `config.json`.

## Database collections

### `repos`: one document per repo, id `OWNER__REPO`

```json
{
  "repo": "owner/repo",
  "org": "owner",
  "source": "personal | owned-org | controlled | named",
  "private": true,
  "language": "TypeScript",
  "pushedAt": "2026-10-18T09:12:00Z",
  "openIssues": 4,
  "botPrs": { "total": 3, "green": 2, "red": 1, "pending": 0, "conflicting": 0, "url": "https://github.com/owner/repo/pulls?q=is%3Apr+is%3Aopen+author%3Aapp%2Fdependabot" },
  "unassignedPrs": 1,
  "stalePrs": 2,
  "prsNote": null,
  "alerts": { "critical": 0, "high": 2, "medium": 1, "low": 0 },
  "alertsNote": null,
  "ci": { "state": "red | green | none | unknown", "url": "https://github.com/owner/repo/actions/runs/123", "since": "2026-10-17T22:01:00Z" },
  "ciNote": null,
  "node": { "pinned": "20", "lts": "24", "behind": true },
  "nodeNote": null,
  "status": "red | yellow | green",
  "reasons": ["2 high alerts", "default branch red", "1 red bot PR", "1 unassigned PR", "2 stale PRs", "1 moderate alert", "Node behind 24"],
  "actions": ["/fix-dependabot-alert https://github.com/owner/repo/security/dependabot/7", "/fix-failing-ci https://github.com/owner/repo/actions/runs/123", "/sweep-dependency-prs owner/repo", "/claim-unassigned-prs owner/repo", "/nudge-stale-prs", "/upgrade-node-version"],
  "updatedAt": "2026-10-19T07:00:00Z"
}
```

### `runs`: one document per refresh, id = ISO timestamp

```json
{ "at": "2026-10-19T07:00:00Z", "repos": 58, "red": 4, "yellow": 11, "green": 43, "alerts": { "critical": 1, "high": 6, "medium": 9, "low": 3 }, "botPrs": 17, "durationSec": 94 }
```

### `meta`: single document `config`

```json
{ "user": "login", "orgs": ["org1", "org2"], "filters": "none", "lastRefresh": "2026-10-19T07:00:00Z" }
```

## KPI tile filters

Each KPI tile and sub-line chip is a filter over `repos` documents. Repo-count tiles show the number of documents matching their predicate, so the count and the filtered table always agree.

| Tile / chip | Hash | Predicate |
| --- | --- | --- |
| Needs you | `#status=red` | `status == "red"` |
| Attention | `#status=yellow` | `status == "yellow"` |
| Healthy | `#status=green` | `status == "green"` (sub-line "of N repos" clears the filter) |
| Critical + high alerts | `#alerts=critical-high` | `alerts.critical + alerts.high > 0` |
| ↳ critical | `#alerts=critical` | `alerts.critical > 0` |
| ↳ moderate | `#alerts=medium` | `alerts.medium > 0` |
| ↳ repos with alerts off | `#alerts=off` | `alerts == null` |
| Red default branch | `#ci=red` | `ci.state == "red"` |
| ↳ repos with no Actions runs | `#ci=none` | `ci.state == "none"` |
| Open bot PRs | `#bot=open` | `botPrs.total > 0` |
| ↳ red | `#bot=red` | `botPrs.red > 0` |
| ↳ repos on Node below LTS | `#node=behind` | `node.behind == true` |

Alert tiles count alerts but filter to the repos that have them; say so in the filter label ("10 alerts in 6 repos"). An unknown or stale hash falls back to no filter.

## Refresh semantics

- Upsert every collected repo document; delete the documents in `changes.removed`.
- Append exactly one `runs` document per refresh; keep the last 90.
- The page sorts red → yellow → green, then by alert severity, then by repo name.

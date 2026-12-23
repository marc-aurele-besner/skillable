# CI recipes for the discoverability regression check

The checker is `scripts/check_discoverability.py` from this skill. Copy it into the target repo as `scripts/check_discoverability.py` (it is stdlib-only, so CI needs nothing but Python 3.9 or newer). The baseline lives at `.discoverability/baseline.json` and is committed.

## Contents

- GitHub Actions: static build
- GitHub Actions: server-rendered app
- Refreshing the baseline
- Build output folders by framework
- Other CI systems
- Tuning and false positives

## GitHub Actions: static build

`.github/workflows/discoverability.yml`:

```yaml
name: Discoverability

on:
  pull_request:
    # Do not add a paths-ignore for Markdown on a site whose pages come from
    # Markdown (Astro, Hugo, Docusaurus, Jekyll): content edits would go unchecked.

permissions:
  contents: read

concurrency:
  group: discoverability-${{ github.ref }}
  cancel-in-progress: true

jobs:
  regression:
    runs-on: ubuntu-latest
    timeout-minutes: 20
    steps:
      - uses: actions/checkout@v7

      - uses: actions/setup-node@v7
        with:
          node-version-file: ".nvmrc"   # or node-version: 22
          cache: npm                    # pnpm / yarn: match the repo's lockfile

      - run: npm ci

      # Build exactly as production does. Production env vars matter here:
      # many sites emit noindex or a different canonical origin when SITE_URL
      # is missing, which is the very regression this job exists to catch.
      - run: npm run build
        env:
          SITE_URL: https://example.com
          NODE_ENV: production

      - uses: actions/setup-python@v7
        with:
          python-version: "3.12"

      - name: Compare against the committed baseline
        run: |
          python3 -I scripts/check_discoverability.py check \
            --dir dist \
            --baseline .discoverability/baseline.json \
            --write-current discoverability-current.json

      - name: Keep the fresh snapshot for review
        if: always()
        uses: actions/upload-artifact@v7
        with:
          name: discoverability-snapshot
          path: discoverability-current.json
          retention-days: 14
```

Match the action versions and pinning style (tags or commit SHAs) of the repo's other workflows. Use the repo's package manager (`pnpm install --frozen-lockfile`, `yarn install --immutable`, `bun install --frozen-lockfile`) and its real build command and output folder. If the repo already has a build job, add the check as steps after it rather than building twice.

## GitHub Actions: server-rendered app

For SSR or hybrid apps (Next.js without `output: "export"`, Nuxt, SvelteKit with a Node adapter, Remix, Astro with an adapter), the HTML only exists when the server runs. Start the production server, wait for it, then point the checker at it:

```yaml
      - run: npm run build
        env:
          SITE_URL: https://example.com

      - name: Start the production server
        run: |
          npm run start -- --port 3000 > server.log 2>&1 &
          for i in $(seq 1 60); do
            curl -fsS -o /dev/null http://localhost:3000/ && exit 0
            sleep 1
          done
          echo "server did not start"; cat server.log; exit 1

      - name: Compare against the committed baseline
        run: |
          python3 -I scripts/check_discoverability.py check \
            --server http://localhost:3000 \
            --baseline .discoverability/baseline.json
```

Server mode also sees response status codes, redirects (`Location`), and the `X-Robots-Tag` header, which dir mode cannot. Take the baseline and run the check in the same mode: a static file server and a framework server answer some paths differently (`/about` versus `/about.html`, trailing slashes).

If pages need a database, start the same seeded database the test suite uses (a `services:` container plus the seed script). Without data, entity pages render empty and the check rightly fails.

## Refreshing the baseline

The baseline records what production should look like. When a pull request changes discoverability on purpose (retiring a section, moving URLs with redirects, renaming titles), refresh the baseline in the same pull request, so the diff of `.discoverability/baseline.json` shows reviewers exactly what changes for crawlers:

```bash
npm run build
python3 -I scripts/check_discoverability.py snapshot --dir dist \
  --base-url https://example.com --out .discoverability/baseline.json
git add .discoverability/baseline.json
git commit -m "Update discoverability baseline: retire /legacy section"
```

Optional guard: require a code owner review on the baseline file so it is not regenerated to silence a failure.

```text
# .github/CODEOWNERS
/.discoverability/baseline.json @your-org/seo-owners
```

Content sites that add pages every day can also refresh the baseline from the default branch on a schedule (a workflow on `push` to `main` that runs `snapshot` and opens a pull request). New pages never fail the check, so a stale baseline only means newer pages are not yet protected.

## Build output folders by framework

| Stack | Command | Folder for `--dir` |
|-------|---------|--------------------|
| Next.js static export (`output: "export"`) | `next build` | `out` |
| Next.js server | `next build && next start` | use `--server` |
| Astro (static) | `astro build` | `dist` |
| Nuxt (prerendered) | `nuxi generate` | `.output/public` |
| SvelteKit `adapter-static` | `vite build` | `build` |
| Remix / React Router (SPA mode or prerender) | `react-router build` | `build/client` |
| Gatsby | `gatsby build` | `public` |
| Hugo | `hugo --minify` | `public` |
| Eleventy | `npx @11ty/eleventy` | `_site` |
| Docusaurus | `docusaurus build` | `build` |
| Jekyll | `bundle exec jekyll build` | `_site` |
| Vite SPA | `vite build` | `dist` (expect the content check to flag client-only pages) |

Check the project's config for a custom output folder before trusting this table.

## Other CI systems

The job is the same everywhere: install, build with production env, run `check`, fail on exit code 1.

GitLab CI:

```yaml
discoverability:
  image: node:22
  stage: test
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
  script:
    - npm ci
    - SITE_URL=https://example.com npm run build
    - apt-get update -qq && apt-get install -y -qq python3
    - python3 -I scripts/check_discoverability.py check --dir dist --baseline .discoverability/baseline.json
```

Vercel, Netlify, and Cloudflare Pages preview deployments can be checked with `--server https://<preview-host>` from a workflow that runs on the deployment status event. Previews usually send `X-Robots-Tag: noindex` on purpose; take a matching baseline from a preview, or use a local server instead.

## Tuning and false positives

| Flag | Default | When to change it |
|------|---------|-------------------|
| `--sitemap-drop` | `0.10` | Raise for sites that prune many pages on purpose; lower for catalogs where any drop is a bug |
| `--min-words` | `50` | Lower for sites made of short pages (tools, galleries) |
| `--word-drop` | `0.5` | Warning only; raise to quiet text-heavy pages that are trimmed often |
| `--fail-on warn` | off | Strict mode for mature sites with a clean baseline |
| `--include '^/(docs|blog)/'` | all | Limit very large sites to the sections that matter |
| `--max-pages` | `5000` | Raise with care: the baseline grows with it |

Findings by level:

- **error** (fails the build): indexable page gone or status changed, `noindex` added, canonical changed or removed, title or description lost, JSON-LD that does not parse, baseline pages left out by `--max-pages`, server HTML text below `--min-words` where it used to be above, new `Disallow` rule, `Sitemap` line removed, sitemap drop over the limit, sitemap errors, sitemap URL that is `noindex` or not 200, `llms.txt` gone or with broken local links, feed gone, broken, or emptied.
- **warn**: canonical added where there was none, URLs removed from the sitemap within the limit, JSON-LD types lost, H1 lost, text shrank by more than `--word-drop`, non-indexable baseline page changed.
- **info** (`--show-info`): title or description text changed, new pages.

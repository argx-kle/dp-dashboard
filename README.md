# Data Product Dashboard

Turns a folder of weekly files (the GitHub extract, plus optional validation-tool exports; NextData is not connected since 2026-12-01 and `inbox/nextdata/` is not read) into a signed-off executive pack: one self-contained `index.html` dashboard and a data-quality report. It follows the argenx Data Product Governance Framework gates, G1 Intake to G6 Retire. Everything runs locally from files; there is no server and no login.

**Where things stand:** `BOARD.md` has the current state (status log, newest first), the roadmap backlog with each item's status, the decisions with their test results, and the open items for the next round.

## 1. See it without installing anything

Open `demo/index.html` in a browser (double-click it). It is the full dashboard on a made-up showcase week, 2026-W47: 60 products in Commercial, TechOps, R&D and G&A, every stage, flag and health state. `demo/index-named.html` is week 2026-W41 with the real data product and domain names and made-up values.

## 2. Set up once

You need **Python 3.11 or newer** and **Node.js 20 or newer** (`python3 --version`, `node --version`). Then, from the repository folder (a clone, a fork or an unzipped download):

```bash
sh scripts/setup.sh
```

It creates the Python environment in `.venv` with the `dp` command, installs the app packages, builds the dashboard template (`app/dist/template.html`), and checks that a test dashboard builds. It takes a minute or two and is safe to run again. Add `--tests` to also install the browser the end-to-end tests use.

## 3. Generate a dashboard

Activate the environment once per terminal, then build from the made-up inbox and open the result:

```bash
source .venv/bin/activate
dp build --inbox tests/fixtures/inbox-golden --week 2026-W41
dp preview --week 2026-W41
```

`dp build` writes `out/2026-W41/`: `index.html` (the dashboard, marked draft), `snapshot.json` (the numbers) and `dq-report.html` (the data-quality report). Try `--inbox tests/fixtures/inbox-platform` for a week with NextData and validation files.

## Weekly run with real files

Put the week's files in a folder called `inbox/` in the repository (git ignores it, together with `out/` and `state/`, so real data is never committed):

```
inbox/
  register.xlsx      the product register: sheets Products, GateEvents, Targets, Capacity
                     (or the same four tables as products.csv, gate_events.csv, targets.csv, capacity.csv)
  nextdata/          not read since 2026-12-01 (GitHub only; READ_NEXTDATA in pipeline/platform.py)
  validation/        optional: repo validation tool results (.xlsx summary or .csv)
  github/            optional: written by `dp fetch-github` (repositories, deployments and their statuses)
  crosswalk.csv      optional: the program lead's decisions on which names are one product, what is counted, display names
```

The empty register template for Data Product Owners is `templates/register.xlsx`. Then, with the environment active:

```bash
dp fetch-github --inbox inbox                     # read the data product repositories from GitHub into inbox/github/
dp check   --inbox inbox                          # read and validate the files; lists blockers and warnings
dp build   --inbox inbox --week 2026-W43          # draft pack in out/2026-W43/
dp preview --week 2026-W43                        # open the draft in the browser
dp approve --week 2026-W43 --by "Program lead"    # sign off: the footer shows who signed, the snapshot is kept in state/
dp publish --week 2026-W43                        # open a pull request that puts the signed-off week live on the CDP app
```

- `dp build` refuses to write a dashboard while any blocker exists. `dq-report.html` lists every problem with file, row and URN.
- `dp approve` refuses if the inbox changed after the draft was built. Approved weeks in `state/` give the next week its "what changed" lines and the plan-slip history, so keep `state/` between runs.

**Publishing to the CDP app.** The dashboard is served at `tech-delivery.argenx.io` (Okta sign-in; the platform team moved it from `tech-delivery-dashboard-prod.argenx.io` on 2 and 3 Dec 2026) by `argenxDataAI/cdp-apps-tech-delivery-dashboard`, which serves one file, `app/pack/index.html`, and deploys every merge to its `main`. `dp publish --week <week>` checks the week is signed off, copies `out/<week>/index.html` there on a branch `publish/<week>` (in a local copy under `.publish/`, ignored by git), pushes the branch and opens the pull request; merging it deploys. It refuses a draft, a pack of another week, and an older week than the live one. `--dry-run` prepares the commit without pushing; `--demo` publishes `demo/index.html` (made-up values) to preview the design, and needs `--force` once a signed-off week is live. It uses the same GitHub CLI login as `dp fetch-github`. In the CDP app repository, everything outside `app/` belongs to the CDP platform: leave it alone, and do not use the app builder's publish, which replaces `app/` wholesale.
- `dp --help` and `dp <command> --help` list every option.

**Automatic refresh.** `dp refresh [--publish]` is one update: the incremental extract, this week's pack as of today and, with `--publish`, a pull request on the CDP app that is merged when the CDP checks pass. It publishes only when the data changed and the live pack is at least 30 minutes old (`--min-interval`); the pack is signed "Automatic refresh (not reviewed by a person)". `--dry-run` shows what it would do. `.github/workflows/refresh.yml` runs it twice a day once the variable `DP_AUTOREFRESH` is "on": 05:17 UTC (06:17 CET, before the day in Europe) and 11:17 UTC (06:17 EST, before the day on the US East Coast; midday in Europe). GitHub may start a scheduled run up to about 30 minutes late, and the update takes about 15 minutes to reach the page. Run it by hand from the Actions tab ("Run workflow") for an update in between. The schedule runs from `main` only, so it starts once the workflow is on `main`. To switch it on:

1. Secrets of this repository: `DP_READ_TOKEN` (read access to the argenxDataAI repositories: `repo` and `read:org`), `DP_PUBLISH_TOKEN` (write access to the CDP app repository: a branch and a pull request), and optionally `DP_INPUTS_URL`.
2. The files that are not on GitHub (crosswalk, validation) are not in git. `python scripts/bundle_inputs.py` zips them; put the zip in a private place the platform team provides and give the workflow a short-lived link as `DP_INPUTS_URL`. The first run downloads it; later runs keep it, and the previous extract, in the Actions cache. Run the workflow by hand with "reseed" after the crosswalk changes.
3. Nothing to do on the CDP app repository: it does not allow auto-merge (checked 2026-12-03), so `dp refresh` waits for the CDP app's checks and merges the pull request itself when they all pass (`--no-merge-green` leaves it for a person). A failed check leaves the pull request open and puts a warning on the run.
4. Set the repository variable `DP_AUTOREFRESH` to `on`. Set it to anything else to stop.

**GitHub connection.** `dp fetch-github` reads every `*-dp-*` repository of the `argenxDataAI` org (set in `registry/platform.yaml`), with its deployments, its creation date, the classification terms linked in its `nextdata/spec.py` (product type, data classification and the rest of the data control framework), its owner (`EDP_OWNER_EMAIL` of `nextdata/.nxd-params.json`, else the spec; the display name from the README's "Data product owner" line) and its declared domain, and only ever reads: the session refuses anything but GET requests and GraphQL queries. Once:

1. `gh auth login` (the command reuses `gh auth token`), or set `GITHUB_TOKEN` (or `GH_TOKEN`) to a token with the `repo` and `read:org` scopes. The token is never written to disk.
2. `dp fetch-github --check` tests the connection: it prints your login, your org membership and the API calls left this hour.

**Owners and domains as the repositories state them.** `python scripts/list_repo_owners.py` lists every `*-dp-*` repository with its team (`config/default.yaml`), declared domain (`EDP_DATA_PRODUCT_DOMAIN`, and the onboarding request's `domain`) and owner (`EDP_OWNER_EMAIL`, README name), each with its file, line and a link, straight from the GitHub API, into `out/dp-repos-from-github-api.csv` (git-ignored). A GitHub login is written as "GitHub login (not shown)".

Behind the BearingPoint proxy (Netskope) nothing else is needed on Windows: Python reads the proxy's certificate from the Windows certificate store. Elsewhere, set `SSL_CERT_FILE` to a PEM bundle that contains it. A full run takes about three minutes and uses about 800 of the 5,000 hourly API calls. The next run is incremental: it reads again only what changed (an unchanged run takes about 25 seconds and GitHub counts about 5 calls); `--full` reads everything, `--reserve <n>` stops before fewer than n calls are left, `--repos <name>` (repeatable) limits it to some repositories. How repositories are matched to products is in `docs/metric-definitions.md` ("GitHub repositories"); a repository the rules miss can be linked in `crosswalk.csv` with `source` github.

**First time with platform files.** Write a first crosswalk and register, review them, then run the week as above (the seeding scripts were written for the NextData and validation exports; since 2026-12-01 NextData is not read, and the crosswalk is kept by hand):

```bash
python scripts/seed_crosswalk.py --inbox inbox   # writes inbox/crosswalk.csv (crosswalk.proposed.csv if one exists): review it, set reviewed=yes
python scripts/seed_register.py  --inbox inbox   # writes inbox/register.xlsx, one Products row per counted product; dpo only from owner-names.yaml
```

How names become products, what is counted and how each product gets its business domain are in `docs/metric-definitions.md` ("Platform sources"). A product's domain comes from the crosswalk's `domain` column, else the domain its team declared in the onboarding request, else `registry/product-domains.yaml` (edit it when a product moves), else the name rules and team domains in `registry/platform.yaml`, else Unknown.

## Feedback form

The word "here" in the banner at the top ("In development. ... Please submit your feedback here.") opens a short form in the app (a rating, what to fix first, three optional questions). The page has no server, so the answers go as one POST to a Power Automate flow that writes a row to an Excel table. Until the flow address is set in `FEEDBACK_ENDPOINT` (`app/src/components/FeedbackForm.tsx`), the word opens the Microsoft Form (`FEEDBACK_URL`, same file), so the link always works.

Set up the flow once (about 5 minutes, a Power Automate licence with the HTTP trigger):

1. Excel on SharePoint or OneDrive: make a workbook with a table (Insert > Table) with the columns `submitted`, `page`, `rating`, `fix`, `task`, `wrong`, `role`, `email`.
2. Power Automate > Create > Instant cloud flow > trigger "When an HTTP request is received" (who can trigger: anyone). Add the step "Parse JSON" with Content set to the expression `json(string(triggerBody()))` (it works whether the body arrives as text or as an object) and a schema of those eight fields, all strings except `rating` (integer). Send one test post with "Test" in the flow, or from the form, before relying on it.
3. Add "Excel Online (Business) > Add a row into a table", point it to the workbook and table, and map the eight fields.
4. Save the flow, copy the "HTTP POST URL", paste it as `FEEDBACK_ENDPOINT`, then rebuild and publish the app.

Know that: the URL sits in the page, so anyone who can open the dashboard (Okta) can post to it; a bad row is deleted in Excel, and the URL can be regenerated in the flow. The form sends only the answers, the page address and the time; the e-mail is optional and typed by the person. The browser does not read the flow's answer (the request is `no-cors` plain text, so no preflight), so a flow that fails after the connection is not seen in the app: look at the flow's run history.

## Demos

```bash
sh scripts/demo.sh                    # open demo/index.html
sh scripts/demo.sh --named            # open demo/index-named.html
sh scripts/demo.sh --rebuild          # rebuild demo/index.html from the current app first (add --named for the named demo)
python scripts/make_showcase.py generate   # rewrite the showcase inbox (tests/fixtures/inbox-showcase/) from the script's table
```

**Consumption scenario.** `python scripts/make_scenario.py generate --inbox inbox` then `python scripts/make_scenario.py build` writes `out/2026-W46/demo-scenario.html`: the real GitHub, NextData and validation files of the inbox, with a made-up register (gate dates, plans, owners, active users, consumers) for the same products, so every metric has a value. About a third of the products are live, more than GitHub shows in production today, so the header carries a "Scenario" notice (`dp build --notice` sets one on any pack). Everything stays under `out/`, which git ignores.

The named demo is built from `tests/fixtures/inbox-named-demo/`: weeks 39 and 40 are built and signed off first, so "what changed" and Slipping are real pipeline results. `python scripts/make_named_demo.py generate --inbox inbox` refreshes that fixture from a real inbox, copying only product names and domains.

## Changing the dashboard

| To change | Edit | Then |
| --- | --- | --- |
| A rule, metric or flag | `registry/*.yaml`, the function in `pipeline/`, `docs/metric-definitions.md` | Add or adjust a test in `tests/acceptance/`; `python scripts/update_golden.py` and review the diff |
| The look or a view | `app/src/` (React + TypeScript; colours, type sizes and fonts are the tokens in `app/src/styles/tokens.css`) | `cd app && npm run dev` previews the showcase week (open `/template.html`); `npm run build` refreshes the template that `dp build` uses |
| The snapshot contract | `schema/snapshot.schema.json` and `pipeline/contracts.py` | `cd app && npm run gen:types` |
| The register template | `pipeline/readers/register.py` | `python scripts/make_register.py --template --out templates/register.xlsx` |

Adding a KPI is a registry entry, a function and a test.

## Tests

```bash
python -m pytest              # acceptance tests, plus end-to-end tests on the built dashboard
cd app && npm test            # component and selector tests
```

The end-to-end tests need the template and the test browser (`sh scripts/setup.sh --tests`); they are skipped when the template is missing. They run against `app/dist/template.html`, so rebuild it (`npm run build` in `app/`) after changing the app.

## Repository layout

| Path | What |
| --- | --- |
| `dp/` | The `dp` command (fetch-github, check, build, preview, approve, publish). |
| `pipeline/` | Readers, lifecycle, data-quality checks, metric and flag functions, snapshot assembly, the data-quality report, the GitHub extract (`github_fetch.py`), publishing to the CDP app (`publish.py`). |
| `registry/` | Metrics, flags, comment screening, domains, the product-to-domain map and the platform rules, as YAML. |
| `schema/` | The snapshot contract between the pipeline and the app. |
| `app/` | The one-file dashboard: React, TypeScript and Vite, built into `app/dist/template.html`. |
| `templates/` | The register workbook template for Data Product Owners. |
| `scripts/` | Setup, demos, register and crosswalk seeding, golden snapshots. |
| `tests/` | Acceptance tests (one per rule in the definitions), end-to-end tests, and the made-up inboxes and golden snapshots in `tests/fixtures/`. |
| `demo/` | The two saved demo dashboards. |
| `docs/` | `metric-definitions.md` (every rule), `adr/` (architecture decisions), `archive/` (the original plans). |

## Guardrails

- Real register values never enter the repository: `inbox/`, `state/` and `out/` are ignored by git. Real product and domain names appear only in `registry/product-domains.yaml`, `tests/fixtures/inbox-named-demo/` and `demo/index-named.html`, which is acceptable because the repository is private.
- No credentials for SharePoint, NextData or Snowflake exist in this release. `dp fetch-github` borrows your GitHub CLI login (or `GITHUB_TOKEN`) at run time and stores nothing.
- Third-party material in the app: the argenx wordmark, the brand fonts (SIL OFL, licences next to them in `app/src/assets/fonts/`) and the vendored react-bits components (MIT + Commons Clause: use in this app is fine, redistributing the components themselves is not; see `app/src/components/reactbits/README.md`).

## On Windows

`scripts/setup.sh` is for macOS and Linux. On Windows the same steps in PowerShell are below (not tested here):

```powershell
py -3 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
cd app; npm ci; npm run build; cd ..
.venv\Scripts\dp build --inbox tests\fixtures\inbox-golden --week 2026-W41
```

In later sessions, `.venv\Scripts\Activate.ps1` puts `dp` on the path (Git Bash: `source .venv/Scripts/activate`).

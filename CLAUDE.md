# Delivery Dashboard

Weekly executive dashboard of argenx data product delivery. Python pipeline (`dp`) turns inbox files into one
self-contained `index.html`; React app in `app/`. Start with `README.md`, `PRODUCT.md`, `BOARD.md` (its status log
has the current state, its Open items what comes next).

## Commands (Windows, Git Bash)

- Setup once: see README "On Windows"; activate with `source .venv/Scripts/activate`.
- Tests: `python -m pytest -q tests --ignore=tests/e2e`; `cd app && npm test`; e2e: `cd app && npm run build`, then
  `python -m pytest -q tests/e2e`. The e2e browser installs behind the corporate proxy with
  `NODE_OPTIONS=--use-system-ca python -m playwright install chromium-headless-shell`.
- Build a pack: `dp build --inbox tests/fixtures/inbox-golden --week 2026-W41`; real data: `dp fetch-github`, `dp check`,
  `dp build`, `dp approve`, `dp publish --week <week>` (see README).
- Contract change: edit `schema/snapshot.schema.json` + `pipeline/contracts.py`, then `cd app && npm run gen:types`.

## Guardrails

- Real data never enters git (`inbox/`, `state/`, `out/`, `.publish/` are ignored). Fixtures use made-up values.
- No individual tracking: no developer or admin logins, commit authors or emails in the inbox tables, snapshot or HTML.
  One exception (user decision 2026-11-23, item 1.3): a product's owner, as its repository declares it, may be shown by
  work email when no display name exists (README.md "Data product owner" or owner-names.yaml give the name). Since
  2026-12-01 (user decision) a team head the repository names is the owner like any other, with no "default" label.
  Never filtered, sorted or searched by email. Never a GitHub login, never developers, admins or consumers; enforced by
  pipeline/privacy.py.
- GitHub data only (user decision 2026-12-01): NextData is not read (`READ_NEXTDATA` in pipeline/platform.py) and
  deployment figures count the Dev/Validation/Production path only (`PATH_ONLY` in pipeline/build.py).
- Template size budget in `tests/e2e/test_dashboard.py` (ADR-001).
- Real weeks have no gate dates: `hasGates()` in `app/src/lib/platform.ts` switches to platform mode. Support both.
- Deployment results are a success share per environment in neutral ink, never red failed counts; below 10
  deployments show counts (`successShare` in `app/src/lib/format.ts`; user decision 2026-12-01).
- Publishing: `dp publish --week <week>` uses the branch `publish/<week>`; once that week was merged, pass a new
  `--branch` (PRs #6 and #7 were both W49).
- GitHub access is read-only. Never push, open pull requests or publish to the CDP app without the user's go.

## Roadmap work

Roadmap items are delivered through the agent team: `/deliver <item>` (`.claude/skills/deliver/SKILL.md`,
`docs/agent-team.md`). Decisions, dissent and test results go in `BOARD.md` ("Roadmap decisions").

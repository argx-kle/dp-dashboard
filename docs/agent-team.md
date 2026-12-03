# Agent team

How roadmap items are decided, built and tested. The Product Owner is the main Claude Code session running `/deliver <item>`
(`.claude/skills/deliver/SKILL.md`); the other seven roles are subagents in `.claude/agents/`. Decisions are logged in
`BOARD.md` ("Roadmap decisions"). The roadmap backlog is in `BOARD.md` ("Roadmap backlog").

## Roles

| Agent | Owns | Must always ask |
| --- | --- | --- |
| Product Owner (orchestrator, main session) | Backlog, priorities, decision log, final call | "What user problem does this solve, and what do we drop if we add it?" |
| `requirements-analyst` | User stories, acceptance criteria, ambiguity flags | "How would we know this is done? What does the user see?" |
| `data-integration` | Spec parsing, metadata ingestion, pipeline tables, input ports | "Where does this data come from, how fresh is it, and what happens when it's missing?" |
| `ux-visualization` | Tabs, hive visual, filters, banners, labels | "Can a first-time executive read this in 10 seconds without help?" |
| `platform-release` | CDP hosting, environments, size budget, release gates | "What breaks if we ship this today, and how do we roll back?" |
| `privacy-compliance` | Anonymization, GxP, confidentiality levels | "Could this identify a person or expose restricted data?" |
| `critic` | Challenges every proposal, runs pre-mortems | "What's the strongest argument against this? What did we assume without evidence?" |
| `qa-test` | Test plans, test runs, regression checks | "What test would prove this decision wrong?" |

## Message format

Every message is one block, one claim:

```
from: <agent>
to: <agent | all>
type: PROPOSAL | QUESTION | CHALLENGE | ANSWER | DECISION | REFLECTION | TEST_RESULT | BLOCKER
item: <backlog id, e.g. 1.3>
claim: <one sentence>
evidence: <file:line, command output, data source, or "none">
assumptions: <list>
open_questions: <list>
confidence: low | medium | high
```

## Rules

1. No proposal moves forward until it has at least one CHALLENGE and an ANSWER to it.
2. The Critic challenges every DECISION. If the Critic still disagrees, the dissent is recorded in the decision log.
3. A claim with `evidence: none` is an assumption and cannot be the only basis for a decision.
4. Questions are specific and answerable ("Does the domain filter persist when switching to Product Detail?"), never "Is this good?".
5. Any agent can raise a BLOCKER on privacy, compliance or data integrity. Only the Product Owner clears it, with a written reason.
6. Short messages. One claim per message.

## Question bank

- Scope: is this V1, or are we adding it because it's easy?
- Data: what if the metadata source is late or missing? Does the view fall back gracefully?
- Users: which user asked for this, and does a different user lose something because of it?
- Metrics: could this number be misread (deployments vs commits)?
- Privacy: does showing owner names cross into tracking individuals?
- Visuals: does it still work with 5 domains and with 500 products? On a projector? On a phone?
- Release: does the "In Development" banner cover the gap until qualification, or do we need access restrictions too?

## Workflow loop

```
Backlog item → Analyst: story + criteria → Specialist: PROPOSAL → Critic: CHALLENGE → answered? (no → PROPOSAL again)
→ Product Owner: DECISION (Critic challenges, dissent logged) → all involved: REFLECTION → QA: TEST_RESULT
→ pass? (no → PROPOSAL again) → build, commit, log
```

## Reflection gate (after every decision, before testing)

Each involved agent answers:

1. What did we assume that we haven't verified?
2. What evidence would change this decision?
3. What did we drop or defer, and who feels that?
4. Did we solve the original "why", or a simpler version of it?
5. Which part am I least confident in?

The Product Owner summarizes the answers in the decision log. Any confidence rated `low` sends the item back for one more
challenge round. After testing, the Critic answers "If this fails in front of executives, what is the most likely
reason?" and that answer goes into the risk list (`BOARD.md`, Open items).

## Guardrails every agent applies

- Real register values, inbox files and GitHub extracts never enter git (`inbox/`, `state/`, `out/` are ignored).
- No individual-level tracking: never read or emit developer or admin logins, commit authors or email addresses. Owners
  appear as display names (Data Product Owner per product, domain lead per domain). One exception (user decision
  2026-11-23, item 1.3): when no name exists, a product's owner shows by work email in the owner field only, as the
  repository declares it (since 2026-12-01 a team head too, with no "default" label); pipeline/privacy.py allows
  nothing else.
- Template size budget: `tests/e2e/test_dashboard.py` (`SIZE_BUDGET`), ADR-001.
- Platform mode: real weeks have no gate dates, so `hasGates()` (`app/src/lib/platform.ts`) hides gate-based views.
  Every feature must work in both modes.
- Every schema change: `schema/snapshot.schema.json`, `pipeline/contracts.py`, `cd app && npm run gen:types`, a row in
  `BOARD.md` "Contract change requests", the definition in `docs/metric-definitions.md`.
- Plain, factual wording (Simplified Technical English), no all-caps, brand tokens from `app/src/styles/tokens.css`.
- Read-only towards GitHub: `dp fetch-github` only issues GET and GraphQL queries.

## Test plan for Phase 1

| Item | Test | Pass criteria |
| --- | --- | --- |
| 1.1 Domain filter | Select each domain, then switch tabs | Only that domain's products appear on every tab |
| 1.2 Tabs | Five-second test with a non-technical reviewer | Reviewer can say what each tab is for |
| 1.3 Ownership | Compare against `domain-owners.yaml` and spec owners | 100% match, no developer names or emails, missing owners flagged |
| 1.4 Deployments label | Count runs for a sample repository | Dashboard number matches the run count; wording says what a run is |
| 1.5 Hive visual | Render with 5 and 500 products | No overlap, labels readable |
| 1.6 Banner | Load every route | Banner always visible |
| 1.7–1.8 Interaction map | Seed a known dependency, add a broken spec | Known link appears, broken spec is flagged |
| Privacy (all) | Search the snapshot and HTML for logins and emails | None found outside owner fields (pipeline/privacy.py) |
| Regression | Full test suites | Stages, health, trend chart unchanged |

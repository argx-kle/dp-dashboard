# Board

Product-owner decisions, open items, contract changes and the status log. Newest entries go at the bottom of each table and at the top of the status log.

## Decisions (product owner)

| Date | Decision |
| --- | --- |
| 2026-10-05 | Build the vertical slice (I0+I1) first; PO reviews look and numbers at H2 before I2 starts. |
| 2026-10-05 | Stack: React + motion + TanStack Table + custom SVG charts; template budget 600 KB (ADR-001). |
| 2026-10-05 | Look: restrained executive. react-bits CountUp, SpotlightCard, AnimatedList, Stepper, GooeyNav, GlareHover. No backgrounds. |
| 2026-10-05 | Git: one commit per completed task. |
| 2026-10-05 | Slice computes all five headline metrics plus the supporting metrics and flags the executive page needs, so H2 shows real numbers in every tile. |
| 2026-10-06 | H2 feedback: dark background, no draft watermark, no all-caps, few fonts per view, domain cluster map with a red/orange/yellow/green signal per product, GlareHover on view navigation. |
| 2026-10-06 | Brand: argenx PowerPoint template 3.0 and Portals guidelines; fonts Instrument Sans + Inria Serif italic (downloaded, SIL OFL). |
| 2026-10-06 | Redesign direction: the category-standard executive dashboard at the craft of Linear, Vercel and Apple Health's summary (impeccable roll declined for canon). ADR-002. |
| 2026-10-07 | Inventory plan approved: platform files (NextData, validation tool) feed product identity and readiness; business domain stays with the register; EDP team layer becomes the pod; never-reviewed rows show "Not yet reported" instead of "Not updated". Governance tooling and glossaries are not counted by default (crosswalk can override). |
| 2026-10-07 | Domain table with expandable rows on the executive Table view (collapsed) and the products page (expanded). Template budget raised from 600 KB to 640 KB instead of trimming code (ADR-001). |
| 2026-10-07 | PO feedback round: title-case "Data Product Delivery"; no sign-off chip in the header; domain rows with disclosure triangles (executive Table view and Products page); "Data product owner" column; calm neutral flags, emphasised numbers; fuzzy order-independent product search; map labels hugging their clusters; products table with pinned header, frozen columns, drag-to-pan and a draggable scrollbar. TanStack Table removed. |
| 2026-10-07 | One domain table: the cloud session's `DomainGroupTable` (PR #1) and the local feedback build overlapped. Kept the local build (DPO column, calm flags, search, scrolling table, no TanStack) and carried over PR #1's signal counts per domain, "n of N shown", print behaviour, and its axe and signal-count checks. Budget stays at PR #1's 640 KB. |
| 2026-10-07 | Domains corrected (everything is commercial): Patient, HCP, Market access, Channel partner, Revenue / vials, Medical affairs, Logistics, plus Unknown; the word Commercial is not shown. (Superseded 2026-10-08, ADR-003: TechOps, R&D and G&A added as areas.) Mapping by product name in `registry/product-domains.yaml` (committed, real names allowed in the private repo), then name rules, then team. EDP team sub-groups dropped; the team is shown on the product page. |
| 2026-10-07 | Second demo with real product and domain names and made-up values (`demo/index-named.html`). Front page: Technical readiness (renamed from Readiness) above Speed and adoption; Reporting coverage moved to the end; both stay conditional. Removed from the code: in-flight age, spec complete, owner coverage, the 12 reserved stubs, and the domain view's leading-indicators table. NextData link on each product page. |
| 2026-10-07 | Clean version (branch `clean-version`): dead code removed; pods removed everywhere (no data had one), including the register's `pod` column; the `dp export` placeholder removed until the PDF export is built; `registry/fields.yaml` removed (nothing read it); design-tool working files removed; plans moved to `docs/archive/`; this board trimmed to decisions, open items and the log; one-command setup (`scripts/setup.sh`). |
| 2026-11-03 | Platform first while the register has no gate dates: the app hides the gate-based views (pipeline unchanged) and leads with delivery. Two new insights: the platform stage map (furthest step on the promotion path per product, failing now) and Delivery health (failing now, production commits without validation, time to recover, onboarding). Product pages open with delivery. Deferred: build quality from the audit workbook (component heatmap, P1 backlog, maturity) and inventory reconciliation. |
| 2026-11-09 | Progress first: failure metrics are of little value to the audience. The overview, map and product pages lead with delivery progress (repositories on the platform, teams, validation, production, successful deployments, momentum, recent milestones); failure rate, failing now, production attempts, production without validation and time to recover move to a folded "Deployment reliability" section at the end of the Delivery view; `runtime_failing` and `deploy_failure_rate` leave the readiness strip (still computed and defined). With gate dates, Speed and adoption sits right under the map. Two packs for week 46: real data, and a consumption scenario (real platform files, made-up register with usage, labelled in the header). |
| 2026-11-09 | Weeks are named by their date ("Week of 9 Nov 2026", axis labels "28 Sep"), never by their number. The repository table keeps the key columns: team, status, type, classification, last production deploy, failed share (no counts, no production deploy count, no sparkline). The finish-spec score is no longer shown (still computed). New: product type (source-aligned, aggregated, consumer-aligned) and data classification (C1–C4) from each repository's `nextdata/spec.py`, as filters on the repository table and the products list, a column in both, and a classification block on each product page with the glossary definitions. |
| 2026-10-30 | GitHub becomes a platform source. The read-only extract moves into this repository as `dp fetch-github` (writes `inbox/github/`). Three readiness metrics: never deployed to production, production deploys per shipping product (30 days), deployment failure rate (30 days). The warning for production environments without protection rules was not taken (none has any today). |

## Roadmap backlog

Product development plan of 2026-11-20 (roles only, no names). Items are delivered with `/deliver <item>` through the
agent team (`docs/agent-team.md`). Design principles: portfolio-level over task-level; automated platform telemetry over
manual data; no individual-level tracking; ship early behind a clear "In Development" label.

| # | Feature | Status | Note |
| --- | --- | --- | --- |
| 0.1 | Six business lifecycle stages | Done | ADR-003. Hidden on real weeks while no product has a gate date (platform mode). |
| 0.2 | Domain health indicator | Done | ADR-003 pace rule. Shows Ahead / On track / Behind / Off track; the roadmap names three states (On Track / At Risk / Off Track): kept as built. |
| 0.3 | Enterprise-wide domain scope | Done | Commercial, TechOps, R&D, G&A. |
| 0.4 | Weekly delivery trend chart | Done | Go-lives per week (gates mode); deployments per week on the Delivery view. |
| 0.5 | Structured input tables for the warehouse | In progress | Today file-based (inbox); no warehouse load in this repository. |
| 0.6 | Hosting on the internal developer platform | In progress | CDP app `tech-delivery-dashboard-prod.argenx.io`, Okta, `dp publish`. |
| 1.1 | Top-level domain filter, kept across tabs | Planned | |
| 1.2 | Tabs: Executive Summary, Domain Deep Dive, Product Detail | Planned | No duplicated widgets. |
| 1.3 | Ownership: domain lead per domain, Data Product Owner per product | Planned | From the register, `nextdata/spec.py` and the onboarding repository's `domain-owners.yaml`; display names only (user decision 2026-11-20). |
| 1.4 | "Deployments per week" definition | Planned | User decision 2026-11-20: keep counting deployment runs (each install of a version in Dev, Validation or Production), fix the wording. The roadmap's "PRs / merges between branches" is not what is counted. |
| 1.5 | Hexagon "hive" cluster visual | Planned | Readable at 100+ products. |
| 1.6 | "In Development" banner | Planned | Every page. |
| 1.7 | Data product interaction map | Planned | Cross-domain links visually distinct. |
| 1.8 | Dependency parsing from repository spec files | Planned | Unparseable specs flagged, not skipped. |
| 1b.1 | Classification filters: GxP, confidentiality, data integrity, product type | Fast-follow | All seven spec classification kinds are already read; confidentiality keeps the spec codes C1–C4 (user decision 2026-11-20). |
| 1b.2 | Product type breakdown per domain | Fast-follow | |
| 2.1 | Anonymized consumption metrics | Deferred | Until telemetry can filter out bots. |
| 2.2 | Runtime query tracking | Deferred | Until stable telemetry pipelines exist. |
| 2.3 | Infrastructure cost tracking | Deferred | Until the central FinOps data product is released. |
| 2.4 | Target delivery dates and milestones | Deferred | Until an automated milestone source exists. |

Out of scope: scraping Jira tickets and auditing granular checklists.

## Roadmap decisions

Logged by the Product Owner at the end of each `/deliver` item.

| Date | Item | Decision | Dissent (Critic) | Lowest-confidence reflection | Test result |
| --- | --- | --- | --- | --- | --- |
| 2026-11-20 | 0 Size budget | Template budget 720 KiB (user's choice), ADR-001 revision with the layer table and open times; Inria Serif subset to "Delivery" now (−24,992 B), guarded by AT-FONT-01..03; showcase pack timed in e2e (< 2 s); each Phase 1 item reports its template delta, and an item is deferred rather than the budget raised again. | Open time and size are proven only for local `file://` opens and packs up to 1.36 MB, while Phase 1 will ship packs of about 1.45 MB or more opened through the CDP app. | Medium (Critic, Platform): the 4x-throttle margin (0.18 s) is checked once per phase, not per item; no timed open through the CDP app yet. | Pass: template 628,989 B of 737,280 B (85%); 238 acceptance, 61 component, 63 e2e. |

## Open items

| Item | Owner | Note |
| --- | --- | --- |
| Metric definitions sign-off (checkpoint H1) | PO, program lead, EDP Governance Lead | `docs/metric-definitions.md` is still a draft. |
| PDF one-pager export | – | Not built. Until then, print the executive overview from the browser (it fits one A4 landscape page). |
| Freshness warning for inbox files | – | The definitions promised a warning for files older than 7 days (`SOURCE_STALE`); it was never built and was taken out of the definitions on 2026-10-07. Validation results already have `VAL_STALE`. |
| Link colour | PO | Link Blue shares its hex with Data Blue (#74CBE5); see DESIGN.md. |
| Past-quarter bars link to their products | A3 | Contract change request below (`TrendPoint.urns[]`). |
| Release 2: connectors and hosting | – | See the archived plans in `docs/archive/`. |

## Contract change requests

| Date | Requested by | Change | Decision |
| --- | --- | --- | --- |
| 2026-10-05 | A1 | Snapshot adds `quarter`, `domains[]`, `registry{metrics,flags}`, `MetricValue.urns[]`, `MetricValue.reason`, `ProductRow.iteration`, `ProductRow.lastGate`, `DataQualityItem.file/row`. Definitions page and "every number links to its products" need them. | Accepted (A1), schema 1.0 |
| 2026-10-05 | A3 | `TrendPoint.urns[]` so past-quarter bars can link to their products (today only the current quarter links, through `certified_qtd`). | Open |
| 2026-10-07 | A1 | Snapshot adds optional `reporting[]` (data coverage), `ProductRow.nextdata`, `ProductRow.platformDomain`, `MetricDefinition.coverage`, `ComponentScore`; `ValidationSummary` gains `score`, `components`, `ownerStatus`, `keyids` and its `p1Findings`/`firstRunPass` become optional; signal adds `unreported`. All additive for readers. | Accepted (PO approved the inventory plan), schema 1.0 |
| 2026-10-07 | A1 | `NextDataSummary` gains `url` and `team`, `NextDataDeployment` gains `url`. Additive. | Accepted (PO asked for the NextData link) |
| 2026-10-07 | PO | Clean version: remove `DomainInfo.pods`, `ProductRow.pod`, `ValidationSummary.firstRunPass` and the source status `stale`. None was ever filled or shown; the app is the only reader and changes with it. | Accepted, schema 1.0 |
| 2026-10-30 | A1 | `MetricValue.source`, coverage kinds and `ReportingItem.kind` gain `github`; `ProductRow.github` (`GithubSummary`: repo, url, lastProdDeploy, prodDeploys30d, deploys30d, failed30d). Additive. | Accepted (GitHub source), schema 1.0 |
| 2026-11-02 | A1 | Snapshot adds optional `delivery` (`Delivery`, `DeliveryEnv`, `DeliveryTotals`, `DeliveryWeek`, `DeliveryTeam`, `DeliveryRepo`, `RepoEnv`): every repository in the GitHub extract and how it deploys. Additive. | Accepted (PO asked for the real GitHub data), schema 1.0 |
| 2026-11-09 | A1 | `GithubSummary` and `DeliveryRepo` gain optional `classification` (kind → code); `Delivery` gains optional `classification[]` (`ClassificationKind`, `ClassificationCode`: the names and definitions). `dp fetch-github` writes `github/specs.csv`. Additive. | Accepted (PO asked for type and classification), schema 1.0 |
| 2026-11-09 | A1 | Snapshot adds optional `notice`; `Delivery` gains `milestones[]` (`DeliveryMilestone`: repo, urn, env, at); `DeliveryTotals` gains `succeeded30d`; `DeliveryWeek` gains `succeeded`; `DeliveryTeam` gains `succeeded30d` and `reached` (repositories per step). Additive. | Accepted (progress first), schema 1.0 |
| 2026-11-03 | A1 | `GithubSummary` gains `reached`, `failingNow`, `recent[]` (`GithubDeploy`) and `weekly`; `Delivery` gains `broken[]` (`DeliveryBroken`) and `bypass[]` (`DeliveryBypass`); `DeliveryTotals` gains `brokenNow`, `pathEnvs`, `bypass30d`, `prodCommits30d`, `recoveryHours30d`, `onboarded`; `DeliveryWeek` gains `firstDeploys`; `DeliveryRepo` gains `reached` and `failingNow`. Additive. | Accepted (platform first), schema 1.0 |

## Status log

- 2026-11-19 · Development moves to `argenxDataAI/delivery-dashboard`; the dashboard is served by the CDP app `argenxDataAI/cdp-apps-tech-delivery-dashboard` (`tech-delivery-dashboard-prod.argenx.io`, Okta, tier 1), approved 17 Nov. New `dp publish`: opens a pull request that puts a signed-off week (or, with `--demo`, the showcase) in the CDP app's `app/pack/index.html`; merging deploys. The 17 Nov deploy (second attempt, after `DEPLOY_ENV` moved from prod to dev) succeeded and serves the showcase week (1.3 MB pack); a re-run on 19 Nov failed at the Azure login ("No subscriptions found"), so new publishes will not deploy until the platform team fixes it. Open: `DEPLOY_ENV` is dev while the host says prod (platform team).
- 2026-11-09 · Classification and a cleaner repository table. `dp fetch-github` re-read 96 repositories and, for the first time, their specs: 67 link classification terms (57 source-aligned, 9 aggregated, 1 consumer-aligned; 51 public, 4 internal, 7 confidential, 4 strictly confidential). 51 of the 66 that state a data classification say C1 Public, the template default, including 10 patient and claims repositories such as cp_patient_registry: worth a check with the owners. Weeks shown by date; spec score hidden. Template 635 KiB of 640 KiB.
- 2026-11-09 · Progress first, and two week-46 packs. `dp fetch-github` read 96 repositories, 4,016 deployments and 10,595 statuses in 104 s. Real week 2026-W46: 83 counted repositories on the platform (+27 in 4 weeks, 12 first deployed in W45), 12 teams, 17 reached validation (11 in the 2 Nov extract), 6 in production (latest 5 Nov), 942 successful deployments in 30 days; 23 validation or production firsts in 12 weeks. Scenario (`scripts/make_scenario.py`): the same 51 products, 18 live, 4 certified in Q4 against a target of 7 (5 forecast), median 139 days to production, 153 to first consumer, 37.5 active users per live product, 2 certified but unused. NextData (7 Oct) and validation (14 Oct) not refreshed. Template 630 KiB of 640 KiB.
- 2026-11-03 · Platform-first app: gate views hide while no product has a gate date and come back on their own. Real week 2026-W45: 46 of 106 repository steps failing now; 2 of 2 production commits in 30 days never deployed to validation (35 of 59 over the whole extract); median time to recover 2.9 h; 71 repositories onboarded, 22 of them in W41. 224 acceptance, 61 end-to-end (15 new, on a pack with no gate dates) and 55 component tests green; template 627 KiB of 640 KiB.
- 2026-11-03 · v2 published: project moved to the repository root; unused code removed (react-bits AnimatedList, two unused helpers); documentation brought in line with the code (Delivery view, domain health and stage rings, data-quality codes, showcase of 60 products); `.gitattributes` added; version 2.0.0.
- 2026-11-02 · Delivery view (`#/delivery`) and an overview panel built from the GitHub extract alone: headline numbers, promotion path, 12 weeks of deployments, teams, and every repository. Real week 2026-W45: 71 counted repositories; 6 reached production, the last on 8 Oct; 1,065 deployments in 30 days, 35% failed; 15 production attempts, 13 failed. `prod_deploy_frequency` now uses products whose repository has reached production. Template 620 KB of 640 KB.
- 2026-11-02 · First live pack, week 2026-W45 (draft, not approved): `dp fetch-github` read 81 repositories, 3,433 deployments and 8,626 statuses in 99 s; inbox completed with the NextData export of 2026-10-07 and the validation audit workbook of 2026-10-14; crosswalk and register seeded, neither reviewed. 51 products, 38 with a repository, 44 with a validation score; 0 blockers, 133 warnings (no plans in the seeded register, 31 repositories not in the register, validation results older than 14 days). The validation reader now reads the audit workbook (`Data product` column, AT-PLAT-05b); before, it reported "no keyid column". 211 acceptance and 40 end-to-end tests green (`PLAYWRIGHT_CHANNEL=msedge` runs them in the installed Edge).
- 2026-10-30 · GitHub source: `dp fetch-github` connected as a member of argenxDataAI and read 80 repositories, 3,366 deployments and 8,428 statuses in 82 s with no failed request. 209 acceptance (AT-GH-01..14, AT-GH-FETCH-01..04, AT-GOLD-04), 40 end-to-end (run in Edge: Playwright's Chromium download is blocked on the BearingPoint network) and 47 component tests green; template 589 KB of 640 KB. Against the named demo's 42 active products, 33 match a repository by name alone; the `iqvia-*` products share one repository (`edp-ops-dp-iqvia`) and are left unmatched.
- 2026-10-07 · Clean version: 159 acceptance, 32 end-to-end, 36 component tests green; template 570 KB of 640 KB. Both demos rebuilt; their numbers are unchanged. The `ND_NOT_IN_REGISTER` warning now names the EDP team (it read the always-empty pod and said "no team"), and the data-quality report's Team column shows the team for the same reason. A real register that still has a `pod` column gets one `UNKNOWN_COLUMN` warning until the column is deleted.
- 2026-10-07 · Real domains round: 160 acceptance, 32 end-to-end, 36 component tests green; no page overflow from 390 to 1920 px; template 572 KB of 640 KB. Three packs built: made-up demo, named demo, real inbox (44 products: HCP 13, Market access 11, Patient 9, Unknown 8, Channel partner 2, Revenue / vials 1). New domain registry and name rules (AT-PLAT-09b, 09c), named demo generator (AT-DEMO-01..03), Technical readiness strip (AT-E2E-22), NextData link and EDP team on the product page (AT-E2E-19).
- 2026-10-07 · Platform sources merged: NextData and validation readers, product identity rules, crosswalk and register seeding (AT-PLAT-01..15); `ND_*` and `VAL_*` checks, readiness, data coverage and "Not yet reported" (AT-PLAT-20..27); app coverage strip, readiness row, platform facts and column (AT-E2E-17..21).
- 2026-10-07 · PO tweaks: Products domain rows total only, no custom scrollbar, hover names on signal marks. 97 acceptance, 22 end-to-end, 26 component tests green; template 548 KB of 640 KB.
- 2026-10-07 · Merged PR #1 (cloud session) with the local feedback round into one domain table (header title case, disclosure triangles, DPO column, calm flags, fuzzy search, map labels, scrolling table): 97 acceptance, 22 end-to-end, 26 component tests green; no page overflow from 390 to 1920 px; template 551 KB of 640 KB.
- 2026-10-06 · H2 redesign built and reviewed (health signal per product, dark argenx theme, overview with rings and cluster map, GlareHover tabs, all views redesigned, DESIGN.md): 97 acceptance, 16 end-to-end, 15 component tests green; template 597 KB of 600 KB; no overflow from 390 to 1920 px.
- 2026-10-05 · I1 vertical slice complete on synthetic data (readers, lifecycle, metrics, flags, data-quality checks, `dp check/build/approve`, app template): 95 acceptance tests, 11 component tests, 13 end-to-end checks green. Template 487 KB, opens from `file://` in well under 2 s. `dp approve` and slip counting came forward from I2/I3 because the snapshot needed `baselineDate`/`slips`.
- 2026-10-05 · I0 contracts written (inbox contract and register template, snapshot schema and TypeScript types, registries, fixtures and golden snapshot); toolchains installed (Python 3.13 venv, Node 22).

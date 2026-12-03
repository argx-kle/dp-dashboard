# Metric definitions (checkpoint H1)

Oct 5, 2026 · Draft for approval by the product owner, program lead and EDP Governance Lead.

Everything below is what the pipeline computes. The acceptance tests in `tests/acceptance/` are written from this document, not from the code. Changing a definition here is a contract change.

## Conventions

| Term | Definition |
| --- | --- |
| Week | ISO week, e.g. `2026-W41`. |
| As-of date | The Friday of the reported ISO week, unless `dp build --as-of` overrides it. Gate events after the as-of date are a blocker. |
| Quarter | Calendar quarter containing the as-of date (Q4 = Oct 1 to Dec 31). |
| Trailing 182 days | The half-open window `(asOf − 182 days, asOf]`. |
| Active product | A product that is neither Retired nor Cancelled. |
| Live product | Status Live or Live · in revision. |
| Median | Standard median. With n below `min_n` (3) the raw values are listed instead of hiding the number. |
| Self-reported | A value typed by a DPO into the register. Always labelled as such until the Snowflake connector replaces it. |
| Area | The level above the domain (`area` in `registry/domains.yaml`): Commercial (Patient, HCP, Market access, Channel partner, Revenue / vials, Medical affairs, Logistics), TechOps, R&D, G&A, and Unassigned for Unknown. Added 2026-10-08. The executive views hide an area or a domain with no products. |

## Status mapping

Gate events are ordered by date. Iteration 1 starts at G1; each G5 starts a new iteration. The status comes from the most recent event.

| Most recent event | Stage | Status |
| --- | --- | --- |
| None (URN reserved) | Inception | In design |
| G1 Intake | Discovery | In design |
| G2 Contract | Design/Develop | In build |
| G3 Build | Test/Launch | In certification |
| G4 Certify (GA) | Operate/Support | Live |
| G5 Revise, after a first G4 | Discovery (scope change) or Design/Develop (bug fix) | Live · in revision |
| G6 Retire | Retire | Retired |
| `cancelled_on` set | unchanged | Cancelled |

`firstG4Date` is the earliest G4 event. `daysInStage` is days from the most recent event to the as-of date, or from `reviewed_on` (else 0) when there is no event.

A G2, G3 or G4 after a G5 continues the new iteration. The status after a G5 followed by G2 is still Live · in revision until the next G4.

## Lifecycle stages (added 2026-10-08)

The executive views name six business stages instead of gate codes (`ProductRow.lifecycle`). Gates stay the governance record: the product page lists them, as the stage each one opens, in its stage history.

| Stage | Starts when | Status |
| --- | --- | --- |
| Ideation | Registered, no gate passed | In design (no event) |
| In design | G1 Intake passed, or a G5 scope change before any G4 | In design |
| In development | G2 Contract passed | In build |
| In testing | G3 Build passed | In certification |
| Live | G4 Certify passed; stays Live during a G5 revision | Live, Live · in revision |
| Failed / retired | G6 Retire passed, or `cancelled_on` set | Retired, Cancelled |

Each stage fills one more quarter of the circle, clockwise from 12 o'clock, on one green ramp that gets brighter as the product advances (product-owner choice, round 5): Ideation grey-green dotted ring, In design 1/4, In development 2/4, In testing 3/4, Live 4/4 in the brightest green, Failed / retired red double ring. A yellow dot marks a product with a flag ("Needs attention" in the legend). The hover card shows the stage and the next gate with its date ("G4 Certify · 20 Oct"). On the map (the hive, since 2026-11-22) the same stages are fill levels of a hexagon: In design 1/4 full to Live full, Ideation a dotted outline, Failed / retired a red double outline.

### Gates

Drafted from the gate names of the Data Product Governance Framework; to be confirmed by the EDP Governance Lead.

| Gate | What passing it means | Opens |
| --- | --- | --- |
| G1 Intake | The portfolio accepts the idea. The business owner and the use case are named. The URN is reserved. The delivery clock starts. | In design |
| G2 Contract | The team and the consumers agree the data contract: schema, meaning, quality rules, service levels and access. | In development |
| G3 Build | The team builds the product on the platform to its contract. Pipelines, tests and documentation are complete. | In testing |
| G4 Certify (GA) | The product passes certification. It is published and available to all users. The first G4 counts as certified. | Live |
| G5 Revise | A live product opens again for a scope change or a fix. A new iteration starts. The product stays Live. | New iteration |
| G6 Retire | The team removes the product from service. A product cancelled before go-live counts as failed. | Failed / retired |

Reasons name the gate: "G4 Certify was due 20 Oct, 31 days overdue".

## Headline metrics (executive tiles)

| Id | Rule | Edge cases |
| --- | --- | --- |
| `certified_qtd` | Count of products whose `firstG4Date` falls in the current quarter. Shown against the Targets sheet for the quarter. | Re-certifications after G5 are not counted; the first G4 decides the quarter. |
| `cycle_time_g1_g4` | Median of `firstG4Date − G1 date`, over products whose `firstG4Date` is in the trailing 182 days. | A product with G2 to G4 but no G1 is a blocker (`NO_G1`). |
| `time_to_first_consumer` | Median of `firstConsumerDate − G1 date`, over products whose `firstConsumerDate` is in the trailing 182 days. | Source label (self-reported or snowflake) carried through. |
| `active_users_median` | Median of `activeUsers30d` over Live products that have a figure. | Live product without a figure is excluded and gets a warning. |

The executive strip shows, in this order: median time to production (`cycle_time_g1_g4`), median time to first consumer, median users per live product, and certified this quarter against its target. `inter_product_share` (live products used by other products) was removed on 2026-10-08 (product owner): too complex to show and track accurately for now. `input_products` stays in the register and on the product page.

## Supporting metrics

| Id | Rule |
| --- | --- |
| `live_count` | Live products. |
| `pipeline_count` | Products In design, In build or In certification. |
| `certified_unused` | Live products with `firstG4Date` 60 or more days before the as-of date, `activeUsers30d` equal to 0 and no consuming product. A missing usage figure is a warning, not an unused product. |
| `g4_forecast` | Active products without G4 whose `planned_ga_date` is in the current quarter and on or after the as-of date, and whose next gate is not OVERDUE. |

These feed the domain table, the map's rings and the BEHIND flag; they are not shown as separate indicator tiles. Removed 2026-10-07 (product owner): `in_flight_age`, `spec_complete`, `owner_coverage` and the reserved stubs for later releases. Counts already shown elsewhere are not repeated as indicators.

## Flags

| Flag | Level | Rule | Signal |
| --- | --- | --- | --- |
| BEHIND | Domain | Health at risk or off track (below target once the quarter is closed). No target, no flag. | Red |
| OVERDUE | Product (active) | `asOf > planned_next_gate_date + 14 days` and the planned gate is not yet passed. | Red |
| SLIPPING | Product (active) | `planned_ga_date` moved later two or more times since its baseline (weekly snapshot comparison). | Orange |
| UNUSED | Product (active) | Same rule as `certified_unused`. | Orange |
| NO_DPO | Product (active) | G1 passed and no named owner: none recorded or not confirmed (item 1.3; since 2026-12-01 a team head the repository names is a named owner; see "Owners"). | Yellow |
| NOT_UPDATED | Product (active) | `reviewed_on` older than 14 days. A product never reviewed is shown as "Not yet reported" instead (changed 2026-10-07: during onboarding every row would otherwise be flagged). | Yellow |
| PENDING_URN | Product | URN starts with `pending:`. | Yellow |

## Domain health (added 2026-10-08, pace rule from 2026-10-08 round 2)

Health is a forecast per domain, and for the organisation, per quarter (`snapshot.health`), never a colour per product. It compares delivery with what was expected **by today**, not with the final target (product-owner decision):

- `elapsed` = days from the quarter start to the as-of date, inclusive, divided by the days in the quarter
- `expected` = target × `elapsed`, rounded to the nearest whole product (halves up), so the numbers on screen are the ones judged
- `pace` = `certified_qtd` ÷ `expected`

| Health (three states since 2026-11-23, ADR-003) | Current quarter |
| --- | --- |
| On track | pace ≥ 90% |
| At risk | 70% to 89% |
| Off track | below 70% |
| No target | no row in the Targets sheet for the quarter |

`ahead` (a detail, not a state) is true when an On track domain has pace ≥ 110%, or something certified while `expected` is 0, so the app can show "On track (ahead of pace)". While `expected` is 0 (less than half a product due: early in a quarter, or a small target) a domain is On track; a target of 0 works the same way. Approved snapshots written before 2026-11-23 can hold the old fourth state `ahead`; it reads as On track. A closed quarter has nothing left to be at risk of: it reads Above target (`certified > target`), Met target (=) or Below target (<). BEHIND on `certified_qtd` means at risk or off track (below target once closed). `forecast` (on plan by the quarter end) and `late` (go-live due by the quarter end, not on plan) stay in the snapshot as context for the summary; they no longer decide the health.

The executive summary gives one fact per line ("At risk. 11 data products live." / "13 expected by today." / "Quarter target: 23 by 31 December."), then names the domains not on track by their health word ("Market access and G&A are off track. TechOps is at risk."), with a key that names every part of the ring (live, on plan, not planned, late, the expected-by-today tick), and a status board: three columns, Off track, At risk and On track (Below, Met and Above target once closed), each domain a `certified/target` pill in its column. "On track (ahead of pace)" (`ahead`) is a detail, never a column or badge: in the pill's and the ring's tooltip, and beside the badge on the domain page. Where the health word is shown, the BEHIND flag's word "Behind" is not; the flag keeps its label in the flag list on the Definitions page (app side of 1.9, 2026-11-23). Health marks are icons in colour: trend up, green (above target); check, green (on track, met target); warning triangle, orange (at risk); stop sign, red (off track); trend down, red (below target). Each pill fills by certified ÷ target, and shows the numbers as **certified**/target. Health is not shown in "Products by domain": that section shows the products at one date.

## Quarter selector (added 2026-10-08)

The executive overview opens on the current quarter; the selector offers the four trend quarters (`#/?q=2026-Q3`). Each closed quarter is rebuilt as it stood on its last day (`snapshot.quarters`): gate events up to that day, products that had passed a gate by then, cancellations up to then, the quarter's targets. Stages, certified, time to production, time to first consumer and health are therefore exact. Plans, flags and usage are only known for the current week, so a closed quarter forecasts nothing, raises no flag and shows usage (`active_users_median`, `certified_unused`) as null with the reason; the attention list is replaced by the products that went live in the quarter.

## Product signal (ranking only since 2026-10-08)

Each product still carries one signal (ADR-002). Since 2026-10-08 it is not drawn: it orders the "Needs attention" list. The rules:

| Signal | Rule | Ring |
| --- | --- | --- |
| Grey, "Retired or cancelled" | Status Retired or Cancelled | Dotted |
| Red, "Off track" | Most severe flag signal is red | Double |
| Orange, "At risk" | Most severe flag signal is orange | Broken (one quarter missing) |
| Yellow, "Attention" | Most severe flag signal is yellow | Dashed |
| Hollow, "Not yet reported" | Active, no flags, and its DPO has never reviewed the row (`reviewed_on` empty) | Thin, no fill |
| Green, "On track" | Active, no flags, reviewed | Solid |

Which flag raises which signal is set in `registry/flags.yaml`. The "Needs attention" list orders flagged products by signal, then by days overdue.

## Technical readiness (added 2026-10-07)

From the platform sources. They move weekly, long before a certification. The "Technical readiness" strip is shown only when validation or GitHub files are in the inbox (below Speed and adoption, on the executive overview and each domain page), with the tiles of the sources present; a metric whose source is missing is null with the reason. Since 2026-12-01 the strip shows three GitHub tiles: "Not yet in production" (`no_prod_deploy`), the median successful production deployments (`prod_deploy_frequency`) and "Median days from repository creation" (`days_to_dev`, `days_to_validation`, `days_to_prod` in one tile). `spec_score_median` is still computed but no longer shown anywhere (strip, coverage, product page and table): the finish-spec score is not relevant to this audience any more. `runtime_failing` (NextData) is no longer computed for real weeks (NextData is not read, 2026-12-01). `deploy_failure_rate` is still computed for older weeks and defined here, but no longer shown: deployment results show as the share that succeeded per environment under Deployment reliability (see Delivery).

| Id | Rule |
| --- | --- |
| `spec_score_median` | Median finish-spec score (validation tool) over active products that have one. Static completeness of the specification, not a launch pass. |
| `runtime_failing` | Active products deployed in NextData whose deployments are all Failed or Unreachable; n is the number of active products deployed. |
| `no_prod_deploy` | Active products whose GitHub repository has not yet deployed to production successfully, up to the as-of date; n is the number of active products with a repository. Added 2026-10-30. Shown as "Not yet in production" since 2026-12-01 (user decision: "No successful production deployment" read as a failure; most of these products are still in Dev or Validation). |
| `days_to_dev`, `days_to_validation`, `days_to_prod` | Median number of days from the day a product's GitHub repository was created (`repositories.csv` `created_at`) to its first successful deployment in that step (Dev `iac-apply-d`, Validation `iac-apply-v`, Production: `github.prod_environments`), up to the as-of date, over the active products that reached the step; a deployment dated before the repository counts as 0. Shown together as one tile, "Median days from repository creation", in the Technical readiness strip. An extract made before 2026-12-01 has no creation dates: the three are null with that reason. Added 2026-12-01 (user request). Dev is usually day 0: the onboarding deploys to Dev the day it creates the repository. |
| `prod_deploy_frequency` | Median number of successful production deployments in the trailing 30 days `(asOf − 30 days, asOf]`, over active products whose repository has deployed to production at least once (GitHub decides, not the register's Live stage); a product with none in the window counts as 0. Added 2026-10-30, pool changed 2026-11-02. |
| `deploy_failure_rate` | Deployments in the trailing 30 days, every environment, whose outcome is failure or error, divided by all deployments with an outcome in that window, over the repositories of active products; n is the number of deployments, the products listed had at least one failure. Pending deployments are not counted. Added 2026-10-30. |

GitHub rules: production is an environment listed in `github.prod_environments` in `registry/platform.yaml` (`iac-apply-p`; GitHub's own production flag is not set on these repositories). A deployment's outcome is its latest `success`, `failure` or `error` status; `inactive` (a success replaced by a newer deployment), `queued` and `in_progress` are ignored, and a deployment without any of the three is pending. Deployments dated after the as-of date are ignored.

## Delivery (added 2026-11-02)

The `#/delivery` view and the Delivery panel on the executive overview come from the GitHub extract alone, so they show real numbers while the register is still being filled. The panel opens the overview while no product has a gate (see "Without gate dates" below), and sits next to Technical readiness once products do. It is shown for the current week only.

**GitHub only, promotion path only (user decision 2026-12-01).** This replaces what the entries below say about NextData and about other environments:
- NextData is not connected. `dp build` does not read `inbox/nextdata/` (`READ_NEXTDATA = False` in `pipeline/platform.py`), so no NextData runtime state, metric (`runtime_failing`), source, check or word reaches the snapshot or the page. "Failing now" comes from GitHub only. A counted GitHub repository is exactly one data product, and the page says "data product" for it.
- Only deployments to an environment of the promotion path count (`PATH_ONLY = True` in `pipeline/build.py`): Dev, Validation, Production. A deployment elsewhere, such as the NextData dev cluster (`nxd.aks.argenx-dev.com`, 230 deployments in the 25 Nov extract) or a destroy run, is in no total, failure count, week or product figure. "Other environments" is therefore always empty.
- Deployment results are shown as the share that succeeded, per environment, Production first ("Deployment success, 30 days: Production 54% · 51 of 95, Validation …, Dev …"), never as one share over every environment, and in neutral ink, never red (user decision 2026-12-01: a failed run is usually retried and fixed, so a failed count is not an alarm). Below 10 deployments the counts are shown instead of a share ("4 of 5"), so "1 of 2" never reads as 50%; a share never rounds to 100% while one failed or to 0% while one succeeded. A product's figures read "23 · 87% succeeded" in the Delivery table, "(87% succeeded)" on its page and one line on the map card, all steps together, with no split by environment ("Deployments, 30 days: 23 · 87% succeeded"; user decision 2026-12-01, concise and high level). `deploy_failure_rate` is still computed for older weeks but no longer shown.
- The "Successful deployments, 30 days" tile says who they came from with the same total as the rest of the page: "by all 100 data products", or "by 97 data products; 3 had no successful deployment in 30 days" (products with at least one successful deployment in the window) (user feedback 2026-12-01: "94 of 96" beside "96" read as two totals). The promotion path counts data products that reached each step at any time, and says so.
- A product that never reached production shows no "last production deployment" at all, instead of "Never". "Never succeeded" stays in the Failing now table, where it is the point.

- **Counted repositories:** every `*-dp-*` repository except tooling and training teams (`exclude_teams`: gov, nxd and, since 2026-11-23 by user decision, training), template, test and placeholder names (the `exclude_*` rules in `registry/platform.yaml`) and crosswalk rows marked not counted. Training repositories are left out of every count the same way as tooling, with the reason "Training repository, not a business data product"; NextData products of the training team too. Excluded repositories are listed behind a toggle and left out of every total. Counted repositories that match no register product are tagged "Not in register".
- **Promotion path:** `github.environments` in `registry/platform.yaml`, in order (Dev `iac-apply-d`, Validation `iac-apply-v`, Production `iac-apply-p`). A repository "reached" a step when at least one deployment there ended in success. Other environments count in the totals only.
- **Window:** `(asOf − 30 days, asOf]`. Deployments are counted when they have an outcome; the success share is success over those (failure or error is the rest).
- **Weekly:** the last 12 ISO weeks up to the as-of date, by the day each deployment started. Since 2026-11-23 the chart shows successful deployments only, split by step of the promotion path (the by-step entry below). A week built before that keeps the earlier chart: "successful" is every deployment whose outcome is success, the rest of the bar is "failed or still running", drawn in a neutral colour, and production successes are marked above the bar.
- **Deployments (wording since 2026-11-20):** the dashboard uses GitHub's noun "deployment" and never "deploy" as a noun. The Definitions page shows these five entries in both modes whenever the GitHub extract is in:
  - *Deployment:* one deployment of a data product to one environment, as GitHub records it. One GitHub Actions workflow run can make more than one deployment, one for each environment. Only the environments of the promotion path count: Dev, Validation and Production (since 2026-12-01; before, other environments such as the NextData dev cluster counted too). The result is success, failure or error; a deployment without a result is still running.
  - *Successful deployments per week (since 2026-11-23, item 1.4b):* the deployments started in the week whose result is success, split by the step of the promotion path where they ran: Dev, Validation and Production. Deployments that failed, ended in error or are still running are not counted; failures are counted under Deployment reliability. On the Delivery view: all data products, or the data products of the selected domain (tooling, template and test repositories are not data products and are not counted). On a product page: that data product only. Weeks run Monday to Sunday in UTC.
  - *Deployments, 30 days:* deployments in the window that have a result, in Dev, Validation and Production. Deployments still running are not counted. The failed ones are counted beside them (since 2026-12-01: counts, not a share).
  - *Successful deployments, 30 days:* deployments in the window whose result is success, in Dev, Validation and Production.
  - *Successful production deployment:* a deployment to Production whose result is success. "Last successful production deployment", "successful in production" and "successful production deployments ever" count only these (`lastProdDeploy`, `prodDeploys30d`, `prodDeploys`, `prodSuccess`).
- **Successful deployments per week, by step (added 2026-11-23, item 1.4b; user decision 2026-11-22):** the deployments started in the week whose result is success, split by the step of the promotion path where they ran: Dev, Validation and Production (`github.environments` in `registry/platform.yaml`, in that order). Successful deployments in environments off the promotion path, such as the NextData dev cluster, are counted as "Other environments". Deployments that failed, ended in error or are still running are not counted; failures are counted under Deployment reliability. The steps and the other environments add up to the successful deployments of the week. Weeks run Monday to Sunday in UTC, by the day the deployment started. On the Delivery view: all counted repositories, or the repositories of the selected domain. On a product page: that product's repository only. Fields: `DeliveryWeek.byStep` (step id -> count) and `DeliveryWeek.succeededOther` (in `Delivery.weekly` and `Delivery.byDomain[*].weekly`); `GithubSummary.weeklyByStep` (step id -> 12 weekly counts, aligned with `weekly`) and `GithubSummary.weeklySucceededOther` (on `ProductRow.github`). Weeks built before 2026-11-23 do not have these fields. Since the app side of 1.4b (2026-11-23), *Successful deployments per week* replaces the earlier per-week entry in the five entries above, so the Definitions page keeps five entries. The chart (`app/src/components/StepWeekChart.tsx`) stacks one segment per step from the bottom in path order, Production in the strongest tone, then "Other environments" in a de-emphasis grey while any of the twelve weeks has one; the legend reads in that order, the week's total is above the bar and in the tooltip, and "Show as a table" lists week by step.
- **Headline (since 2026-11-09, progress first):** repositories on the platform (counted repositories with a deployment, and how many had their first deployment in the last 4 weeks); teams building (team segments of the counted repositories, and how many have a repository in production); reached validation (counted repositories with a successful validation deployment); in production (counted repositories with a successful production deployment, ever, with the latest one); successful deployments in the window.
- **Milestones (added 2026-11-09):** the first successful deployment of each counted repository in each step of the promotion path (`Delivery.milestones`). The overview lists the validation and production firsts, newest first, beside the platform map ("Recent milestones"; "Closest to production", the products at the validation step, while there are none). Momentum shows the running total of repositories on the platform over the 12 weeks, the first deployments per week and the validation or production firsts per week. A product page shows the day it first reached each step.
- **By team:** repositories, how many reached each step after the first, and successful deployments in the window.
- **Business domain of a repository (added 2026-11-20):** every repository, counted or not, has one domain of `registry/domains.yaml` (`DeliveryRepo.domain`, the domain id; Unknown is a domain too), first hit wins (`pipeline/github.py`, `assign_domains`). `DeliveryRepo.domainSource` names the step that decided, with the labels of the product rules ("Platform sources", "From names to products", step 5):
  1. `crosswalk`: a crosswalk row with `source` github, the repository as `name` and a `domain`;
  2. `register`: the domain of the register product the repository belongs to (see "GitHub repositories" below; a second repository of one product too); since 2026-11-23 only when the register gives a domain other than Unknown;
  3. `onboarding request` (added 2026-11-23): the domain the team declared when it asked for the repository, the `domain` of its onboarding request (`requests/data-product/*.yaml` in `edp-github-repo-onboarding`, `github.request_folder`; the request belongs to `edp-<team>-dp-<product>`, whatever the file is called; `request_domain` in `github/repositories.csv`); when the request has none, `EDP_DATA_PRODUCT_DOMAIN` of the repository's `nextdata/.nxd-params.json` (`nxd_domain`). Values are matched to `registry/domains.yaml` with its aliases (genadm is G&A; research, development and r&d are R&D). Values that name only an area or no business domain (`github.area_only_domains`: commercial, dt, governance, gov) are kept in the extract but place nothing and raise no warning: the next step decides. A declared value that is not a domain is a `GH_UNKNOWN_DOMAIN` warning for counted repositories only;
  4. (not used since 2026-12-01: NextData is not read) a NextData product with one of the repository's names (`dp-<team>-x-y`, `x-y`, `x-y-nxd`): that product's domain, with the rule that decided it there (`crosswalk`, `product-domains.yaml`, `name rule` or `team`); skipped when no rule decided it;
  5. `product-domains.yaml`: `registry/product-domains.yaml`, by any of those names;
  6. `name rule`: the `domain_rules` of `registry/platform.yaml` on `x-y`, the name without the team prefix (since 2026-11-23; before, the team word counted as a word of the name);
  7. `team`: `team_domains` (patient, hcp, claims);
  8. `default`: `default_domain` (Unknown).

  The declared domain wins over the name rule (product owner default, 2026-11-23, until the program lead decides). Every counted repository whose sources disagree is listed in a `GH_DOMAIN_CONFLICT` warning, with the values and the domain it shows under: the onboarding request against `EDP_DATA_PRODUCT_DOMAIN`, and the declared domain (request, else `.nxd-params.json`) against the domain the name rule would give, also when the register decided. A repository the crosswalk places is not listed: the crosswalk is already a decision. Counted repositories without a request domain or without `EDP_DATA_PRODUCT_DOMAIN` are `GH_DOMAIN_SOURCE_MISSING` information (one line per source); an onboarding request file that cannot be read (not valid YAML, no team or product) is a `GH_DOMAIN_SOURCE_MISSING` warning with its file; an extract made before 2026-11-23 has neither column, and one information line says so. Only repository and domain names are listed. A domain name that is not in `registry/domains.yaml` is a `GH_UNKNOWN_DOMAIN` warning, and the next step decides. Counted repositories that only the default places are a `GH_NO_DOMAIN` warning (one line per EDP team); they show under Unknown. The register comes after the crosswalk because the crosswalk overrides every rule (`registry/platform.yaml`).
- **By domain (`Delivery.byDomain`, added 2026-11-20):** for each domain with at least one counted repository, in the order of `registry/domains.yaml`: the same totals, environments, 12 weeks and teams as for the organisation, over that domain's counted repositories (`DeliveryScope`). The environments are the organisation's list in its order, rows with zero kept. Each counted repository is in exactly one domain, so the integer totals, the weekly counts and the environment counts of the domains add up to the organisation's. Failing now, production without validation and milestones stay organisation lists; the app filters them by `DeliveryRepo.domain`. Time to recover is the median of the domain's own recoveries; `recoverySamples` is the number of recoveries behind a median (organisation or domain), and the app hides a median of fewer than 3.
- **Repository table (since 2026-11-09):** repository, team, status (the dots of the promotion path and the furthest step reached: Production, Validation, Dev; Deploying when nothing succeeded yet; Not deployed), product type, data classification, last successful production deployment, and the share of the repository's deployments with an outcome in the window that failed (a percentage only, no counts). Filters for product type and data classification, each with its count, sit above the table.
- **Weeks are named by their first day** (the Monday, "28 Sep"), never by their ISO number; the header reads "Week of 9 Nov 2026".

### Classification (added 2026-11-09)

`dp fetch-github` reads `nextdata/spec.py` on each repository's default branch and keeps the first data control framework term of each kind that a non-comment line links, e.g. `confidentiality_C3_confidential` (`github/specs.csv`). Since 2026-11-22 (item 1.8) the default branch is always used, as for the inputs ("Dependencies" below); `main` is read only when the default branch has no `nextdata/spec.py` at all. For the kinds the spec links no term, the classification comes from `EDP_DESIGN` in `nextdata/.nxd-params.json` on the same branch (repositories whose spec builds the product with `edp.data_product()`): each classification field's value maps to its term by the repository's `nextdata/edp_platform/design_rules.toml`, else by the platform's copy of it (`pipeline/spec_inputs.py`, `DESIGN_FIELDS`); `specs.csv` then names `.nxd-params.json` as the path. Only the classification fields of `EDP_DESIGN` are read, never the owner. Before 2026-11-22 the fetch fell back to `main` whenever the default-branch spec linked no term, and showed the older classification of `main`. The code decides, not the spelling after it (specs write both `aggregate` and `aggregated`). Names and definitions come from the framework glossary (`edp-gov-dp-data_control_framework`, `nextdata/glossary.yaml`), copied into `registry/platform.yaml` (`github.classification`).

| Kind | Codes |
| --- | --- |
| Product type (`data_product_type`) | DPT1 Source-aligned, DPT2 Aggregated, DPT3 Consumer-aligned |
| Data classification (`confidentiality`) | C1 Public, C2 Internal Use, C3 Confidential, C4 Restricted (labels since 2026-12-03; before: Internal, Strictly confidential) |
| Consumer type, data quality integrity, GxP, AI Act tier, security integrity | shown on the product page |

The repository table and the products list filter by product type (`ptype`) and data classification (`conf`); `none` lists those whose spec links no term of that kind. A product shows the classification of its matched repository.

**Map of products (the hive, items 1.5 and 1.10, 2026-11-22).** One hexagon per product, filled to its stage (lifecycle stage with gate dates; platform stage without: Dev 1/3, Validation 2/3, Production full, "Not deployed yet" dotted (a repository with no successful deployment; "Repository" before 2026-12-01), "Not on GitHub" thin grey only in weeks built with a register). Above each domain's block: "N products · M production" (platform mode; M = products whose furthest step is the last step of the promotion path) or "N products · M live" (gates mode; M = products in Live), then the product types: the count of the domain's products per `data_product_type` code in their matched repository's spec, every registry code shown (zeros too) with its name shortened ("source", "aggregated", "consumer"), plus "type not in spec: n" for products whose spec links no type or that have no repository. The type line is left out when none of the domain's products has a type. These counts always cover every product of the domain. The executive overview draws at most 12 cells per domain: a larger domain shows 11 products chosen in the same stage mix (largest remainder, each stage within one cell of its share; flagged products first within a stage) and a "+N more" cell, N being the products left out. The domain page draws all of them.

### Deployment reliability (added 2026-11-03 as Delivery health; moved 2026-11-09)

From the same deployments, over counted repositories (`pipeline/github.py`, `pipeline/delivery.py`). Only deployments with an outcome count; a pending one says nothing yet. Since 2026-11-09 these figures are a folded section at the end of the Delivery view, for the platform team: deployment success per environment in the window (since 2026-12-01; before, the failure rate and production attempts), failing now (with its table), production without validation and time to recover. The overview, the map and the product pages no longer lead with them.

| Figure | Rule |
| --- | --- |
| Failing now | A repository and step of the promotion path whose latest deployment failed or ended in error. Failing since = the first failure after the last success there. Out of every repository and step with at least one outcome. |
| Production without validation | Commits deployed to production successfully in the window that had no successful deployment of the same commit in the step before production (Validation) earlier in the same repository. Counted once per commit. Commits are matched exactly: a production deployment of a different commit (a merge commit, say) counts even when its changes were validated. |
| Time to recover | Median hours from a failed deployment in the window to the next successful deployment in the same repository and environment, measured from the first failure of a run of failures. Failures never followed by a success are left out. `recoverySamples` is the number of recoveries (added 2026-11-20). |
| Repositories onboarded | Counted repositories with at least one deployment; per week, those whose first deployment falls in it. Shown in the Delivery headline and Momentum since 2026-11-09. |

### Platform stage (added 2026-11-03)

A product's furthest step on the promotion path with a successful deployment (`ProductRow.github.reached`): Production, Validation or Dev; Repository when it has a repository but nothing succeeded; Not on GitHub when no repository matches. GitHub decides, never the register: a gate is a governance decision and the dashboard does not infer one from a deployment. A product is **failing now** when the latest deployment of one of its steps failed (`ProductRow.github.failingNow`) or NextData reports it Failed or Unreachable; the Products list keeps a `failing=1` filter for it, and the product page says so in a quiet line at the end of its delivery section.

## Dependencies (added 2026-11-22, items 1.7 and 1.8)

Which data product reads which (`snapshot.links`) and which team may read which product (`snapshot.grants`). Read-only: `dp fetch-github` reads files as text and never runs them.

- **Spec inputs (source `spec`):** each repository's `nextdata/spec.py` on its default branch (`main` only when the default branch has no spec). Every `data_product_input().source(<url>)` whose url has the form `/data-product/[<env>/]<name>#/output/port/<port>` is an input of the port of `<name>`. The url is worked out from the text (`pipeline/spec_inputs.py`) in the forms the teams use, recorded in `github/inputs.csv` as `resolved_how`: `literal` (written in the call), `constant` (a constant of the spec, f-strings with `{_ENVIRONMENT}` too), `imported` (a constant of another module of the `nextdata` folder that the spec imports, such as the `UPSTREAM` table of `layout.py`; only modules a source needs are read), `helper` (a local function called once per upstream), `env_default` (the default of `os.environ.get(KEY, "<url>")`), `params` (a value of `.nxd-params.json`). `{_ENVIRONMENT}` and `edp.environment` stand for any environment: a link does not say in which environments it exists.
- **Producer:** `<name>` is matched to the repository whose `EDP_DP_NAME` (`.nxd-params.json`) it is, else to `edp-<team>-dp-<x_y>` by the name `dp-<team>-x-y`. A name that matches no repository is a `SPEC_INPUT_UNKNOWN` warning, and the link keeps the name as written.
- **Register inputs (source `register`):** the `input_products` of active products on the Products sheet (self-references left out), as for "consumed by".
- **Link ends:** repository names when a repository is known (a register URN is replaced by its matched repository, so one product is one node), else the register URN, else the name the spec writes. One link per producer, consumer, port and source: a dependency that both the spec and the register declare is two links. A spec that reads its own port gives no link. Links of repositories that are not counted stay in the list (the app can hide them by `DeliveryRepo.excluded`).
- **Cross-domain:** `crossDomain` is true when the business domains of the two ends differ (the domain of a repository from "Business domain of a repository" above; of a URN from the register), false when they are the same, and null when either domain is Unknown or there is none. `fromDomain` and `toDomain` give the domain ids when known.
- **Furthest step (`onPath`):** for each end with a repository, the furthest step of the promotion path it reached with a successful deployment (`DeliveryRepo.reached`), as of the as-of date.
- **Team access (`snapshot.grants`):** `<access_folder>/<owner team>/<product>.yaml` in the onboarding repository (`github.access_repo` in `registry/platform.yaml`), default branch. Each request gives the requesting team, the port and the environments; nothing else is read. A grant names a team, not a product, so it is not a link (`Link.source` keeps `grant` reserved). A grant is `GRANT_WITHOUT_INPUT` when no repository of the requesting team has a spec input of that product and port (information: the access can be for work that is not in a spec yet, or no longer used). Files with `requests: []` give no row.
- **What cannot be read is flagged, never skipped:** a source whose url cannot be known (a name defined only at run time, a call that is not static, a template placeholder such as `<upstream-name>`), a spec that does not parse, or an access request file that is not valid YAML is a row of `github/spec_issues.csv` and a `SPEC_UNPARSED` warning (one per source, with file and line). Counted repositories with no `nextdata/spec.py` on the default branch or `main` are `SPEC_MISSING` (one line per EDP team). An extract made before 2026-11-22 has no `inputs.csv`: a `GH_FETCH` warning says so, and only register links show.
- **Privacy:** the spec text is redacted before it is read (every `.user(...)` argument and every email address); parameter keys that name people (owner, consumers, users, admins, developers, members, emails) are never read for dependencies (`EDP_OWNER_EMAIL` is read only by the owner rules, see "Owners"); only producer name, port, input name, file and line leave the fetch. The build checks again: an `inputs.csv` or `access.csv` row whose names carry a login or an email address is left out (`LINK_NAME_REJECTED`, 2026-11-23). No login, email, CODEOWNERS file or member list is read.
- **Freshness:** the links are as fresh as the GitHub extract (`GH_STALE` after 7 days).

## Owners (added 2026-11-23, item 1.3)

One Data Product Owner per product (`ProductRow.dpo`, `dpoSource`, `ownerStatus`). Domain leads are not shown: no
source in GitHub maps teams to domain leads (user decision 2026-11-22).

**The owner a repository declares is its DPO (user decision 2026-12-01).** This replaces what the entries below say
about `default`: an owner equal to a team head is no longer told apart. The build gives it `declared` and its source
(`register`, `nextdata` or `spec`), it counts for "Owner named", NO_DPO does not fire for it, and the app shows it
like any other owner, by name or email, with no "Default owner (domain head)" or "Onboarding default" label. The
fetch still writes `default` in `github/owners.csv` (a fact about the value); `OWNER_HEADS_UNKNOWN` is no longer
raised. An older week's `default` reads as declared in the app. **Display name from the README (2026-12-01):** the
onboarding template since 2026-11 writes `- **Data product owner:** <Name> (`<email>`)` in `README.md`; `dp
fetch-github` reads `README.md` on the spec's branch and writes the name as `owner_name` in `github/owners.csv` only
when the email beside it is the owner declared in `.nxd-params.json` or the spec, and the name looks like a person's
name (2 to 5 words of letters, no login, no digits). The build shows that name instead of the email (screened; a
match shows the email and raises `OWNER_SCREENING`); `owner-names.yaml` still wins. In the 1 Dec extract 1 of 118
repositories has the line.

- **Sources, first found wins (`dpoSource`):** `register` (the `dpo` column of the Products sheet, a display name),
  `nextdata` (the owner of the product in the NextData catalog; placeholders such as "Unassigned" name nobody),
  `spec` (the repository: `EDP_OWNER_EMAIL` of `nextdata/.nxd-params.json`, else the `owner().user(...)` or
  `"data_product_owner"` value of `nextdata/spec.py`, both on the branch the spec is read from), then none.
  `default` is an owner, from any source, equal to the head of any team in the onboarding repository's
  `domain-owners.yaml`: the onboarding workflow fills the owner with the team's head until the team names one. The
  build compares SHA-256 hashes of the lower-cased email (`github/owner_heads.csv`), so the heads' emails are never
  kept (QA 2026-11-23: before, a NextData owner equal to a head counted as declared unless a repository used it).
- **Status (`ownerStatus`):** `declared` (an owner is named; counts for "Owner named"; since 2026-12-01 also a team
  head the repository names); `default` (until 2026-12-01 only: the onboarding default, shown as "Default owner
  (domain head)"; no longer written, and an older week's `default` reads as declared in the app); `missing` (no owner recorded: none in any source, or the repository names a
  GitHub login, a login with a domain such as `argx-...@...`, an empty value or something that is not one email
  address); `not_confirmed` (a repository owner whose validation owner status is not Declared: Suspect, Drift,
  Unconfirmed, Unresolved, or any other value; not shown; register owners are kept). The status is matched exactly,
  in any case, never as a part of a longer text ("Not declared" is not Declared); a value outside the five known
  ones is also counted in the information item `VALIDATION_OWNER_STATUS_UNKNOWN` (QA 2026-11-23).
  `scripts/seed_register.py` seeds a register owner only for Declared, so it never names an owner the build hides.
- **What is shown:** a display name (`owner-names.yaml`, else the README's "Data product owner" line, 2026-12-01);
  else (user decision 2026-11-23, CLAUDE.md guardrail exception) the work email of the owner declared in the
  repository. Never a GitHub login, never developers, admins, consumers or
  an access list. `inbox/owner-names.yaml` (optional, never in git) maps a role to a display name:
  `products: {<product URN or repository>: {name: <display name>, email: <the owner's email>}}`. An entry is used
  only while its email is still the owner found this week; otherwise the email is shown and `OWNER_NAME_STALE`
  says so. Names are read fresh from the sources every week and never carried forward from an earlier snapshot.
- **Disagreement:** when the spec and `.nxd-params.json` name different emails, `.nxd-params.json` wins (it is what
  the spec's `owner()` control uses) and `OWNER_MISMATCH` lists the repository in `dq-report.html` only.
- **The fetch (`github/owners.csv`):** `repo_name`, `ref`, `source` (params or spec), `status` (declared, default,
  login_like, not_email, empty, missing, no_spec; `default` is still written as a fact about the value, the build
  treats it as declared since 2026-12-01), `owner_email` (written only for declared and default), `owner_name` (the
  README's display name for that email, added 2026-12-01) and `mismatch`. `fetch.csv` `owner_heads` is the number of team heads read from `domain-owners.yaml`
  (`github.domain_owners` in `registry/platform.yaml`), and `github/owner_heads.csv` (`head_hash` only) their SHA-256
  hashes; the heads' emails stay in memory. Blank when the file could not be read. (`OWNER_HEADS_UNKNOWN` is no
  longer raised since 2026-12-01: the heads no longer change how an owner is shown.)
- **Screening and the privacy scan:** a register owner, a name in `owner-names.yaml` or a NextData owner that
  matches `registry/screening.yaml` (now with `login`, `argx-...`) is a blocker (`OWNER_SCREENING`); an owner
  email is screened for everything but the email pattern. `dp build`, `dp approve` and `dp publish` scan the
  snapshot and the HTML (`pipeline/privacy.py`): any email, @ sign or login outside the owner fields (in a value or
  a key, at any depth), or an email in an owner field the build did not put there, is a blocker (`PRIVACY_SCAN`) and
  nothing is written, approved or published. `dp publish` first checks the embedded snapshot against
  `schema/snapshot.schema.json` (QA 2026-11-23).
- **In the app (app side of 1.3, 2026-11-23):** the product page has an "Owner" fact in both modes: a declared
  owner by name or email with its source ("from the repository"; register and NextData sources show no source
  line since 2026-12-01); "No owner recorded"; "Owner not confirmed" (muted, the rule on hover). The products list
  has an Owner column in both modes (the declared owner by name or email, else the status word). The hover card on
  the map shows the same owner (2026-12-01). The column cannot be sorted, no link or parameter filters by owner (the former `dpo=` filter is gone)
  and search matches a declared owner's display name or the status word, never an email (privacy P4). An email is
  plain text, never a mailto link. "Owner named" (`reporting` kind `dpo`) is in Reporting coverage in both modes, on
  the overview and the domain page, while coverage is incomplete. The Definitions page lists the three statuses and
  the privacy note.
- **Freshness:** as fresh as the GitHub extract (`GH_STALE`) and the NextData export. An extract made before
  2026-11-23 has no `owners.csv`: a `GH_FETCH` warning says so and no repository owner is shown.

## Without gate dates (added 2026-11-03)

While no product in the register has a gate event, the app hides what the gates drive: the quarter and domain health, lifecycle stages, flags and Needs attention, Speed and adoption, the trend, the gate columns of the product table, the register inputs of Reporting coverage and their definitions. The pipeline still computes all of it. In their place the overview leads with progress: Delivery, Momentum, the map ringing each product by its platform stage beside "Recent milestones" (in place of Needs attention), Technical readiness and Reporting coverage. Each product page opens with its delivery: the promotion path with the day each step was first reached, twelve weeks and the latest deployments. (Until 2026-11-09 the overview led with Delivery health and a "Failing now" list, and the map marked failing products with a dot.) Everything comes back by itself once gate dates are in the register.

## Data coverage (added 2026-10-07)

For every scope (org and each domain) and each kind of input, the snapshot's `reporting` list says how many products have it and which do not. Each metric names the input it needs (`coverage` in `registry/metrics.yaml`), and the app shows the coverage next to the number whenever it is incomplete, so a figure built on missing data never reads like a delivery result. The "Reporting coverage" strip sits at the end of the executive overview and of each domain page, and only while some input is below 80%.

| Kind | Base | Has the data when |
| --- | --- | --- |
| `gates` | Active products | At least one gate event |
| `plans` | Active products without a G4 | A planned GA date |
| `reviewed` | Active products | The DPO has reviewed the row at least once |
| `dpo` | Active products | A DPO is named (`ownerStatus` declared; an owner not confirmed does not count, 2026-11-23; a team head the repository names counts since 2026-12-01) |
| `usage` | Live products | An active-users figure |
| `consumers` | Live products | A first-consumer date |
| `validation` | Active products (only when validation results are in the inbox) | A finish-spec score |
| `nextdata` | Active products (only when a NextData listing is in the inbox) | At least one deployment |
| `github` | Active products (only when a GitHub extract is in the inbox) | A matched repository |

## Trend

For each of the last four quarters including the current one, and each domain: products whose `firstG4Date` falls in the quarter, and the target from the Targets sheet (null when none).

By week (added 2026-10-08, `snapshot.weekly`): for each of those quarters and every ISO week (Monday to Sunday) overlapping it, the products whose `firstG4Date` falls between the quarter start and the end of that week (or the quarter end, or the as-of date, when earlier), in total and per domain. The current quarter stops at the as-of week. The app draws them against a target pace that rises evenly from zero to the quarter's target at its last week; the quarter's bar unfolds into its weeks when the unit changes.

## What changed

Up to three lines comparing the current snapshot with the last approved one: new certifications, new flags raised, flags cleared. The first snapshot states that there is no previous week.

## Data-quality rules

| Severity | Rule | Code |
| --- | --- | --- |
| Blocker | Required sheet or column missing; file unreadable | `MISSING_TABLE`, `MISSING_COLUMN`, `UNREADABLE` |
| Blocker | Duplicate URN in Products | `DUPLICATE_URN` |
| Blocker | Gate events not in gate order within an iteration, or dated after the as-of date | `GATE_ORDER`, `FUTURE_DATE` |
| Blocker | G2, G3 or G4 without a G1 | `NO_G1` |
| Blocker | Gate event for an unknown URN | `UNKNOWN_URN` |
| Blocker | Domain not in `registry/domains.yaml` (Products, Targets or Capacity) | `UNKNOWN_DOMAIN` |
| Blocker | Unparseable date or number | `BAD_VALUE` |
| Blocker | DPO comment matches a screening pattern (email, phone, ID-like string, login) or term | `SCREENING` |
| Blocker | An owner (register, `owner-names.yaml`, NextData or repository) matches a screening pattern or term; see "Owners". Added 2026-11-23 | `OWNER_SCREENING` |
| Blocker | An email, @ sign or login outside the owner fields of the snapshot or the HTML (blocks `dp build`, `dp approve`, `dp publish`). Added 2026-11-23 | `PRIVACY_SCAN` |
| Blocker | Snapshot fails schema validation | `SCHEMA` |
| Warning | Gate event without evidence link | `NO_EVIDENCE` |
| Warning | Active product without a plan for its next gate, or a plan for a gate already passed | `NO_PLAN`, `STALE_PLAN` |
| Warning | Live product without a usage figure | `NO_USAGE` |
| Warning | G5 without `g5_path` (treated as scope change) | `NO_G5_PATH` |
| Warning | Unknown column ignored | `UNKNOWN_COLUMN` |
| Warning | NextData listing line with the wrong number of values (skipped) | `ND_PARSE` |
| Warning | App template missing; `index.html` not written | `NO_TEMPLATE` |
| Warning | NextData listing present but empty | `SOURCE_MISSING` |
| Warning | NextData, validation, GitHub and crosswalk checks (see "Platform warnings" below) | `ND_*`, `VAL_*`, `GH_*`, `XWALK_*` |
| Warning | A dependency declaration that cannot be read; counted repositories without a spec; an input naming no repository (see "Dependencies") | `SPEC_UNPARSED`, `SPEC_MISSING`, `SPEC_INPUT_UNKNOWN` |
| Warning | Spec inputs or access requests in the extract whose names carry a login or an email address (hand edited, or an older extract): left out of `links` and `grants`, one line with the counts, no value. Added 2026-11-23 | `LINK_NAME_REJECTED` |
| Information | Validation owner statuses outside Declared, Suspect, Drift, Unconfirmed, Unresolved (count only; the repository owner is not confirmed). Added 2026-11-23 | `VALIDATION_OWNER_STATUS_UNKNOWN` |
| Warning | Products with no owner recorded (one line with the count); counted repositories that name a GitHub login as owner (count only); a stale or broken `owner-names.yaml` entry; team heads not read. See "Owners". Added 2026-11-23 | `OWNER_MISSING`, `OWNER_LOGIN_VALUE`, `OWNER_NAME_STALE`, `OWNER_NAMES`, `OWNER_HEADS_UNKNOWN` |
| Report only | The spec and `.nxd-params.json` name different owners (in `dq-report.html`, never in the snapshot). Added 2026-11-23 | `OWNER_MISMATCH` |
| Information | A team access request that no spec of the team uses (see "Dependencies"). Added 2026-11-22: information items need no action this week and are not counted as warnings | `GRANT_WITHOUT_INPUT` |

## Platform sources (added 2026-10-07)

Optional inbox files, read every week when present. They never block a pack: every problem is a warning.

| File | What it is | Grain |
| --- | --- | --- |
| `nextdata/*.txt` | NextData `dp list` output: name, environment, version, state, RPC, URL | One row per deployment |
| `nextdata/*.csv` with a `parent` column | NextData domain tree; used only to check domain hygiene and that its counts reconcile with the listing | One row per domain |
| `nextdata/*.csv` otherwise | NextData catalog lookup: name, domain, version, state, owner (later URN and ports) | One row per name |
| `validation/*.xlsx` or `*.csv` | Repo validation tool results: finish-spec score, component scores, owner declared in the repository. Either the status inventory (a `keyid` column) or the audit workbook itself (a `Data product` column naming the audited folder, `name-version (copy)`, read as keyid and version; `Completeness score` is the score) | One row per keyid |
| `github/*.csv` | `dp fetch-github` output: `repositories.csv` (with `dp_name`, the product's `EDP_DP_NAME`; `request_domain` and `nxd_domain`, the declared domains, added 2026-11-23; `created_at`, the day GitHub created the repository, added 2026-12-01), `deployments.csv`, `deployment_statuses.csv`, `specs.csv` (classification), `inputs.csv`, `spec_issues.csv` and `access.csv` (dependencies, added 2026-11-22), `owners.csv` (the owner each repository declares, added 2026-11-23), `owner_heads.csv` (SHA-256 hashes of the team heads' emails, added 2026-11-23), `fetch.csv` (when and from which org; `owner_heads`, added 2026-11-23), `issues.csv` (requests GitHub did not answer) | One row per repository, deployment, status, term, input, issue or access request |
| `crosswalk.csv` | Program lead's decisions per name: product, counted or not, business domain (empty: use the product-to-domain map), display name, reviewed. Rows with `source` github link a repository to a product | One row per name |

### From names to products

NextData lists deployments, not products, and the validation tool has its own keyids. The rules below run in order; `crosswalk.csv` overrides any of them, name by name (`scripts/seed_crosswalk.py` writes a first version to review).

1. **Older names.** A bare name `X` and a team-prefixed name `dp-<team>-X` are one product, and the prefixed name is the product's key, unless `X`'s repository or NextData domain points to another team (then `dp-<team>-X` is a separate product built on `X`). `X-vN` is another version of `X`.
2. **Validation keyids** match a NextData name exactly, with a team prefix, with an `-nxd` suffix, with the same words in another order, as the prefix of exactly one name, or as a clone (identical results) of a matched keyid. A keyid that matches nothing is a product known only to the validation tool ("Not deployed").
3. **Not counted** (listed with the reason in the data-quality report): names matching a pattern in `registry/platform.yaml` (template, test, sandbox or synthetic, placeholder `dp-<team>-<word>-dp`); tooling and training teams (`gov`, `nxd`, `training`); every deployment unreachable and the catalog does not know the name; deployed only in a demo environment and never validated.
4. **Team layer.** The `<team>` in `dp-<team>-…` is the EDP team subdomain (ops, hcp, patient, claims): Source systems, HCP team, Patient team, Claims team. For a bare name: its repository name (`…-ops-dp-…`), else its NextData domain (`EDP/OPS`), else the team of other bare products with the same first word, else a team word in the name. The team is shown on the product page; it is not a sub-group inside the domain (changed 2026-10-07).
5. **Business domain** (Patient, HCP, Market access, Channel partner, Revenue / vials, Medical affairs, Logistics, TechOps, R&D, G&A, or Unknown; `registry/domains.yaml`), first match wins:
   1. the crosswalk's `domain` column, for one name;
   2. `registry/product-domains.yaml`, the durable product-to-domain map, keyed by product key, NextData name or keyid;
   3. the name rules (`domain_rules` in `registry/platform.yaml`): a phrase in the name (`channel-partner`, `buy-n-bill`) or a whole word (`claims`, `payer`, `mmit` → Market access; `hcp`, `veeva`, `ama`, `territory` → HCP; `patient` → Patient; `msl`, `kol` → Medical affairs; `logistics`, `3pl` → Logistics; `revenue`, `vial`, `sales` → Revenue / vials);
   4. the team (`team_domains`: patient → Patient, hcp → HCP, claims → Market access);
   5. `default_domain` (Unknown).

   `scripts/seed_crosswalk.py` leaves `domain` empty and shows the result in `domain_by_rule` with the rule that decided, so a seeded crosswalk never freezes today's mapping.
6. **Display name**: the crosswalk, else the repository's business name when it is written as a proper name, else the technical name without its team prefix (acronyms in `registry/platform.yaml` stay upper case). Two counted products with the same display name get their team in brackets.
7. **Runtime** of a product: Started if any of its deployments is Started, else Failed, else Unreachable; Not deployed when NextData has none. Its environment is the best one among its running deployments (prod, nxd, demo, dev), and its NextData link is that deployment's URL from the listing (each deployment's own URL is listed too).

A register product is matched to its platform product by URN: `nxd:<name>`, a catalog URN, or a URN whose last segment is a NextData name or keyid.

### GitHub repositories (added 2026-10-30)

`dp fetch-github` reads every repository of the org whose name contains `-dp-` (read-only). A repository `edp-<team>-dp-<x_y>` belongs to a register product, first match wins:

1. a crosswalk row with `source` github and the repository as `name`: `product` is the register URN or a NextData name; `include` no leaves the repository out;
2. the repository's `data_product_urn` custom property equals the register URN (no repository has it yet; it is read as soon as the org defines it);
3. `dp-<team>-x-y`, `x-y` or `x-y-nxd` is the last segment of the register URN or a NextData name of the product.

Repositories of tooling and training teams (`gov`, `nxd`, `training`) and with names matching any `exclude_patterns` entry in `registry/platform.yaml` (template, test, sandbox or synthetic, placeholder) are not counted. When two repositories match one product, the first by these rules (then by name) is used.

### Products from GitHub (added 2026-11-24, item 1.11)

When the inbox has **no register** (no `register.xlsx` and no `products.csv`) and the GitHub extract is present, the product list is the counted repositories, and GitHub is the single source of truth for which products exist (user decision 2026-11-24).

- **One counted repository is one product.** Counted is the rule above (the crosswalk, else tooling teams and `exclude_patterns`). Training, tooling, template and test repositories are not products. A second repository that matches the same product shares it (`GH_DUPLICATE`).
- **Identity.** `nxd:<key>`: the platform product key when a NextData or validation name matches one of the repository's names (`dp-<team>-x-y`, `x-y`, `x-y-nxd`), else `dp-<team>-x-y` from the repository name.
- **Name.** The platform name when a person set it (crosswalk `display_name`, the validation report's business name); otherwise the repository name without its team prefix, in words (`edp-cpdata-dp-cp_patient_registry` shows as "Cp patient registry"). Two products with one name get their team in brackets.
- **Domain.** The repository's domain (`assign_domains`, the rules under "Delivery"), so the hive, the headline and Delivery count the same 95.
- **NextData and validation** add runtime, score and owner to a product; a platform name that no repository matches is not a product and raises no warning. `ND_NOT_IN_REGISTER`, `ND_NOT_IN_CATALOG`, `GH_NOT_IN_REGISTER`, `NO_PLAN` and `NO_USAGE` are not raised: they compare against a register.
- **Not available without a register:** gate dates, planned dates, usage, targets, capacity and a declared owner name. A register in the inbox restores the earlier behaviour.

### Keeping the extract fresh (added 2026-11-25, item 1.12)

`dp fetch-github` reads again only what changed since the last extract. The last extract is the base (`inbox/github/*.csv`), what the last run saw is in `inbox/github/.sync.json` (repository names, push times, ETags and the GraphQL ids of deployments still in progress: no personal data). `--full` reads everything.

- **Specification, classification, inputs, owner** of a repository: read again when its `pushed_at` changed. Otherwise the rows of the last extract stand. When the team heads of the onboarding repository (their hashes) change, every owner is read again, because the owner rule compares against them.
- **Deployments** of a repository: one conditional request (`If-None-Match`). `304 Not Modified` keeps the last rows and does not count against GitHub's hourly limit; a changed list is read in full.
- **Statuses**: read only for a deployment that is new or not settled. Settled: the latest status (several can share the latest second) is `success`, `failure`, `error` or `inactive`, or the deployment never got a status and is more than a day old.
- **Onboarding repository** (requests, access grants): the team heads every run (two calls), the request and access files only when the repository was pushed to.
- **Same result as a full read.** Checked on the real organisation on 2026-11-25: the incremental and the full extract are byte-identical in every file but the fetch time.
- **Cost, measured:** a full read is 792 REST calls and about 3 minutes (the hourly limit of a token is 5,000); an unchanged run is 122 requests of which 112 are `304`, and GitHub counts about 5, in about 25 seconds. `--reserve N` stops the run, keeping the last extract, when fewer than N calls are left (`dp refresh` uses 500) and never waits more than two minutes for a rate limit.
- **Going live** (`dp refresh --publish`): the pack is built for this week as of today. It is published only when its content (everything but the build time and the sign-off) differs from the live pack, and the live pack is at least `--min-interval` minutes old (30; a deployment takes about 7). The pack is signed "Automatic refresh (not reviewed by a person)", goes on its own branch `publish/<week>-auto-<time>`, and the pull request is set to merge when the CDP app's checks pass.

### Platform warnings

| Code | Rule |
| --- | --- |
| `ND_NOT_FOUND` | A counted name is in the listing but the catalog lookup returned NOT FOUND. |
| `ND_NO_OWNER` | Replaced on 2026-11-23 by `OWNER_MISSING` (see "Owners"): a product without a NextData owner can still have one in the register or its repository. |
| `ND_DOMAIN` | Team-prefixed products registered under another NextData domain than their team domain `EDP/<TEAM>` (one line per team and domain). |
| `ND_RECONCILE` | The domain tree's top-level counts do not add up to the number of deployments in the listing. |
| `ND_DUPLICATE` | One product is deployed under two or more names (retire the older one). |
| `XWALK_MISSING`, `XWALK_NEW`, `XWALK_UNREVIEWED` | No crosswalk; names decided by rule because the crosswalk does not list them yet; crosswalk rows not marked reviewed. |
| `ND_NOT_IN_REGISTER` | A counted platform product has no row on the Products sheet. |
| `ND_NOT_IN_CATALOG` | A register product (other than `pending:`) is not in the NextData listing. |
| `ND_EXCLUDED` | A register product is one the platform rules leave out (the crosswalk can count it). |
| `ND_STATUS` | Live in the register, but NextData shows no running production deployment. |
| `VAL_STALE`, `VAL_NO_DATE` | Validation results older than 14 days at the as-of date; no run date in the file (the file date is used). |
| `GH_STATUS` | Live in the register, but the product's repository has no successful production deployment. |
| `GH_NOT_IN_REGISTER` | Counted repositories that match no product on the Products sheet (one line per EDP team). |
| `GH_DUPLICATE` | A second repository matches a product that already uses another; its deployments are not counted. |
| `GH_NO_DOMAIN` | Counted repositories that no domain rule places; they show under Unknown (one line per EDP team). Added 2026-11-20. |
| `GH_UNKNOWN_DOMAIN` | A domain name in the crosswalk or a registry that is not in `registry/domains.yaml`; the next rule decides the repository's domain. Added 2026-11-20. |
| `GH_DOMAIN_CONFLICT` | Counted repositories whose domain sources disagree (onboarding request against `EDP_DATA_PRODUCT_DOMAIN`, or the declared domain against the name rule), with the domain each shows under, for the program lead. Warning. Added 2026-11-23. |
| `GH_DOMAIN_SOURCE_MISSING` | Counted repositories without an onboarding request domain or without `EDP_DATA_PRODUCT_DOMAIN`, or an extract without these columns (information); an onboarding request file that cannot be read (warning). Added 2026-11-23. |
| `GH_STALE` | The GitHub extract is more than 7 days older than the as-of date. |
| `GH_FETCH` | Requests GitHub did not answer when the extract ran (from `issues.csv`), or deployments that name no known repository. |

The validation tool's check IDs (A8, B3, D3, G1, G2, …) are not governance gates. The dashboard always writes them as "check G2".

## Decisions recorded here (from the engineering plan, section 17, in `docs/archive/`)

1. Status mapping: as above.
2. Inbox location: a OneDrive-synced SharePoint folder owned by the program team; the pipeline only sees a local path.
3. Cancellation before GA: `cancelled_on` on the Products sheet. The product keeps its stage and shows status Cancelled; it leaves every active-product metric.
4. Consumer definition: Release 1 is self-reported, so the DPO decides. Proposal for Release 2: product-team and service-account access do not count.
5. Quarters are calendar quarters. The program lead sets each domain's target in the Targets sheet.

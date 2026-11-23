Made-up `dp fetch-github` output for the GitHub tests (`tests/acceptance/test_github.py`), matched to the products
of `tests/fixtures/inbox-platform`. Tests copy it into a copy of that inbox as `github/`. As of 2026-10-09:

| Repository | Matches | Case |
| --- | --- | --- |
| edp-ops-dp-crmsys | nxd:dp-ops-crmsys (Live) | prod successes in and before the window, a superseded (inactive) success, a failure, a re-run that ends in success, a pending deployment, one after the as-of date |
| edp-hcp-dp-hcp_master | nxd:dp-hcp-hcp-master (Live) | no prod deployment (GH_STATUS), an error |
| edp-patient-dp-journey_insights | nxd:dp-patient-journey-insights | one dev success |
| edp-claims-dp-rx_claims | nxd:dp-claims-rx-claims | no deployments |
| edp-ops-dp-legacy_cube | urn:dp:com:legacy-cube | prod success outside the window |
| edp-patient-dp-pj_app | nxd:hubservice-nxd | matched by its data_product_urn |
| edp-patient-dp-crmsys | nxd:dp-ops-crmsys | second repository for one product (GH_DUPLICATE) |
| edp-ops-dp-orphan_feed | nothing | GH_NOT_IN_REGISTER |
| edp-nxd-dp-template, edp-hcp-dp-survey_test | not counted | tooling team, test name |
| (repositories.csv request_domain, nxd_domain) | crmsys Commercial / commercial (area only), hcp_master HCP, legacy_cube genadm / genadm; the rest none | declared domains (added 2026-11-23), what the fetch writes from `tests/fixtures/github-specs` |
| (specs.csv) | crmsys DPT1/C3/CT3, hcp_master DPT2/C2, journey_insights DPT3/C4 (main branch), template DPT2/C2/CT1/GxP1/AIA1 (EDP_DESIGN in `.nxd-params.json`) | classification from each repository's spec, else its EDP_DESIGN |
| (owners.csv, fetch.csv owner_heads) | crmsys, rx_claims (spec and params disagree: params), template: declared; hcp_master: declared in the spec; legacy_cube (its own team's head), journey_insights (another team's head): default; pj_app: a login (never written); survey_test, orphan_feed: none; patient crmsys: no spec. 4 team heads read | the owner each repository declares (item 1.3), what the fetch writes from `tests/fixtures/github-specs` (`tests/acceptance/test_owners.py`) |
| (inputs.csv, spec_issues.csv, access.csv) | see `tests/fixtures/github-specs/README.md` | dependencies (items 1.7, 1.8): what `dp fetch-github` writes from the made-up specs there (`tests/acceptance/test_dependencies.py` checks the two agree) |

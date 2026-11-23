Made-up repository files that a stub GitHub serves to `dp fetch-github` in `tests/acceptance/test_dependencies.py`
(items 1.7 and 1.8). Layout: `<repository>/<branch>/<path>`; `repos.csv` gives each repository's default branch. The
fetch must write exactly `tests/fixtures/github/{inputs,spec_issues,access,specs}.csv` from them (AT-DEPS-01). Every
name, email and login is invented; the emails and the login are there to prove they never leave the fetch.

| Repository (default branch) | Case |
| --- | --- |
| edp-ops-dp-crmsys (dev) | No data product input; classification terms in the spec; `.user(...)` with an email |
| edp-hcp-dp-hcp_master (dev) | Literal form: reads dp-ops-crmsys. main holds an older spec with another input, which is not read (default-branch rule) |
| edp-patient-dp-journey_insights (main) | layout.py form: `from layout import UPSTREAM`, a loop over it, `output_port_url()`; imports `models`, which is never fetched |
| edp-patient-dp-pj_app (main) | Local helper form: `_upstream("dp-patient-journey-insights")`, port from the helper's default |
| edp-ops-dp-legacy_cube (dev) | Environment default form (`os.environ.get(KEY, "<url>")`); no terms, no EDP_DESIGN; named dp-ops-legacy-olap-cube (EDP_DP_NAME); an admin login in `.nxd-params.json` that is never read |
| edp-claims-dp-rx_claims (main) | Module constant form (f-string with `{_ENVIRONMENT}`) reading legacy_cube by its EDP_DP_NAME; an unfilled template placeholder (SPEC_UNPARSED) |
| edp-ops-dp-orphan_feed (main) | Reads dp-ops-ghost-feed, which has no repository (SPEC_INPUT_UNKNOWN) |
| edp-patient-dp-crmsys (main) | No spec on any branch (SPEC_MISSING) |
| edp-hcp-dp-survey_test (dev) | No spec on dev, one on main: main is read. Not counted (test name), so its link is in the snapshot but not on the Delivery totals |
| edp-nxd-dp-template (dev) | A spec without inputs or terms; classification from EDP_DESIGN in `.nxd-params.json` on dev. main has older terms, not read (before 1.8 they were shown). Not counted (tooling team), so the app's filter counts do not change |
| edp-github-repo-onboarding (main) | `DP-TO-DP-ACCESS/<team>/<product>.yaml`: HCP may read crmsys (used by hcp_master), Patient may read hcp_master (used by journey_insights), claims may read orphan_feed (no spec uses it: GRANT_WITHOUT_INPUT), rx_claims has `requests: []`, pj_app's file is broken YAML (SPEC_UNPARSED), `.sample` is ignored |
| edp-github-repo-onboarding (main), `requests/data-product/` | Onboarding requests (declared domain, added 2026-11-23): `ops-crm-system.yaml` is crmsys's request (joined on team and product, not the file name; domain Commercial, an area only) and holds made-up developers, admins, Okta group owners and a design owner with emails and logins that must never leave the fetch; `HCP-hcp-master.yaml` (team in capitals, product hcp-master); `ops-legacy_cube.yaml` (genadm, the G&A alias); `patient-future_idea.yaml` names no repository (ignored); `broken.yaml` (not valid YAML) and `no-team.yaml` are REQUEST_UNPARSED; `archive/` is not read. crmsys and legacy_cube also set EDP_DATA_PRODUCT_DOMAIN in `.nxd-params.json` (commercial, genadm) |
| Owners (item 1.3) | `domain-owners.yaml` in the onboarding repository: four made-up team heads, read into memory only. crmsys: EDP_OWNER_EMAIL and the spec agree; hcp_master: `owner().user(<login>, <email>)` in the spec, no params (the login is not kept); legacy_cube: EDP_OWNER_EMAIL is the ops head (default); journey_insights: the hcp head (default, another team's head); rx_claims: the spec's `"data_product_owner"` and EDP_OWNER_EMAIL disagree (params wins, OWNER_MISMATCH); pj_app: EDP_OWNER_EMAIL is a login (login_like); orphan_feed: an access list and consumers that are never read as owners |

The resulting chain crmsys -> hcp_master -> journey_insights -> pj_app has three levels; hcp_master -> journey_insights
is cross-domain (HCP to Patient); journey_insights -> pj_app stays in Patient (pj_app's register product is in Unknown;
since 2026-11-23 the register no longer places a repository in Unknown, so its team decides).

"""AT-DEP: what one "deployment" is, and what each deployment count covers (roadmap item 1.4).

Decision (2026-11-20): the dashboard counts GitHub deployments (one install of a version in one environment), not
commits, pull requests or merges between branches. Rules: docs/metric-definitions.md, "Delivery", the
"Deployments" entries; the same text is on the Definitions page (app/src/views/DefinitionsView.tsx).

Item 1.4b (user decision 2026-11-22): the weekly chart switches to successful deployments split by step of the
promotion path (DeliveryWeek.byStep / succeededOther, GithubSummary.weeklyByStep / weeklySucceededOther), AT-DEP-14..21.

Each test here would fail if a count were commits, pull requests or workflow runs instead of deployments, or if a
count did not cover what its definition says. The extract is made up and written by the test itself
(as of 2026-10-09, Friday of 2026-W41; week of 5 Oct = 2026-10-05..11; window (2026-09-09, 2026-10-09]).
"""

from __future__ import annotations

import csv
import inspect
import re
import shutil
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
import yaml

from conftest import FIXTURES, PLATFORM_INBOX, WEEK
from pipeline import github_fetch
from pipeline.build import run_build
from pipeline.github import weekly_counts, weeks
from pipeline.readers.github import read_github


@pytest.fixture(scope="module", autouse=True)
def _other_environments_counted():
    """These tests cover how environments off the promotion path are counted ("Other environments"). The shipped
    build counts the path only (pipeline/build.py PATH_ONLY, user decision 2026-12-01; tests/acceptance/test_github_only.py)."""
    import pipeline.build as build

    before = build.PATH_ONLY
    build.PATH_ONLY = False
    yield
    build.PATH_ONLY = before

AS_OF = date(2026, 10, 9)
ROOT = Path(__file__).resolve().parents[2]
SAMPLE = "edp-ops-dp-crmsys"  # matches nxd:dp-ops-crmsys in the platform inbox

REPOS = [
    (9001, SAMPLE),
    (9002, "edp-ops-dp-alpha_feed"),  # counted, not in the register
    (9003, "edp-ops-dp-survey_test"),  # a test repository: listed, never counted
]

# (repository, id, environment, commit, started, terminal status or "" for still running)
DEPLOYMENTS = [
    # one commit, c1, installed in Dev, Validation and Production (re-run once in Production): four deployments
    (SAMPLE, "d1", "iac-apply-d", "c1", "2026-10-05T00:00:00Z", "success"),  # Monday 00:00 UTC: week of 5 Oct
    (SAMPLE, "d2", "iac-apply-v", "c1", "2026-10-05T08:00:00Z", "success"),
    (SAMPLE, "d3", "iac-apply-p", "c1", "2026-10-06T08:00:00Z", "failure"),
    (SAMPLE, "d4", "iac-apply-p", "c1", "2026-10-06T09:00:00Z", "success"),
    # c2: an environment off the promotion path, and one still running
    (SAMPLE, "d5", "nxd-dev", "c2", "2026-10-07T08:00:00Z", "error"),
    (SAMPLE, "d6", "iac-apply-d", "c2", "2026-10-08T08:00:00Z", ""),
    (SAMPLE, "d7", "iac-apply-d", "c3", "2026-10-04T23:59:59Z", "success"),  # Sunday: week of 28 Sep
    (SAMPLE, "d8", "iac-apply-d", "c4", "2026-10-10T08:00:00Z", "success"),  # after the as-of date
    ("edp-ops-dp-alpha_feed", "a1", "iac-apply-p", "z1", "2026-10-07T10:00:00Z", "success"),
    ("edp-ops-dp-survey_test", "t1", "iac-apply-d", "y1", "2026-10-07T10:00:00Z", "success"),
]


def _write(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def _extract(folder: Path, deployments=DEPLOYMENTS) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    cols = github_fetch.TABLES
    _write(folder / "repositories.csv", cols["repositories"], [[i, n, f"example-org/{n}", f"https://github.example/example-org/{n}", "False", "", ""] for i, n in REPOS])
    _write(folder / "deployments.csv", cols["deployments"], [[r, i, e, "False", sha, t] for r, i, e, sha, t, _ in deployments])
    statuses = []
    for r, i, _e, _sha, t, state in deployments:
        statuses.append([r, i, "in_progress", t, "GraphQL"])
        if state:
            statuses.append([r, i, state, t, "GraphQL"])
    _write(folder / "deployment_statuses.csv", cols["deployment_statuses"], statuses)
    _write(folder / "fetch.csv", ["fetched_at", "org"], [["2026-10-09T06:00:00Z", "example-org"]])
    return folder


def _build(base: Path, extra=None) -> dict:
    inbox = base / "inbox"
    shutil.copytree(PLATFORM_INBOX, inbox)
    _extract(inbox / "github")
    if extra:
        extra(inbox / "github")
    res = run_build(inbox, WEEK, base / "out", base / "state", template_path=base / "none")
    assert res.built, [i.message for i in res.check.blockers]
    return res.snapshot


@pytest.fixture(scope="module")
def snap(tmp_path_factory) -> dict:
    return _build(tmp_path_factory.mktemp("deployments"))


def _github(snap: dict) -> dict:
    return next(p for p in snap["products"] if p["urn"] == "nxd:dp-ops-crmsys")["github"]


def _week(snap: dict, start: str) -> dict:
    return next(w for w in snap["delivery"]["weekly"] if w["start"] == start)


# --- A deployment is one install in one environment, not a commit, a pull request or a workflow run -----------


def test_at_dep_01_sample_repository_week_equals_its_deployment_rows(snap):
    """Test plan 1.4: the dashboard number for a sample repository equals the deployments GitHub recorded."""
    rows = [d for d in DEPLOYMENTS if d[0] == SAMPLE and "2026-10-05" <= d[4][:10] <= "2026-10-09"]
    commits = {d[3] for d in rows}
    assert (len(rows), len(commits)) == (6, 2)
    assert _github(snap)["weekly"][-1] == 6  # product page, "Deployments per week": deployments, not the 2 commits
    repo = next(r for r in snap["delivery"]["repos"] if r["name"] == SAMPLE)
    assert repo["weekly"][-1] == 6


def test_at_dep_02_one_commit_in_three_environments_is_three_or_more_deployments(snap):
    # c1 went to Dev, Validation and Production, and Production was run twice: four deployments of one commit
    assert _week(snap, "2026-10-05")["deploys"] >= 4
    assert _github(snap)["deploys30d"] == 6  # d1..d5 and d7 have a result; one commit is not one deployment


def test_at_dep_03_nothing_but_deployments_is_read(tmp_path):
    """Made-up pull request, merge and commit files next to the extract change no number."""

    def noise(folder: Path) -> None:
        _write(folder / "pulls.csv", ["repo_name", "number", "merged_at", "base", "head"], [[SAMPLE, n, f"2026-10-0{n}T10:00:00Z", "main", f"feature-{n}"] for n in range(5, 9)])
        _write(folder / "commits.csv", ["repo_name", "sha", "committed_at"], [[SAMPLE, f"k{n}", "2026-10-06T10:00:00Z"] for n in range(20)])

    plain, noisy = _build(tmp_path / "plain"), _build(tmp_path / "noisy", noise)
    assert noisy["delivery"]["weekly"] == plain["delivery"]["weekly"]
    assert noisy["delivery"]["totals"] == plain["delivery"]["totals"]
    assert _github(noisy) == _github(plain)


def test_at_dep_04_the_fetcher_asks_github_for_deployments_only():
    """dp fetch-github writes no pull request, merge or commit table and calls no such endpoint (the dependency
    tables of item 1.8, inputs, spec_issues and access, come from spec and access request files; owners, item 1.3, from
    the spec and .nxd-params.json)."""
    assert set(github_fetch.TABLES) == {"repositories", "deployments", "deployment_statuses", "specs", "inputs", "spec_issues", "access", "owners", "owner_heads", "issues", "fetch"}
    src = inspect.getsource(github_fetch)
    for endpoint in ("/pulls", "/commits", "/merges", "/compare", "/actions/runs", "pullRequests", "mergedAt"):
        assert endpoint not in src, endpoint
    assert "/deployments" in src


# --- "Deployments per week": every deployment started in the week, all environments, any result ---------------


def test_at_dep_05_per_week_counts_every_environment_and_result_including_running(snap):
    w = _week(snap, "2026-10-05")
    # sample d1..d6 (Dev, Validation, Production, nxd-dev; success, failure, error, still running) + alpha_feed a1;
    # the test repository's t1 is not counted, d8 is after the as-of date
    assert w["deploys"] == 7
    assert (w["succeeded"], w["failed"], w["prodSuccess"]) == (4, 2, 2)
    assert w["deploys"] - w["succeeded"] == 3  # "failed or still running": d3, d5 and the running d6


def test_at_dep_06_weeks_run_monday_to_sunday(snap):
    assert _week(snap, "2026-09-28")["deploys"] == 1  # d7, Sunday 23:59:59 UTC
    assert _github(snap)["weekly"][-2:] == [1, 6]


def test_at_dep_07_weeks_are_utc_whatever_offset_the_timestamp_carries(tmp_path):
    """Definition: "Weeks run Monday to Sunday in UTC." 01:00 on Monday at +02:00 is 23:00 on Sunday in UTC."""
    deps = [(SAMPLE, "u1", "iac-apply-d", "c9", "2026-10-05T01:00:00+02:00", "success")]
    run, _ = read_github(_extract(tmp_path / "github", deps))
    assert weekly_counts(run.repos[SAMPLE].deployments, weeks(AS_OF))[-2:] == [1, 0]


def test_at_dep_08_delivery_view_and_product_page_count_the_same_deployments(snap):
    """The two charts differ only in scope: all counted repositories against this repository."""
    rows = {r["name"]: r for r in snap["delivery"]["repos"]}
    counted = [r for r in rows.values() if not r.get("excluded")]
    assert rows["edp-ops-dp-survey_test"]["excluded"] == "Test"
    for i, w in enumerate(snap["delivery"]["weekly"]):
        assert w["deploys"] == sum(r["weekly"][i] for r in counted)
    assert rows[SAMPLE]["weekly"] == _github(snap)["weekly"]


# --- "Deployments, 30 days" and "Successful production deployment" ------------------------------------------


def test_at_dep_09_thirty_days_counts_deployments_with_a_result_in_every_environment(snap):
    g = _github(snap)
    assert (g["deploys30d"], g["failed30d"]) == (6, 2)  # d6 still running is left out; d5 (nxd-dev, error) is in
    t = snap["delivery"]["totals"]
    assert (t["deploys30d"], t["failed30d"], t["succeeded30d"]) == (7, 2, 5)


def test_at_dep_10_successful_production_counts_only_production_successes(snap):
    g = _github(snap)
    assert (g["prodDeploys30d"], g["lastProdDeploy"]) == (1, "2026-10-06")  # d4; the failed d3 is not one
    repo = next(r for r in snap["delivery"]["repos"] if r["name"] == SAMPLE)
    assert (repo["prodDeploys"], repo["lastProdDeploy"]) == (1, "2026-10-06")


# --- Wording: the definitions never say commit, pull request or merge for a deployment count -----------------

ANY_RESULT_PHRASE = "every deployment started in the week, in all environments, with any result, including those still running"
BY_STEP_PHRASES = (
    "whose result is success, split by the step of the promotion path where they ran",
    "deployments that failed, ended in error or are still running are not counted",
    "failures are counted under deployment reliability",  # since 2026-12-01 only the path counts: no "other environments"
)

NOT_A_DEPLOYMENT = re.compile(r"\b(commits?|pull requests?|PRs?|merges?|merged|merging)\b", re.I)


def _doc_deployment_entries() -> str:
    text = (ROOT / "docs" / "metric-definitions.md").read_text(encoding="utf-8")
    block = text.split("- **Deployments (wording", 1)[1].split("\n- **", 1)[0]
    return block


def test_at_dep_11_definitions_never_call_a_deployment_a_commit_pr_or_merge():
    doc = _doc_deployment_entries()
    # 1.4b: when the app side lands, "Successful deployments per week, by step" replaces "Deployments per week"
    assert doc.count("  - *") == 5, "five entries: Deployment, Deployments per week (by step after 1.4b), Deployments, 30 days, Successful deployments, 30 days, Successful production deployment"
    assert not NOT_A_DEPLOYMENT.search(doc), NOT_A_DEPLOYMENT.search(doc)
    view = (ROOT / "app" / "src" / "views" / "DefinitionsView.tsx").read_text(encoding="utf-8")
    section = view.split('title="Deployments"', 1)[1].split("</Section>", 1)[0]
    assert not NOT_A_DEPLOYMENT.search(section), NOT_A_DEPLOYMENT.search(section)
    metrics = {m["id"]: m for m in yaml.safe_load((ROOT / "registry" / "metrics.yaml").read_text(encoding="utf-8"))}
    for mid in ("no_prod_deploy", "prod_deploy_frequency", "deploy_failure_rate"):
        for key in ("label", "short_label", "definition"):
            assert not NOT_A_DEPLOYMENT.search(metrics[mid][key]), (mid, key)


def test_at_dep_12_docs_and_definitions_page_say_the_same_thing():
    """The four entries in docs/metric-definitions.md and on the Definitions page agree, sentence by sentence."""
    doc = _doc_deployment_entries()
    view = (ROOT / "app" / "src" / "views" / "DefinitionsView.tsx").read_text(encoding="utf-8")
    section = view.split('title="Deployments"', 1)[1].split("</Section>", 1)[0]
    norm = lambda s: re.sub(r"\s+", " ", s.replace("\\'", "'").replace("${window}", "30")).lower()  # noqa: E731
    # 1.4b: the per-week entry is the by-step one once the Definitions page has it, and then the docs entry must be too
    by_step = BY_STEP_PHRASES[0] in norm(section)
    per_week = BY_STEP_PHRASES if by_step else (ANY_RESULT_PHRASE,)
    if by_step:
        assert ANY_RESULT_PHRASE not in norm(doc) and ANY_RESULT_PHRASE not in norm(section)
    for phrase in (
        "one deployment of a data product to one environment, as github records it",
        "one github actions workflow run can make more than one deployment, one for each environment",
        *per_week,
        "tooling, template and test repositories are not data products and are not counted",
        "weeks run monday to sunday in utc",
        "deployments still running are not counted",
        "a deployment to production whose result is success",
    ):
        assert phrase in norm(doc), ("docs", phrase)
        assert phrase in norm(section), ("view", phrase)


def test_at_dep_13_success_only_metrics_say_successful():
    """1.4: every label of a count of successful deployments says so (registry labels feed the Definitions table)."""
    metrics = {m["id"]: m for m in yaml.safe_load((ROOT / "registry" / "metrics.yaml").read_text(encoding="utf-8"))}
    for mid in ("no_prod_deploy", "prod_deploy_frequency"):
        assert "successful" in metrics[mid]["definition"].lower()
    for key in ("label", "short_label"):
        assert "success" in metrics["prod_deploy_frequency"][key].lower(), (key, metrics["prod_deploy_frequency"][key])
        # "Not yet in production" (user decision 2026-12-01: "No successful production deployment" read as a failure)
        assert "not yet in production" in metrics["no_prod_deploy"][key].lower()


# --- 1.4b "Successful deployments per week, by step" -------------------------------------------------------------

STEPS = ["iac-apply-d", "iac-apply-v", "iac-apply-p"]  # registry/platform.yaml github.environments, in order
# Added to the made-up extract for the by-step cases: an off-path success, two UTC week boundaries, one still running
EXTRA = [
    (SAMPLE, "x1", "nxd-dev", "c2", "2026-10-07T09:00:00Z", "success"),  # off the path: other environments, week of 5 Oct
    (SAMPLE, "x2", "iac-apply-v", "c3", "2026-10-05T01:00:00+02:00", "success"),  # Sunday 23:00 UTC: week of 28 Sep
    ("edp-ops-dp-alpha_feed", "x3", "iac-apply-d", "z2", "2026-10-04T23:30:00-01:00", "success"),  # Monday 00:30 UTC: week of 5 Oct
    (SAMPLE, "x4", "iac-apply-p", "c2", "2026-10-08T10:00:00Z", ""),  # still running
]


@pytest.fixture(scope="module")
def snap_x(tmp_path_factory) -> dict:
    return _build(tmp_path_factory.mktemp("by-step"), lambda folder: _extract(folder, DEPLOYMENTS + EXTRA))


def _step_sum(w: dict) -> int:
    return sum(w["byStep"].values()) + w["succeededOther"]


def _scopes(snap: dict) -> list[tuple[str, list[dict]]]:
    d = snap["delivery"]
    return [("org", d["weekly"]), *((dom, sc["weekly"]) for dom, sc in d["byDomain"].items())]


def test_at_dep_14_every_week_has_every_step_in_path_order(snap, snap_x):
    for s in (snap, snap_x):
        for scope, weeks_ in _scopes(s):
            assert len(weeks_) == 12, scope
            for w in weeks_:
                assert list(w["byStep"]) == STEPS, (scope, w["week"])  # zero steps kept
        for p in s["products"]:
            if p.get("github"):
                g = p["github"]
                assert list(g["weeklyByStep"]) == STEPS
                assert all(len(v) == len(g["weekly"]) == 12 for v in g["weeklyByStep"].values())
                assert len(g["weeklySucceededOther"]) == 12


def test_at_dep_15_steps_plus_other_equal_succeeded_org_and_each_domain(snap, snap_x):
    for s in (snap, snap_x):
        d = s["delivery"]
        assert len(d["byDomain"]) >= 2
        for scope, weeks_ in _scopes(s):
            for w in weeks_:
                assert _step_sum(w) == w["succeeded"], (scope, w["week"])
                assert w["byStep"]["iac-apply-p"] == w["prodSuccess"], (scope, w["week"])
        for i, w in enumerate(d["weekly"]):  # each counted repository is in one domain: the domains add up to the org
            for e in STEPS:
                assert w["byStep"][e] == sum(sc["weekly"][i]["byStep"][e] for sc in d["byDomain"].values())
            assert w["succeededOther"] == sum(sc["weekly"][i]["succeededOther"] for sc in d["byDomain"].values())


def _expected_successes(repo: str, deployments) -> list[int]:
    """Successful deployments of one repository per week, straight from the made-up rows (not through the pipeline)."""
    out = [0] * 12
    for r, _i, _e, _sha, t, state in deployments:
        day = datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone(timezone.utc).date()
        for i, m in enumerate(weeks(AS_OF)):
            if r == repo and state == "success" and day <= AS_OF and 0 <= (day - m).days < 7:
                out[i] += 1
    return out


def test_at_dep_16_steps_plus_other_equal_successes_for_each_product(snap, snap_x):
    for s, deployments in ((snap, DEPLOYMENTS), (snap_x, DEPLOYMENTS + EXTRA)):
        products = [p for p in s["products"] if p.get("github")]
        assert products
        for p in products:
            g = p["github"]
            per_week = [sum(g["weeklyByStep"][e][i] for e in STEPS) + g["weeklySucceededOther"][i] for i in range(12)]
            assert per_week == _expected_successes(g["repo"], deployments), p["urn"]
            assert all(x <= n for x, n in zip(per_week, g["weekly"]))


def test_at_dep_17_failures_errors_and_running_are_not_counted(snap):
    w = _week(snap, "2026-10-05")
    # d1 Dev, d2 Validation, d4 and a1 Production; not d3 (failure), d5 (error) or d6 (still running)
    assert (w["byStep"], w["succeededOther"]) == ({"iac-apply-d": 1, "iac-apply-v": 1, "iac-apply-p": 2}, 0)
    g = _github(snap)
    assert ({e: v[-1] for e, v in g["weeklyByStep"].items()}, g["weeklySucceededOther"][-1]) == ({"iac-apply-d": 1, "iac-apply-v": 1, "iac-apply-p": 1}, 0)
    assert g["weekly"][-1] == 6  # the deployments with any result are unchanged


def test_at_dep_18_off_path_successes_go_to_other(snap_x):
    w = _week(snap_x, "2026-10-05")
    assert w["succeededOther"] == 1  # x1 in nxd-dev; the error d5 there is not counted
    assert "nxd-dev" not in w["byStep"]
    assert w["byStep"] == {"iac-apply-d": 2, "iac-apply-v": 1, "iac-apply-p": 2}  # x3 joins Dev; x4 still running is out
    assert _github(snap_x)["weeklySucceededOther"][-1] == 1


def test_at_dep_19_by_step_weeks_are_utc_monday_to_sunday(snap_x):
    # x2 at 01:00 Monday +02:00 is Sunday 23:00 UTC: week of 28 Sep; x3 at 23:30 Sunday -01:00 is Monday 00:30 UTC
    prev = _week(snap_x, "2026-09-28")
    assert prev["byStep"] == {"iac-apply-d": 1, "iac-apply-v": 1, "iac-apply-p": 0}  # d7 (Sunday 23:59:59 UTC) and x2
    assert [v[-2] for v in _github(snap_x)["weeklyByStep"].values()] == [1, 1, 0]
    assert _week(snap_x, "2026-10-05")["byStep"]["iac-apply-d"] == 2  # d1 and x3


def test_at_dep_20_by_step_holds_on_the_github_fixture(tmp_path):
    """The richer fixture (tests/fixtures/github): several domains and products, every scope adds up."""
    inbox = tmp_path / "inbox"
    shutil.copytree(PLATFORM_INBOX, inbox)
    shutil.copytree(FIXTURES / "github", inbox / "github")
    res = run_build(inbox, WEEK, tmp_path / "out", tmp_path / "state", template_path=tmp_path / "none")
    assert res.built
    s = res.snapshot
    for scope, weeks_ in _scopes(s):
        for w in weeks_:
            assert _step_sum(w) == w["succeeded"], (scope, w["week"])
    run, _ = read_github(inbox / "github")
    products = [p for p in s["products"] if p.get("github")]
    assert len(products) >= 2
    for p in products:
        g = p["github"]
        deps = [d for d in run.repos[g["repo"]].deployments if d.day <= AS_OF and d.outcome == "success"]
        for e in STEPS:
            assert g["weeklyByStep"][e] == weekly_counts([d for d in deps if d.env == e], weeks(AS_OF)), (p["urn"], e)
        assert g["weeklySucceededOther"] == weekly_counts([d for d in deps if d.env not in STEPS], weeks(AS_OF)), p["urn"]


def test_at_dep_21_the_by_step_definition_is_written_down():
    """docs/metric-definitions.md defines the by-step count and names its fields (the app side follows in 1.4b)."""
    text = (ROOT / "docs" / "metric-definitions.md").read_text(encoding="utf-8")
    entry = text.split("Successful deployments per week, by step", 1)[1].split("\n- **", 1)[0]
    norm = re.sub(r"\s+", " ", entry).lower()
    for phrase in (*BY_STEP_PHRASES, "weeks run monday to sunday in utc", "other environments"):
        assert phrase in norm, phrase
    for name in ("DeliveryWeek.byStep", "DeliveryWeek.succeededOther", "GithubSummary.weeklyByStep", "GithubSummary.weeklySucceededOther"):
        assert name in entry, name
    assert not NOT_A_DEPLOYMENT.search(entry), NOT_A_DEPLOYMENT.search(entry)

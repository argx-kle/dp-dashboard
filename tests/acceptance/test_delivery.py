"""AT-DEL: the Delivery section, built from the GitHub extract alone (every repository, register or not).

Rules: docs/metric-definitions.md, section "Delivery". Fixture: tests/fixtures/github (its README lists each case),
copied into the platform inbox. As of 2026-10-09 (Friday of 2026-W41); window (2026-09-09, 2026-10-09].
"""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from datetime import date, datetime, timezone

import pytest

from conftest import FIXTURES, PLATFORM_INBOX, WEEK
from pipeline.build import run_build
from pipeline.github import failing_streaks, recovery_hours, unvalidated_prod
from pipeline.readers.github import GhDeployment, GithubRepo

AS_OF = date(2026, 10, 9)


@pytest.fixture(scope="module")
def built(tmp_path_factory, regs):
    base = tmp_path_factory.mktemp("delivery")
    inbox = base / "inbox"
    shutil.copytree(PLATFORM_INBOX, inbox)
    shutil.copytree(FIXTURES / "github", inbox / "github")
    res = run_build(inbox, WEEK, base / "out", base / "state", regs=regs, template_path=base / "none")
    assert res.built
    return res.snapshot


@pytest.fixture(scope="module")
def delivery(built):
    return built["delivery"]


def _repo(delivery, name):
    return next(r for r in delivery["repos"] if r["name"] == name)


def test_at_del_01_tooling_and_tests_are_listed_but_not_counted(delivery):
    excluded = {r["name"]: r["excluded"] for r in delivery["repos"] if r.get("excluded")}
    assert excluded == {"edp-nxd-dp-template": "Platform tooling, not a business data product", "edp-hcp-dp-survey_test": "Test"}
    assert len(delivery["repos"]) == 10 and delivery["totals"]["repos"] == 8


def test_at_del_02_totals_over_the_window(delivery):
    t = delivery["totals"]
    # crmsys 4 (one pending, one after the as-of date), hcp_master 2, journey_insights 1, patient crmsys 1, orphan_feed 1
    assert (t["deploys30d"], t["failed30d"]) == (9, 3)
    assert (t["prodAttempts30d"], t["prodFailed30d"]) == (4, 1)
    assert t["active30d"] == 5  # a pending deployment still counts as activity
    assert t["reachedProd"] == 3  # crmsys, legacy_cube (before the window), orphan_feed
    assert (t["lastProdDeploy"], t["lastProdRepo"]) == ("2026-10-05", "edp-ops-dp-crmsys")  # 10-12 is after the as-of date
    assert t["notInRegister"] == 1  # orphan_feed; a second repository of a product still has its URN


def test_at_del_03_promotion_path_in_configured_order(delivery):
    envs = [(e["id"], e["label"], e["path"], e["prod"], e["repos"], e["deploys30d"], e["failed30d"]) for e in delivery["envs"]]
    assert envs == [
        ("iac-apply-d", "Dev", True, False, 2, 4, 2),
        ("iac-apply-v", "Validation", True, False, 1, 1, 0),
        ("iac-apply-p", "Production", True, True, 3, 4, 1),
    ]


def test_at_del_04_twelve_weeks_up_to_the_as_of_week(delivery):
    weeks = delivery["weekly"]
    assert len(weeks) == 12 and weeks[0]["week"] == "2026-W30" and weeks[-1]["week"] == "2026-W41"
    assert weeks[-1] == {"week": "2026-W41", "start": "2026-10-05", "deploys": 3, "failed": 1, "prodSuccess": 1, "firstDeploys": 0, "succeeded": 1, "byStep": {"iac-apply-d": 0, "iac-apply-v": 0, "iac-apply-p": 1}, "succeededOther": 0}
    assert weeks[-2] == {"week": "2026-W40", "start": "2026-09-28", "deploys": 5, "failed": 2, "prodSuccess": 1, "firstDeploys": 3, "succeeded": 3, "byStep": {"iac-apply-d": 2, "iac-apply-v": 0, "iac-apply-p": 1}, "succeededOther": 0}


def test_at_del_05_teams(delivery):
    teams = [(t["team"], t["label"], t["repos"], t["deploys30d"], t["failed30d"], t["reachedProd"]) for t in delivery["teams"]]
    assert teams == [
        ("ops", "Source systems", 3, 5, 1, 3),
        ("patient", "Patient team", 3, 2, 1, 0),
        ("claims", "Claims team", 1, 0, 0, 0),
        ("hcp", "HCP team", 1, 2, 1, 0),
    ]
    by = {t["team"]: (t["succeeded30d"], t["reached"]) for t in delivery["teams"]}
    assert by["ops"] == (4, {"iac-apply-d": 1, "iac-apply-v": 0, "iac-apply-p": 3})
    assert by["hcp"] == (1, {"iac-apply-d": 0, "iac-apply-v": 1, "iac-apply-p": 0})


def test_at_del_06_repository_row(delivery):
    r = _repo(delivery, "edp-ops-dp-crmsys")
    assert r["urn"] == "nxd:dp-ops-crmsys" and r["team"] == "ops"
    assert r["envs"] == [
        {"env": "iac-apply-d", "lastSuccess": "2026-10-02", "deploys30d": 2, "failed30d": 1},
        {"env": "iac-apply-p", "lastSuccess": "2026-10-05", "deploys30d": 2, "failed30d": 0},
    ]
    assert (r["prodDeploys"], r["lastProdDeploy"], r["lastDeploy"], r["lastFailure"]) == (3, "2026-10-05", "2026-10-08", "2026-10-01")
    assert r["weekly"][-1] == 2  # 103 and the pending 105
    assert _repo(delivery, "edp-patient-dp-crmsys")["urn"] == "nxd:dp-ops-crmsys"
    assert "urn" not in _repo(delivery, "edp-ops-dp-orphan_feed")
    assert _repo(delivery, "edp-claims-dp-rx_claims")["envs"] == []


def test_at_del_06b_succeeded_and_milestones(delivery):
    # successes in the window: crmsys 102, 103, 107 (its latest status is success), hcp_master 202, journey_insights 301, orphan_feed 601
    assert delivery["totals"]["succeeded30d"] == 6
    # the first success of each counted repository in each step of the path, newest first; crmsys's 10-12
    # deployment is after the as-of date, the template repository is not counted
    assert [(m["repo"], m["env"], m["at"]) for m in delivery["milestones"]] == [
        ("edp-ops-dp-crmsys", "iac-apply-d", "2026-10-02"),
        ("edp-ops-dp-orphan_feed", "iac-apply-p", "2026-10-01"),
        ("edp-patient-dp-journey_insights", "iac-apply-d", "2026-09-30"),
        ("edp-hcp-dp-hcp_master", "iac-apply-v", "2026-09-20"),
        ("edp-ops-dp-crmsys", "iac-apply-p", "2026-08-01"),
        ("edp-ops-dp-legacy_cube", "iac-apply-p", "2026-07-01"),
    ]
    assert delivery["milestones"][0]["urn"] == "nxd:dp-ops-crmsys" and "urn" not in delivery["milestones"][1]


def test_at_del_07_absent_without_the_extract(golden_snapshot):
    assert "delivery" not in golden_snapshot


# --- Delivery health (docs/metric-definitions.md, "Delivery health") ---------------------------------------------


def _dep(env, day, outcome, sha="", hour=10):
    return GhDeployment(id=f"{env}{day}{hour}", env=env, created_at=datetime(2026, 10, day, hour, tzinfo=timezone.utc), outcome=outcome, sha=sha)


def test_at_del_08_failing_now(delivery):
    t = delivery["totals"]
    # hcp_master dev ended in error; the second crmsys repository's only production deployment failed
    assert [(b["repo"], b["env"], b["since"], b.get("lastSuccess")) for b in delivery["broken"]] == [
        ("edp-patient-dp-crmsys", "iac-apply-p", "2026-10-01", None),
        ("edp-hcp-dp-hcp_master", "iac-apply-d", "2026-10-06", None),
    ]
    # crmsys dev and prod, hcp_master dev and validation, journey_insights dev, legacy_cube, patient crmsys and orphan_feed prod
    assert (t["brokenNow"], t["pathEnvs"]) == (2, 8)
    assert _repo(delivery, "edp-hcp-dp-hcp_master")["failingNow"] == ["iac-apply-d"]
    assert _repo(delivery, "edp-hcp-dp-hcp_master")["reached"] == "iac-apply-v"
    assert "reached" not in _repo(delivery, "edp-claims-dp-rx_claims")


def test_at_del_09_failing_since_the_first_failure_after_the_last_success(platform_cfg):
    repo = GithubRepo(name="r", deployments=[
        _dep("iac-apply-d", 2, "success"), _dep("iac-apply-d", 3, "failure"), _dep("iac-apply-d", 5, "error"),
        _dep("iac-apply-d", 6, "pending"),  # no outcome yet: says nothing
        _dep("iac-apply-v", 4, "failure"), _dep("iac-apply-v", 5, "success"),
    ])
    [s] = failing_streaks(repo, platform_cfg, AS_OF)
    assert (s.env, s.since, s.last_success) == ("iac-apply-d", date(2026, 10, 3), date(2026, 10, 2))


def test_at_del_10_production_commits_without_validation(delivery, platform_cfg):
    t = delivery["totals"]
    # crmsys a2 and a3 and orphan_feed f1 reached production in the window; none was deployed to validation
    assert (t["bypass30d"], t["prodCommits30d"]) == (3, 3)
    assert [(b["repo"], b["sha"], b["at"]) for b in delivery["bypass"]] == [
        ("edp-ops-dp-crmsys", "a3", "2026-10-05"),
        ("edp-ops-dp-orphan_feed", "f1", "2026-10-01"),
        ("edp-ops-dp-crmsys", "a2", "2026-09-25"),
    ]
    repo = GithubRepo(name="r", deployments=[
        _dep("iac-apply-v", 1, "success", "s1"), _dep("iac-apply-p", 2, "success", "s1"),  # validated first
        _dep("iac-apply-p", 3, "success", "s1"),  # the same commit again: one commit
        _dep("iac-apply-v", 4, "failure", "s2"), _dep("iac-apply-p", 4, "success", "s2", hour=11),  # validation failed
        _dep("iac-apply-p", 6, "success", "s3"), _dep("iac-apply-v", 7, "success", "s3"),  # validated only afterwards
        _dep("iac-apply-p", 7, "failure", "s4"),  # a failed production deployment is not a production commit
    ])
    skipped, commits = unvalidated_prod(repo, platform_cfg, AS_OF)
    assert commits == 3 and sorted(d.sha for d in skipped) == ["s2", "s3"]


def test_at_del_11_recovery_time(delivery):
    # crmsys dev: failed on 10-01 10:00, next success started 10-02 10:00
    assert delivery["totals"]["recoveryHours30d"] == 24.0
    repo = GithubRepo(name="r", deployments=[
        _dep("iac-apply-d", 1, "failure"), _dep("iac-apply-d", 1, "failure", hour=11), _dep("iac-apply-d", 1, "success", hour=13),
        _dep("iac-apply-p", 2, "failure"),  # never recovered: not counted
    ])
    assert recovery_hours(repo, AS_OF) == [3.0]  # from the first failure of the run


def test_at_del_12_onboarding(delivery):
    # first deployments: crmsys W31, hcp_master W38, journey_insights, patient crmsys and orphan_feed W40;
    # legacy_cube (2026-07-01) is before the 12 weeks; rx_claims has none
    assert delivery["totals"]["onboarded"] == 6
    assert [w["firstDeploys"] for w in delivery["weekly"]] == [0, 1, 0, 0, 0, 0, 0, 0, 1, 0, 3, 0]


def test_at_del_13_classification_from_the_spec(delivery):
    assert _repo(delivery, "edp-ops-dp-crmsys")["classification"] == {"data_product_type": "DPT1", "confidentiality": "C3", "consumer_type": "CT3"}
    assert _repo(delivery, "edp-patient-dp-journey_insights")["classification"] == {"data_product_type": "DPT3", "confidentiality": "C4"}
    assert "classification" not in _repo(delivery, "edp-ops-dp-legacy_cube")  # its spec links no term, no EDP_DESIGN
    # EDP_DESIGN in .nxd-params.json (item 1.8): the template's spec on its default branch links no term
    assert _repo(delivery, "edp-nxd-dp-template")["classification"]["data_product_type"] == "DPT2"
    kinds = {k["kind"]: k for k in delivery["classification"]}
    assert list(kinds)[:2] == ["data_product_type", "confidentiality"]
    assert [(c["code"], c["label"]) for c in kinds["data_product_type"]["codes"]] == [("DPT1", "Source-aligned"), ("DPT2", "Aggregated"), ("DPT3", "Consumer-aligned")]
    assert kinds["confidentiality"]["label"] == "Data classification"


# --- Business domain of each repository and Delivery.byDomain (docs/metric-definitions.md, "Delivery") ----------


def _append(path, lines):
    text = path.read_text(encoding="utf-8")
    path.write_text(text + ("" if text.endswith("\n") else "\n") + "\n".join(lines) + "\n", encoding="utf-8")


@pytest.fixture(scope="module")
def sources(tmp_path_factory, regs):
    """The GitHub fixture plus made-up repositories and crosswalk rows that reach every step of the domain rules.

    For this test only: team ops -> TechOps (team_domains), dp-ops-made-up-feed -> Medical affairs (product-domains).
    """
    base = tmp_path_factory.mktemp("domains")
    inbox = base / "inbox"
    shutil.copytree(PLATFORM_INBOX, inbox)
    shutil.copytree(FIXTURES / "github", inbox / "github")
    gh = inbox / "github"
    url = "https://github.example/example-org/"
    _append(gh / "repositories.csv", [
        f"2001,edp-ops-dp-rxfeed_monthly,example-org/edp-ops-dp-rxfeed_monthly,{url}edp-ops-dp-rxfeed_monthly,False,,",
        f"2002,edp-ops-dp-made_up_feed,example-org/edp-ops-dp-made_up_feed,{url}edp-ops-dp-made_up_feed,False,,",
        f"2003,edp-ops-dp-vial_counter,example-org/edp-ops-dp-vial_counter,{url}edp-ops-dp-vial_counter,False,,",
        f"2004,edp-lab-dp-misc_feed,example-org/edp-lab-dp-misc_feed,{url}edp-lab-dp-misc_feed,False,,",
    ])
    _append(gh / "deployments.csv", [
        "edp-ops-dp-vial_counter,901,iac-apply-d,False,v1,2026-10-03T10:00:00Z",
        "edp-ops-dp-vial_counter,902,iac-apply-d,False,v2,2026-10-03T16:00:00Z",
        "edp-ops-dp-made_up_feed,903,iac-apply-d,False,m1,2026-10-04T10:00:00Z",
        "edp-ops-dp-made_up_feed,904,iac-apply-d,False,m2,2026-10-04T12:00:00Z",
    ])
    _append(gh / "deployment_statuses.csv", [
        "edp-ops-dp-vial_counter,901,failure,2026-10-03T10:05:00Z,GraphQL",
        "edp-ops-dp-vial_counter,902,success,2026-10-03T16:05:00Z,GraphQL",
        "edp-ops-dp-made_up_feed,903,error,2026-10-04T10:05:00Z,GraphQL",
        "edp-ops-dp-made_up_feed,904,success,2026-10-04T12:05:00Z,GraphQL",
    ])
    _append(inbox / "crosswalk.csv", [
        "github,edp-ops-dp-crmsys,,,,,Logistics,,yes",  # beats the register (HCP)
        "github,edp-hcp-dp-hcp_master,,,,,Atlantis,,",  # not a domain: GH_UNKNOWN_DOMAIN, the register decides
    ])
    cfg = replace(regs.platform, team_domains={**regs.platform.team_domains, "ops": "TechOps"}, product_domains={**regs.platform.product_domains, "dp-ops-made-up-feed": "Medical affairs"})
    res = run_build(inbox, WEEK, base / "out", base / "state", regs=replace(regs, platform=cfg), template_path=base / "none")
    assert res.built
    return res.snapshot


def test_at_del_14_domain_first_hit_wins(sources):
    got = {r["name"]: (r["domain"], r["domainSource"]) for r in sources["delivery"]["repos"]}
    assert got == {
        "edp-ops-dp-crmsys": ("logistics", "crosswalk"),  # crosswalk before register
        "edp-hcp-dp-hcp_master": ("hcp", "register"),  # its crosswalk domain does not resolve: the chain continues
        "edp-patient-dp-crmsys": ("hcp", "register"),  # a second repository of a product
        "edp-patient-dp-journey_insights": ("patient", "register"),
        "edp-claims-dp-rx_claims": ("market-access", "register"),
        "edp-ops-dp-legacy_cube": ("revenue-vials", "register"),
        "edp-patient-dp-pj_app": ("patient", "team"),  # the register says Unknown: skipped since 2026-11-23, the next rule decides
        "edp-ops-dp-rxfeed_monthly": ("logistics", "crosswalk"),  # the NextData product rxfeed-monthly, by its own crosswalk row
        "edp-ops-dp-made_up_feed": ("medical-affairs", "product-domains.yaml"),
        "edp-ops-dp-vial_counter": ("revenue-vials", "name rule"),  # the word vial
        "edp-ops-dp-orphan_feed": ("techops", "team"),
        "edp-lab-dp-misc_feed": ("unknown", "default"),
        "edp-nxd-dp-template": ("unknown", "default"),  # not counted, still has a domain
        "edp-hcp-dp-survey_test": ("hcp", "name rule"),
    }


def test_at_del_15_domain_warnings(sources, built):
    dq = [q for q in sources["dataQuality"] if q["rule"] in ("GH_NO_DOMAIN", "GH_UNKNOWN_DOMAIN")]
    assert sorted((q["rule"], q["file"]) for q in dq) == [("GH_NO_DOMAIN", "github/repositories.csv"), ("GH_UNKNOWN_DOMAIN", "crosswalk.csv")]
    unknown = next(q["message"] for q in dq if q["rule"] == "GH_UNKNOWN_DOMAIN")
    assert "'Atlantis'" in unknown and unknown.endswith(": edp-hcp-dp-hcp_master")
    # one line per EDP team, counted repositories only (the template repository is not counted)
    no_domain = next(q["message"] for q in dq if q["rule"] == "GH_NO_DOMAIN")
    assert no_domain.startswith("1 counted lab repository matches no domain rule; it shows under Unknown") and no_domain.endswith(": edp-lab-dp-misc_feed")
    lines = [q["message"] for q in built["dataQuality"] if q["rule"] == "GH_NO_DOMAIN"]
    assert len(lines) == 1 and lines[0].startswith("1 counted ops repository") and lines[0].endswith(": edp-ops-dp-orphan_feed")
    assert not [q for q in built["dataQuality"] if q["rule"] == "GH_UNKNOWN_DOMAIN"]


INT_TOTALS = ["repos", "active30d", "deploys30d", "failed30d", "succeeded30d", "prodAttempts30d", "prodFailed30d", "reachedProd", "notInRegister", "brokenNow", "pathEnvs", "bypass30d", "prodCommits30d", "recoverySamples", "onboarded"]
WEEK_COUNTS = ["deploys", "failed", "prodSuccess", "firstDeploys", "succeeded"]


@pytest.mark.parametrize("which", ["built", "sources"])
def test_at_del_16_domains_add_up_to_the_organisation(which, request):
    snap = request.getfixturevalue(which)
    d = snap["delivery"]
    scopes = d["byDomain"]
    ids = [x["id"] for x in snap["domains"]]
    assert list(scopes) == [i for i in ids if i in scopes]  # snapshot.domains ids, in that order
    counted = [r for r in d["repos"] if not r.get("excluded")]
    assert set(scopes) == {r["domain"] for r in counted}  # every domain with a counted repository, no other
    for k in INT_TOTALS:
        assert sum(s["totals"][k] for s in scopes.values()) == d["totals"][k], k
    for i, week in enumerate(d["weekly"]):
        assert all(s["weekly"][i]["week"] == week["week"] for s in scopes.values())
        for k in WEEK_COUNTS:
            assert sum(s["weekly"][i][k] for s in scopes.values()) == week[k], (week["week"], k)
    for i, e in enumerate(d["envs"]):
        for k in ("repos", "deploys30d", "failed30d"):
            assert sum(s["envs"][i][k] for s in scopes.values()) == e[k]
    for dom, s in scopes.items():
        assert [e["id"] for e in s["envs"]] == [e["id"] for e in d["envs"]]  # the organisation's list, zero rows kept
        mine = {r["name"] for r in counted if r["domain"] == dom}
        assert s["totals"]["repos"] == len(mine) == sum(t["repos"] for t in s["teams"])  # each counted repository in one domain
        assert s["totals"]["brokenNow"] == len([b for b in d["broken"] if b["repo"] in mine])
        assert s["totals"]["bypass30d"] == len([b for b in d["bypass"] if b["repo"] in mine])


def test_at_del_17_recovery_per_domain_from_its_own_samples(sources, built):
    d = sources["delivery"]
    # crmsys dev 24 h (Logistics by the crosswalk), vial_counter dev 6 h, made_up_feed dev 2 h
    assert (d["totals"]["recoveryHours30d"], d["totals"]["recoverySamples"]) == (6.0, 3)
    by = {k: (v["totals"].get("recoveryHours30d"), v["totals"]["recoverySamples"]) for k, v in d["byDomain"].items()}
    assert by["logistics"] == (24.0, 1) and by["revenue-vials"] == (6.0, 1) and by["medical-affairs"] == (2.0, 1)
    assert by["hcp"] == (None, 0)
    assert built["delivery"]["totals"]["recoverySamples"] == 1


def test_at_del_18_no_login_or_email_in_the_domain_fields(sources):
    d = sources["delivery"]
    text = json.dumps({"byDomain": d["byDomain"], "repos": [{k: r[k] for k in ("domain", "domainSource")} for r in d["repos"]]})
    assert "@" not in text
    assert "example-user" not in json.dumps(sources)  # the stub's login; fetch.csv no longer keeps it (2026-11-23), and it never reaches the snapshot

"""AT-DOMSRC: the domain a team declared (onboarding request, .nxd-params.json) and the rule order (item 1.1 follow-up).

Rules: docs/metric-definitions.md, "Business domain of a repository" and "Counted repositories". Fixtures (made up):
tests/fixtures/inbox-platform with tests/fixtures/github, and the repositories below added to repositories.csv with
their declared domains. What `dp fetch-github` writes from onboarding requests is checked in test_dependencies.py
(AT-DEPS-01, AT-DEPS-05, AT-DEPS-20) against tests/fixtures/github-specs.
"""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

import pytest

from conftest import FIXTURES, PLATFORM_INBOX, WEEK
from pipeline.build import run_build
from pipeline.github import exclusion, rule_name
from pipeline.github_fetch import _declared, request_repo
from pipeline.platform import load_platform, resolve

GITHUB = FIXTURES / "github"
URL = "https://github.example/example-org/"

# (repository, request_domain, nxd_domain): every case is made up.
DECLARED = [
    ("edp-patient-dp-pj_app", "research", ""),  # the register says Unknown: skipped; research is an alias of R&D
    ("edp-claims-dp-rx_claims", "genadm", ""),  # the register decides; the request disagrees with the name rule
    ("edp-scm-dp-made_up_vials", "TechOps", "TechOps"),  # the request beats the name rule (vials)
    ("edp-fin-dp-made_up_ledger", "commercial", "genadm"),  # an area only in the request: .nxd-params.json decides
    ("edp-hcp-dp-made_up_survey", "dt", "Governance"),  # both area only: no warning, the name rule decides (survey)
    ("edp-claims-dp-made_up_precision", "", ""),  # no team word in the rest of the name: the team decides
    ("edp-cmc-dp-made_up_batch", "TechOps", "R&D"),  # request and .nxd-params.json disagree: the request is used
    ("edp-ops-dp-made_up_odd", "Atlantis", "development"),  # not a domain: GH_UNKNOWN_DOMAIN, the fallback decides
    ("edp-training-dp-made_up_patient_tutorial", "research", "training"),  # training: not counted, never listed
    ("edp-ops-dp-legacy_cube", "genadm", "R&D"),  # the crosswalk decides: its disagreement is not listed
]


def _github(dst: Path, columns: bool = True) -> Path:
    shutil.copytree(GITHUB, dst)
    with open(dst / "repositories.csv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    by = {r["repo_name"]: r for r in rows}
    for i, (repo, req, nxd) in enumerate(DECLARED):
        row = by.get(repo)
        if row is None:
            row = {"repo_id": str(3000 + i), "repo_name": repo, "full_name": f"example-org/{repo}", "html_url": URL + repo, "archived": "False", "data_product_urn": "", "data_product_urn_source": "", "dp_name": ""}
            rows.append(row)
        row["request_domain"], row["nxd_domain"] = req, nxd
    cols = list(rows[0]) if columns else [c for c in rows[0] if c not in ("request_domain", "nxd_domain")]
    with open(dst / "repositories.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return dst


def _build(base: Path, regs, columns: bool = True):
    inbox = base / "inbox"
    shutil.copytree(PLATFORM_INBOX, inbox)
    _github(inbox / "github", columns)
    with open(inbox / "crosswalk.csv", "a", encoding="utf-8", newline="") as fh:
        fh.write("github,edp-ops-dp-legacy_cube,,,,,Logistics,,yes\n")
    res = run_build(inbox, WEEK, base / "out", base / "state", regs=regs, template_path=base / "none")
    assert res.built, [i.message for i in res.check.blockers]
    return res.snapshot


@pytest.fixture(scope="module")
def snap(tmp_path_factory, regs):
    return _build(tmp_path_factory.mktemp("domsrc"), regs)


def _domains(snap) -> dict[str, tuple[str, str]]:
    return {r["name"]: (r["domain"], r["domainSource"]) for r in snap["delivery"]["repos"]}


def _dq(snap, rule):
    return [q for q in snap["dataQuality"] if q["rule"] == rule]


def test_at_domsrc_01_rule_order(snap):
    got = _domains(snap)
    assert got["edp-patient-dp-pj_app"] == ("r-and-d", "onboarding request")  # register Unknown skipped, alias research
    assert got["edp-claims-dp-rx_claims"] == ("market-access", "register")  # the register before the request
    assert got["edp-scm-dp-made_up_vials"] == ("techops", "onboarding request")  # the request before the name rule
    assert got["edp-fin-dp-made_up_ledger"] == ("g-and-a", "onboarding request")  # .nxd-params.json as the fallback
    assert got["edp-hcp-dp-made_up_survey"] == ("hcp", "name rule")  # area-only values are skipped
    assert got["edp-cmc-dp-made_up_batch"] == ("techops", "onboarding request")  # the request before .nxd-params.json
    assert got["edp-ops-dp-made_up_odd"] == ("r-and-d", "onboarding request")  # development, after an unknown request value
    assert got["edp-ops-dp-legacy_cube"] == ("logistics", "crosswalk")  # the crosswalk first


def test_at_domsrc_02_name_rule_reads_the_name_without_the_team_prefix(snap):
    assert rule_name("edp-claims-dp-made_up_precision") == "made-up-precision"
    assert rule_name("not-a-dp-repo") == "not-a-dp-repo"
    # "claims" is only the team word: before 2026-11-23 the name rule placed it; now the team does (same domain)
    assert _domains(snap)["edp-claims-dp-made_up_precision"] == ("market-access", "team")


def test_at_domsrc_03_aliases_and_area_only_values(regs):
    d = regs.domains
    assert {v: d.resolve(v).id for v in ["genadm", "research", "r&d", "development", "TechOps", "techops"]} == {
        "genadm": "g-and-a", "research": "r-and-d", "r&d": "r-and-d", "development": "r-and-d", "TechOps": "techops", "techops": "techops"}
    cfg = regs.platform
    assert all(cfg.area_only(v) and d.resolve(v) is None for v in ["commercial", "Commercial", "dt", "governance", "Governance", "gov"])
    assert not cfg.area_only("training") and not cfg.area_only(None)


def test_at_domsrc_04_area_only_values_raise_no_unknown_domain(snap):
    unknown = _dq(snap, "GH_UNKNOWN_DOMAIN")
    text = " ".join(q["message"] for q in unknown)
    for v in ("'commercial'", "'dt'", "'Governance'", "'training'"):  # training: that repository is not counted
        assert v not in text
    odd = [q for q in unknown if "'Atlantis'" in q["message"]]
    assert len(odd) == 1 and "onboarding request" in odd[0]["message"] and odd[0]["message"].endswith(": edp-ops-dp-made_up_odd")
    assert odd[0]["file"] == "github/repositories.csv"


def test_at_domsrc_05_conflicts_are_listed_for_the_lead(snap):
    items = _dq(snap, "GH_DOMAIN_CONFLICT")
    assert [q["severity"] for q in items] == ["warning", "warning"]
    vs_nxd, vs_rule = (next(q["message"] for q in items if k in q["message"]) for k in ("EDP_DATA_PRODUCT_DOMAIN", "name rule would not give"))
    assert vs_nxd.startswith("1 counted repository has an onboarding request domain that differs")
    assert "edp-cmc-dp-made_up_batch (request TechOps, .nxd-params.json R&D; shows under TechOps, by onboarding request)" in vs_nxd
    assert vs_rule.startswith("2 counted repositories declare a domain that the name rule would not give")
    assert "edp-scm-dp-made_up_vials (request TechOps, name rule Revenue / vials; shows under TechOps, by onboarding request)" in vs_rule
    assert "edp-claims-dp-rx_claims (request G&A, name rule Market access; shows under Market access, by register)" in vs_rule
    listed = " ".join(q["message"] for q in items)
    assert "legacy_cube" not in listed  # the crosswalk decided
    assert "training" not in listed  # not counted
    assert "made_up_ledger" not in listed and "made_up_survey" not in listed  # no name rule disagreement


def test_at_domsrc_06_missing_sources_are_information(snap):
    items = _dq(snap, "GH_DOMAIN_SOURCE_MISSING")
    key = lambda m: "EDP_DATA_PRODUCT_DOMAIN" if "EDP_DATA_PRODUCT_DOMAIN" in m else "domain"  # noqa: E731
    info = {key(q["message"]): q for q in items if q["severity"] == "info"}
    assert len(info) == 2 and len([q for q in items if q["severity"] == "info"]) == 2
    no_request = info["domain"]["message"]
    assert "edp-github-repo-onboarding requests/data-product" in no_request
    assert "edp-ops-dp-orphan_feed" in no_request and "edp-claims-dp-made_up_precision" in no_request
    assert "edp-nxd-dp-template" not in no_request and "training" not in no_request  # not counted
    assert "edp-ops-dp-crmsys" not in no_request  # Commercial (an area) is still a declared value
    assert "edp-patient-dp-pj_app" in info["EDP_DATA_PRODUCT_DOMAIN"]["message"]
    # the two onboarding request files of the fixture that cannot be read are warnings, with the file
    broken = sorted(q["message"] for q in items if q["severity"] == "warning")
    assert len(broken) == 2 and "requests/data-product/broken.yaml:3" in broken[0] and "requests/data-product/no-team.yaml" in broken[1]
    assert not [q for q in snap["dataQuality"] if q["rule"] == "SPEC_UNPARSED" and "requests/data-product" in q["message"]]


def test_at_domsrc_07_an_older_extract_says_so(tmp_path, regs):
    old = _build(tmp_path, regs, columns=False)
    items = _dq(old, "GH_DOMAIN_SOURCE_MISSING")
    assert [(q["severity"], "run `dp fetch-github`" in q["message"]) for q in items if "columns" in q["message"]] == [("info", True)]
    assert _domains(old)["edp-patient-dp-pj_app"] == ("patient", "team")  # no declared domain used
    assert not _dq(old, "GH_DOMAIN_CONFLICT")


def test_at_domsrc_08_training_repositories_are_not_counted(snap, regs, tmp_path):
    reason = "Training repository, not a business data product"
    assert exclusion("edp-training-dp-made_up_patient_tutorial", regs.platform) == reason
    repo = next(r for r in snap["delivery"]["repos"] if r["name"] == "edp-training-dp-made_up_patient_tutorial")
    assert repo["excluded"] == reason
    counted = [r for r in snap["delivery"]["repos"] if not r.get("excluded")]
    assert snap["delivery"]["totals"]["repos"] == len(counted)
    # a NextData product of the training team is not counted either
    inbox = tmp_path / "inbox"
    shutil.copytree(PLATFORM_INBOX, inbox)
    listing = inbox / "nextdata" / "data-products.txt"
    gov = next(line for line in listing.read_text(encoding="utf-8").splitlines() if "dp-gov-policy-framework" in line)
    with open(listing, "a", encoding="utf-8") as fh:
        fh.write(gov.replace("dp-gov-policy-framework", "dp-training-made-up-tutor") + "\n")
    res = resolve(load_platform(inbox), regs.platform)
    assert {p.key: p.reason for p in res.excluded}["dp-training-made-up-tutor"] == reason


def test_at_domsrc_09_schema_and_privacy(snap):
    assert "onboarding request" in {r["domainSource"] for r in snap["delivery"]["repos"]}
    text = json.dumps(snap)
    assert "@" not in text and "argx-" not in text.lower()


def test_at_domsrc_10_fetch_helpers_join_on_team_and_product_and_keep_no_person():
    assert request_repo("HCP", "hcp-master") == "edp-hcp-dp-hcp_master"
    assert request_repo(" cmc ", "batch_record") == "edp-cmc-dp-batch_record"
    assert _declared(" TechOps ") == "TechOps"
    assert _declared("made.up@example.test") is None and _declared("argx-made-up") is None
    assert _declared(["TechOps"]) is None and _declared("") is None and _declared(None) is None

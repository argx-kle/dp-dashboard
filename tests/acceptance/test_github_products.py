"""AT-GP: the product list from GitHub alone (item 1.11, 2026-11-24): no register, every counted repository is a product.

Rules: docs/metric-definitions.md, section "Products from GitHub". Fixture: tests/fixtures/github (invented) copied into
the platform inbox with its register removed. As of 2026-10-09.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from conftest import FIXTURES, PLATFORM_INBOX, WEEK
from pipeline.build import run_build, run_check
from pipeline.readers.github import read_github
from pipeline.readers.register import has_register
from datetime import date

GITHUB = FIXTURES / "github"
AS_OF = date(2026, 10, 9)


def _inbox(tmp: Path) -> Path:
    dst = tmp / "inbox"
    shutil.copytree(PLATFORM_INBOX, dst)
    shutil.copytree(GITHUB, dst / "github")
    for f in list(dst.iterdir()):
        if f.is_file() and f.name.lower() in {"register.xlsx", "products.csv", "gate_events.csv", "targets.csv", "capacity.csv"}:
            f.unlink()
    return dst


@pytest.fixture(scope="module")
def built(tmp_path_factory, regs):
    base = tmp_path_factory.mktemp("ghproducts")
    inbox = _inbox(base)
    assert not has_register(inbox)
    res = run_build(inbox, WEEK, base / "out", base / "state", regs=regs, template_path=base / "none")
    assert res.built, [i.message for i in res.check.blockers]
    return res


def test_at_gp_01_every_counted_repository_is_one_product(built):
    snap = built.snapshot
    repos = {r["name"]: r for r in snap["delivery"]["repos"]}
    counted = {n for n, r in repos.items() if not r.get("excluded")}
    by_repo = {p["github"]["repo"] for p in snap["products"] if p.get("github")}
    # the one repository left over is the second repository of crmsys (GH_DUPLICATE): it shares its product
    assert counted - by_repo == {"edp-patient-dp-crmsys"}
    assert len(snap["products"]) == len(counted) - 1
    assert snap["delivery"]["totals"]["notInRegister"] == 0


def test_at_gp_02_no_register_warnings_and_no_not_on_github(built):
    rules = {d["rule"] for d in built.snapshot["dataQuality"]}
    assert not rules & {"GH_NOT_IN_REGISTER", "ND_NOT_IN_REGISTER", "ND_NOT_IN_CATALOG", "NO_PLAN", "NO_USAGE"}
    assert all(p.get("github") for p in built.snapshot["products"] if p["urn"] in {r["urn"] for r in built.snapshot["delivery"]["repos"] if r.get("urn")})


def test_at_gp_03_domain_is_the_repository_domain(built):
    snap = built.snapshot
    dom = {r["urn"]: r["domain"] for r in snap["delivery"]["repos"] if r.get("urn")}
    for p in snap["products"]:
        if p["urn"] in dom:
            assert p["domain"] == dom[p["urn"]], p["urn"]


def test_at_gp_04_excluded_repositories_are_not_products(built):
    snap = built.snapshot
    excluded = {r["name"] for r in snap["delivery"]["repos"] if r.get("excluded")}
    assert excluded  # the fixture has template and test repositories
    assert not excluded & {p["github"]["repo"] for p in snap["products"] if p.get("github")}


def test_at_gp_05_register_present_keeps_the_register_list(tmp_path, regs):
    inbox = tmp_path / "inbox"
    shutil.copytree(PLATFORM_INBOX, inbox)
    shutil.copytree(GITHUB, inbox / "github")
    assert has_register(inbox)
    check, ctx = run_check(inbox, AS_OF, regs)
    assert any(i.rule == "GH_NOT_IN_REGISTER" for i in check.issues)  # old behaviour: orphan_feed has no product

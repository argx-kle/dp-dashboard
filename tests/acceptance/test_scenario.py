"""AT-SCEN: the consumption scenario (scripts/make_scenario.py): the platform files of an inbox kept as they are, a
made-up register for the same products, and every headline metric with a value.

Run on the named demo's inbox with the GitHub fixture added, so no real data is needed.
"""

from __future__ import annotations

import shutil
from collections import Counter

import pytest

from conftest import FIXTURES
from scripts.make_named_demo import OUT as NAMED_INBOX
from scripts.make_scenario import NOTICE, WEEK, build_scenario, generate

EXEC = ["certified_qtd", "cycle_time_g1_g4", "time_to_first_consumer", "active_users_median", "live_count", "certified_unused", "g4_forecast"]


@pytest.fixture(scope="module")
def scenario(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("scenario")
    src = tmp / "source"
    shutil.copytree(NAMED_INBOX, src)
    shutil.copytree(FIXTURES / "github", src / "github")
    generate(src, base=tmp / "base")
    return tmp, build_scenario(tmp / "work", base=tmp / "base", template_path=tmp / "none").snapshot


def test_at_scen_01_platform_files_are_copied_unchanged(scenario):
    tmp, _ = scenario
    for f in ["github/deployments.csv", "nextdata/data-products.txt", "crosswalk.csv"]:
        assert (tmp / "base" / "inbox" / f).read_bytes() == (tmp / "source" / f).read_bytes(), f


def test_at_scen_02_every_headline_metric_has_a_value(scenario):
    _, snap = scenario
    org = {m["id"]: m for m in snap["metrics"] if m["scope"] == "org"}
    for mid in EXEC:
        assert org[mid].get("value") is not None, (mid, org[mid].get("reason"))
    assert org["live_count"]["value"] >= 15  # a fuller future state: about a third of the products live
    assert org["certified_qtd"]["value"] >= 3


def test_at_scen_03_same_products_a_few_flags_and_the_notice(scenario):
    _, snap = scenario
    assert snap["weekId"] == WEEK and snap["notice"] == NOTICE
    assert len(snap["products"]) == 44
    flags = Counter(f["code"] for p in snap["products"] for f in p["flags"])
    assert {"UNUSED", "OVERDUE", "SLIPPING", "NO_DPO", "NOT_UPDATED"} <= set(flags)
    assert sum(flags.values()) <= 8, flags
    assert any(p["consumedByProducts"] for p in snap["products"])  # source systems feed team products

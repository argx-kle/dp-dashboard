"""GitHub only (user decision 2026-12-01): NextData is not connected, so the default build reads no NextData file and
no NextData fact, source, check or word reaches the snapshot. The other tests switch the reader on to keep testing the
NextData rules (tests/conftest.py). Deployment figures count the promotion path only (Dev, Validation, Production)."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pipeline.build as build
import pipeline.platform as platform
from conftest import FIXTURES, PLATFORM_INBOX, WEEK
from pipeline.build import run_build


def test_at_gho_01_default_build_reads_no_nextdata(tmp_path, regs, monkeypatch):
    monkeypatch.setattr(platform, "READ_NEXTDATA", False)
    assert (PLATFORM_INBOX / "nextdata").is_dir()  # the files are there, and still not read
    res = run_build(PLATFORM_INBOX, WEEK, tmp_path / "out", tmp_path / "state", regs=regs, template_path=tmp_path / "none")
    assert res.built, [i.message for i in res.check.blockers]
    snap = res.snapshot
    assert not any("nextdata" in p for p in snap["products"])
    assert not any("platformDomain" in p for p in snap["products"])
    assert not any(s["name"].startswith("NextData") for s in snap.get("sources", []))
    assert not any(m["source"] == "nextdata" for m in snap["metrics"]), "a NextData metric was computed"
    assert not any(m.get("coverage") == "nextdata" for m in snap["registry"]["metrics"])
    # ND_NOT_IN_REGISTER may still come from the validation tool on this register-mode fixture; no check names NextData
    assert "nextdata" not in json.dumps(snap).lower(), "a NextData word reached the snapshot"


def test_at_gho_02_the_switches_ship_github_only_and_path_only():
    assert re.search(r"^READ_NEXTDATA = False$", Path(platform.__file__).read_text(encoding="utf-8"), re.M)
    assert re.search(r"^PATH_ONLY = True$", Path(build.__file__).read_text(encoding="utf-8"), re.M)


OFF_PATH_DEPLOYMENTS = [
    "edp-ops-dp-crmsys,991,nxd.aks.argenx-dev.com,False,z1,2026-10-06T10:00:00Z",
    "edp-ops-dp-crmsys,992,nxd.aks.argenx-dev.com,False,z2,2026-10-07T10:00:00Z",
]
OFF_PATH_STATUSES = [
    "edp-ops-dp-crmsys,991,failure,2026-10-06T10:05:00Z,GraphQL",
    "edp-ops-dp-crmsys,992,success,2026-10-07T10:05:00Z,GraphQL",
]


def _crm(snap: dict) -> dict:
    return next(p for p in snap["products"] if (p.get("github") or {}).get("repo") == "edp-ops-dp-crmsys")["github"]


def test_at_gho_03_only_the_promotion_path_counts(tmp_path, regs, monkeypatch):
    """A deployment to an environment off the path (the NextData dev cluster, a destroy run) is not a delivery step:
    it is in no total, no failure count and no week (pipeline/build.py PATH_ONLY)."""
    inbox = tmp_path / "inbox"
    shutil.copytree(PLATFORM_INBOX, inbox)
    shutil.copytree(FIXTURES / "github", inbox / "github")
    with (inbox / "github" / "deployments.csv").open("a", encoding="utf-8", newline="") as f:
        f.write("".join(line + "\n" for line in OFF_PATH_DEPLOYMENTS))
    with (inbox / "github" / "deployment_statuses.csv").open("a", encoding="utf-8", newline="") as f:
        f.write("".join(line + "\n" for line in OFF_PATH_STATUSES))

    monkeypatch.setattr(build, "PATH_ONLY", False)
    counted = run_build(inbox, WEEK, tmp_path / "o1", tmp_path / "s1", regs=regs, template_path=tmp_path / "none").snapshot
    monkeypatch.setattr(build, "PATH_ONLY", True)
    snap = run_build(inbox, WEEK, tmp_path / "o2", tmp_path / "s2", regs=regs, template_path=tmp_path / "none").snapshot

    before, after = _crm(counted), _crm(snap)
    assert (before["deploys30d"] - after["deploys30d"], before["failed30d"] - after["failed30d"]) == (2, 1)
    d = snap["delivery"]
    path = set(regs.platform.github_environments)
    assert {e["id"] for e in d["envs"]} <= path
    assert all(w["succeededOther"] == 0 for w in d["weekly"])
    for r in d["repos"]:
        assert {e["env"] for e in r["envs"]} <= path, r["name"]
    for p in snap["products"]:
        if p.get("github"):
            assert not any(x["env"] not in path for x in p["github"]["recent"]), p["urn"]
            assert sum(p["github"]["weeklySucceededOther"]) == 0, p["urn"]

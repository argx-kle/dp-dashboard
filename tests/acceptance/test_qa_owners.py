"""QA of item 1.3 (owners and the privacy gate): tests that would fail if the decision were wrong.

Independent of AT-OWN-01..23 (tests/acceptance/test_owners.py, whose helpers are reused). Every name, email and login
is made up (@example.test, argx-made-up...). Rules: docs/metric-definitions.md "Owners", pipeline/privacy.py.
"""

from __future__ import annotations

import copy
import csv
import json
import re
from pathlib import Path

import openpyxl
import pytest

from conftest import FIXED_GENERATED_AT, FIXTURES, WEEK
from pipeline import privacy
from pipeline.build import run_approve, run_build, run_check
from pipeline.owners import owner_row
from pipeline.publish import PublishError, check_pack, prepare
from pipeline.snapshot import validate
from test_owners import URN, _build, _inbox, _products, _rewrite_owner, _template

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
OWNER_BLANK = {URN[k] for k in ("crmsys", "hcp_master", "journey", "rx", "cube")}


def _set_catalog_owner(inbox: Path, name: str, owner: str) -> None:
    path = inbox / "nextdata" / "nextdata_catalog.csv"
    with open(path, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        cols, rows = reader.fieldnames, list(reader)
    hit = [r for r in rows if r["name"] == name]
    assert hit, name
    for r in hit:
        r["owner"] = owner
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def _set_validation_status(inbox: Path, keyid: str, status: str) -> None:
    path = inbox / "validation" / "validation-summary.xlsx"
    wb = openpyxl.load_workbook(path)
    ws = wb["Inventory"]
    row = next(c.row for c in ws["B"] if c.value == keyid)
    ws[f"E{row}"] = status
    wb.save(path)


def _replace(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, old
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _pack_text(res) -> str:
    out = ""
    for name in ("snapshot.json", "index.html"):
        f = res.out_dir / name
        if f.exists():
            out += f.read_text(encoding="utf-8")
    return out


def _assert_blocked_or_clean(res, needle: str) -> None:
    """Either the build is refused (nothing but the DQ report written), or the value never reaches the pack."""
    if res.built:
        text = _pack_text(res)
        assert needle.lower() not in text.lower(), "the injected value reached the pack"
        assert privacy.snapshot_findings(res.snapshot) == []
        assert privacy.html_findings((res.out_dir / "index.html").read_text(encoding="utf-8")) == []
    else:
        assert not (res.out_dir / "snapshot.json").exists() and not (res.out_dir / "index.html").exists()
        assert res.check.blockers
        scan = [i.message for i in res.check.blockers if i.rule == "PRIVACY_SCAN"]
        assert all(needle.lower() not in m.lower() and "example" not in m for m in scan), "a PRIVACY_SCAN message quotes the value"


# --- TR-1 Precedence: register -> NextData catalog -> repository -> none ----------------------------------------------


@pytest.mark.parametrize("placeholder", ["Unassigned", "  UNASSIGNED ", "TBD", "n/a", "-"])
def test_qa_own_01_catalog_placeholder_names_nobody(tmp_path, regs, placeholder):
    """A placeholder in the NextData owner column falls through to the repository owner (params, dpo.rx@)."""
    inbox = _inbox(tmp_path, OWNER_BLANK)
    _set_catalog_owner(inbox, "dp-claims-rx-claims", placeholder)
    res = _build(inbox, tmp_path, regs)
    rx = _products(res.snapshot)[URN["rx"]]
    assert (rx.get("dpo"), rx.get("dpoSource"), rx.get("ownerStatus")) == ("dpo.rx@example.test", "spec", "declared")
    assert placeholder.strip() not in json.dumps([p.get("dpo") for p in res.snapshot["products"]])


def test_qa_own_02_catalog_email_beats_the_repository(tmp_path, regs):
    inbox = _inbox(tmp_path, OWNER_BLANK)
    _set_catalog_owner(inbox, "dp-claims-rx-claims", "Cat.Owner@Example.test")
    res = _build(inbox, tmp_path, regs, template=_template(tmp_path))
    rx = _products(res.snapshot)[URN["rx"]]
    assert (rx["dpo"], rx["dpoSource"], rx["ownerStatus"]) == ("Cat.Owner@Example.test", "nextdata", "declared")
    assert "cat.owner@example.test" in res.check.owner_emails  # the privacy allowlist, lower case
    assert "dpo.rx@example.test" not in json.dumps(res.snapshot)  # the repository owner is not shown as well
    assert privacy.html_findings((res.out_dir / "index.html").read_text(encoding="utf-8"), res.check.owner_emails) == []


def test_qa_own_03_register_beats_catalog_and_repository(tmp_path, regs):
    inbox = _inbox(tmp_path)  # rx keeps its register owner "Farid Amin"
    _set_catalog_owner(inbox, "dp-claims-rx-claims", "cat.owner@example.test")
    res = _build(inbox, tmp_path, regs)
    rx = _products(res.snapshot)[URN["rx"]]
    assert (rx["dpo"], rx["dpoSource"], rx["ownerStatus"]) == ("Farid Amin", "register", "declared")
    assert "@" not in json.dumps(rx)


def test_qa_own_04_catalog_login_is_never_an_owner(tmp_path, regs):
    """A login in the NextData owner column is skipped (repository owner used) and counted in OWNER_LOGIN_VALUE."""
    inbox = _inbox(tmp_path, OWNER_BLANK)
    _set_catalog_owner(inbox, "dp-claims-rx-claims", "ARGX-Made-Up")
    res = _build(inbox, tmp_path, regs)
    rx = _products(res.snapshot)[URN["rx"]]
    assert (rx["dpo"], rx["dpoSource"]) == ("dpo.rx@example.test", "spec")
    assert "argx-" not in json.dumps(res.snapshot).lower()
    msgs = [i.message for i in res.check.issues if i.rule == "OWNER_LOGIN_VALUE"]
    assert msgs and msgs[0].startswith("2 counted repositories")


def test_qa_own_05_no_source_is_missing(tmp_path, regs):
    inbox = _inbox(tmp_path, OWNER_BLANK)
    _rewrite_owner(inbox, "edp-claims-dp-rx_claims", source="", status="missing", owner_email="", mismatch="False")
    res = _build(inbox, tmp_path, regs)
    rx = _products(res.snapshot)[URN["rx"]]
    assert rx["ownerStatus"] == "missing" and "dpo" not in rx and "dpoSource" not in rx


# --- TR-2 Default: an owner equal to ANY team head is the default; a login or non-email is missing --------------------


def test_qa_own_06_catalog_owner_equal_to_a_team_head_is_default(tmp_path, regs):
    """head.claims@example.test is a team head in domain-owners.yaml, but no repository is left at it. Owned by NextData,
    it is still the onboarding default (rule: an owner equal to ANY team head is default)."""
    inbox = _inbox(tmp_path, OWNER_BLANK)
    _set_catalog_owner(inbox, "dp-claims-rx-claims", "head.claims@example.test")
    res = _build(inbox, tmp_path, regs)
    rx = _products(res.snapshot)[URN["rx"]]
    assert rx["ownerStatus"] == "default", f"a team head's email shows as {rx['ownerStatus']} ({rx.get('dpoSource')})"


def test_qa_own_07_catalog_owner_equal_to_a_head_seen_in_the_extract_is_default(tmp_path, regs):
    inbox = _inbox(tmp_path, OWNER_BLANK)
    _set_catalog_owner(inbox, "dp-claims-rx-claims", "HEAD.HCP@EXAMPLE.TEST")  # journey's repository is left at it
    res = _build(inbox, tmp_path, regs)
    rx = _products(res.snapshot)[URN["rx"]]
    assert (rx["ownerStatus"], rx["dpoSource"]) == ("default", "default")
    cov = next(r for r in res.snapshot["reporting"] if r["kind"] == "dpo" and r["scope"] == "org")
    assert URN["rx"] in cov["missing"]


@pytest.mark.parametrize(
    "params, status",
    [
        ('{"EDP_OWNER_EMAIL": "ARGX-Made-Up"}', "login_like"),
        ('{"EDP_OWNER_EMAIL": " argx-made-up "}', "login_like"),
        ('{"EDP_OWNER_EMAIL": "made-up-login"}', "not_email"),
        ('{"EDP_OWNER_EMAIL": "Made Up <made.up@example.test>"}', "not_email"),
        ('{"EDP_OWNER_EMAIL": "a@example.test, b@example.test"}', "not_email"),
        ('{"EDP_OWNER_EMAIL": "made.up at example dot test"}', "not_email"),
    ],
)
def test_qa_own_08_a_login_or_non_email_is_never_written(params, status):
    row = owner_row("edp-ops-dp-x", "dev", "x = 1", params, set())
    assert (row["status"], row["owner_email"], row["source"]) == (status, None, None)


def test_qa_own_09_a_login_shaped_email_is_not_written_to_the_inbox():
    """EDP_OWNER_EMAIL "argx-made-up@example.test" is a login with a domain: owners.csv must not keep it (the reader
    drops it, AT-OWN-22, but the fetch should not write it: no logins in the inbox tables)."""
    row = owner_row("edp-ops-dp-x", "dev", "x = 1", '{"EDP_OWNER_EMAIL": "argx-made-up@example.test"}', set())
    assert "argx-" not in (row["owner_email"] or "").lower(), row


# --- TR-3 Mismatch: params beats spec; OWNER_MISMATCH in the DQ report only -------------------------------------------


def test_qa_own_10_mismatch_rules():
    same = owner_row("r", "dev", 'x = owner().user("Dpo.X@Example.test")', '{"EDP_OWNER_EMAIL": "dpo.x@example.test"}', set())
    assert (same["source"], same["mismatch"]) == ("params", False)  # case only: no mismatch
    diff = owner_row("r", "dev", 'x = owner().user("spec.x@example.test")', '{"EDP_OWNER_EMAIL": "head.x@example.test"}', {"head.x@example.test"})
    assert (diff["source"], diff["status"], diff["owner_email"], diff["mismatch"]) == ("params", "default", "head.x@example.test", True)
    assert "spec.x@" not in json.dumps(diff)


def test_qa_own_11_mismatch_never_reaches_the_snapshot_or_html(tmp_path, regs):
    inbox = _inbox(tmp_path, OWNER_BLANK)
    res = _build(inbox, tmp_path, regs, template=_template(tmp_path))
    assert any(i.rule == "OWNER_MISMATCH" for i in res.check.issues)
    assert "OWNER_MISMATCH" not in _pack_text(res)
    assert "dpo.rx.spec@" not in _pack_text(res)


# --- TR-4 Display: owner-names.yaml while its email matches, else the email (OWNER_NAME_STALE) -----------------------


def test_qa_own_12_owner_names_by_repository_and_case(tmp_path, regs):
    inbox = _inbox(tmp_path, OWNER_BLANK)
    (inbox / "owner-names.yaml").write_text(
        "products:\n"
        "  edp-claims-dp-rx_claims: {name: Made-Up Rx Lead, email: '  DPO.RX@EXAMPLE.TEST '}\n"
        f"  {URN['journey']}: {{name: Made-Up Patient Head, email: head.hcp@example.test}}\n",
        encoding="utf-8",
    )
    res = _build(inbox, tmp_path, regs)
    p = _products(res.snapshot)
    assert (p[URN["rx"]]["dpo"], p[URN["rx"]]["ownerStatus"]) == ("Made-Up Rx Lead", "declared")
    assert (p[URN["journey"]]["dpo"], p[URN["journey"]]["ownerStatus"]) == ("Made-Up Patient Head", "default")
    assert "dpo.rx@example.test" not in res.check.owner_emails  # shown by name: not on the allowlist
    assert not [i for i in res.check.issues if i.rule == "OWNER_NAME_STALE"]


def test_qa_own_13_a_stale_entry_shows_the_email_and_never_the_old_name(tmp_path, regs):
    inbox = _inbox(tmp_path, OWNER_BLANK)
    (inbox / "owner-names.yaml").write_text(
        f"products:\n  {URN['rx']}: {{name: Made-Up Former Lead, email: former.lead@example.test}}\n", encoding="utf-8"
    )
    res = _build(inbox, tmp_path, regs, template=_template(tmp_path))
    rx = _products(res.snapshot)[URN["rx"]]
    assert rx["dpo"] == "dpo.rx@example.test"
    text = _pack_text(res) + (res.out_dir / "dq-report.html").read_text(encoding="utf-8")
    assert "Made-Up Former Lead" not in text and "former.lead@" not in text
    stale = [i for i in res.check.issues if i.rule == "OWNER_NAME_STALE"]
    assert len(stale) == 1 and stale[0].urn == URN["rx"]


@pytest.mark.parametrize(
    "name, rule",
    [("Made-Up (made.up@example.test)", "email"), ("Made-Up +41 61 555 12 34", "phone"), ("Made Up argx-made-up", "login")],
)
def test_qa_own_14_a_name_that_fails_screening_blocks(tmp_path, regs, name, rule):
    inbox = _inbox(tmp_path, OWNER_BLANK)
    (inbox / "owner-names.yaml").write_text(f"products:\n  {URN['rx']}: {{name: '{name}', email: dpo.rx@example.test}}\n", encoding="utf-8")
    res = _build(inbox, tmp_path, regs, template=_template(tmp_path))
    assert not res.built and not (res.out_dir / "index.html").exists()
    hits = [i.message for i in res.check.blockers if i.rule == "OWNER_SCREENING"]
    assert hits == [f"owner-names.yaml: the name for {URN['rx']} matches screening rule ({rule}); display names only"]


# --- TR-5 not_confirmed: Suspect / Drift / Unconfirmed / Unresolved hide a repository owner ---------------------------


@pytest.mark.parametrize("status", ["Suspect", "Drift", "Unconfirmed", "Unresolved", "suspect", "Owner drift (metadata)"])
@pytest.mark.parametrize("row", [("declared", "dpo.pj@example.test"), ("default", "head.ops@example.test")])
def test_qa_own_15_unconfirmed_statuses_hide_the_repository_owner(tmp_path, regs, status, row):
    inbox = _inbox(tmp_path)
    _rewrite_owner(inbox, "edp-patient-dp-pj_app", source="params", status=row[0], owner_email=row[1])
    _set_validation_status(inbox, "hubservice", status)
    (inbox / "owner-names.yaml").write_text(f"products:\n  {URN['hub']}: {{name: Made-Up Hidden Owner, email: {row[1]}}}\n", encoding="utf-8")
    res = _build(inbox, tmp_path, regs, template=_template(tmp_path))
    hub = _products(res.snapshot)[URN["hub"]]
    assert hub["ownerStatus"] == "not_confirmed" and "dpo" not in hub
    assert row[1] not in json.dumps(hub)
    if row[0] == "declared":
        assert row[1] not in _pack_text(res)
    assert "Made-Up Hidden Owner" not in _pack_text(res)
    cov = next(r for r in res.snapshot["reporting"] if r["kind"] == "dpo" and r["scope"] == "org")
    assert URN["hub"] in cov["missing"]


def test_qa_own_16_a_confirmed_status_shows_the_owner(tmp_path, regs):
    inbox = _inbox(tmp_path)
    _rewrite_owner(inbox, "edp-patient-dp-pj_app", source="params", status="declared", owner_email="dpo.pj@example.test")
    _set_validation_status(inbox, "hubservice", "Declared")
    res = _build(inbox, tmp_path, regs)
    hub = _products(res.snapshot)[URN["hub"]]
    assert (hub["dpo"], hub["ownerStatus"]) == ("dpo.pj@example.test", "declared")


# --- TR-6 "Owner named" coverage counts declared only ------------------------------------------------------------------


def test_qa_own_17_owner_named_counts_declared_only(tmp_path, regs):
    inbox = _inbox(tmp_path, OWNER_BLANK)
    _rewrite_owner(inbox, "edp-patient-dp-pj_app", source="params", status="declared", owner_email="dpo.pj@example.test")  # hub: not_confirmed
    res = _build(inbox, tmp_path, regs)
    p = _products(res.snapshot)
    assert {u: p[u]["ownerStatus"] for u in p} == {
        URN["crmsys"]: "declared", URN["hcp_master"]: "declared", URN["rx"]: "declared",
        URN["journey"]: "default", URN["cube"]: "default", URN["hub"]: "not_confirmed",
    }
    org = next(r for r in res.snapshot["reporting"] if r["kind"] == "dpo" and r["scope"] == "org")
    assert set(org["missing"]) == {u for u in p if p[u]["ownerStatus"] != "declared"}
    assert org["have"] == sum(1 for u in p if p[u]["ownerStatus"] == "declared")
    for r in res.snapshot["reporting"]:
        if r["kind"] == "dpo":
            assert all(p[u]["ownerStatus"] != "declared" for u in r["missing"])


# --- TR-7 Privacy gate: only owner emails in owner fields; blocks build, approve and publish before any write ---------


INJECTIONS = {
    "product name": lambda inbox: _replace(inbox / "products.csv", "CRM system", "CRM system made.up@example.test"),
    "product name, upper case": lambda inbox: _replace(inbox / "products.csv", "CRM system", "CRM MADE.UP@EXAMPLE.TEST"),
    "product name, partial": lambda inbox: _replace(inbox / "products.csv", "CRM system", "CRM ask made.up@example"),
    "product name, script break": lambda inbox: _replace(inbox / "products.csv", "CRM system", "CRM </script><b>made.up@example.test</b>"),
    "comment": lambda inbox: _replace(inbox / "products.csv", "2026-08-20,,2026-10-06", "2026-08-20,Ask made.up@example.test,2026-10-06"),
    "owner email reused in a name": lambda inbox: _replace(inbox / "products.csv", "Rx claims", "Rx claims (dpo.rx@example.test)"),
    "owner email reused in a comment": lambda inbox: _replace(inbox / "products.csv", "2026-08-20,,2026-10-06", "2026-08-20,Ask dpo.crm@example.test,2026-10-06"),
    "catalog name (DQ message)": lambda inbox: open(inbox / "nextdata" / "nextdata_catalog.csv", "a", encoding="utf-8").write("feed-made.up@example.test,EDP/Ops,1.0.0,Started,\n"),
    "crosswalk display name": lambda inbox: _replace(inbox / "crosswalk.csv", ",Demo glossary,", ",Demo glossary made.up@example.test,"),
    "domain in the register": lambda inbox: _replace(inbox / "products.csv", "Revenue / vials", "made.up@example.test"),
    "login in a product name": lambda inbox: _replace(inbox / "products.csv", "Legacy cube", "Legacy cube argx-made-up"),
}


@pytest.mark.parametrize("where", list(INJECTIONS))
def test_qa_own_18_an_email_or_login_in_any_field_blocks_or_never_reaches_the_pack(tmp_path, regs, where):
    inbox = _inbox(tmp_path, OWNER_BLANK)
    INJECTIONS[where](inbox)
    res = _build(inbox, tmp_path, regs, template=_template(tmp_path))
    needle = {"login in a product name": "argx-made-up", "owner email reused in a name": "Rx claims (dpo.rx", "owner email reused in a comment": "Ask dpo.crm"}.get(where, "made.up@example")
    _assert_blocked_or_clean(res, needle)


@pytest.mark.parametrize(
    "where",
    ["domain name", "metric definition", "flag label", "team name", "notice"],
)
def test_qa_own_19_registry_text_and_notice(tmp_path, regs, where):
    r = copy.deepcopy(regs)
    notice = None
    if where == "domain name":
        r.domains.domains[1].name = "HCP made.up@example.test"
    elif where == "metric definition":
        r.metrics[0].definition += " Ask made.up@example.test."
    elif where == "flag label":
        r.flags[0].label += " argx-made-up"
    elif where == "team name":
        k = next(iter(r.platform.teams))
        r.platform.teams[k] = "Team made.up@example.test"
    else:
        notice = "Questions to made.up@example.test"
    inbox = _inbox(tmp_path, OWNER_BLANK)
    res = run_build(inbox, WEEK, tmp_path / "out", tmp_path / "state", regs=r, generated_at=FIXED_GENERATED_AT, template_path=_template(tmp_path), notice=notice)
    _assert_blocked_or_clean(res, "argx-made-up" if where == "flag label" else "made.up@example")


def test_qa_own_20_a_key_inside_a_product_is_scanned():
    """The docstring: every string AND KEY of the snapshot. dp publish runs no schema check, so a product key carrying an
    email must be found by the scan itself."""
    snap = json.loads((FIXTURES / "showcase" / "2026-W47.json").read_text(encoding="utf-8"))
    snap["products"][0]["made.up@example.test"] = 1
    assert privacy.snapshot_findings(snap) != []


def test_qa_own_21_owner_fields_are_checked_by_structure_in_publish():
    snap = json.loads((FIXTURES / "showcase" / "2026-W47.json").read_text(encoding="utf-8"))
    assert privacy.snapshot_findings(snap) == []
    i = next(n for n, p in enumerate(snap["products"]) if "@" in (p.get("dpo") or ""))
    for change in (
        {"ownerStatus": "not_confirmed"}, {"ownerStatus": "missing"}, {"dpoSource": "register"}, {"dpoSource": None},
        {"dpo": "argx-made-up@example.test"}, {"dpo": "a@example.test b@example.test"}, {"dpo": "made.up@example"},
    ):
        bad = copy.deepcopy(snap)
        bad["products"][i].update(change)
        found = privacy.snapshot_findings(bad)
        assert len(found) == 1 and found[0].startswith(f"products/{i}/dpo: "), (change, found)
    old = copy.deepcopy(snap)  # a week built before 2026-11-23: no ownerStatus, no dpoSource
    for p in old["products"]:
        p.pop("ownerStatus", None), p.pop("dpoSource", None)
        if "@" in (p.get("dpo") or ""):
            p.pop("dpo")
    assert privacy.snapshot_findings(old) == [] and validate(old) == []
    old["products"][i]["dpo"] = "made.up@example.test"  # an email with no status is not an owner field
    assert privacy.snapshot_findings(old) == [f"products/{i}/dpo: email"]


def test_qa_own_22_publish_refuses_before_any_git_command(tmp_path, regs, monkeypatch):
    """Draft or demo, the scan runs before sync_checkout: no clone, no fetch, no checkout, no file copied."""
    import subprocess

    inbox = _inbox(tmp_path, OWNER_BLANK)
    res = _build(inbox, tmp_path, regs, template=_template(tmp_path))
    run_approve(WEEK, "Program lead", tmp_path / "out", tmp_path / "state", None, template_path=_template(tmp_path))
    calls: list = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: calls.append(a) or (_ for _ in ()).throw(AssertionError("git ran")))
    pack = res.out_dir / "index.html"
    clean = pack.read_text(encoding="utf-8")
    for bad in (
        clean.replace('"Rx claims"', '"Rx claims dpo.rx@example.test"', 1),  # an owner email reused in a non-owner field
        clean.replace('"Rx claims"', '"Rx claims @made-up"', 1),  # an @ sign alone
        clean.replace("<body>", "<body><!-- ARGX-MADE-UP -->"),  # a login outside the snapshot
    ):
        assert bad != clean
        pack.write_text(bad, encoding="utf-8")
        for demo in (False, True):
            with pytest.raises(PublishError, match="Privacy scan"):
                prepare(pack, WEEK, tmp_path / "checkout", "https://git.invalid/none.git", demo=demo)
    assert calls == [] and not (tmp_path / "checkout").exists()


def test_qa_own_23_approve_writes_nothing_when_the_scan_fails(tmp_path, regs):
    inbox = _inbox(tmp_path, OWNER_BLANK)
    res = _build(inbox, tmp_path, regs, template=_template(tmp_path))
    snap_path, html_path = res.out_dir / "snapshot.json", res.out_dir / "index.html"
    data = json.loads(snap_path.read_text(encoding="utf-8"))
    i = next(n for n, p in enumerate(data["products"]) if p["urn"] == URN["rx"])
    data["products"][i]["dpoSource"] = "register"  # an owner email presented as a register display name
    snap_path.write_text(json.dumps(data), encoding="utf-8")
    before = (snap_path.read_bytes(), html_path.read_bytes())
    with pytest.raises(RuntimeError, match="Privacy scan"):
        run_approve(WEEK, "Program lead", tmp_path / "out", tmp_path / "state", None, template_path=_template(tmp_path))
    assert (snap_path.read_bytes(), html_path.read_bytes()) == before
    assert not (tmp_path / "state" / "snapshots").exists()
    with pytest.raises(PublishError, match="Privacy scan"):
        check_pack(data, WEEK, demo=True)


def test_qa_own_24_build_scan_uses_the_allowlist(tmp_path, regs):
    """At build time only emails the owner rules placed are allowed: an owner email moved to another product's owner
    field (hand-made, structurally valid) is still found."""
    inbox = _inbox(tmp_path, OWNER_BLANK)
    res = _build(inbox, tmp_path, regs)
    snap = copy.deepcopy(res.snapshot)
    i = next(n for n, p in enumerate(snap["products"]) if p["urn"] == URN["hub"])
    snap["products"][i].update(dpo="other.owner@example.test", dpoSource="spec", ownerStatus="declared")
    assert privacy.snapshot_findings(snap) == []  # structure alone accepts it (approve and publish)
    assert privacy.snapshot_findings(snap, res.check.owner_emails) == [f"products/{i}/dpo: email"]


# --- TR-8 Inbox tables, seed_register, showcase and named demo ---------------------------------------------------------


def test_qa_own_25_inbox_tables_hold_no_login_and_emails_only_as_owners():
    for folder in (FIXTURES / "github", FIXTURES / "inbox-showcase" / "github", FIXTURES / "inbox-named-demo" / "github"):
        if not folder.is_dir():
            continue
        for path in folder.glob("*.csv"):
            rows = list(csv.DictReader(open(path, encoding="utf-8-sig", newline="")))
            text = path.read_text(encoding="utf-8-sig")
            assert "argx-" not in text.lower(), path
            if path.name == "fetch.csv":
                assert list(rows[0]) == ["fetched_at", "org", "repos", "owner_heads"] and "@" not in text, path
            elif path.name == "owners.csv":
                for r in rows:
                    assert (r["owner_email"] != "") == (r["status"] in ("declared", "default")), (path, r["repo_name"])
                    assert all("@" not in v for k, v in r.items() if k != "owner_email"), path
            else:
                assert not EMAIL.search(text), path


def test_qa_own_26_seed_register_writes_no_email_part(platform_copy):
    from scripts.seed_register import seed_rows

    rows, prov, warnings = seed_rows(platform_copy)
    wb = openpyxl.load_workbook(platform_copy / "validation" / "validation-summary.xlsx")
    owners = [c.value for c in wb["Inventory"]["C"] if isinstance(c.value, str) and "@" in c.value]
    locals_ = {EMAIL.search(o).group(0).split("@")[0].lower() for o in owners}
    assert locals_ >= {"a.lane", "c.ngata"}
    cells = [str(v).lower() for r in rows for v in r.values()] + [str(v).lower() for line in prov for v in line] + [w.lower() for w in warnings]
    for part in locals_ | {"example.com"}:
        assert not [c for c in cells if part in c], part
    assert not [c for c in cells if "@" in c or "argx-" in c]


def test_qa_own_27_seed_register_does_not_name_an_owner_the_build_would_hide(platform_copy):
    """hcp-master's owner is marked Drift by the validation tool; the build hides a Drift repository owner
    (not_confirmed). Seeding its display name into the register would show it anyway (register owners are kept)."""
    from scripts.seed_register import seed_rows

    (platform_copy / "owner-names.yaml").write_text("products:\n  nxd:dp-hcp-hcp-master: {name: Made-Up Drift Owner, email: c.ngata@example.com}\n", encoding="utf-8")
    rows, _, _ = seed_rows(platform_copy)
    assert not [r for r in rows if r.get("dpo") == "Made-Up Drift Owner"]


@pytest.mark.parametrize("script", ["make_showcase", "make_named_demo"])
def test_qa_own_28_showcase_and_named_demo_pass_the_gate(tmp_path, script):
    import importlib

    mod = importlib.import_module(f"scripts.{script}")
    res = mod.build_weeks(tmp_path, template_path=_template(tmp_path))
    assert res.built
    html = (res.out_dir / "index.html").read_text(encoding="utf-8")
    assert privacy.snapshot_findings(res.snapshot, res.check.owner_emails) == []
    assert privacy.html_findings(html, res.check.owner_emails) == [] and privacy.html_findings(html) == []
    assert "argx-" not in html.lower()
    emails = set(EMAIL.findall(html))
    owner_fields = {p["dpo"] for p in res.snapshot["products"] if p.get("ownerStatus") in ("declared", "default") and "@" in (p.get("dpo") or "")}
    assert emails == owner_fields
    rest = html
    for e in owner_fields:
        rest = rest.replace(e, "")
    snap_part = re.search(r'id="snapshot"[^>]*>([\s\S]*?)</script>', rest).group(1)
    assert "@" not in snap_part

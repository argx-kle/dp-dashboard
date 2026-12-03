"""AT-OWN: the Data Product Owner per product (item 1.3) and the privacy scan of a pack.

Rules: docs/metric-definitions.md, section "Owners". Fixtures (made up): tests/fixtures/github-specs (the owner cases
are listed in its README) and tests/fixtures/github/owners.csv, what `dp fetch-github` writes from them; the platform
inbox's register, with the owner of some products blanked per test. Every name, email and login is invented.
"""

from __future__ import annotations

import csv
import json
import re
import shutil
from pathlib import Path

import pytest

from conftest import FIXTURES, FIXED_GENERATED_AT, PLATFORM_INBOX, WEEK
from pipeline import privacy
from pipeline.build import run_approve, run_build, run_check
from pipeline.github_fetch import write_tables
from pipeline.owners import domain_heads, owner_row, params_owner_value, spec_owner_values
from pipeline.publish import PublishError, check_pack, prepare
from pipeline.registry import load_screening
from pipeline.snapshot import dq_to_model, validate

GITHUB = FIXTURES / "github"
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
URN = {
    "crmsys": "nxd:dp-ops-crmsys",
    "hcp_master": "nxd:dp-hcp-hcp-master",
    "journey": "nxd:dp-patient-journey-insights",
    "rx": "nxd:dp-claims-rx-claims",
    "hub": "nxd:hubservice-nxd",
    "cube": "urn:dp:com:legacy-cube",
}


def _inbox(tmp: Path, blank: set[str] = frozenset(), github: bool = True) -> Path:
    """The platform inbox with the GitHub fixture; the register owner (dpo) of the `blank` products removed."""
    dst = tmp / "inbox"
    shutil.copytree(PLATFORM_INBOX, dst)
    if github:
        shutil.copytree(GITHUB, dst / "github")
    path = dst / "products.csv"
    with open(path, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        cols, rows = reader.fieldnames, list(reader)
    for r in rows:
        if r["urn"] in blank:
            r["dpo"] = ""
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return dst


def _build(inbox: Path, tmp: Path, regs, template: Path | None = None):
    return run_build(inbox, WEEK, tmp / "out", tmp / "state", regs=regs, generated_at=FIXED_GENERATED_AT, template_path=template or tmp / "none")


def _products(snap: dict) -> dict[str, dict]:
    return {p["urn"]: p for p in snap["products"]}


def _rewrite_owner(inbox: Path, repo: str, **values) -> None:
    path = inbox / "github" / "owners.csv"
    with open(path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        cols, rows = reader.fieldnames, list(reader)
    for r in rows:
        if r["repo_name"] == repo:
            r.update(values)
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


@pytest.fixture(scope="module")
def owned(tmp_path_factory, regs):
    """Built with no register owner for crmsys, hcp_master, journey_insights, rx_claims and legacy_cube."""
    tmp = tmp_path_factory.mktemp("owners")
    inbox = _inbox(tmp, {URN[k] for k in ("crmsys", "hcp_master", "journey", "rx", "cube")})
    res = _build(inbox, tmp, regs)
    assert res.built, [i.message for i in res.check.blockers]
    return res


# --- The fetch: github/owners.csv --------------------------------------------------------------------------------


def test_at_own_01_owner_per_repository_from_the_same_branch_as_the_spec():
    rows = {r["repo_name"]: r for r in csv.DictReader(open(GITHUB / "owners.csv", encoding="utf-8-sig"))}
    got = {k: (r["ref"], r["source"], r["status"], r["owner_email"], r["mismatch"]) for k, r in rows.items()}
    assert got == {
        "edp-claims-dp-rx_claims": ("main", "params", "declared", "dpo.rx@example.test", "True"),  # params wins over the spec
        "edp-hcp-dp-hcp_master": ("dev", "spec", "declared", "dpo.hcp@example.test", "False"),  # the login next to it is not kept
        "edp-hcp-dp-survey_test": ("main", "", "missing", "", "False"),
        "edp-nxd-dp-template": ("dev", "params", "declared", "dpo.template@example.test", "False"),
        "edp-ops-dp-crmsys": ("dev", "params", "declared", "dpo.crm@example.test", "False"),
        "edp-ops-dp-legacy_cube": ("dev", "params", "default", "head.ops@example.test", "False"),  # its own team's head
        "edp-ops-dp-orphan_feed": ("main", "", "missing", "", "False"),  # access list and consumers are not owners
        "edp-patient-dp-crmsys": ("main", "", "no_spec", "", "False"),
        "edp-patient-dp-journey_insights": ("main", "params", "default", "head.hcp@example.test", "False"),  # another team's head
        "edp-patient-dp-pj_app": ("main", "", "login_like", "", "False"),  # the onboarding's admin-login fallback
    }


def test_at_own_02_the_fetch_keeps_no_login_head_or_other_person():
    """Only owner emails of declared and default owners are written; heads stay in memory, logins are never kept."""
    text = "\n".join(p.read_text(encoding="utf-8-sig") for p in GITHUB.glob("*.csv"))
    assert "argx-" not in text.lower()
    assert set(EMAIL.findall(text)) == {"dpo.rx@example.test", "dpo.hcp@example.test", "dpo.template@example.test", "dpo.crm@example.test", "head.ops@example.test", "head.hcp@example.test"}
    for person in ("head.claims@", "head.patient@", "dpo.rx.spec@", "made.up.consumer@", "made.up.reader@", "made.up.owner@", "made.up.developer@"):
        assert person not in text


def test_at_own_03_spec_owner_forms():
    spec = '''
import os
_OWNER = "const.owner@example.test"
_ENV_OWNER = os.environ["EDP_OWNER_EMAIL"]
spec = (
    data_product(name="dp-x")
    .owner()
    .user("argx-made-up", "chain.owner@example.test")
    .control("dp:owner", owner().user(_OWNER))
    .control("dp:owner", owner().user(_ENV_OWNER))
    .control("dp:access", data_product_access().user("reader@example.test"))
)
_META = {"data_product_owner": "meta.owner@example.test", "consumers": ["c@example.test"]}
describe(data_product_owner="kw.owner@example.test")
# owner().user("commented@example.test")
'''
    assert spec_owner_values(spec) == ["argx-made-up", "chain.owner@example.test", "const.owner@example.test", "meta.owner@example.test", "kw.owner@example.test"]
    assert spec_owner_values("def broken(:\n") == [] and spec_owner_values(None) == []
    assert params_owner_value('{"EDP_OWNER_EMAIL": "p@example.test", "EDP_ADMINS": "argx-a"}') == "p@example.test"
    assert params_owner_value("not json") is None and params_owner_value('{"EDP_OWNER_EMAIL": ["a"]}') is None
    assert domain_heads("ops: Head.Ops@Example.test\nhcp: argx-made-up\n") == {"head.ops@example.test"}
    assert domain_heads("ops: [unclosed\n") is None and domain_heads(None) is None


@pytest.mark.parametrize(
    "spec, params, heads, expected",
    [
        ('x = owner().user("s@example.test")', '{"EDP_OWNER_EMAIL": "p@example.test"}', set(), ("params", "declared", "p@example.test", True)),
        ('x = owner().user("s@example.test")', '{"EDP_OWNER_EMAIL": "argx-made-up-admin"}', set(), ("spec", "declared", "s@example.test", False)),
        ("x = 1", '{"EDP_OWNER_EMAIL": "argx-made-up-admin"}', set(), (None, "login_like", None, False)),
        ("x = 1", '{"EDP_OWNER_EMAIL": ""}', set(), (None, "empty", None, False)),
        ("x = 1", '{"EDP_OWNER_EMAIL": "Made-Up Person"}', set(), (None, "not_email", None, False)),
        ("x = 1", None, set(), (None, "missing", None, False)),
        (None, None, set(), (None, "no_spec", None, False)),
        ("x = 1", '{"EDP_OWNER_EMAIL": "Head@example.test"}', {"head@example.test"}, ("params", "default", "Head@example.test", False)),
        ("x = 1", '{"EDP_OWNER_EMAIL": "head@example.test"}', None, ("params", "declared", "head@example.test", False)),  # heads unknown
    ],
)
def test_at_own_04_owner_row_rules(spec, params, heads, expected):
    row = owner_row("edp-ops-dp-x", "dev", spec, params, heads)
    assert (row["source"], row["status"], row["owner_email"], row["mismatch"]) == expected


# --- The build: precedence and statuses --------------------------------------------------------------------------


def test_at_own_05_precedence_register_nextdata_repository(owned):
    p = _products(owned.snapshot)
    assert (p[URN["hcp_master"]]["dpo"], p[URN["hcp_master"]]["dpoSource"], p[URN["hcp_master"]]["ownerStatus"]) == ("HCP data team", "nextdata", "declared")
    assert (p[URN["crmsys"]]["dpo"], p[URN["crmsys"]]["dpoSource"], p[URN["crmsys"]]["ownerStatus"]) == ("dpo.crm@example.test", "spec", "declared")
    assert (p[URN["rx"]]["dpo"], p[URN["rx"]]["dpoSource"]) == ("dpo.rx@example.test", "spec")  # params wins
    for key in ("cube", "journey"):  # own team's head; another team's head: still the DPO the repository declares (2026-12-01)
        assert (p[URN[key]]["dpoSource"], p[URN[key]]["ownerStatus"]) == ("spec", "declared")
    assert p[URN["cube"]]["dpo"] == "head.ops@example.test" and p[URN["journey"]]["dpo"] == "head.hcp@example.test"
    hub = p[URN["hub"]]  # its repository names a login
    assert hub["ownerStatus"] == "missing" and "dpo" not in hub and "dpoSource" not in hub


def test_at_own_06_register_owner_wins(tmp_path, regs):
    res = _build(_inbox(tmp_path), tmp_path, regs)
    p = _products(res.snapshot)
    assert (p[URN["crmsys"]]["dpo"], p[URN["crmsys"]]["dpoSource"], p[URN["crmsys"]]["ownerStatus"]) == ("Ana Lane", "register", "declared")


def test_at_own_07_a_team_head_the_repository_declares_is_the_owner(owned):
    """User decision 2026-12-01: the owner a repository declares is its DPO, also when it is the team head."""
    p = _products(owned.snapshot)
    assert not any(f["code"] == "NO_DPO" for f in p[URN["journey"]]["flags"])
    assert not any(f["code"] == "NO_DPO" for f in p[URN["crmsys"]]["flags"])
    cov = next(r for r in owned.snapshot["reporting"] if r["kind"] == "dpo" and r["scope"] == "org")
    assert URN["hub"] in cov["missing"] and URN["journey"] not in cov["missing"] and URN["crmsys"] not in cov["missing"]
    assert "default" not in {x.get("ownerStatus") for x in p.values()} | {x.get("dpoSource") for x in p.values()}


def test_at_own_08_not_confirmed_hides_a_repository_owner(tmp_path, regs):
    """The validation tool marks hubservice's owner Unconfirmed: a repository owner is not shown."""
    inbox = _inbox(tmp_path)
    _rewrite_owner(inbox, "edp-patient-dp-pj_app", source="params", status="declared", owner_email="dpo.pj@example.test")
    res = _build(inbox, tmp_path, regs)
    hub = _products(res.snapshot)[URN["hub"]]
    assert hub["validation"]["ownerStatus"] == "Unconfirmed"
    assert (hub["ownerStatus"], hub["dpoSource"]) == ("not_confirmed", "spec") and "dpo" not in hub
    assert "dpo.pj@example.test" not in json.dumps(res.snapshot)


def test_at_own_09_dq_items(owned):
    rules = {}
    for i in owned.check.issues:
        rules.setdefault(i.rule, []).append(i)
    assert [i.message for i in rules["OWNER_MISSING"]] == ["No owner recorded for 1 of 6 products (none in the register, the NextData catalog or the repository; a GitHub login is not an owner)"]
    assert [i.message for i in rules["OWNER_LOGIN_VALUE"]] == ["1 counted repository names a GitHub login, not an email, as owner (EDP_OWNER_EMAIL or the spec); a login is never shown"]
    assert "ND_NO_OWNER" not in rules  # replaced by OWNER_MISSING
    mismatch = rules["OWNER_MISMATCH"]
    assert [i.message for i in mismatch] == ["edp-claims-dp-rx_claims: nextdata/spec.py and .nxd-params.json name different owners; EDP_OWNER_EMAIL of .nxd-params.json is used"]
    assert mismatch[0].report_only
    shown = {d["rule"] for d in owned.snapshot["dataQuality"]}
    assert "OWNER_MISMATCH" not in shown and "OWNER_MISSING" in shown  # the DQ report only
    assert "OWNER_MISMATCH" in (owned.out_dir / "dq-report.html").read_text(encoding="utf-8")
    assert dq_to_model(mismatch) == []


def test_at_own_10_an_extract_without_owners(tmp_path, regs):
    inbox = _inbox(tmp_path, {URN["crmsys"]})
    (inbox / "github" / "owners.csv").unlink()
    check, _ = run_check(inbox, FIXED_GENERATED_AT.date(), regs)
    assert any(i.rule == "GH_FETCH" and "owners.csv" in i.message for i in check.issues)
    res = _build(inbox, tmp_path, regs)
    assert _products(res.snapshot)[URN["crmsys"]]["ownerStatus"] == "missing"


def test_at_own_11_readme_name_shown_instead_of_the_email(tmp_path, regs):
    """README.md "Data product owner: Name (`email`)" (owner_name, 2026-12-01): the name is shown, the email is not."""
    inbox = _inbox(tmp_path, {URN["crmsys"]})
    _rewrite_owner(inbox, "edp-ops-dp-crmsys", owner_name="Made-Up Crm Owner")
    res = _build(inbox, tmp_path, regs)
    crm = _products(res.snapshot)[URN["crmsys"]]
    assert (crm["dpo"], crm["dpoSource"], crm["ownerStatus"]) == ("Made-Up Crm Owner", "spec", "declared")
    assert "dpo.crm@example.test" not in json.dumps(res.snapshot)
    # no longer raised: team heads do not change how an owner is shown
    (inbox / "github" / "fetch.csv").write_text("fetched_at,org,repos,owner_heads\n2026-10-09T06:00:00+00:00,example-org,10,\n", encoding="utf-8")
    check, _ = run_check(inbox, FIXED_GENERATED_AT.date(), regs)
    assert not any(i.rule == "OWNER_HEADS_UNKNOWN" for i in check.issues)


def test_at_own_11b_readme_owner_name_rules():
    from pipeline.owners import owner_row, readme_owner_name

    text = "- **Team:** Ops\n- **Data product owner:** Made-Up Person (`dpo.x@example.test`)\n"
    assert readme_owner_name(text, "DPO.X@example.test") == "Made-Up Person"
    assert readme_owner_name(text, "other@example.test") is None  # another owner than the declared one: stale
    assert readme_owner_name("- **Data product owner:** argx-made-up (`dpo.x@example.test`)", "dpo.x@example.test") is None
    assert readme_owner_name("- **Data product owner:**  (`dpo.x@example.test`)", "dpo.x@example.test") is None
    row = owner_row("r", "dev", "x = 1", '{"EDP_OWNER_EMAIL": "dpo.x@example.test"}', set(), text)
    assert (row["owner_email"], row["owner_name"]) == ("dpo.x@example.test", "Made-Up Person")
    assert owner_row("r", "dev", "x = 1", '{"EDP_OWNER_EMAIL": "argx-made-up"}', set(), text)["owner_name"] is None


# --- owner-names.yaml: display names, only while the email is still the owner's ------------------------------------


def test_at_own_12_owner_names(tmp_path, regs):
    inbox = _inbox(tmp_path, {URN["rx"], URN["crmsys"], URN["cube"]})
    (inbox / "owner-names.yaml").write_text(
        "products:\n"
        f"  {URN['rx']}: {{name: Made-Up Rx Owner, email: DPO.rx@example.test}}\n"  # the same owner: the name is shown
        "  edp-ops-dp-crmsys: {name: Made-Up Former Owner, email: someone.else@example.test}\n"  # another owner: stale
        "  edp-ops-dp-legacy_cube: {name: Made-Up Head}\n",  # no email to check against: ignored
        encoding="utf-8",
    )
    res = _build(inbox, tmp_path, regs)
    p = _products(res.snapshot)
    assert (p[URN["rx"]]["dpo"], p[URN["rx"]]["dpoSource"]) == ("Made-Up Rx Owner", "spec")
    assert p[URN["crmsys"]]["dpo"] == "dpo.crm@example.test"
    assert p[URN["cube"]]["dpo"] == "head.ops@example.test"
    stale = [i.message for i in res.check.issues if i.rule == "OWNER_NAME_STALE"]
    assert stale == ["owner-names.yaml: the entry for edp-ops-dp-crmsys names another owner than this week's; the declared owner is shown"]
    assert any(i.rule == "OWNER_NAMES" and "legacy_cube" in i.message for i in res.check.issues)
    assert "someone.else@" not in json.dumps(res.snapshot) and "someone.else@" not in (res.out_dir / "dq-report.html").read_text(encoding="utf-8")
    assert "Owner names" in {s["name"] for s in res.snapshot["sources"]}


def test_at_own_13_owner_names_errors_never_quote_the_file(tmp_path, regs):
    inbox = _inbox(tmp_path)
    (inbox / "owner-names.yaml").write_text("products:\n  urn:x: {name: Made-Up, email: quoted.person@example.test\n", encoding="utf-8")
    check, _ = run_check(inbox, FIXED_GENERATED_AT.date(), regs)
    msgs = [i.message for i in check.issues if i.rule == "OWNER_NAMES"]
    assert len(msgs) == 1 and msgs[0].startswith("owner-names.yaml is not valid YAML") and "@" not in msgs[0]


def test_at_own_14_a_person_detail_in_a_name_or_the_register_is_a_blocker(tmp_path, regs):
    inbox = _inbox(tmp_path, {URN["rx"]})
    (inbox / "owner-names.yaml").write_text(f"products:\n  {URN['rx']}: {{name: Made-Up argx-made-up, email: dpo.rx@example.test}}\n", encoding="utf-8")
    check, _ = run_check(inbox, FIXED_GENERATED_AT.date(), regs)
    assert [i.message for i in check.blockers if i.rule == "OWNER_SCREENING"] == [f"owner-names.yaml: the name for {URN['rx']} matches screening rule (login); display names only"]

    inbox2 = _inbox(tmp_path / "b")
    text = (inbox2 / "products.csv").read_text(encoding="utf-8").replace("Ana Lane", "ana.lane@example.test", 1).replace("Chris Ngata", "argx-made-up-login", 1)
    (inbox2 / "products.csv").write_text(text, encoding="utf-8")
    check, _ = run_check(inbox2, FIXED_GENERATED_AT.date(), regs)
    hits = [(i.urn, i.message) for i in check.blockers if i.rule == "OWNER_SCREENING"]
    assert hits == [
        (URN["crmsys"], "The register owner (dpo) matches screening rule (email); the register takes display names only"),
        (URN["hcp_master"], "The register owner (dpo) matches screening rule (login); the register takes display names only"),
    ]
    assert all("@" not in m and "argx-" not in m for _, m in hits)


def test_at_own_15_the_login_pattern():
    s = load_screening()
    assert s.match("argx-made-up") == "login" and s.match("ask ARGX-Made-Up please") == "login"
    assert s.match("argenx-wide rollout") is None and s.match("edp-ops-dp-crmsys") is None
    assert s.match("dpo.crm@example.test", skip=("email",)) is None and s.match("dpo.crm@example.test") == "email"


# --- The privacy scan: snapshot, HTML, approve, publish ----------------------------------------------------------


def test_at_own_16_the_scan_allows_only_owner_emails_placed_by_the_build(owned):
    snap = owned.snapshot
    assert privacy.snapshot_findings(snap, owned.check.owner_emails) == [] and privacy.snapshot_findings(snap) == []
    assert owned.check.owner_emails == {"dpo.crm@example.test", "dpo.rx@example.test", "head.ops@example.test", "head.hcp@example.test"}
    bad = json.loads(json.dumps(snap))
    i = next(n for n, p in enumerate(bad["products"]) if p["urn"] == URN["crmsys"])
    bad["products"][i]["name"] = "Ask made.up@example.test"
    bad["products"][i]["dpoComment"] = "argx-made-up"
    bad["notice"] = "@made-up-handle"
    bad["delivery"]["repos"][0]["made.up@example.test"] = 1
    found = privacy.snapshot_findings(bad)
    assert f"products/{i}/name: email" in found and f"products/{i}/dpoComment: login" in found and "notice: @ sign" in found
    assert any("a key with an email" in f for f in found)
    assert not any("example.test" in f or "argx-" in f for f in found)  # places and kinds, never the value
    other = json.loads(json.dumps(snap))
    other["products"][i]["dpoSource"] = "register"  # a register owner is a display name, never an email
    assert privacy.snapshot_findings(other) == [f"products/{i}/dpo: email"]
    assert privacy.snapshot_findings(snap, {"dpo.rx@example.test"}) != []  # emails the build did not place


def test_at_own_17_build_blocks_on_an_unexpected_email(tmp_path, regs):
    inbox = _inbox(tmp_path)
    text = (inbox / "products.csv").read_text(encoding="utf-8").replace("CRM system", "CRM system (ask made.up@example.test)", 1)
    (inbox / "products.csv").write_text(text, encoding="utf-8")
    res = _build(inbox, tmp_path, regs)
    assert not res.built and not (res.out_dir / "snapshot.json").exists() and not (res.out_dir / "index.html").exists()
    blocked = [i.message for i in res.check.blockers if i.rule == "PRIVACY_SCAN"]
    assert blocked and all("made.up@" not in m for m in blocked)


def _template(tmp: Path) -> Path:
    t = tmp / "template.html"
    t.write_text('<!doctype html><html><head><style>@media print{a{color:red}}</style></head><body><script type="application/json" id="snapshot">{}</script></body></html>', encoding="utf-8")
    return t


def test_at_own_18_html_outside_the_snapshot(owned, tmp_path):
    good = _template(tmp_path).read_text(encoding="utf-8").replace("{}", json.dumps(owned.snapshot))
    assert privacy.html_findings(good) == []  # CSS @media is not a person
    bad = good.replace("<body>", "<body><!-- made.up@example.test argx-made-up -->")
    assert set(privacy.html_findings(bad)) == {"index.html outside the snapshot: email", "index.html outside the snapshot: login"}


def test_at_own_19_approve_refuses_an_unexpected_email(tmp_path, regs):
    inbox = _inbox(tmp_path, {URN["crmsys"]})
    res = _build(inbox, tmp_path, regs, template=_template(tmp_path))
    assert res.built and (res.out_dir / "index.html").exists()
    path = res.out_dir / "snapshot.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["notice"] = "Questions to made.up@example.test"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(RuntimeError, match="Privacy scan"):
        run_approve(WEEK, "Program lead", tmp_path / "out", tmp_path / "state", None, template_path=_template(tmp_path))
    assert json.loads(path.read_text(encoding="utf-8"))["signOff"]["status"] == "draft"

    data.pop("notice")
    path.write_text(json.dumps(data), encoding="utf-8")
    html = res.out_dir / "index.html"
    html.write_text(html.read_text(encoding="utf-8").replace("<body>", "<body><p>argx-made-up</p>"), encoding="utf-8")
    with pytest.raises(RuntimeError, match="Privacy scan"):
        run_approve(WEEK, "Program lead", tmp_path / "out", tmp_path / "state", None, template_path=_template(tmp_path))

    _build(inbox, tmp_path, regs, template=_template(tmp_path))  # a clean draft again; the sign-off names a person's email
    with pytest.raises(RuntimeError, match="Privacy scan"):
        run_approve(WEEK, "made.up@example.test", tmp_path / "out", tmp_path / "state", None, template_path=_template(tmp_path))


def test_at_own_20_approve_and_publish_accept_owner_emails(tmp_path, regs):
    inbox = _inbox(tmp_path, {URN["crmsys"]})
    res = _build(inbox, tmp_path, regs, template=_template(tmp_path))
    run_approve(WEEK, "Program lead", tmp_path / "out", tmp_path / "state", None, template_path=_template(tmp_path))
    html = (res.out_dir / "index.html").read_text(encoding="utf-8")
    assert "dpo.crm@example.test" in html and privacy.html_findings(html) == []
    data = json.loads((res.out_dir / "snapshot.json").read_text(encoding="utf-8"))
    assert validate(data) == [] and check_pack(data, WEEK, demo=False) == WEEK


def test_at_own_21_publish_refuses_an_unexpected_email(tmp_path, regs):
    inbox = _inbox(tmp_path, {URN["crmsys"]})
    res = _build(inbox, tmp_path, regs, template=_template(tmp_path))
    run_approve(WEEK, "Program lead", tmp_path / "out", tmp_path / "state", None, template_path=_template(tmp_path))
    data = json.loads((res.out_dir / "snapshot.json").read_text(encoding="utf-8"))
    data["products"][0]["name"] = "made.up@example.test"
    with pytest.raises(PublishError, match="Privacy scan"):
        check_pack(data, WEEK, demo=False)
    pack = res.out_dir / "index.html"
    pack.write_text(pack.read_text(encoding="utf-8").replace("<body>", "<body><i>made.up@example.test</i>"), encoding="utf-8")
    with pytest.raises(PublishError, match="Privacy scan"):  # before any git command: the checkout is never touched
        prepare(pack, WEEK, tmp_path / "no-checkout", "https://git.invalid/none.git")
    assert not (tmp_path / "no-checkout").exists()


def test_at_own_22_fetch_tables_round_trip(tmp_path):
    """owners.csv as written is what the reader keeps: no value of a row that is not declared or default."""
    from pipeline.readers.github import read_github

    rows = [
        {"repo_name": "edp-ops-dp-a", "ref": "dev", "source": "params", "status": "declared", "owner_email": "a@example.test", "mismatch": False},
        {"repo_name": "edp-ops-dp-b", "ref": "dev", "source": "", "status": "login_like", "owner_email": "argx-made-up", "mismatch": False},
        {"repo_name": "edp-ops-dp-c", "ref": "dev", "source": "params", "status": "declared", "owner_email": "argx-made-up@example.test", "mismatch": False},
    ]
    tables = {"repositories": [{"repo_name": r["repo_name"]} for r in rows], "owners": rows, "fetch": [{"fetched_at": "2026-10-09T06:00:00+00:00", "org": "example-org", "repos": 3, "owner_heads": 2}]}
    write_tables(tables, tmp_path)
    run, issues = read_github(tmp_path)
    assert {k: (o.status, o.email) for k, o in run.owners.items()} == {"edp-ops-dp-a": ("declared", "a@example.test"), "edp-ops-dp-b": ("login_like", None), "edp-ops-dp-c": ("not_email", None)}
    assert run.owner_heads == 2 and run.has_owners


def test_at_own_23_a_link_or_grant_naming_a_person_is_left_out(tmp_path, regs):
    """QA 2026-11-23 (test_qa_deps_09d): inputs.csv and access.csv are read as they are (hand edited, older extract);
    a row whose names carry a login or an email never reaches snapshot.links or snapshot.grants (LINK_NAME_REJECTED)."""
    inbox = _inbox(tmp_path)
    with open(inbox / "github" / "inputs.csv", "a", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["edp-patient-dp-pj_app", "argx-made-up-scratch", "api", "x", "literal", "main", "30"])
        w.writerow(["edp-patient-dp-pj_app", "feed@example.test", "api", "y", "literal", "main", "31"])
        w.writerow(["edp-patient-dp-pj_app", "dp-ops-crmsys", "api", "ask @made-up-handle", "literal", "main", "32"])
    with open(inbox / "github" / "access.csv", "a", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerow(["hcp", "made.up@example.test", "snowflake", "dev", "DP-TO-DP-ACCESS/x.yaml"])
    res = _build(inbox, tmp_path, regs, template=_template(tmp_path))
    assert res.built, [i.message for i in res.check.blockers]
    text = json.dumps({"links": res.snapshot["links"], "grants": res.snapshot.get("grants")})
    assert "@" not in text and "argx-" not in text.lower()
    assert privacy.html_findings((res.out_dir / "index.html").read_text(encoding="utf-8"), res.check.owner_emails) == []
    rejected = [i.message for i in res.check.issues if i.rule == "LINK_NAME_REJECTED"]
    assert rejected == ["3 spec inputs (inputs.csv) and 1 access request (access.csv) name a login or an email address and are left out of the interaction map; run `dp fetch-github` again"]
    assert "LINK_NAME_REJECTED" in {d["rule"] for d in res.snapshot["dataQuality"]}
    assert len(res.snapshot["links"]) == len(_build(_inbox(tmp_path / "plain"), tmp_path / "plain", regs).snapshot["links"])

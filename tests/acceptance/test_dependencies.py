"""AT-DEPS: dependencies between data products (items 1.7 data half, 1.8).

Rules: docs/metric-definitions.md, section "Dependencies". Fixtures (made up): tests/fixtures/github-specs, the
spec, layout, parameter and access request files a stub GitHub serves (README there lists each case), and
tests/fixtures/github/{inputs,spec_issues,access,specs}.csv, what `dp fetch-github` writes from them.
"""

from __future__ import annotations

import base64
import csv
import json
import re
import shutil
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import pytest
import requests

from conftest import FIXTURES, GOLDEN_INBOX, PLATFORM_INBOX, WEEK
from pipeline.build import run_build
from pipeline.github_fetch import TABLES, GitHub, ReadOnlySession, write_tables
from pipeline.readers.github import read_github
from pipeline.snapshot import validate
from pipeline.spec_inputs import design_fields, design_terms, parse_params, redact, scan_spec

SPECS = FIXTURES / "github-specs"
GITHUB = FIXTURES / "github"
API = "https://api.test"
ORG = "example-org"
ACCESS_REPO = "edp-github-repo-onboarding"
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


# --- A stub GitHub that serves tests/fixtures/github-specs ------------------------------------------------------


def _default_branches() -> dict[str, str]:
    with open(SPECS / "repos.csv", encoding="utf-8") as fh:
        return {r["repo_name"]: r["default_branch"] for r in csv.DictReader(fh)}


class SpecStub(requests.adapters.BaseAdapter):
    def __init__(self):
        super().__init__()
        self.calls: list[tuple[str, str]] = []
        self.branches = _default_branches() | {ACCESS_REPO: "main"}

    def _answer(self, method: str, url: str):
        u = urlparse(url)
        path, q = unquote(u.path), parse_qs(u.query)
        if method == "POST":
            return 200, {"data": {"nodes": []}}
        if path == "/user":
            return 200, {"login": "example-user"}
        if path.startswith("/user/memberships"):
            return 200, {"state": "active", "role": "member"}
        if path == "/rate_limit":
            return 200, {"resources": {"core": {"remaining": 4999, "limit": 5000}}}
        if path == f"/orgs/{ORG}/repos":
            if q.get("page", ["1"])[0] != "1":
                return 200, []
            return 200, [self._repo(n) for n in [*self.branches, "other-repo"]]
        if path == f"/orgs/{ORG}/properties/values":
            return 200, [{"repository_name": "edp-patient-dp-pj_app", "properties": [{"property_name": "data_product_urn", "value": "nxd:hubservice-nxd"}]}]
        if path == "/search/code":
            return 200, {"items": []}
        m = re.fullmatch(rf"/repos/{ORG}/([^/]+)(/.*)?", path)
        if not m:
            return 404, {"message": "Not Found"}
        repo, rest = m.group(1), m.group(2) or ""
        if rest == "":
            return 200, self._repo(repo)
        if rest == "/deployments":
            return 200, []
        if rest.startswith("/contents/"):
            f = SPECS / repo / q.get("ref", ["main"])[0] / rest[len("/contents/"):]
            if not f.is_file():
                return 404, {"message": "Not Found"}
            return 200, {"type": "file", "path": rest[len("/contents/"):], "content": base64.b64encode(f.read_bytes()).decode()}
        if rest.startswith("/git/trees/"):
            root = SPECS / repo / rest[len("/git/trees/"):]
            return 200, {"truncated": False, "tree": [{"path": p.relative_to(root).as_posix(), "type": "blob"} for p in sorted(root.rglob("*")) if p.is_file()]}
        return 404, {"message": "Not Found"}

    def _repo(self, name: str) -> dict:
        return {"id": abs(hash(name)) % 10000, "name": name, "full_name": f"{ORG}/{name}", "html_url": f"https://github.example/{ORG}/{name}", "archived": False, "default_branch": self.branches.get(name, "main")}

    def send(self, request, **kw):
        self.calls.append((request.method, request.url))
        status, body = self._answer(request.method, request.url)
        r = requests.Response()
        r.status_code, r.request, r.url = status, request, request.url
        r._content = json.dumps(body).encode()
        r.headers["content-type"] = "application/json"
        return r

    def close(self):
        pass


@pytest.fixture(scope="module")
def fetched():
    session = ReadOnlySession(API + "/graphql")
    stub = SpecStub()
    session.mount(API, stub)
    gh = GitHub("t0ken", ORG, session=session, api=API, sleep=lambda s: None)
    result = gh.fetch("-dp-", workers=1, access_repo=ACCESS_REPO)
    return result, stub


def _csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _as_written(rows: list[dict], cols: list[str]) -> list[dict]:
    return [{c: "" if r.get(c) is None else str(r.get(c)) for c in cols} for r in rows]


# --- The fetch: what dp fetch-github writes from the specs ------------------------------------------------------


def test_at_deps_01_fetch_writes_the_fixture_tables(fetched, tmp_path):
    """The made-up specs give exactly tests/fixtures/github/{inputs,spec_issues,access,specs}.csv."""
    result, _ = fetched
    write_tables(result.tables, tmp_path)
    for t in ("inputs", "spec_issues", "access", "specs", "owners", "owner_heads"):
        assert _csv(tmp_path / f"{t}.csv") == _csv(GITHUB / f"{t}.csv"), t
    cols = ("dp_name", "request_domain", "nxd_domain")
    names = {r["repo_name"]: tuple(r[c] for c in cols) for r in _csv(tmp_path / "repositories.csv")}
    assert {r["repo_name"]: tuple(r[c] for c in cols) for r in _csv(GITHUB / "repositories.csv")} == names


def test_at_deps_02_each_resolution_form(fetched):
    rows = {(r["consumer_repo"], r["producer_dp_name"]): r for r in fetched[0].tables["inputs"]}
    assert rows[("edp-hcp-dp-hcp_master", "dp-ops-crmsys")]["resolved_how"] == "literal"
    assert rows[("edp-claims-dp-rx_claims", "dp-ops-legacy-olap-cube")]["resolved_how"] == "constant"  # f-string with {_ENVIRONMENT}
    assert rows[("edp-patient-dp-journey_insights", "dp-hcp-hcp-master")]["resolved_how"] == "imported"  # layout.py UPSTREAM
    assert rows[("edp-patient-dp-pj_app", "dp-patient-journey-insights")]["resolved_how"] == "helper"
    assert rows[("edp-ops-dp-legacy_cube", "dp-ops-crmsys")]["resolved_how"] == "env_default"
    assert rows[("edp-patient-dp-journey_insights", "dp-hcp-hcp-master")]["input_name"] == "hcp_master"  # from the loop
    assert rows[("edp-patient-dp-pj_app", "dp-patient-journey-insights")]["input_name"] == "journeys"  # from the call site
    assert rows[("edp-patient-dp-pj_app", "dp-patient-journey-insights")]["port"] == "api"  # the helper's default


def test_at_deps_03_inputs_come_from_the_default_branch(fetched):
    """hcp_master's default branch is dev: main's older input is not read. survey_test has no spec on its default
    branch (dev), so main is read. A repository with a spec nowhere is SPEC_MISSING."""
    result, _ = fetched
    hcp = [r for r in result.tables["inputs"] if r["consumer_repo"] == "edp-hcp-dp-hcp_master"]
    assert [(r["producer_dp_name"], r["ref"]) for r in hcp] == [("dp-ops-crmsys", "dev")]
    assert not [r for r in result.tables["inputs"] if r["producer_dp_name"] == "dp-ops-retired-crm"]
    survey = [r for r in result.tables["inputs"] if r["consumer_repo"] == "edp-hcp-dp-survey_test"]
    assert [r["ref"] for r in survey] == ["main"]
    assert [(i["repo"], i["code"]) for i in result.tables["spec_issues"] if i["code"] == "SPEC_MISSING"] == [("edp-patient-dp-crmsys", "SPEC_MISSING")]


def test_at_deps_04_classification_from_edp_design_on_the_default_branch(fetched):
    """The template's spec on its default branch (dev) links no term; EDP_DESIGN in .nxd-params.json on dev gives
    the classification. main's older terms (DPT1, C3) are not used: before 1.8 the fetch fell back to main for them."""
    specs = [r for r in fetched[0].tables["specs"] if r["repo_name"] == "edp-nxd-dp-template"]
    assert {r["kind"]: r["code"] for r in specs} == {"data_product_type": "DPT2", "confidentiality": "C2", "consumer_type": "CT1", "gxp_classification": "GxP1", "ai-act_tier": "AIA1"}
    assert {(r["ref"], r["path"]) for r in specs} == {("dev", "nextdata/.nxd-params.json")}
    # spec terms win over EDP_DESIGN; a spec without terms and without EDP_DESIGN gives no classification
    crm = [r for r in fetched[0].tables["specs"] if r["repo_name"] == "edp-ops-dp-crmsys"]
    assert {r["path"] for r in crm} == {"nextdata/spec.py"}
    assert not [r for r in fetched[0].tables["specs"] if r["repo_name"] == "edp-ops-dp-legacy_cube"]


def test_at_deps_05_only_reads_and_only_the_files_it_needs(fetched):
    _, stub = fetched
    assert {m for m, _ in stub.calls} <= {"GET", "POST"}
    files = sorted({unquote(urlparse(u).path).split("/contents/", 1)[1] for _, u in stub.calls if "/contents/" in u})
    allowed = re.compile(r"^(nextdata/spec\.py|nextdata/\.nxd-params\.json|nextdata/edp_platform/design_rules\.toml|nextdata/[a-z_/]+\.py|DP-TO-DP-ACCESS/[^/]+/[^/]+\.ya?ml|requests/data-product/[^/]+\.ya?ml|domain-owners\.yaml|README\.md)$")
    assert [f for f in files if not allowed.match(f)] == []
    assert "nextdata/layout.py" in files
    assert "nextdata/models.py" not in files  # imported by journey_insights, but no source needs it
    assert not [u for _, u in stub.calls if re.search(r"CODEOWNERS|/collaborators|/members(\?|/|$)|/teams|/commits|/pulls", u)]


def test_at_deps_06_access_requests_keep_team_port_and_environments(fetched):
    result, _ = fetched
    assert _as_written(result.tables["access"], TABLES["access"]) == [
        {"requesting_team": "HCP", "product": "edp-ops-dp-crmsys", "port": "snowflake", "environments": "dev;val;prod", "file": "DP-TO-DP-ACCESS/Ops/crmsys.yaml"},
        {"requesting_team": "Patient", "product": "edp-hcp-dp-hcp_master", "port": "snowflake", "environments": "dev;val;prod", "file": "DP-TO-DP-ACCESS/HCP/hcp_master.yaml"},
        {"requesting_team": "claims", "product": "edp-ops-dp-orphan_feed", "port": "snowflake", "environments": "dev", "file": "DP-TO-DP-ACCESS/Ops/orphan_feed.yaml"},
    ]
    broken = [i for i in result.tables["spec_issues"] if i["repo"] == ACCESS_REPO and i["code"] == "SPEC_UNPARSED"]  # onboarding requests: AT-DOMSRC-06
    assert [(i["file"], i["code"]) for i in broken] == [("DP-TO-DP-ACCESS/patient/pj_app.yaml", "SPEC_UNPARSED")]


# --- The resolver, form by form -----------------------------------------------------------------------------------


def _one(text: str, **kw):
    inputs, issues = scan_spec(text, **kw)
    return [(i.producer, i.port, i.how) for i in inputs], [(i.line, i.reason) for i in issues]


def test_at_deps_07_resolver_forms():
    head = "import os\nfrom nxd.spec import data_product, data_product_input\n"
    assert _one(head + 'data_product_input().source("/data-product/dp-a-one#/output/port/p")')[0] == [("dp-a-one", "p", "literal")]
    assert _one(head + 'X = f"/data-product/{os.environ.get(\'EDP_ENVIRONMENT\')}/dp-a-one#/output/port/p"\ndata_product_input().source(X)')[0] == [("dp-a-one", "p", "constant")]
    assert _one(head + 'UP = os.getenv("UP", "/data-product/dp-a-one#/output/port/p")\ndata_product_input().source(UP)')[0] == [("dp-a-one", "p", "env_default")]
    assert _one(head + 'data_product_input().source(os.environ["UP"])', params={"UP": "/data-product/dp-a-one#/output/port/p"})[0] == [("dp-a-one", "p", "params")]
    layout = 'BASE = "/data-product/{}#/output/port/{}"\nUPSTREAM = [BASE.format(n, "p") for n in ("dp-a-one", "dp-a-two")]\n'
    text = head + "from layout import *\nfor u in UPSTREAM:\n    data_product_input().source(u)\n"
    assert _one(text, loader=lambda m: layout if m == "layout" else None)[0] == [("dp-a-one", "p", "imported"), ("dp-a-two", "p", "imported")]
    helper = head + 'def up(n):\n    url = "/data-product/" + n + "#/output/port/p"\n    return data_product_input().source(url)\n\nup("dp-a-one")\nup("dp-a-two")\n'
    assert _one(helper)[0] == [("dp-a-one", "p", "helper"), ("dp-a-two", "p", "helper")]


def test_at_deps_08_what_cannot_be_known_is_an_issue_with_its_line():
    head = "import os\nfrom nxd.spec import data_product_input\n"
    _, issues = _one(head + 'data_product_input().source("/data-product/<upstream-name>#/output/port/<port>")')
    assert issues == [(3, "placeholder in the source: /data-product/<upstream-name>#/output/port/<port>")]
    _, issues = _one(head + "data_product_input().source(os.environ['NOT_SET'])")
    assert issues == [(3, "environment variable NOT_SET has no default and is not in .nxd-params.json")]
    _, issues = _one(head + "from layout import UP\ndata_product_input().source(UP)")
    assert issues == [(4, "UP comes from layout, which is not a readable module of the nextdata folder")]
    _, issues = _one(head + "data_product_input().source(make_url())")
    assert issues[0][0] == 3 and "not defined" in issues[0][1]
    _, issues = _one("def broken(:\n")
    assert issues and "does not parse" in issues[0][1]


def test_at_deps_09_nothing_in_the_spec_is_run(tmp_path):
    marker = tmp_path / "ran.txt"
    text = f'open(r"{marker}", "w").write("x")\nimport os\nos.system("exit 1")\nfrom nxd.spec import data_product_input\ndata_product_input().source(open(r"{marker}").read())\n'
    inputs, issues = scan_spec(text)
    assert not marker.exists() and inputs == [] and len(issues) == 1


def test_at_deps_10_redaction_keeps_line_numbers_and_drops_people():
    text = 'x = (spec\n  .user(\n    "argx-someone",\n    "someone@example.test",\n  )\n)\n# mail other@example.test\ny = 1\n'
    out = redact(text)
    assert "argx-someone" not in out and "@" not in out
    assert out.count("\n") == text.count("\n")
    assert out.splitlines()[7] == "y = 1"


def test_at_deps_11_params_never_keep_people():
    p = parse_params(json.dumps({"EDP_DP_NAME": "dp-a-one", "EDP_OWNER_EMAIL": "x@example.test", "EDP_ADMINS": "argx-a", "EDP_DESIGN": {"data_product_owner": "x@example.test", "data_product_type": "Aggregated"}}))
    assert p.dp_name == "dp-a-one" and p.values == {"EDP_DP_NAME": "dp-a-one"}
    assert p.design == {"data_product_type": "Aggregated"}
    assert parse_params("not json").values == {}


def test_at_deps_12_design_rules_of_the_repository_win():
    rules = '[fields.data_product_type]\ntarget = "glossary"\ntype = "string"\n[fields.data_product_type.options]\n"Source aligned" = "data_product_type_DPT1_source_aligned"\n'
    assert design_terms({"data_product_type": " source ALIGNED "}, design_fields(rules)) == ["data_product_type_DPT1_source_aligned"]
    assert design_terms({"confidentiality_level": "Internal Use"}, design_fields(None)) == ["confidentiality_C2_internal"]
    assert design_terms({"confidentiality_level": "TBD"}, design_fields(None)) == []


# --- Reader, links, grants and checks in the snapshot ----------------------------------------------------------------


def _inbox(tmp: Path, github: Path | None = GITHUB) -> Path:
    dst = tmp / "inbox"
    shutil.copytree(PLATFORM_INBOX, dst)
    if github is not None:
        shutil.copytree(github, dst / "github")
    return dst


@pytest.fixture(scope="module")
def built(tmp_path_factory, regs):
    base = tmp_path_factory.mktemp("deps")
    template = Path(__file__).resolve().parents[2] / "app" / "dist" / "template.html"
    res = run_build(_inbox(base), WEEK, base / "out", base / "state", regs=regs, template_path=template if template.exists() else base / "none")
    assert res.built, [i.message for i in res.check.blockers]
    return res


@pytest.fixture(scope="module")
def snap(built):
    return built.snapshot


def _links(snap, source=None):
    return {(x["from"], x["to"]): x for x in snap["links"] if source is None or x["source"] == source}


def test_at_deps_13_reader():
    run, issues = read_github(GITHUB)
    assert issues == []
    assert run.has_inputs and run.has_access
    assert run.repos["edp-ops-dp-legacy_cube"].dp_name == "dp-ops-legacy-olap-cube"
    assert len(run.inputs) == 7 and len(run.grants) == 3
    assert {i.code for i in run.spec_issues} == {"SPEC_UNPARSED", "SPEC_MISSING", "REQUEST_UNPARSED"}


def test_at_deps_14_a_three_level_chain_in_the_snapshot(snap):
    spec = _links(snap, "spec")
    chain = ["edp-ops-dp-crmsys", "edp-hcp-dp-hcp_master", "edp-patient-dp-journey_insights", "edp-patient-dp-pj_app"]
    for a, b in zip(chain, chain[1:]):
        assert (a, b) in spec, (a, b)
    assert spec[("edp-ops-dp-legacy_cube", "edp-claims-dp-rx_claims")]["port"] == "snowflake"  # named by its EDP_DP_NAME


def test_at_deps_15_cross_domain(snap):
    spec = _links(snap, "spec")
    assert spec[("edp-ops-dp-crmsys", "edp-hcp-dp-hcp_master")]["crossDomain"] is False  # HCP -> HCP
    hj = spec[("edp-hcp-dp-hcp_master", "edp-patient-dp-journey_insights")]
    assert hj["crossDomain"] is True and (hj["fromDomain"], hj["toDomain"]) == ("hcp", "patient")
    jp = spec[("edp-patient-dp-journey_insights", "edp-patient-dp-pj_app")]
    # pj_app's register product is in Unknown; since 2026-11-23 the register no longer places it there, its team does
    assert jp["crossDomain"] is False and (jp["fromDomain"], jp["toDomain"]) == ("patient", "patient")
    ghost = spec[("dp-ops-ghost-feed", "edp-ops-dp-orphan_feed")]
    assert ghost["crossDomain"] is None and "fromDomain" not in ghost  # no repository


def test_at_deps_16_register_links_and_the_furthest_step(snap):
    reg = _links(snap, "register")
    assert set(reg) == {("edp-ops-dp-crmsys", "edp-hcp-dp-hcp_master"), ("edp-ops-dp-crmsys", "edp-patient-dp-journey_insights")}
    assert all(x.get("port") is None for x in reg.values())
    on = _links(snap, "spec")[("edp-ops-dp-crmsys", "edp-hcp-dp-hcp_master")]["onPath"]
    assert on == {"from": "iac-apply-p", "to": "iac-apply-v"}  # crmsys reached production, hcp_master validation


def test_at_deps_17_grants(snap):
    assert snap["grants"] == [
        {"team": "Patient", "product": "edp-hcp-dp-hcp_master", "port": "snowflake", "environments": ["dev", "val", "prod"]},
        {"team": "HCP", "product": "edp-ops-dp-crmsys", "port": "snowflake", "environments": ["dev", "val", "prod"]},
        {"team": "claims", "product": "edp-ops-dp-orphan_feed", "port": "snowflake", "environments": ["dev"]},
    ]


def _dq(snap, rule):
    return [d for d in snap["dataQuality"] if d["rule"] == rule]


def test_at_deps_18_broken_specs_are_flagged_not_skipped(snap):
    unparsed = _dq(snap, "SPEC_UNPARSED")
    assert [d["severity"] for d in unparsed] == ["warning", "warning"]
    assert any("edp-claims-dp-rx_claims (main) nextdata/spec.py:12: placeholder in the source" in d["message"] for d in unparsed)
    assert any("DP-TO-DP-ACCESS/patient/pj_app.yaml" in d["message"] for d in unparsed)
    assert next(d for d in unparsed if "rx_claims" in d["message"])["urn"] == "nxd:dp-claims-rx-claims"
    missing = _dq(snap, "SPEC_MISSING")
    assert [d["message"] for d in missing] == ["1 patient data product has no spec file (spec.py) on the default branch or main, so its inputs are not known: edp-patient-dp-crmsys"]
    unknown = _dq(snap, "SPEC_INPUT_UNKNOWN")
    assert len(unknown) == 1 and "edp-ops-dp-orphan_feed reads dp-ops-ghost-feed" in unknown[0]["message"]


def test_at_deps_19_grant_without_input_is_information(snap, built):
    info = _dq(snap, "GRANT_WITHOUT_INPUT")
    assert [(d["severity"], d["message"]) for d in info] == [("info", "Team claims may read edp-ops-dp-orphan_feed (port snowflake; dev), but the spec of no claims data product declares it as an input")]
    assert info[0] not in [vars(w) for w in built.check.warnings]


def test_at_deps_20_privacy(fetched, built, tmp_path):
    """No email address, @ sign or login in the dependency tables, the snapshot or the HTML."""
    result, _ = fetched
    write_tables(result.tables, tmp_path)
    for t in ("inputs", "spec_issues", "access", "specs", "repositories"):
        text = (tmp_path / f"{t}.csv").read_text(encoding="utf-8-sig")
        assert "@" not in text and "argx-" not in text.lower(), t
    for t in ("inputs", "spec_issues", "access"):
        text = (GITHUB / f"{t}.csv").read_text(encoding="utf-8-sig")
        assert "@" not in text and "argx-" not in text.lower(), t
    data = json.dumps(built.snapshot)
    assert "@" not in data and "argx-" not in data.lower()
    html = built.out_dir / "index.html"
    if html.exists():
        text = html.read_text(encoding="utf-8")
        assert not EMAIL.search(text) and "argx-" not in text.lower()


def test_at_deps_21_an_older_extract_says_so(tmp_path, regs):
    """An extract from before 1.8 has no inputs.csv: a GH_FETCH warning, register links only, no grants."""
    old = tmp_path / "old-github"
    shutil.copytree(GITHUB, old)
    for t in ("inputs", "spec_issues", "access"):
        (old / f"{t}.csv").unlink()
    res = run_build(_inbox(tmp_path, old), WEEK, tmp_path / "out", tmp_path / "state", regs=regs, template_path=tmp_path / "none")
    assert res.built
    assert any(d["rule"] == "GH_FETCH" and "inputs.csv" in d["message"] for d in res.snapshot["dataQuality"])
    assert {x["source"] for x in res.snapshot["links"]} == {"register"}
    assert "grants" not in res.snapshot


def test_at_deps_22_register_only_and_older_snapshots(tmp_path, regs, golden_snapshot):
    """Without a GitHub extract the links come from the register (URNs); a snapshot without links still validates."""
    assert golden_snapshot["links"] and {x["source"] for x in golden_snapshot["links"]} == {"register"}
    assert all(x["from"].startswith(("urn:", "nxd:", "pending:")) for x in golden_snapshot["links"])
    older = {k: v for k, v in golden_snapshot.items() if k not in ("links", "grants")}
    assert validate(older) == []
    assert GOLDEN_INBOX.is_dir()


def test_at_deps_23_qa_round_one():
    """QA 2026-11-23 (PO decisions): aliases and bound builders resolve; a rebound name is an ambiguous binding; a
    spec mistake is an issue, never an exception; str.format fields cannot reach objects; scrub runs before any cut."""
    from pipeline.spec_inputs import clip, scrub

    url = '"/data-product/dp-a-one#/output/port/p"'
    alias = "from nxd.spec import data_product_input as dpi\ndpi().source(" + url + ")\n"
    bound = "from nxd.spec import data_product_input\ninp = data_product_input()\ninp.source(" + url + ")\n"
    assert _one(alias)[0] == [("dp-a-one", "p", "literal")] and _one(bound)[0] == [("dp-a-one", "p", "literal")]
    rebound = "from nxd.spec import data_product_input\nU = " + url + "\nU = U\ndata_product_input().source(U)\n"
    assert _one(rebound) == ([], [(4, "ambiguous binding: U is bound more than once in its module (or in a loop or condition)")])
    typo = "from nxd.spec import data_product_input\ndata_product_input().source('{}/{}'.format('x'))\n"
    assert _one(typo) == ([], [(2, "cannot follow the value (IndexError)")])
    fields = "import os\nfrom nxd.spec import data_product_input\ndata_product_input().source('{0.name}'.format(os))\n"
    assert _one(fields)[1][0][0] == 3 and not _one(fields)[0]
    assert scrub("ask @made-up-handle or a.b@example.test or argx-x or a.b@exa") == "ask <at> or <email> or <login> or <at>"
    assert "@" not in clip("x" * 195 + "someone@example.test")

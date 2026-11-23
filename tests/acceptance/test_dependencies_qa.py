"""QA (items 1.7 data half, 1.8, and the dp approve fix of 1d1135c): adversarial made-up specs against the static
resolver and the fetch. Each test is written to fail if a decision is wrong:

- "never executed": code with side effects anywhere in a spec or in a module it imports must not run;
- "resolved or flagged, never silently dropped": every data_product_input().source(...) is an input with the
  producer Python would see, or a SPEC_UNPARSED issue on its line; a spec mistake never stops the fetch;
- privacy: no "@" and no "argx-" in inputs / spec_issues / access CSVs, the snapshot or the HTML, even when the
  spec writes emails, logins and GitHub mentions next to the inputs;
- a broken placeholder is a visible warning (dp check, dq-report.html, the footer count);
- dp approve signs off exactly the build the reviewer saw.

Every name, email, handle and login below is invented.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import test_dependencies as deps
from conftest import WEEK
from pipeline import TEMPLATE_PATH
from pipeline.build import run_approve, run_build
from pipeline.github_fetch import GitHub, ReadOnlySession, write_tables
from pipeline.spec_inputs import scan_spec

HEAD = "import os\nfrom nxd.spec import data_product, data_product_input\n"
URL_A = '"/data-product/dp-a-one#/output/port/p"'
URL_B = '"/data-product/dp-a-two#/output/port/p"'
LOGIN = re.compile(r"argx-", re.IGNORECASE)


def _lines(text: str) -> dict[str, int]:
    """Line number of each `# S<n>` marker (a source call the test follows)."""
    return {m.group(1): text[: m.start()].count("\n") + 1 for m in re.finditer(r"# (S\d+)\b", text)}


def _scan(text: str, modules: dict[str, str] | None = None):
    try:
        return scan_spec(text, lambda m: (modules or {}).get(m))
    except Exception as exc:  # noqa: BLE001 - the point: a spec mistake must be an issue, never an exception
        pytest.fail(f"scan_spec raised {type(exc).__name__}: {exc}; a spec mistake must become a SPEC_UNPARSED issue, not stop dp fetch-github")


# --- Never executed -----------------------------------------------------------------------------------------------


def test_qa_deps_01_side_effects_anywhere_never_run(tmp_path, monkeypatch):
    marker = tmp_path / "ran.txt"
    calls: list = []
    monkeypatch.setattr(os, "system", lambda *a, **k: calls.append(("os.system", a)) or 0)
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: calls.append(("Popen", a)))
    m = repr(marker.as_posix())  # no backslash: an f-string expression may not hold one before Python 3.12
    layout = "import os\nopen(MARK, 'w').write('layout')\nos.system('echo layout')\nURL = " + URL_A + "\n"
    models = "open(MARK, 'w').write('models')\nclass JourneyModel:\n    pass\n"
    spec = (
        "import os, subprocess\n"
        "from layout import URL\n"
        "from models import JourneyModel\n"
        "from nxd.spec import data_product, data_product_input\n"
        "open(MARK, 'w').write('spec')\n"
        "__import__('os').system('echo spec')\n"
        "\n"
        "def deco(f):\n"
        "    open(MARK, 'w').write('decorator')\n"
        "    return f\n"
        "\n"
        "@deco\n"
        "def up(n, _side=open(MARK, 'w')):\n"
        "    open(MARK, 'w').write('helper body')\n"
        "    return data_product_input().source(n)  # S2\n"
        "\n"
        "class Meta(type):\n"
        "    def __new__(mcs, *a):\n"
        "        open(MARK, 'w').write('metaclass')\n"
        "        return super().__new__(mcs, *a)\n"
        "\n"
        "class Hook(metaclass=Meta):\n"
        "    side = open(MARK, 'w').write('class body')\n"
        "\n"
        "spec = (\n"
        "    data_product(name='dp-a-three')\n"
        "    .input('one', data_product_input().source(URL).model(JourneyModel))  # S1\n"
        "    .input('two', up(URL))\n"
        "    .input('three', data_product_input().source(eval('URL')))  # S3\n"
        "    .input('four', data_product_input().source(exec('x = 1') or URL))  # S4\n"
        "    .input('five', data_product_input().source(getattr(os, 'system')('echo five') or URL))  # S5\n"
        "    .input('six', data_product_input().source(subprocess.check_output(['echo']).decode()))  # S6\n"
        "    .input('seven', data_product_input().source(f\"{open(MARK, 'w').write('f-string')}\"))  # S7\n"
        "    .input('eight', data_product_input().source(os.environ.get('X', os.system('echo default'))))  # S8\n"
        "    .input('nine', data_product_input().source(URL.format(open(MARK, 'w'))))  # S9\n"
        ")\n"
    ).replace("MARK", m)
    inputs, issues = _scan(spec, {"layout": layout.replace("MARK", m), "models": models.replace("MARK", m)})
    assert not marker.exists(), marker.read_text()
    assert calls == []
    lines = _lines(spec)
    seen = {i.line for i in inputs} | {i.line for i in issues}
    assert [s for s, ln in lines.items() if ln not in seen] == [], "every source is an input or an issue"
    # The two plain forms resolve; nothing that would need running code resolves.
    got = {i.line: i.producer for i in inputs}
    assert got.get(lines["S1"]) == "dp-a-one" and got.get(lines["S2"]) == "dp-a-one"
    for s in ("S3", "S4", "S5", "S6", "S7", "S8"):
        assert lines[s] not in got, s


def test_qa_deps_02_side_effects_in_fetched_modules_never_run(tmp_path, monkeypatch):
    """Through the stub GitHub: journey_insights' layout.py and models.py carry module-level side effects."""
    specs = tmp_path / "specs"
    shutil.copytree(deps.SPECS, specs)
    marker = tmp_path / "ran.txt"
    nd = specs / "edp-patient-dp-journey_insights" / "main" / "nextdata"
    layout = (nd / "layout.py").read_text(encoding="utf-8")
    (nd / "layout.py").write_text(f"open({str(marker)!r}, 'w').write('layout')\n__import__('os').system('exit 3')\n" + layout, encoding="utf-8")
    (nd / "models.py").write_text(f"open({str(marker)!r}, 'w').write('models')\nclass JourneyModel:\n    pass\n", encoding="utf-8")
    calls: list = []
    monkeypatch.setattr(os, "system", lambda *a, **k: calls.append(a) or 0)
    result, _ = _fetch(specs, monkeypatch)
    assert not marker.exists() and calls == []
    assert ("edp-patient-dp-journey_insights", "dp-hcp-hcp-master") in {(r["consumer_repo"], r["producer_dp_name"]) for r in result.tables["inputs"]}


# --- Tricky forms: resolved to what Python would see, or flagged on their line; never silently dropped -------------

LAYOUT = {"layout": "URL = " + URL_A + "\nUPSTREAM = {'one': " + URL_A + "}\n"}

FORMS = [
    # (id, spec text with "# S<n>" on each source line, modules, {marker: producers Python would declare there})
    ("aliased-from-import", HEAD + "from layout import URL as U\ndata_product_input().source(U)  # S1\n", LAYOUT, {"S1": {"dp-a-one"}}),
    ("nextdata-prefixed-import", HEAD + "from nextdata.layout import URL\ndata_product_input().source(URL)  # S1\n", LAYOUT, {"S1": {"dp-a-one"}}),
    ("relative-import", HEAD + "from .layout import URL\ndata_product_input().source(URL)  # S1\n", LAYOUT, {"S1": {"dp-a-one"}}),
    ("import-module-as-alias", HEAD + "import layout as L\ndata_product_input().source(L.URL)  # S1\n", LAYOUT, {"S1": {"dp-a-one"}}),
    ("from-nextdata-import-module", HEAD + "from nextdata import layout\ndata_product_input().source(layout.URL)  # S1\n", LAYOUT, {"S1": {"dp-a-one"}}),
    ("aliased-data-product-input", "from nxd.spec import data_product, data_product_input as dpi\nspec = data_product(name='dp-x').input('a', dpi().source(" + URL_A + "))  # S1\n", None, {"S1": {"dp-a-one"}}),
    ("input-object-in-a-variable", HEAD + "inp = data_product_input()\nspec = data_product(name='dp-x').input('a', inp.source(" + URL_A + "))  # S1\n", None, {"S1": {"dp-a-one"}}),
    ("module-attribute-call", "import nxd.spec as ns\nns.data_product_input().source(" + URL_A + ")  # S1\n", None, {"S1": {"dp-a-one"}}),
    ("f-string-with-dict-lookup", HEAD + "ENV = 'dev'\nUP = {'a': 'dp-a-one'}\nPORT = 'p'\ndata_product_input().source(f\"/data-product/{ENV}/{UP['a']}#/output/port/{PORT}\")  # S1\n", None, {"S1": {"dp-a-one"}}),
    ("f-string-with-imported-dict", HEAD + "from layout import UPSTREAM\ndata_product_input().source(f\"{UPSTREAM['one']}\")  # S1\n", LAYOUT, {"S1": {"dp-a-one"}}),
    ("dict-get-with-default", HEAD + "UP = {}\ndata_product_input().source(UP.get('a', " + URL_A + "))  # S1\n", None, {"S1": {"dp-a-one"}}),
    ("string-concatenation", HEAD + "N = 'dp-a' + '-one'\ndata_product_input().source('/data-product/' + N + '#/output/port/' + 'p')  # S1\n", None, {"S1": {"dp-a-one"}}),
    ("str-join", HEAD + "data_product_input().source(''.join(['/data-product/', 'dp-a-one', '#/output/port/p']))  # S1\n", None, {"S1": {"dp-a-one"}}),
    ("percent-format", HEAD + "data_product_input().source('/data-product/%s#/output/port/%s' % ('dp-a-one', 'p'))  # S1\n", None, {"S1": {"dp-a-one"}}),
    ("str-format", HEAD + "data_product_input().source('/data-product/{}#/output/port/{}'.format('dp-a-one', 'p'))  # S1\n", None, {"S1": {"dp-a-one"}}),
    ("function-defined-after-use", HEAD + "def later():\n    return data_product_input().source(url())  # S1\n\ndef url():\n    return " + URL_A + "\n\nlater()\n", None, {"S1": {"dp-a-one"}}),
    ("loop-over-tuples", HEAD + "for n, p in [('dp-a-one', 'p'), ('dp-a-two', 'q')]:\n    data_product_input().source(f'/data-product/{n}#/output/port/{p}')  # S1\n", None, {"S1": {"dp-a-one", "dp-a-two"}}),
    ("loop-over-dict-keys", HEAD + "UP = {'a': " + URL_A + ", 'b': " + URL_B + "}\nfor k in UP:\n    data_product_input().source(UP[k])  # S1\n", None, {"S1": {"dp-a-one", "dp-a-two"}}),
    ("nested-loops", HEAD + "for t in ['a']:\n    for n in ['one', 'two']:\n        data_product_input().source(f'/data-product/dp-{t}-{n}#/output/port/p')  # S1\n", None, {"S1": {"dp-a-one", "dp-a-two"}}),
    ("list-comprehension", HEAD + "NAMES = ['dp-a-one', 'dp-a-two']\nINS = [data_product_input().source(f'/data-product/{n}#/output/port/p') for n in NAMES]  # S1\n", None, {"S1": {"dp-a-one", "dp-a-two"}}),
    ("dict-comprehension", HEAD + "INS = {n: data_product_input().source(f'/data-product/{n}#/output/port/p') for n in ('dp-a-one', 'dp-a-two')}  # S1\n", None, {"S1": {"dp-a-one", "dp-a-two"}}),
    ("comprehension-with-a-condition", HEAD + "NAMES = ['dp-a-one', 'dp-a-two']\nINS = [data_product_input().source(f'/data-product/{n}#/output/port/p') for n in NAMES if n != 'dp-a-two']  # S1\n", None, {"S1": {"dp-a-one"}}),
    ("helper-in-a-comprehension", HEAD + "def up(n):\n    return data_product_input().source(f'/data-product/{n}#/output/port/p')  # S1\n\nINS = [up(n) for n in ['dp-a-one', 'dp-a-two']]\n", None, {"S1": {"dp-a-one", "dp-a-two"}}),
    ("loop-with-enumerate", HEAD + "for i, n in enumerate(['dp-a-one']):\n    data_product_input().source(f'/data-product/{n}#/output/port/p')  # S1\n", None, {"S1": {"dp-a-one"}}),
    ("while-loop", HEAD + "NAMES = ['dp-a-one']\nwhile NAMES:\n    n = NAMES.pop()\n    data_product_input().source(f'/data-product/{n}#/output/port/p')  # S1\n", None, {"S1": {"dp-a-one"}}),
    ("constant-reassigned-between-sources", HEAD + "URL = " + URL_A + "\na = data_product_input().source(URL)  # S1\nURL = " + URL_B + "\nb = data_product_input().source(URL)  # S2\n", None, {"S1": {"dp-a-one"}, "S2": {"dp-a-two"}}),
    ("loop-variable-shadows-a-constant", HEAD + "n = 'dp-a-zero'\nfor n in ['dp-a-one']:\n    pass\ndata_product_input().source(f'/data-product/{n}#/output/port/p')  # S1\n", None, {"S1": {"dp-a-one"}}),
    ("if-else-at-module-level", HEAD + "if os.environ.get('X'):\n    URL = " + URL_A + "\nelse:\n    URL = " + URL_B + "\ndata_product_input().source(URL)  # S1\n", None, {"S1": {"dp-a-one", "dp-a-two"}}),
    ("conditional-expression", HEAD + "data_product_input().source(" + URL_A + " if os.environ.get('X') else " + URL_B + ")  # S1\n", None, {"S1": {"dp-a-one", "dp-a-two"}}),
    ("env-or-default", HEAD + "URL = os.environ.get('U') or " + URL_A + "\ndata_product_input().source(URL)  # S1\n", None, {"S1": {"dp-a-one"}}),
    ("lambda", HEAD + "mk = lambda u: data_product_input().source(u)  # S1\nmk(" + URL_A + ")\n", None, {"S1": {"dp-a-one"}}),
    ("class-attribute", HEAD + "class C:\n    URL = " + URL_A + "\ndata_product_input().source(C.URL)  # S1\n", None, {"S1": {"dp-a-one"}}),
    ("keyword-argument", HEAD + "data_product_input().source(url=" + URL_A + ")  # S1\n", None, {"S1": {"dp-a-one"}}),
    # Mistakes a team can push: Python would fail on them too, so the fetch must flag them on their line.
    ("format-with-a-missing-argument", HEAD + "data_product_input().source('/data-product/{}/{}#/output/port/p'.format('dp-a-one'))  # S1\n", None, {"S1": set()}),
    ("percent-with-a-missing-key", HEAD + "data_product_input().source('/data-product/%(n)s#/output/port/p' % {})  # S1\n", None, {"S1": set()}),
    ("unpacking-too-few-values", HEAD + "A, B = (" + URL_A + ",)\ndata_product_input().source(B)  # S1\n", None, {"S1": set()}),
    ("index-out-of-range-in-a-loop", HEAD + "UP = [" + URL_A + "]\nfor i in [0, 1]:\n    data_product_input().source(UP[i])  # S1\n", None, {"S1": {"dp-a-one"}}),
    ("helper-with-a-missing-argument", HEAD + "def up(n, port):\n    return data_product_input().source(f'/data-product/{n}#/output/port/{port}')  # S1\n\nup('dp-a-one')\n", None, {"S1": set()}),
]


@pytest.mark.parametrize("text,modules,want", [f[1:] for f in FORMS], ids=[f[0] for f in FORMS])
def test_qa_deps_03_every_source_is_resolved_right_or_flagged(text, modules, want):
    inputs, issues = _scan(text, modules)
    lines = _lines(text)
    flagged = {i.line for i in issues}
    for s, truth in want.items():
        ln = lines[s]
        got = {i.producer for i in inputs if i.line == ln}
        assert got <= truth, f"{s} (line {ln}) resolved to {got}, but Python would declare {truth or 'nothing (the spec fails)'}"
        assert got == truth or ln in flagged, f"{s} (line {ln}) silently dropped: inputs {got} of {truth}, no issue on the line; issues: {[(i.line, i.reason) for i in issues]}"


def test_qa_deps_04_format_fields_do_not_reach_python_internals():
    """str.format may only fill in values from the text; "{0.__class__...}" walks into the resolver's own objects."""
    text = HEAD + "data_product_input().source('/data-product/{0.__class__.__name__}#/output/port/p'.format(os))  # S1\n"
    inputs, issues = _scan(text)
    assert [i.producer for i in inputs] == [], "the producer name came from the resolver's internals, not from the spec"
    assert _lines(text)["S1"] in {i.line for i in issues}


# --- The fetch through a stub GitHub ---------------------------------------------------------------------------------


def _fetch(specs: Path, monkeypatch):
    monkeypatch.setattr(deps, "SPECS", specs)
    session = ReadOnlySession(deps.API + "/graphql")
    stub = deps.SpecStub()
    session.mount(deps.API, stub)
    gh = GitHub("t0ken", deps.ORG, session=session, api=deps.API, sleep=lambda s: None)
    return gh.fetch("-dp-", workers=1, access_repo=deps.ACCESS_REPO), stub


def test_qa_deps_05_one_broken_spec_does_not_stop_the_fetch(tmp_path, monkeypatch):
    """A team pushes a spec with a typo ("{}/{}".format(one argument)). The other repositories still come through,
    and that spec is a SPEC_UNPARSED issue with its line."""
    specs = tmp_path / "specs"
    shutil.copytree(deps.SPECS, specs)
    repo = "edp-ops-dp-format_typo"
    f = specs / repo / "main" / "nextdata" / "spec.py"
    f.parent.mkdir(parents=True)
    f.write_text(HEAD + "spec = data_product(name='dp-ops-format-typo').input('a', data_product_input().source('/data-product/{}/{}#/output/port/p'.format('dp-ops-crmsys')))\n", encoding="utf-8")
    with open(specs / "repos.csv", "a", encoding="utf-8") as fh:
        fh.write(f"{repo},main\n")
    try:
        result, _ = _fetch(specs, monkeypatch)
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"dp fetch-github stopped on one repository's spec: {type(exc).__name__}: {exc}")
    assert len([r for r in result.tables["inputs"] if r["consumer_repo"] != repo]) == 7
    assert [(i["line"], i["code"]) for i in result.tables["spec_issues"] if i["repo"] == repo] == [(3, "SPEC_UNPARSED")]


# --- Privacy: people written next to the inputs ------------------------------------------------------------------

ADVERSARIAL_SPEC = '''"""Made-up spec. Owner: dpo.feed@example.test (argx-made-up-owner); ask @made-up-handle."""
import os

from nxd.spec import data_product, data_product_input

# argx-made-up-owner (owner.feed@example.test) asked for these inputs.
_OWNER = "argx-made-up-owner"
_MAIL = "owner.feed" + "@" + "example.test"

spec = (
    data_product(name="dp-ops-orphan-feed")
    .owner().user(_OWNER, "owner.feed@example.test")
    .input("ghost", data_product_input().source("/data-product/dp-ops-ghost-feed#/output/port/files").description(f"ask {_MAIL}"))
    .input("todo", data_product_input().source("TODO @made-up-handle: name the producer"))
    .input("mailbox", data_product_input().source("/data-product/" + _MAIL + "#/output/port/files"))
    .input("long", data_product_input().source("PADDING" + "owner.feed" + "@" + "example.test"))
    .input(_OWNER, data_product_input().source("/data-product/dp-ops-crmsys#/output/port/snowflake"))
)
'''.replace("PADDING", "x" * 105)

ADVERSARIAL_ACCESS = """# Requested by owner.feed@example.test, approved by argx-made-up-approver.
requests:
  - requesting_team: claims
    port: snowflake
    environments: [dev]
    requested_by: owner.feed@example.test
    approved_by: argx-made-up-approver
    contacts: ["@made-up-handle", "argx-made-up-second"]
"""


@pytest.fixture(scope="module")
def adversarial(tmp_path_factory, regs):
    """The fixture specs, with orphan_feed's spec and access request writing people next to the inputs; fetched
    through the stub, then built (platform inbox) with the app template when it is there."""
    base = tmp_path_factory.mktemp("adv")
    specs = base / "specs"
    shutil.copytree(deps.SPECS, specs)
    (specs / "edp-ops-dp-orphan_feed" / "main" / "nextdata" / "spec.py").write_text(ADVERSARIAL_SPEC, encoding="utf-8")
    (specs / deps.ACCESS_REPO / "main" / "DP-TO-DP-ACCESS" / "Ops" / "orphan_feed.yaml").write_text(ADVERSARIAL_ACCESS, encoding="utf-8")
    with pytest.MonkeyPatch.context() as mp:
        result, _ = _fetch(specs, mp)
    tables = base / "tables"
    write_tables(result.tables, tables)
    github = base / "github"
    shutil.copytree(deps.GITHUB, github)
    for t in ("inputs", "spec_issues", "access"):
        shutil.copy(tables / f"{t}.csv", github / f"{t}.csv")
    inbox = deps._inbox(base, github)
    res = run_build(inbox, WEEK, base / "out", base / "state", regs=regs, template_path=TEMPLATE_PATH if TEMPLATE_PATH.exists() else base / "none")
    assert res.built, [i.message for i in res.check.blockers]
    return {"result": result, "tables": tables, "inbox": inbox, "built": res}


def _people(text: str) -> list[str]:
    return sorted(set(re.findall(r".{0,30}(?:@|argx-).{0,30}", text, re.IGNORECASE)))


def test_qa_deps_06_the_adversarial_specs_are_read(adversarial):
    """Sanity: the adversarial file is read, its good inputs are kept and its bad sources are flagged."""
    rows = [r for r in adversarial["result"].tables["inputs"] if r["consumer_repo"] == "edp-ops-dp-orphan_feed"]
    assert {r["producer_dp_name"] for r in rows} == {"dp-ops-ghost-feed", "dp-ops-crmsys"}
    issues = [i for i in adversarial["result"].tables["spec_issues"] if i["repo"] == "edp-ops-dp-orphan_feed"]
    assert len(issues) == 3, issues


@pytest.mark.parametrize("table", ["inputs", "spec_issues", "access", "specs", "repositories"])
def test_qa_deps_07_no_people_in_the_fetched_tables(adversarial, table):
    text = (adversarial["tables"] / f"{table}.csv").read_text(encoding="utf-8-sig")
    assert _people(text) == [], f"github/{table}.csv"


def test_qa_deps_08_no_people_in_the_snapshot(adversarial):
    assert _people(json.dumps(adversarial["built"].snapshot)) == []


@pytest.mark.skipif(not TEMPLATE_PATH.exists(), reason="app/dist/template.html not built")
def test_qa_deps_09_no_people_in_the_html(adversarial):
    html = (adversarial["built"].out_dir / "index.html").read_text(encoding="utf-8")
    snap = re.search(r'<script type="application/json" id="snapshot">(.*?)</script>', html, re.DOTALL).group(1)
    assert _people(snap) == []
    assert not deps.EMAIL.search(html) and not LOGIN.search(html)
    dq = (adversarial["built"].out_dir / "dq-report.html").read_text(encoding="utf-8")
    assert _people(dq) == [], "dq-report.html"


# --- A broken placeholder is a visible warning -------------------------------------------------------------------


def test_qa_deps_10_a_broken_placeholder_is_visible(adversarial):
    """rx_claims' unfilled "<upstream-name>" placeholder: printed by dp check, listed in dq-report.html, counted in
    the footer's warnings."""
    from click.testing import CliRunner

    from dp.cli import main

    want = "edp-claims-dp-rx_claims (main) nextdata/spec.py:12: placeholder in the source"
    out = CliRunner().invoke(main, ["check", "--inbox", str(adversarial["inbox"]), "--week", WEEK]).output
    line = next((ln for ln in out.splitlines() if want in ln), None)
    assert line is not None, out
    assert re.search(r"\bWARNING\s+SPEC_UNPARSED\b", line), line
    built = adversarial["built"]
    dq = (built.out_dir / "dq-report.html").read_text(encoding="utf-8")
    assert "SPEC_UNPARSED" in dq and "nextdata/spec.py:12: placeholder in the source" in dq
    warnings = [d for d in built.snapshot["dataQuality"] if d["severity"] == "warning"]
    assert any(want in d["message"] and d["rule"] == "SPEC_UNPARSED" for d in warnings)


# --- dp approve signs off the build the reviewer saw (AT-STATE-05/06) -------------------------------------------

DRAFT_APP = '<!doctype html><html><body><p id="app">app build A, reviewed</p><script type="application/json" id="snapshot">{}</script><p>after</p></body></html>'
NEWER_APP = '<!doctype html><html><body><p id="app">APP-BUILD-B-UNREVIEWED</p><script type="application/json" id="snapshot">{}</script></body></html>'
SNAP = re.compile(r'<script type="application/json" id="snapshot">(.*?)</script>', re.DOTALL)


def test_qa_state_07_approve_keeps_the_draft_build_when_a_newer_template_exists(tmp_path, inbox_copy, regs):
    template = tmp_path / "template.html"
    template.write_text(DRAFT_APP, encoding="utf-8")
    assert run_build(inbox_copy, WEEK, tmp_path / "out", tmp_path / "state", regs=regs, template_path=template).built
    html = tmp_path / "out" / WEEK / "index.html"
    draft = html.read_text(encoding="utf-8")
    template.write_text(NEWER_APP, encoding="utf-8")  # npm run build finished with new app code after the review
    run_approve(WEEK, "Program lead", tmp_path / "out", tmp_path / "state", None, template_path=template)
    text = html.read_text(encoding="utf-8")
    assert "app build A, reviewed" in text and "APP-BUILD-B-UNREVIEWED" not in text
    # Only the snapshot block changed, and it is exactly snapshot.json.
    assert SNAP.sub("", text) == SNAP.sub("", draft)
    inner = json.loads(SNAP.search(text).group(1).replace("<\\/", "</"))
    assert inner == json.loads((tmp_path / "out" / WEEK / "snapshot.json").read_text(encoding="utf-8"))
    assert inner["signOff"]["status"] == "approved"
    # A second approval is refused and leaves the signed-off file alone.
    with pytest.raises(RuntimeError, match="already approved"):
        run_approve(WEEK, "Someone else", tmp_path / "out", tmp_path / "state", None, template_path=template)
    assert html.read_text(encoding="utf-8") == text


def test_qa_state_08_a_snapshot_with_script_text_survives_approval(tmp_path, inbox_copy, regs):
    """A made-up product name holding "</script>" and the placeholder tag itself: the approved HTML keeps one
    snapshot block, parseable, equal to snapshot.json."""
    import csv

    products = inbox_copy / "products.csv"
    with open(products, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    rows[0]["name"] ='Made Up </script><script type="application/json" id="snapshot">{"x":1}</script>'
    with open(products, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    template = tmp_path / "template.html"
    template.write_text(DRAFT_APP, encoding="utf-8")
    res = run_build(inbox_copy, WEEK, tmp_path / "out", tmp_path / "state", regs=regs, template_path=template)
    assert res.built, [i.message for i in res.check.blockers]
    run_approve(WEEK, "Program lead", tmp_path / "out", tmp_path / "state", None, template_path=template)
    text = (tmp_path / "out" / WEEK / "index.html").read_text(encoding="utf-8")
    assert len(SNAP.findall(text)) == 1 and "<p>after</p>" in text
    inner = json.loads(SNAP.search(text).group(1).replace("<\\/", "</"))
    assert inner == json.loads((tmp_path / "out" / WEEK / "snapshot.json").read_text(encoding="utf-8"))


def test_qa_state_09_no_reviewed_html_means_no_signed_off_html_from_another_build(tmp_path, inbox_copy, regs):
    """The draft was built while app/dist was empty (NO_TEMPLATE: no index.html to review). If approve then puts the
    snapshot into whatever template exists now, the signed-off index.html is a build nobody reviewed."""
    res = run_build(inbox_copy, WEEK, tmp_path / "out", tmp_path / "state", regs=regs, template_path=tmp_path / "none")
    assert res.built and not (tmp_path / "out" / WEEK / "index.html").exists()
    template = tmp_path / "template.html"
    template.write_text(NEWER_APP, encoding="utf-8")
    try:
        run_approve(WEEK, "Program lead", tmp_path / "out", tmp_path / "state", None, template_path=template)
    except RuntimeError:
        return  # refusing is right
    html = tmp_path / "out" / WEEK / "index.html"
    assert not html.exists() or "APP-BUILD-B-UNREVIEWED" not in html.read_text(encoding="utf-8"), "approve wrote a signed-off index.html from a template that was not the reviewed draft"

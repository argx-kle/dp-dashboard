"""QA for roadmap 1.7 (the Dependencies view) in the built template, from file:// in Chromium.

Written to fail if a decision is wrong: every link once and the right way round, line styles in the browser, the
summary recount, no overlap at 5 / 50 / 200 products with dense links and cycles (real fonts), the domain filter
(unknown d, picker, reload), product and domain pages against the links, the access table against the pipeline's
GRANT_WITHOUT_INPUT items, edge cases (older snapshot, long names, 200+ links), keyboard, axe, print, phone, header
height, and privacy. Made-up data only: the GitHub fixture, rows this file adds to a copy of it, and invented products.
"""

from __future__ import annotations

import copy
import csv
import json
import random
import re
import shutil
import sys
import time
from pathlib import Path

import pytest

from conftest import FIXTURES, PLATFORM_INBOX, WEEK
from pipeline import ROOT, TEMPLATE_PATH
from pipeline.build import run_build
from test_dashboard import AXE, _axe, _open, _snapshot, browser, github_pack, nogates_pack  # noqa: F401 (fixtures)

pytestmark = pytest.mark.skipif(not TEMPLATE_PATH.exists(), reason="app/dist/template.html not built")

SNAPSHOT_RE = re.compile(r'<script type="application/json" id="snapshot">(.*?)</script>', re.DOTALL)


# --- expectations worked out from snapshot.links / grants directly ---------------------------------------------------


def _expect(snap: dict, d: str | None = None) -> dict:
    excluded = {r["name"] for r in (snap.get("delivery") or {}).get("repos", []) if r.get("excluded")}
    known = {x["id"] for x in snap["domains"]}
    visible = [lk for lk in snap.get("links") or [] if lk["from"] not in excluded and lk["to"] not in excluded]
    dom: dict[str, str] = {}
    for lk in visible:
        if lk.get("fromDomain") in known:
            dom.setdefault(lk["from"], lk["fromDomain"])
        if lk.get("toDomain") in known:
            dom.setdefault(lk["to"], lk["toDomain"])
    dom_of = lambda i: dom.get(i, "unknown")  # noqa: E731
    pairs: dict[tuple, str] = {}
    rank = {"yes": 2, "unknown": 1, "no": 0}
    for lk in visible:
        c = "yes" if lk["crossDomain"] is True else "no" if lk["crossDomain"] is False else "unknown"
        k = (lk["from"], lk["to"])
        if k not in pairs or rank[c] > rank[pairs[k]]:
            pairs[k] = c
    scoped = {k: v for k, v in pairs.items() if not d or d in (dom_of(k[0]), dom_of(k[1]))}
    ends = {e for k in scoped for e in k}
    readers: dict[str, set] = {}
    for f, t in pairs:
        readers.setdefault(f, set()).add(t)
    mine = {e for e in ends if not d or dom_of(e) == d}
    cross = sum(1 for v in scoped.values() if v == "yes")
    return {"pairs": scoped, "ends": ends, "mine": mine, "dom_of": dom_of, "readers": readers, "cross": cross, "share": round(100 * cross / len(scoped)) if scoped else 0}


def _short(i: str) -> str:
    t = re.sub(r"^urn:[^:]+:[^:]+:", "", re.sub(r"^dp-[^-]+-", "", re.sub(r"^edp-[^-]+-dp-", "", i)))
    t = re.sub(r"[_-]+", " ", t).strip() or i
    return t[:1].upper() + t[1:]


def _name(snap: dict, i: str) -> str:
    repo = next((r for r in (snap.get("delivery") or {}).get("repos", []) if r["name"] == i), None)
    p = next((p for p in snap["products"] if (p.get("github") or {}).get("repo") == i), None) or next((p for p in snap["products"] if p["urn"] == i), None)
    if p is None and repo and repo.get("urn"):
        p = next((p for p in snap["products"] if p["urn"] == repo["urn"]), None)
    return p["name"] if p else _short(i)


# --- a copy of the GitHub fixture with made-up extra rows: a cycle, another cross-domain read, tricky grants ----------

EXTRA_INPUTS = [
    # crmsys -> hcp_master -> journey_insights -> pj_app -> crmsys: a cycle through four products
    ["edp-ops-dp-crmsys", "dp-patient-pj-app", "api", "loop", "literal", "dev", "20"],
    # HCP master read by Claims (market access): one more cross-domain link
    ["edp-claims-dp-rx_claims", "dp-hcp-hcp-master", "snowflake", "hcp", "literal", "main", "15"],
]
EXTRA_ACCESS = [
    ["HCP EU", "edp-ops-dp-crmsys", "snowflake", "dev", "DP-TO-DP-ACCESS/Ops/crmsys-eu.yaml"],  # no HCP EU team reads it
    ["HCP", "edp-ops-dp-crmsys", "snowflake_v2", "dev;val", "DP-TO-DP-ACCESS/Ops/crmsys-v2.yaml"],  # HCP reads snowflake, not _v2
    ["ops.lead@example.com", "edp-hcp-dp-hcp_master", "snowflake", "dev", "DP-TO-DP-ACCESS/HCP/x.yaml"],  # an address as team
    ["Patient (EU)", "edp-ops-dp-missing", "api", "prod", "DP-TO-DP-ACCESS/Ops/missing.yaml"],  # not in the extract
    ["claims", "edp-hcp-dp-hcp_master", "snowflake", "dev", "DP-TO-DP-ACCESS/HCP/claims.yaml"],  # declared (rx_claims reads it)
]


def _append(path: Path, rows: list[list[str]]) -> None:
    with open(path, "a", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerows(rows)


def _qa_inbox(base: Path, gates: bool = True, inputs=EXTRA_INPUTS, access=EXTRA_ACCESS) -> Path:
    inbox = base / "inbox"
    shutil.copytree(PLATFORM_INBOX, inbox)
    shutil.copytree(FIXTURES / "github", inbox / "github")
    _append(inbox / "github" / "inputs.csv", inputs)
    _append(inbox / "github" / "access.csv", access)
    if not gates:
        events = inbox / "gate_events.csv"
        events.write_text(events.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")
    return inbox


@pytest.fixture(scope="module")
def qa_pack(tmp_path_factory, regs) -> Path:
    base = tmp_path_factory.mktemp("deps-qa-pack")
    res = run_build(_qa_inbox(base), WEEK, base / "out", base / "state", regs=regs)
    assert res.built
    return base


@pytest.fixture(scope="module")
def qa_nogates_pack(tmp_path_factory, regs) -> Path:
    base = tmp_path_factory.mktemp("deps-qa-nogates")
    res = run_build(_qa_inbox(base, gates=False), WEEK, base / "out", base / "state", regs=regs)
    assert res.built
    return base


# --- made-up snapshots injected into the template ----------------------------------------------------------------


def _showcase() -> dict:
    return json.loads((ROOT / "tests" / "fixtures" / "showcase" / "2026-W47.json").read_text(encoding="utf-8"))


def _dep_snapshot(n: int, fan_in: int = 5, back: float = 0.15, cross: float = 0.5, seed: int = 1, gates: bool = True, name=None, ghosts: int = 3) -> dict:
    """The showcase week with n made-up products (no repository; links between URNs) over its first eight domains."""
    r = random.Random(seed)
    s = _showcase()
    tpl = s["products"][0]
    doms = [d["id"] for d in s["domains"]][:8]
    products = []
    for i in range(n):
        p = copy.deepcopy(tpl)
        p.update(urn=f"urn:dp:qa:{i}", name=name(i) if name else f"QA product {i}", domain=doms[i % len(doms)], flags=[], github=None)
        if not gates:
            p["gates"] = []
        products.append(p)
    links = []

    def add(a, b, source, port=None):
        pa, pb = products[a], products[b]
        lk = {"from": pa["urn"], "to": pb["urn"], "source": source, "crossDomain": pa["domain"] != pb["domain"], "fromDomain": pa["domain"], "toDomain": pb["domain"]}
        if port:
            lk["port"] = port
        links.append(lk)

    for i in range(1, n):
        k = min(i, 1 + int(r.random() * fan_in))
        picks: set[int] = set()
        while len(picks) < k:
            j = int(r.random() * i)
            if r.random() > cross:
                same = [x for x in range(i) if products[x]["domain"] == products[i]["domain"]]
                if same:
                    j = same[int(r.random() * len(same))]
            picks.add(j)
        for j in sorted(picks):
            add(j, i, "register")
            if r.random() < 0.3:
                add(j, i, "spec", "snowflake")
        if back and r.random() < back:
            add(i, int(r.random() * i), "spec", "api")
    for g in range(ghosts if n else 0):
        t = products[(g * 7) % n]
        links.append({"from": f"dp-qa-ghost-{g}", "to": t["urn"], "source": "spec", "port": "files", "crossDomain": None, "toDomain": t["domain"]})
    s["products"] = products
    s["links"] = links
    s["grants"] = []
    return s


@pytest.fixture(scope="module")
def dep_pages(tmp_path_factory):
    from pipeline.inject import inject

    base = tmp_path_factory.mktemp("deps-qa-pages")
    tpl = TEMPLATE_PATH.read_text(encoding="utf-8")
    cache: dict = {}

    def get(key: str, make):
        if key not in cache:
            snap = make()
            path = base / f"{key}.html"
            path.write_text(inject(tpl, json.dumps(snap)), encoding="utf-8")
            cache[key] = (path, snap)
        return cache[key]

    return get


def _page(browser, path: Path, route: str, width=1400, height=900):
    ctx = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.goto(path.as_uri() + route)
    pg.wait_for_selector("main [data-testid]")
    return ctx, pg, errors


GEOMETRY = """() => {
  const box = (e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  const nodes = [...document.querySelectorAll('[data-testid=dep-node]')].map((n) => ({
    id: n.dataset.id, domain: n.dataset.domain, r: box(n.querySelector('rect')), t: box(n.querySelectorAll('text')[0]), m: box(n.querySelectorAll('text')[1]) }));
  const lanes = [...document.querySelectorAll('[data-testid=dep-lane]')].map((l) => ({ domain: l.dataset.domain, r: box(l.querySelector('rect')), t: box(l.querySelector('text')) }));
  const edges = [...document.querySelectorAll('[data-testid=dep-edge]')].map((p) => {
    const m = p.getScreenCTM(); const len = p.getTotalLength();
    const a = p.getPointAtLength(0).matrixTransform(m); const b = p.getPointAtLength(len).matrixTransform(m);
    const cs = getComputedStyle(p);
    return { from: p.dataset.from, to: p.dataset.to, cross: p.dataset.cross, a: [a.x, a.y], b: [b.x, b.y], stroke: cs.stroke, w: parseFloat(p.getAttribute('stroke-width')), dash: p.getAttribute('stroke-dasharray'), marker: p.getAttribute('marker-end') };
  });
  const svg = box(document.querySelector('[data-testid=dep-map] svg'));
  return { nodes, lanes, edges, svg };
}"""


def _assert_geometry(g: dict) -> None:
    nodes = g["nodes"]
    assert nodes
    for i, a in enumerate(nodes):
        for b in nodes[i + 1 :]:
            ra, rb = a["r"], b["r"]
            assert ra[2] <= rb[0] + 0.5 or rb[2] <= ra[0] + 0.5 or ra[3] <= rb[1] + 0.5 or rb[3] <= ra[1] + 0.5, ("boxes overlap", a["id"], b["id"])
    lanes = {lane["domain"]: lane for lane in g["lanes"]}
    order = [lane["r"] for lane in g["lanes"]]
    for up, down in zip(order, order[1:]):
        assert up[3] <= down[1] + 0.5, ("lanes overlap", up, down)
    for n in nodes:
        lane = lanes[n["domain"]]["r"]
        assert lane[1] - 0.5 <= n["r"][1] and n["r"][3] <= lane[3] + 0.5, ("box outside its domain lane", n["id"])
        # Real fonts: the cut name and the "reads n · read by m" line stay inside the box.
        assert n["t"][2] <= n["r"][2] + 0.5, ("name runs out of its box", n["id"], n["t"], n["r"])
        assert n["m"][2] <= n["r"][2] + 0.5, ("meta line runs out of its box", n["id"])
    for lane in g["lanes"]:
        assert lane["t"][2] <= g["svg"][2] + 0.5, ("lane label cut by the drawing", lane["domain"])
    by_id = {n["id"]: n for n in nodes}
    for e in g["edges"]:
        a, b = by_id[e["from"]]["r"], by_id[e["to"]]["r"]
        # Drawn from the producer's right side into the consumer's left side (arrowhead room 7 px).
        assert abs(e["a"][0] - a[2]) < 1 and a[1] - 0.5 <= e["a"][1] <= a[3] + 0.5, ("does not start at the producer", e)
        assert abs(e["b"][0] - (b[0] - 7)) < 1 and b[1] - 0.5 <= e["b"][1] <= b[3] + 0.5, ("does not end at the consumer", e)
        assert e["marker"] == f"url(#dep-arrow-{e['cross']})"


STYLE = {"yes": ("rgb(116, 203, 229)", 3.2, None), "no": (None, 1.5, None), "unknown": (None, 2.0, "0.5 5")}


def _assert_styles(edges: list[dict]) -> None:
    for e in edges:
        stroke, w, dash = STYLE[e["cross"]]
        if stroke:
            assert e["stroke"] == stroke, e
        assert e["w"] == w and e["dash"] == dash, e
    strokes = {c: {e["stroke"] for e in edges if e["cross"] == c} for c in ("yes", "no", "unknown")}
    present = [c for c in strokes if strokes[c]]
    for i, c in enumerate(present):
        for o in present[i + 1 :]:
            assert not strokes[c] & strokes[o], ("two link kinds share a colour", c, o, strokes)


# =====================================================================================================================
# AC1 links match the snapshot
# =====================================================================================================================


@pytest.mark.parametrize("mode", ["gates", "nogates"])
@pytest.mark.parametrize("d", [None, "hcp", "patient"])
def test_qa_deps_01_every_link_once_right_way_round_with_its_style(request, browser, mode, d):
    pack_dir = request.getfixturevalue("qa_pack" if mode == "gates" else "qa_nogates_pack")
    snap = _snapshot(pack_dir)
    x = _expect(snap, d)
    ctx, pg, errors = _open(browser, pack_dir, "#/dependencies" + (f"?d={d}" if d else ""))
    pg.wait_for_selector("[data-testid=dep-edge]", state="attached")
    g = pg.evaluate(GEOMETRY)
    drawn = [(e["from"], e["to"]) for e in g["edges"]]
    assert sorted(drawn) == sorted(x["pairs"]) and len(set(drawn)) == len(drawn)
    assert {(e["from"], e["to"]): e["cross"] for e in g["edges"]} == x["pairs"]
    assert {n["id"] for n in g["nodes"]} == x["ends"]
    _assert_geometry(g)
    _assert_styles(g["edges"])
    legend = pg.inner_text("[data-testid=dep-legend]")
    for c, word in (("yes", "Crosses domains"), ("no", "Same domain"), ("unknown", "Domain not known")):
        if c in x["pairs"].values():
            assert word in legend, (c, legend)
    # Table: consumer in "Product", producer in "Reads from", one row per pair.
    pg.click("[data-testid=dep-view-table]")
    rows = pg.eval_on_selector_all("[data-testid=dep-row]", "rs => rs.map(r => [...r.querySelectorAll('td')].slice(0, 2).map(td => td.querySelector('a, span').textContent))")
    assert sorted(map(tuple, rows)) == sorted((_name(snap, t), _name(snap, f)) for f, t in x["pairs"])
    # Summary: a recount from the links.
    fig = lambda t: pg.inner_text(f"[data-testid={t}] .text-figure").strip()  # noqa: E731
    assert fig("dep-connected") == str(len(x["mine"]))
    assert fig("dep-links") == str(len(x["pairs"]))
    assert fig("dep-cross") == str(x["cross"])
    assert f"{x['share']}% of links cross a domain boundary" in pg.inner_text("[data-testid=dep-cross]")
    top = sorted(((len(x["readers"].get(i, ())), _name(snap, i)) for i in x["mine"] if x["readers"].get(i)), key=lambda t: (-t[0], t[1].lower()))[:3]
    shown = pg.eval_on_selector_all("[data-testid=dep-most-read] li", "ls => ls.map(l => [l.firstElementChild.textContent, Number(l.lastElementChild.textContent)])")
    assert [(n, k) for n, k in shown] == [(name, k) for k, name in top]
    assert errors == [], errors
    ctx.close()


# =====================================================================================================================
# AC2 layout
# =====================================================================================================================


@pytest.mark.parametrize("mode", ["gates", "platform"])
@pytest.mark.parametrize("n,fan_in", [(5, 3), (50, 6), (200, 8)])
def test_qa_deps_02_no_overlap_dense_links_and_cycles(browser, dep_pages, n, fan_in, mode):
    path, snap = dep_pages(f"dense-{n}-{mode}", lambda: _dep_snapshot(n, fan_in=fan_in, gates=mode == "gates", seed=n))
    x = _expect(snap)
    t0 = time.perf_counter()
    ctx, pg, errors = _page(browser, path, "#/dependencies")
    pg.wait_for_selector("[data-testid=dep-edge]", state="attached")
    elapsed = time.perf_counter() - t0
    g = pg.evaluate(GEOMETRY)
    assert len(g["nodes"]) == len(x["ends"]) and len(g["edges"]) == len(x["pairs"])
    _assert_geometry(g)
    _assert_styles(g["edges"])
    assert elapsed < 5, f"{n} products drew in {elapsed:.1f}s"
    first = pg.eval_on_selector("[data-testid=dep-map] svg", "e => e.outerHTML")
    pg.reload()
    pg.wait_for_selector("[data-testid=dep-edge]", state="attached")
    assert pg.eval_on_selector("[data-testid=dep-map] svg", "e => e.outerHTML") == first, "same week, same picture"
    assert errors == [], errors
    ctx.close()


# =====================================================================================================================
# AC3 domain filter
# =====================================================================================================================


def test_qa_deps_03_unknown_d_is_ignored(browser, qa_pack):
    x = _expect(_snapshot(qa_pack))
    ctx, pg, errors = _open(browser, qa_pack, "#/dependencies?d=no-such-domain")
    pg.wait_for_selector("[data-testid=dep-edge]", state="attached")
    assert pg.locator("[data-testid=scope-tag]").count() == 0
    assert pg.locator("[data-testid=dep-edge]").count() == len(x["pairs"])
    assert pg.locator("[data-testid=dep-node][data-outside=true]").count() == 0
    assert pg.eval_on_selector("[data-testid=domain-picker]", "e => e.value") == ""
    assert errors == [], errors
    ctx.close()


def test_qa_deps_03b_picker_on_the_map_then_reload_then_clear(browser, qa_pack):
    snap = _snapshot(qa_pack)
    ctx, pg, errors = _open(browser, qa_pack, "#/dependencies")
    pg.wait_for_selector("[data-testid=dep-edge]", state="attached")
    pg.select_option("[data-testid=domain-picker]", "patient")
    pg.wait_for_selector("[data-testid=scope-tag]")
    x = _expect(snap, "patient")
    for _ in range(2):
        assert "d=patient" in pg.url
        assert pg.inner_text("[data-testid=scope-tag]").strip() == "Domain: Patient, with the products it links to in other domains"
        edges = pg.eval_on_selector_all("[data-testid=dep-edge]", "es => es.map(e => [e.dataset.from, e.dataset.to])")
        assert sorted(map(tuple, edges)) == sorted(x["pairs"])
        outside = pg.eval_on_selector_all("[data-testid=dep-node][data-outside=true]", "ns => ns.map(n => [n.dataset.id, n.getAttribute('aria-label')])")
        assert sorted(i for i, _ in outside) == sorted(e for e in x["ends"] if x["dom_of"](e) != "patient")
        assert all("(other domain)" in label for _, label in outside)
        assert pg.get_attribute("[data-testid=dep-lane] >> nth=0", "data-domain") == "patient"
        pg.reload()
        pg.wait_for_selector("[data-testid=dep-edge]", state="attached")
    pg.click("[data-testid=domain-clear]")
    pg.wait_for_function("!location.hash.includes('d=')")
    assert pg.locator("[data-testid=dep-edge]").count() == len(_expect(snap)["pairs"])
    assert pg.locator("[data-testid=scope-tag]").count() == 0
    assert errors == [], errors
    ctx.close()


def test_qa_deps_03c_links_keep_the_domain_from_map_and_product_page(browser, qa_pack):
    ctx, pg, errors = _open(browser, qa_pack, "#/products/nxd:dp-hcp-hcp-master?d=hcp")
    pg.wait_for_selector("[data-testid=product-links-map]")
    assert "d=hcp" in pg.get_attribute("[data-testid=product-links-map]", "href")
    for a in pg.eval_on_selector_all("[data-testid=product-links] a", "as => as.map(a => a.getAttribute('href'))"):
        assert "d=hcp" in a, a
    pg.click("[data-testid=product-links-map]")
    pg.wait_for_selector("[data-testid=dep-edge]", state="attached")
    for h in pg.eval_on_selector_all("[data-testid=dependencies-view] a[href^='#/products']", "as => as.map(a => a.getAttribute('href'))"):
        assert "d=hcp" in h, h
    assert errors == [], errors
    ctx.close()


# =====================================================================================================================
# AC4 product and domain pages
# =====================================================================================================================


@pytest.mark.parametrize("mode", ["gates", "nogates"])
def test_qa_deps_04_product_and_domain_pages_equal_the_links(request, browser, mode):
    pack_dir = request.getfixturevalue("qa_pack" if mode == "gates" else "qa_nogates_pack")
    snap = _snapshot(pack_dir)
    x = _expect(snap)
    repos = {r["name"]: r for r in snap["delivery"]["repos"]}

    def urn(i):
        p = next((p for p in snap["products"] if (p.get("github") or {}).get("repo") == i), None) or next((p for p in snap["products"] if p["urn"] == i), None)
        return p["urn"] if p else (repos.get(i) or {}).get("urn")

    ctx, pg, errors = _open(browser, pack_dir, "#/")
    checked = 0
    for p in snap["products"]:
        ids = {e for k in x["pairs"] for e in k if urn(e) == p["urn"]}
        reads = sorted({_name(snap, f) for f, t in x["pairs"] if t in ids and f not in ids}, key=str.lower)
        read_by = sorted({_name(snap, t) for f, t in x["pairs"] if f in ids and t not in ids}, key=str.lower)
        pg.goto(pg.url.split("#")[0] + f"#/products/{p['urn']}")
        pg.wait_for_selector("[data-testid=product-links]")
        got = lambda t: pg.eval_on_selector_all(f"[data-testid={t}] li", "ls => ls.map(l => l.firstElementChild.textContent)")  # noqa: E731
        assert sorted(got("product-reads"), key=str.lower) == reads, p["urn"]
        assert sorted(got("product-read-by"), key=str.lower) == read_by, p["urn"]
        checked += bool(reads or read_by)
    assert checked >= 5
    for d in snap["domains"]:
        want_in = sum(1 for (f, t), c in x["pairs"].items() if c == "yes" and x["dom_of"](t) == d["id"])
        want_out = sum(1 for (f, t), c in x["pairs"].items() if c == "yes" and x["dom_of"](f) == d["id"])
        pg.goto(pg.url.split("#")[0] + f"#/domain/{d['id']}")
        pg.wait_for_selector("[data-testid=domain-view]")
        assert (pg.get_attribute("[data-testid=domain-cross]", "data-in"), pg.get_attribute("[data-testid=domain-cross]", "data-out")) == (str(want_in), str(want_out)), d["id"]
    assert errors == [], errors
    ctx.close()


# =====================================================================================================================
# AC5 approved access
# =====================================================================================================================


def test_qa_deps_05_access_table_equals_grants_and_the_pipeline_verdict(browser, qa_pack):
    snap = _snapshot(qa_pack)
    gwi = [d["message"] for d in snap["dataQuality"] if d["rule"] == "GRANT_WITHOUT_INPUT"]
    prefix = lambda g: f"Team {g['team']} may read {g['product']} (port {g['port']};"  # noqa: E731
    # Every pipeline item names exactly one grant (no prefix of one grant is the start of another's message).
    for m in gwi:
        assert len([g for g in snap["grants"] if m.startswith(prefix(g))]) == 1, m
    flagged = {(g["team"], g["product"], g["port"]) for g in snap["grants"] if any(m.startswith(prefix(g)) for m in gwi)}
    assert len(flagged) == len(gwi)
    # The made-up rows: which ones the pipeline must flag (worked out by hand from inputs.csv).
    assert flagged == {
        ("claims", "edp-ops-dp-orphan_feed", "snowflake"),
        ("HCP EU", "edp-ops-dp-crmsys", "snowflake"),
        ("HCP", "edp-ops-dp-crmsys", "snowflake_v2"),
        # ("ops.lead@example.com" as team, edp-hcp-dp-hcp_master, snowflake): since ccbbf5b (1.3 data) a grant row naming
        # a person is dropped by the pipeline (LINK_NAME_REJECTED), so it is neither a grant nor a GRANT_WITHOUT_INPUT item.
        ("Patient (EU)", "edp-ops-dp-missing", "api"),
    }
    ctx, pg, errors = _open(browser, qa_pack, "#/dependencies")
    pg.wait_for_selector("[data-testid=dep-grant-row]")
    rows = pg.eval_on_selector_all(
        "[data-testid=dep-grant-row]",
        "rs => rs.map(r => { const td = [...r.querySelectorAll('td')]; return [td[0].textContent, td[1].querySelector('a, span').getAttribute('title'), td[2].textContent, td[3].textContent, td[4].textContent, r.dataset.declared]; })",
    )
    assert sorted((t, p, port, envs) for t, p, port, envs, _, _ in rows) == sorted((g["team"], g["product"], g["port"], ", ".join(g["environments"]) or "none") for g in snap["grants"])
    for t, p, port, _, text, declared in rows:
        no = (t, p, port) in flagged
        assert declared == ("false" if no else "true"), (t, p, port)
        assert text == ("No declared read yet" if no else "Yes"), (t, p, port)
    assert errors == [], errors
    ctx.close()


# =====================================================================================================================
# AC6 edge cases
# =====================================================================================================================


def test_qa_deps_06_older_snapshot_without_links_or_grants(browser, dep_pages, github_pack):
    def make():
        s = _snapshot(github_pack)
        s.pop("links", None)
        s.pop("grants", None)
        return s

    path, _ = dep_pages("older", make)
    ctx, pg, errors = _page(browser, path, "#/dependencies")
    assert pg.wait_for_selector("[data-testid=dep-empty]").is_visible()
    assert pg.locator("[data-testid=dep-grants]").count() == 0
    pg.goto(path.as_uri() + "#/products/nxd:dp-hcp-hcp-master")
    pg.wait_for_selector("[data-testid=product-view]")
    assert pg.locator("[data-testid=product-links]").count() == 0
    assert "Built on" in pg.inner_text("[data-testid=product-view]")
    pg.goto(path.as_uri() + "#/domain/hcp")
    pg.wait_for_selector("[data-testid=domain-view]")
    assert pg.locator("[data-testid=domain-cross]").count() == 0
    assert errors == [], errors
    ctx.close()


def test_qa_deps_06b_long_names_stay_in_their_boxes(browser, dep_pages):
    long = lambda i: f"Quarterly harmonised {i} " + "cross-border specialty pharmacy dispensing " * 4 + "WWWWMMMM"  # noqa: E731
    path, snap = dep_pages("long", lambda: _dep_snapshot(14, fan_in=2, name=long, ghosts=0))
    for width in (1400, 390):
        ctx, pg, errors = _page(browser, path, "#/dependencies", width=width)
        if width < 640:
            pg.click("[data-testid=dep-view-map]")
        pg.wait_for_selector("[data-testid=dep-edge]", state="attached")
        g = pg.evaluate(GEOMETRY)
        _assert_geometry(g)
        assert pg.evaluate("document.documentElement.scrollWidth") <= width, "the page does not scroll sideways"
        pg.click("[data-testid=dep-view-table]")
        assert long(0) in pg.inner_text("[data-testid=dep-table]")
        assert pg.evaluate("document.documentElement.scrollWidth") <= width
        assert errors == [], errors
        ctx.close()


def test_qa_deps_06c_more_than_200_links(browser, dep_pages):
    path, snap = dep_pages("dense-120", lambda: _dep_snapshot(120, fan_in=6, seed=4))
    x = _expect(snap)
    assert len(x["pairs"]) > 200
    t0 = time.perf_counter()
    ctx, pg, errors = _page(browser, path, "#/dependencies")
    pg.wait_for_selector("[data-testid=dep-edge]", state="attached")
    assert time.perf_counter() - t0 < 5
    assert pg.locator("[data-testid=dep-edge]").count() == len(x["pairs"])
    assert pg.get_attribute("[data-testid=dep-table]", "data-count") == str(len(x["pairs"]))
    # Hover a busy node: its links light, the rest dim, within a frame or two.
    busiest = max(x["readers"], key=lambda i: len(x["readers"][i]))
    pg.hover(f"[data-testid=dep-node][data-id='{busiest}']")
    lit = pg.eval_on_selector_all("[data-testid=dep-edge][data-lit=true]", "es => es.length")
    assert lit == sum(1 for f, t in x["pairs"] if busiest in (f, t))
    assert errors == [], errors
    ctx.close()


# =====================================================================================================================
# AC7 accessibility and display
# =====================================================================================================================


def test_qa_deps_07_tab_reaches_every_box_in_reading_order_and_enter_opens(browser, qa_pack):
    ctx, pg, errors = _open(browser, qa_pack, "#/dependencies")
    pg.wait_for_selector("[data-testid=dep-node]")
    total = pg.locator("[data-testid=dep-node]").count()
    pg.focus("[data-testid=dep-view-map]")
    seen = []
    for _ in range(total + 40):
        pg.keyboard.press("Tab")
        info = pg.evaluate("() => { const a = document.activeElement; return a && a.dataset.testid === 'dep-node' ? [a.dataset.id, a.getBoundingClientRect().top, a.getBoundingClientRect().left] : null }")
        if info:
            seen.append(info)
        elif seen:
            break
    assert len(seen) == total and len({s[0] for s in seen}) == total, seen
    lanes = pg.eval_on_selector_all("[data-testid=dep-lane]", "ls => ls.map(l => l.querySelector('rect').getBoundingClientRect().top)")
    lane_of = lambda top: max(i for i, t in enumerate(lanes) if t <= top + 0.5)  # noqa: E731
    keys = [(lane_of(t), left, t) for _, t, left in seen]
    assert keys == sorted(keys), "Tab goes lane by lane, left to right, top to bottom"
    # Enter on a box without a product does nothing; on a product it opens the product page.
    other = pg.locator("[data-testid=dep-node][tabindex='0']").first
    other.focus()
    url = pg.url
    pg.keyboard.press("Enter")
    pg.wait_for_timeout(200)
    assert pg.url == url
    pg.focus("a[data-testid=dep-node] >> nth=0")
    pg.keyboard.press("Enter")
    pg.wait_for_selector("[data-testid=product-view]")
    assert errors == [], errors
    ctx.close()


@pytest.mark.skipif(not AXE.exists(), reason="axe-core not installed in app/node_modules")
@pytest.mark.parametrize("which", ["qa", "dense-200", "long", "qa-d-patient"])
def test_qa_deps_07b_axe(browser, dep_pages, qa_pack, which):
    if which.startswith("qa"):
        ctx, pg, errors = _open(browser, qa_pack, "#/dependencies" + ("?d=patient" if which == "qa-d-patient" else ""))
    elif which == "long":
        path, _ = dep_pages("long", lambda: _dep_snapshot(14, fan_in=2, name=lambda i: f"Quarterly harmonised {i} " + "cross-border specialty pharmacy dispensing " * 4, ghosts=0))
        ctx, pg, errors = _page(browser, path, "#/dependencies")
    else:
        path, _ = dep_pages("dense-200-gates", lambda: _dep_snapshot(200, fan_in=8, gates=True, seed=200))
        ctx, pg, errors = _page(browser, path, "#/dependencies")
    pg.wait_for_selector("[data-testid=dep-edge]", state="attached")
    _axe(pg)
    pg.click("[data-testid=dep-view-table]")
    _axe(pg)
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("which", ["qa", "dense-120"])
def test_qa_deps_07c_print_shows_the_table_not_the_map(browser, dep_pages, qa_pack, which):
    if which == "qa":
        ctx, pg, errors = _open(browser, qa_pack, "#/dependencies")
        n = len(_expect(_snapshot(qa_pack))["pairs"])
    else:
        path, snap = dep_pages("dense-120", lambda: _dep_snapshot(120, fan_in=6, seed=4))
        ctx, pg, errors = _page(browser, path, "#/dependencies")
        n = len(_expect(snap)["pairs"])
    pg.wait_for_selector("[data-testid=dep-edge]", state="attached")
    pg.emulate_media(media="print")
    assert not pg.is_visible("[data-testid=dep-map]")
    assert pg.is_visible("[data-testid=dep-table]")
    assert pg.locator("[data-testid=dep-row]:visible").count() == n
    # Also from the Table view chosen on screen.
    pg.emulate_media(media="screen")
    pg.click("[data-testid=dep-view-table]")
    pg.emulate_media(media="print")
    assert pg.is_visible("[data-testid=dep-table]")
    assert errors == [], errors
    ctx.close()


def test_qa_deps_07d_phone_opens_on_the_table(browser, qa_pack):
    ctx, pg, errors = _open(browser, qa_pack, "#/dependencies", width=390, height=844)
    assert pg.is_visible("[data-testid=dep-table]")
    assert not pg.is_visible("[data-testid=dep-map]")
    assert pg.get_attribute("[data-testid=dep-view-table]", "aria-checked") == "true"
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("width", [640, 768, 1024, 1280, 1440, 1920])
def test_qa_deps_07e_header_height_same_as_the_overview(browser, qa_pack, width):
    heights = {}
    for route in ["#/", "#/dependencies", "#/dependencies?d=hcp", "#/dependencies?d=unknown", "#/dependencies?d=market-access"]:
        ctx, pg, errors = _open(browser, qa_pack, route, width=width, height=900)
        heights[route] = pg.eval_on_selector("header", "e => e.getBoundingClientRect().height")
        assert errors == [], errors
        ctx.close()
    base = heights["#/"]
    assert all(abs(h - base) <= 0.5 for h in heights.values()), heights


# =====================================================================================================================
# AC9 privacy
# =====================================================================================================================

PEOPLE_DOM = """() => {
  const out = [document.body.innerText];
  for (const e of document.querySelectorAll('*')) for (const a of e.attributes) if (a.name !== 'style' && a.name !== 'class' && a.name !== 'd') out.push(a.value);
  for (const t of document.querySelectorAll('title')) out.push(t.textContent);
  return out.join('\\n');
}"""


def _assert_no_people(browser, html: Path, routes: list[str]) -> None:
    text = html.read_text(encoding="utf-8")
    m = SNAPSHOT_RE.search(text)
    assert m
    embedded = m.group(1)
    # Since ccbbf5b (1.3 data, user decision 2026-11-23) a product owner's work email may stand in its owner field
    # (ProductRow.dpo; pipeline/privacy.py allows exactly those). Any other email, @ or login still fails.
    owners = {p["dpo"] for p in json.loads(embedded).get("products", []) if "@" in (p.get("dpo") or "")}
    for o in owners:
        embedded = embedded.replace(json.dumps(o)[1:-1], "")
    assert "@" not in embedded and "argx-" not in embedded.lower(), re.findall(r".{40}(?:@|argx-).{40}", embedded, re.IGNORECASE)[:5]
    tpl = TEMPLATE_PATH.read_text(encoding="utf-8")
    rest, tpl_rest = SNAPSHOT_RE.sub("", text), SNAPSHOT_RE.sub("", tpl)
    assert rest.count("@") == tpl_rest.count("@"), "an @ outside the template's own CSS"
    for route in routes:
        ctx, pg, errors = _page(browser, html, route)
        if route.startswith("#/dependencies"):
            pg.wait_for_selector("[data-testid=dependencies-view]")
            dom = pg.evaluate(PEOPLE_DOM)
            if pg.locator("[data-testid=dep-view-table]").count():
                pg.click("[data-testid=dep-view-table]")
                dom += pg.evaluate(PEOPLE_DOM)
        else:
            dom = pg.evaluate(PEOPLE_DOM)
        for o in owners:
            dom = dom.replace(o, "")
        assert "@" not in dom and "argx-" not in dom.lower(), (route, re.findall(r".{30}(?:@|argx-).{30}", dom, re.IGNORECASE)[:5])
        assert errors == [], errors
        ctx.close()


def _fetch_from_specs(dest: Path) -> None:
    """dp fetch-github against the stub GitHub of tests/acceptance/test_dependencies.py, which serves the made-up specs
    in tests/fixtures/github-specs (emails and a login in them on purpose)."""
    sys.path.insert(0, str(ROOT / "tests" / "acceptance"))
    try:
        import test_dependencies as td  # noqa: PLC0415
    finally:
        sys.path.pop(0)
    from pipeline.github_fetch import GitHub, ReadOnlySession, write_tables

    session = ReadOnlySession(td.API + "/graphql")
    session.mount(td.API, td.SpecStub())
    result = GitHub("t0ken", td.ORG, session=session, api=td.API, sleep=lambda s: None).fetch("-dp-", workers=1, access_repo=td.ACCESS_REPO)
    write_tables(result.tables, dest)


def test_qa_deps_09_no_people_from_specs_with_emails_and_logins(browser, tmp_path, regs):
    inbox = tmp_path / "inbox"
    shutil.copytree(PLATFORM_INBOX, inbox)
    shutil.copytree(FIXTURES / "github", inbox / "github")  # deployments etc.; the spec tables are overwritten below
    _fetch_from_specs(inbox / "github")
    res = run_build(inbox, WEEK, tmp_path / "out", tmp_path / "state", regs=regs)
    assert res.built and res.snapshot.get("links")
    html = tmp_path / "out" / WEEK / "index.html"
    _assert_no_people(browser, html, ["#/dependencies", "#/dependencies?d=hcp", "#/products/nxd:dp-ops-crmsys", "#/products/nxd:dp-hcp-hcp-master", "#/domain/hcp", "#/delivery"])


def test_qa_deps_09b_no_people_from_the_qa_rows(browser, qa_pack):
    """access.csv here has a team written as an email address (rows this file adds)."""
    _assert_no_people(browser, qa_pack / "out" / WEEK / "index.html", ["#/dependencies", "#/products/nxd:dp-hcp-hcp-master"])


def test_qa_deps_09c_showcase(browser, tmp_path):
    res = run_build(ROOT / "tests" / "fixtures" / "inbox-showcase", "2026-W47", tmp_path / "out", tmp_path / "state")
    assert res.built
    _assert_no_people(browser, tmp_path / "out" / "2026-W47" / "index.html", ["#/dependencies", "#/dependencies?d=hcp", "#/domain/hcp"])


def test_qa_deps_09d_a_hand_edited_or_older_extract_never_shows_a_login(browser, tmp_path, regs):
    """The fetch refuses a producer name with a login or @ (spec_inputs.py), but the build reads inputs.csv as it is.
    The issue messages are scrubbed "even from an older extract" (links.py); the link ends must be too."""
    inbox = _qa_inbox(tmp_path, inputs=[["edp-patient-dp-pj_app", "argx-jdoe-scratch", "api", "x", "literal", "main", "30"], ["edp-patient-dp-pj_app", "feed@example.com", "api", "y", "literal", "main", "31"]], access=[])
    res = run_build(inbox, WEEK, tmp_path / "out", tmp_path / "state", regs=regs)
    assert res.built
    _assert_no_people(browser, tmp_path / "out" / WEEK / "index.html", ["#/dependencies"])

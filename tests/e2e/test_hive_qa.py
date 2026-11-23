"""QA for roadmap 1.5 (hive) and 1.10 (product types per domain) in the built template, from file:// in Chromium.

Written to fail if a decision is wrong: the cap and its sample, "+N more", the label counts, the 80 % naming rule
at 12 px, one screen at 5 / 60 / 150 / 500 products in both modes, keyboard, the Table equivalent, print, axe, the
product-type line, the domain filter and the gates-mode 1536 px breakpoint. Made-up snapshots only (the showcase week
with invented products, built by test_dashboard._hive_snapshot).
"""

from __future__ import annotations

import copy
import json
import re
from collections import Counter

import pytest

from pipeline import TEMPLATE_PATH
from test_dashboard import AXE, _assert_hive_geometry, _axe, _hive_page, _hive_snapshot, browser  # noqa: F401 (fixture)

pytestmark = pytest.mark.skipif(not TEMPLATE_PATH.exists(), reason="app/dist/template.html not built")

CAP = 12
TYPE_SHORT = {"DPT1": "source", "DPT2": "aggregated", "DPT3": "consumer"}


def _variant(n: int, mode: str, kind: str = "plain") -> dict:
    s = _hive_snapshot(n, mode == "gates")
    if kind in ("flagged", "many-flagged"):
        flag = copy.deepcopy(next(p for p in json.loads(json.dumps(_showcase()))["products"] if p["flags"])["flags"][:1])
        for i, p in enumerate(s["products"]):
            if i % (9 if kind == "flagged" else 2) == 0:
                p["flags"] = copy.deepcopy(flag)
                p["signal"] = "yellow"
        if kind == "many-flagged":
            # The most severe flag on the product its stage's sample drops (flagged ones sampled in name order).
            from collections import Counter as _C

            big = _C(p["domain"] for p in s["products"]).most_common(1)[0][0]
            mine = [p for p in s["products"] if p["domain"] == big and p["flags"]]
            stage = _C(p["lifecycle"] for p in mine).most_common(1)[0][0]
            last = max((p for p in mine if p["lifecycle"] == stage), key=lambda p: p["name"])
            last["signal"] = "red"
    if kind == "unknown-type":
        # A code the registry does not know and many without a type: the third label line gets five parts.
        for i, p in enumerate(s["products"]):
            if p.get("github") and i % 5 == 1:
                p["github"]["classification"] = {"data_product_type": "DPT9"}
    return s


_SHOWCASE: dict = {}


def _showcase() -> dict:
    if not _SHOWCASE:
        from pipeline import ROOT

        _SHOWCASE.update(json.loads((ROOT / "tests" / "fixtures" / "showcase" / "2026-W47.json").read_text(encoding="utf-8")))
    return _SHOWCASE


@pytest.fixture(scope="module")
def qa_pages(tmp_path_factory):
    from pipeline.inject import inject

    base = tmp_path_factory.mktemp("hive-qa")
    tpl = TEMPLATE_PATH.read_text(encoding="utf-8")
    cache: dict = {}

    def get(n: int, mode: str, kind: str = "plain"):
        key = (n, mode, kind)
        if key not in cache:
            snap = _variant(n, mode, kind)
            path = base / f"hive-{n}-{mode}-{kind}.html"
            path.write_text(inject(tpl, json.dumps(snap)), encoding="utf-8")
            cache[key] = (path, snap)
        return cache[key]

    return get


def _top_key(snap: dict, mode: str) -> str:
    if mode == "gates":
        return "Live"
    path = [e["id"] for e in snap["delivery"]["envs"] if e.get("path")]
    return path[-1]


def _stage_key(snap: dict, p: dict, mode: str) -> str:
    if mode == "gates":
        return p["lifecycle"]
    if not p.get("github"):
        return "none"
    path = [e["id"] for e in snap["delivery"]["envs"] if e.get("path")]
    return p["github"]["reached"] if p["github"].get("reached") in path else "repository"


def _by_domain(snap: dict) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for p in snap["products"]:
        out.setdefault(p["domain"], []).append(p)
    return out


def _names(pg) -> list[dict]:
    return pg.evaluate(
        """() => [...document.querySelectorAll('[data-testid=hive-map] [data-testid^=hive-block-]')].map((b) => ({
             id: b.dataset.testid.slice('hive-block-'.length),
             cells: b.querySelectorAll('[data-testid=cluster-bubble]').length,
             named: b.querySelectorAll('[data-testid=cluster-bubble] [data-testid=hex-name]').length,
             cut: [...b.querySelectorAll('[data-testid=cluster-bubble] [data-testid=hex-name]')].filter((t) => t.textContent.includes('…')).length,
             sizes: [...b.querySelectorAll('[data-testid=cluster-bubble] [data-testid=hex-name]')].map((t) => parseFloat(getComputedStyle(t).fontSize)),
           }))"""
    )


# --- One screen, both modes, 5 / 60 / 150 / 500 products --------------------------------------------------------


@pytest.mark.parametrize("viewport", [(1920, 1080), (1366, 768)], ids=["1920", "1366"])
@pytest.mark.parametrize("mode", ["platform", "gates"])
@pytest.mark.parametrize("n,kind", [(5, "plain"), (150, "plain"), (500, "unknown-type")], ids=["5", "150", "500-unknown-type"])
def test_qa_hive_01_one_screen_names_and_cap(browser, qa_pages, n, kind, mode, viewport):
    width, height = viewport
    path, snap = qa_pages(n, mode, kind)
    ctx, pg, errors = _hive_page(browser, path, width, height)
    sec = pg.eval_on_selector("section[aria-labelledby=domains-h]", "e => { const r = e.getBoundingClientRect(); return { top: r.top + scrollY, bottom: r.bottom + scrollY, h: r.height } }")
    header = pg.eval_on_selector("header", "e => e.getBoundingClientRect().height")
    if mode == "platform":
        assert sec["bottom"] <= height, sec
    else:
        assert sec["h"] <= height - header, (sec, header)
    g = _assert_hive_geometry(pg, "[data-testid=hive-map]")
    assert min(c["w"] for c in g["cells"]) >= 23.5
    by = _by_domain(snap)
    for b in _names(pg):
        more = pg.locator(f"[data-testid=hive-block-{b['id']}] [data-testid=hive-more]")
        assert b["cells"] + more.count() <= CAP, b
        assert b["cells"] + (int(more.get_attribute("data-count")) if more.count() else 0) == len(by[b["id"]]), b
        # 80 % rule: a block is named in full or not at all, never below 12 px, at most 20 % cut.
        assert b["named"] in (0, b["cells"]), b
        assert all(sz >= 12 for sz in b["sizes"]), b
        assert b["cut"] <= 0.2 * b["cells"] + 1e-9, b
    assert errors == [], errors
    ctx.close()


# --- The sample, "+N more" and the label counts --------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["platform", "gates"])
def test_qa_hive_02_sample_keeps_the_stage_mix_and_labels_count_everything(browser, qa_pages, mode):
    path, snap = qa_pages(500, mode)
    ctx, pg, errors = _hive_page(browser, path, 1920, 1080)
    by = _by_domain(snap)
    sampled = 0
    for d, items in by.items():
        block = f"[data-testid=hive-block-{d}]"
        shown = Counter(pg.eval_on_selector_all(f"{block} [data-testid=cluster-bubble]", "els => els.map((e) => e.dataset.stage)"))
        truth = Counter(_stage_key(snap, p, mode) for p in items)
        if len(items) > CAP:
            sampled += 1
            assert sum(shown.values()) == CAP - 1
            for st, k in truth.items():
                assert abs(shown.get(st, 0) - k * (CAP - 1) / len(items)) <= 1, (d, st, shown, truth)
        else:
            assert shown == truth
        # Second line: every product, and the top stage over every product.
        top = sum(1 for p in items if _stage_key(snap, p, mode) == _top_key(snap, mode))
        counts = pg.inner_text(f"[data-testid=hive-counts-{d}]")
        assert re.fullmatch(rf"{len(items)} products? · {top} (live|production)", counts.strip()), (d, counts, top)
        # Third line (1.10): each type over every product, "type not in spec: n" for the rest.
        types = " · ".join(pg.eval_on_selector_all(f"[data-testid=hive-types-{d}]", "els => els.map((e) => e.textContent)"))
        # PO decision 2026-11-23: counted over products with a repository, as on the Products page.
        cls = Counter(((p.get("github") or {}).get("classification") or {}).get("data_product_type") for p in items if p.get("github"))
        for code, short in TYPE_SHORT.items():
            assert f"{cls.get(code, 0)} {short}" in types, (d, types, cls)
        none = cls.get(None, 0)
        assert (f"type not in spec: {none}" in types) == (none > 0), (d, types)
    assert sampled >= 6
    assert errors == [], errors
    ctx.close()


def test_qa_hive_03_every_more_cell_opens_its_domain_with_every_product(browser, qa_pages):
    path, snap = qa_pages(500, "platform")
    by = _by_domain(snap)
    ctx, pg, errors = _hive_page(browser, path, 1920, 1080)
    mores = pg.eval_on_selector_all("[data-testid=hive-more]", "els => els.map((e) => ({ d: e.dataset.domain, n: +e.dataset.count, href: e.getAttribute('href') }))")
    assert len(mores) >= 6
    for m in mores:
        assert re.match(rf"^#/domain/{re.escape(m['d'])}\?(.*&)?d={re.escape(m['d'])}(&|$)", m["href"]), m
    for m in (mores[0], mores[-1]):
        pg.goto(path.as_uri() + "#/")
        pg.wait_for_selector("[data-testid=hive-map]")
        pg.click(f"[data-testid=hive-block-{m['d']}] [data-testid=hive-more]")
        pg.wait_for_selector("[data-testid=domain-cluster-map]")
        pg.wait_for_timeout(200)
        urns = set(pg.eval_on_selector_all("[data-testid=domain-cluster-map] [data-testid=cluster-bubble]", "els => els.map((e) => e.dataset.urn)"))
        assert urns == {p["urn"] for p in by[m["d"]]}, m["d"]
        assert pg.eval_on_selector("[data-testid=domain-picker]", "e => e.value") == m["d"]
    assert errors == [], errors
    ctx.close()


# --- Keyboard, Table equivalent, print, axe --------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["platform", "gates"])
def test_qa_hive_04_keyboard_walks_a_sampled_block_to_more_and_opens_it(browser, qa_pages, mode):
    path, snap = qa_pages(500, mode)
    names = {p["urn"]: p["name"] for p in snap["products"]}
    ctx, pg, errors = _hive_page(browser, path, 1920, 1080)
    pg.focus("[data-testid=domains-view-table]")
    seen = 0
    for _ in range(40):
        pg.keyboard.press("Tab")
        tid = pg.evaluate("document.activeElement.dataset.testid")
        if tid == "hive-more":
            break
        assert tid == "cluster-bubble", tid
        urn = pg.evaluate("document.activeElement.dataset.urn")
        assert names[urn] in pg.inner_text("[data-testid=product-preview]"), urn
        seen += 1
    assert pg.evaluate("document.activeElement.dataset.testid") == "hive-more"
    domain = pg.evaluate("document.activeElement.dataset.domain")
    assert seen >= CAP - 1, seen  # at least the sampled block's 11 cells come before its "+N more"
    pg.keyboard.press("Enter")
    pg.wait_for_selector("[data-testid=domain-view]")
    assert f"d={domain}" in pg.evaluate("location.hash")
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("mode", ["platform", "gates"])
def test_qa_hive_05_table_view_lists_every_product(browser, qa_pages, mode):
    path, snap = qa_pages(500, mode)
    ctx, pg, errors = _hive_page(browser, path, 1920, 1080)
    pg.click("[data-testid=domains-view-table]")
    pg.click("[data-testid=toggle-all-domains]")
    pg.wait_for_timeout(300)
    hrefs = pg.eval_on_selector_all("[data-testid^=domain-rows-] [data-testid=product-row-link]", "els => els.map((e) => decodeURIComponent(e.getAttribute('href')))")
    urns = {h.split("#/products/", 1)[1].split("?", 1)[0] for h in hrefs}
    assert urns == {p["urn"] for p in snap["products"]}, len(urns)
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("mode", ["platform", "gates"])
def test_qa_hive_06_print_hides_the_map_and_the_sample_note(browser, qa_pages, mode):
    path, _ = qa_pages(500, mode)
    ctx, pg, errors = _hive_page(browser, path, 1400, 900)
    assert pg.is_visible("[data-testid=hive-sample-note]")
    pg.emulate_media(media="print")
    assert not pg.is_visible("[data-testid=hive-map]")
    assert not pg.is_visible("[data-testid=hive-sample-note]")
    assert pg.is_visible("table[aria-label='Domain summary']")
    assert errors == [], errors
    ctx.close()


@pytest.mark.skipif(not AXE.exists(), reason="axe-core not installed in app/node_modules")
@pytest.mark.parametrize("n,mode,route", [(500, "gates", "#/"), (500, "gates", "#/domain/techops"), (5, "platform", "#/"), (150, "gates", "#/"), (150, "platform", "#/?d=techops")])
def test_qa_hive_07_axe(browser, qa_pages, n, mode, route):
    path, _ = qa_pages(n, mode)
    ctx, pg, errors = _hive_page(browser, path, 1400, 900, route)
    _axe(pg)
    assert errors == [], errors
    ctx.close()


# --- The domain filter with the hive ---------------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["platform", "gates"])
def test_qa_hive_08_domain_filter_shows_one_block_with_its_own_counts(browser, qa_pages, mode):
    path, snap = qa_pages(500, mode)
    by = _by_domain(snap)
    d = max(by, key=lambda k: len(by[k]))
    ctx, pg, errors = _hive_page(browser, path, 1920, 1080, f"#/?d={d}")
    assert pg.eval_on_selector_all("[data-testid=hive-map] [data-testid^=hive-block-]", "els => els.map((e) => e.dataset.testid)") == [f"hive-block-{d}"]
    cells = pg.locator(f"[data-testid=hive-block-{d}] [data-testid=cluster-bubble]").count()
    more = pg.locator(f"[data-testid=hive-block-{d}] [data-testid=hive-more]")
    assert cells + more.count() <= CAP and cells + int(more.get_attribute("data-count")) == len(by[d])
    assert f"d={d}" in more.get_attribute("href")
    assert pg.inner_text(f"[data-testid=hive-counts-{d}]").startswith(f"{len(by[d])} products")
    legend = sum(int(x) for x in pg.eval_on_selector_all("section[aria-labelledby=domains-h] [data-testid^=legend-count-]:not([data-testid=legend-count-attention])", "els => els.map((e) => e.dataset.count)"))
    assert legend == len(by[d]), legend
    # Pick another domain in the header: the hive follows; clear: every domain is back.
    other = next(k for k in by if k != d)
    pg.select_option("[data-testid=domain-picker]", other)
    pg.wait_for_function(f"() => !!document.querySelector('[data-testid=hive-block-{other}]') && !document.querySelector('[data-testid=hive-block-{d}]')")
    pg.select_option("[data-testid=domain-picker]", "")
    pg.wait_for_function(f"() => document.querySelectorAll('[data-testid=hive-map] [data-testid^=hive-block-]').length === {len(by)}")
    assert errors == [], errors
    ctx.close()


# --- Gates mode: Needs attention beside the hive from 1536 px ------------------------------------------------------


@pytest.mark.parametrize("viewport", [(1440, 900), (1535, 864), (1536, 864), (1920, 1080)], ids=["1440", "1535", "1536x864", "1920"])
def test_qa_hive_09_attention_beside_the_hive_from_1536(browser, qa_pages, viewport):
    width, height = viewport
    path, _ = qa_pages(500, "gates", "flagged")
    ctx, pg, errors = _hive_page(browser, path, width, height)
    box = "e => { const r = e.getBoundingClientRect(); return { left: r.left, right: r.right, top: r.top + scrollY, bottom: r.bottom + scrollY, h: r.height } }"
    hive = pg.eval_on_selector("section[aria-labelledby=domains-h]", box)
    att = pg.eval_on_selector("[data-testid=attention]", box)
    header = pg.eval_on_selector("header", "e => e.getBoundingClientRect().height")
    if width >= 1536:
        assert att["left"] >= hive["right"] and abs(att["top"] - hive["top"]) < 1, (hive, att)
        assert abs(att["bottom"] - hive["bottom"]) < 1, "the column takes the height of the hive panel"
    else:
        assert att["top"] >= hive["bottom"], (hive, att)
    # Either way the hive panel fits one screen under the sticky header, with 24 px cells.
    assert hive["h"] <= height - header, (hive, header)
    g = _assert_hive_geometry(pg, "[data-testid=hive-map]")
    assert min(c["w"] for c in g["cells"]) >= 23.5
    # The attention list shows whole items and no inner scroll.
    assert pg.eval_on_selector("[data-testid=attention]", "e => e.scrollHeight <= e.clientHeight + 1")
    assert errors == [], errors
    ctx.close()


def test_qa_hive_10_attention_row_of_a_hidden_product_lights_its_more_cell(browser, qa_pages):
    """DESIGN.md, Lists: hovering a Needs attention row lights the product's cell, or its domain's "+N more" cell
    when the cap leaves the product out."""
    path, snap = qa_pages(500, "gates", "many-flagged")
    ctx, pg, errors = _hive_page(browser, path, 1920, 1080)
    shown = set(pg.eval_on_selector_all("[data-testid=hive-map] [data-testid=cluster-bubble]", "els => els.map((e) => e.dataset.urn)"))
    rows = pg.eval_on_selector_all("[data-testid=needs-attention-item]", "els => els.map((e, i) => ({ i, href: decodeURIComponent(e.getAttribute('href')) }))")
    domain = {p["urn"]: p["domain"] for p in snap["products"]}
    hidden = next((r for r in rows if r["href"].split("#/products/", 1)[1].split("?", 1)[0] not in shown), None)
    assert hidden is not None, "some flagged product is left out by the cap"
    urn = hidden["href"].split("#/products/", 1)[1].split("?", 1)[0]
    pg.hover(f"[data-testid=needs-attention-item] >> nth={hidden['i']}")
    pg.wait_for_timeout(250)
    stroke = pg.eval_on_selector(f"[data-testid=hive-block-{domain[urn]}] [data-testid=hive-more] path:nth-of-type(2)", "e => e.style.stroke")
    assert "clear" in stroke, stroke
    assert errors == [], errors
    ctx.close()

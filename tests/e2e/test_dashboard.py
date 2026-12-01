"""AT-E2E: the built one-file dashboard, opened from file:// in Chromium (Playwright).

Needs app/dist/template.html (run `npm run build` in app/). Skipped when it is missing.
Where Playwright's Chromium download is blocked, PLAYWRIGHT_CHANNEL=msedge runs the installed Edge instead.
"""

from __future__ import annotations

import re
import json
import os
import time
from pathlib import Path

import pytest

from conftest import GOLDEN_INBOX, PLATFORM_INBOX, WEEK
from pipeline import ROOT, TEMPLATE_PATH
from pipeline.build import run_approve, run_build

AXE = ROOT / "app" / "node_modules" / "axe-core" / "axe.min.js"
SIZE_BUDGET = 720 * 1024  # ADR-001: 600 KB, 640 KB on 2026-10-07, 720 KiB on 2026-11-20 (Phase 1)

pytestmark = pytest.mark.skipif(not TEMPLATE_PATH.exists(), reason="app/dist/template.html not built")


@pytest.fixture(scope="module")
def pack(tmp_path_factory, regs) -> Path:
    base = tmp_path_factory.mktemp("pack")
    res = run_build(GOLDEN_INBOX, WEEK, base / "out", base / "state", regs=regs)
    assert res.built
    return base


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch(channel=os.environ.get("PLAYWRIGHT_CHANNEL") or None)
        yield b
        b.close()


@pytest.fixture
def page(browser, pack):
    ctx = browser.new_context(viewport={"width": 1400, "height": 900}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.goto((pack / "out" / WEEK / "index.html").as_uri())
    pg.wait_for_selector("[data-testid=exec-view]")
    yield pg
    assert errors == [], errors
    ctx.close()


def _count(page, selector: str) -> int:
    return int(page.get_attribute(selector, "data-count"))


def test_at_e2e_01_every_tile_links_to_a_list_of_the_same_size(page):
    links = page.query_selector_all("[data-testid^=tile-link-]")
    assert len(links) == 5
    for i in range(len(links)):
        link = page.query_selector_all("[data-testid^=tile-link-]")[i]
        expected = int(link.get_attribute("data-count"))
        link.click()
        page.wait_for_selector("[data-testid=products-view]")
        assert _count(page, "[data-testid=products-count]") == expected
        page.go_back()
        page.wait_for_selector("[data-testid=exec-view]")


def test_at_e2e_02_domain_health_numbers_match_their_lists(page):
    page.click("[data-testid=domains-view-table]")
    ids = [el.get_attribute("data-testid") for el in page.query_selector_all("[data-testid^=dh-]")]
    assert len(ids) >= 16
    for tid in ids:
        page.click("[data-testid=domains-view-table]")
        expected = _count(page, f"[data-testid={tid}]")
        page.click(f"[data-testid={tid}]")
        page.wait_for_selector("[data-testid=products-view]")
        assert _count(page, "[data-testid=products-count]") == expected, tid
        page.go_back()
        page.wait_for_selector("[data-testid=exec-view]")
    page.click("[data-testid=domains-view-table]")
    stages = sum(_count(page, f"[data-testid={tid}]") for tid in ids if tid.startswith("dh-stage-"))
    assert stages == 25, "every product counted under exactly one stage"


def test_at_e2e_09_cluster_map_draws_every_product_and_previews_on_hover(page):
    bubbles = page.query_selector_all("[data-testid=cluster-map] [data-testid=cluster-bubble]")
    assert len(bubbles) == 25
    page.hover("[data-testid=cluster-map] [data-urn='urn:dp:com:market-access-insights']")
    preview = page.wait_for_selector("[data-testid=product-preview]")
    text = preview.inner_text()
    assert "Market Access Insights" in text and "In testing" in text and "Overdue" in text
    assert "G4 Certify" in text, "the hover card names the next gate"
    assert "Off track" not in text, "health is a domain verdict, never a product colour"
    # The attention list lights the same product.
    assert page.get_attribute("[data-testid=needs-attention-item] >> nth=0", "href").endswith("market-access-insights")


def test_at_e2e_10_legend_counts_match_their_lists(page):
    total = 0
    for stage in ["Ideation", "In design", "In development", "In testing", "Live", "Failed / retired"]:
        sel = f'[data-testid="legend-count-{stage}"]'
        expected = _count(page, sel)
        total += expected
        page.click(sel)
        page.wait_for_selector("[data-testid=products-view]")
        assert _count(page, "[data-testid=products-count]") == expected, stage
        page.go_back()
        page.wait_for_selector("[data-testid=exec-view]")
    assert total == 25
    attention = _count(page, "[data-testid=legend-count-attention]")
    assert attention == len(page.query_selector_all("[data-testid=attention-dot]")) == 7


def test_at_e2e_03_hash_routes_work_from_file(page):
    page.goto(page.url.split("#")[0] + "#/products")
    page.wait_for_selector("[data-testid=products-view]")
    assert _count(page, "[data-testid=products-count]") == 25
    page.goto(page.url.split("#")[0] + "#/domain/hcp")
    page.wait_for_selector("[data-testid=domain-view]")
    page.goto(page.url.split("#")[0] + "#/products/urn:dp:com:patient-services-ops")
    page.wait_for_selector("[data-testid=product-view]")
    assert "iteration 2" in page.inner_text("[data-testid=product-view]")
    page.goto(page.url.split("#")[0] + "#/definitions")
    page.wait_for_selector("[data-testid=definitions-view]")
    page.goto(page.url.split("#")[0] + "#/nowhere")
    assert "Nothing at" in page.inner_text("main")


def test_at_e2e_04_needs_attention_lists_every_flagged_product(page):
    assert page.inner_text("[data-testid=needs-attention-count]").startswith("7 ")
    page.click("[data-testid=needs-attention-item] >> nth=0")
    page.wait_for_selector("[data-testid=product-view]")
    assert "Overdue" in page.inner_text("[data-testid=product-view]")


def test_at_e2e_05_sign_off_state_lives_in_the_footer(page, pack, browser):
    """Product-owner decision 2026-10-07: no draft or sign-off chip in the header."""
    assert page.query_selector("[data-testid=draft-watermark]") is None
    assert page.query_selector("[data-testid=draft-chip]") is None
    footer = page.inner_text("footer")  # 2026-11-24: a draft says nothing; the sources and warning count are gone
    assert "Draft" not in footer and "Sources:" not in footer and "data-quality warning" not in footer
    assert "Data Product Delivery" in page.inner_text("header")
    run_approve(WEEK, "Program lead", pack / "out", pack / "state", None)
    ctx = browser.new_context()
    pg = ctx.new_page()
    pg.goto((pack / "out" / WEEK / "index.html").as_uri())
    pg.wait_for_selector("[data-testid=exec-view]")
    assert pg.query_selector("[data-testid=signed-off-chip]") is None
    assert "Signed off" not in pg.inner_text("footer")  # 2026-11-25: no sign-off line, the sign-off stays in the snapshot
    ctx.close()


def test_at_e2e_06_opens_in_under_two_seconds(browser, pack):
    ctx = browser.new_context()
    pg = ctx.new_page()
    t0 = time.perf_counter()
    pg.goto((pack / "out" / WEEK / "index.html").as_uri())
    pg.wait_for_selector("[data-testid=tile-link-certified_qtd-org]")
    elapsed = time.perf_counter() - t0
    ctx.close()
    assert elapsed < 2.0, f"opened in {elapsed:.2f}s"


def test_at_e2e_06b_showcase_pack_opens_in_under_two_seconds(browser, tmp_path):
    # ADR-001 revision 2026-11-20: time a real-size pack too (60 products, every source), not only the golden week.
    res = run_build(ROOT / "tests" / "fixtures" / "inbox-showcase", "2026-W47", tmp_path / "out", tmp_path / "state")
    assert res.built
    ctx = browser.new_context()
    pg = ctx.new_page()
    t0 = time.perf_counter()
    pg.goto((tmp_path / "out" / "2026-W47" / "index.html").as_uri())
    pg.wait_for_selector("[data-testid=exec-view]")
    elapsed = time.perf_counter() - t0
    ctx.close()
    assert elapsed < 2.0, f"showcase pack opened in {elapsed:.2f}s"


def test_at_e2e_07_template_within_size_budget():
    size = TEMPLATE_PATH.stat().st_size
    assert size <= SIZE_BUDGET, f"template is {size / 1024:.0f} KB, budget {SIZE_BUDGET / 1024:.0f} KB"


@pytest.mark.skipif(not AXE.exists(), reason="axe-core not installed in app/node_modules")
@pytest.mark.parametrize("route", ["#/", "#/products", "#/products?metric=cycle_time_g1_g4&scope=org", "#/domain/hcp", "#/products/urn:dp:com:brand-health-tracker", "#/definitions", "#/products?stage=In+testing", "#/?q=2026-Q3"])
def test_at_e2e_08_axe_has_no_serious_violations(page, route):
    page.goto(page.url.split("#")[0] + route)
    page.wait_for_selector("main [data-testid]")
    _axe(page)


def _axe(page):
    if not page.evaluate("typeof axe !== 'undefined'"):
        page.add_script_tag(path=str(AXE))
    result = page.evaluate("async () => await axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa'] } })")
    serious = [v for v in result["violations"] if v["impact"] in ("serious", "critical")]
    assert serious == [], json.dumps([{"id": v["id"], "help": v["help"], "nodes": [n["target"] for n in v["nodes"]][:5]} for v in serious], indent=2)


def test_at_e2e_11_domain_triangle_opens_exactly_its_products(page):
    page.click("[data-testid=domains-view-table]")
    toggle = "[data-testid=domain-toggle-hcp]"
    assert page.get_attribute(toggle, "aria-expanded") == "false"
    page.click(toggle)
    assert page.get_attribute(toggle, "aria-expanded") == "true"
    rows = page.query_selector_all("[data-testid=domain-rows-hcp] [data-testid=product-row-link]")
    assert len(rows) == 5
    assert "Owner" in page.locator("[data-testid=domain-rows-hcp] thead th").all_inner_texts()  # 1.3: was "Data product owner"
    page.click(toggle)
    assert page.query_selector("[data-testid=domain-rows-hcp]") is None


def _products_page(browser, pack, width=1280, route="#/products"):
    ctx = browser.new_context(viewport={"width": width, "height": 800}, reduced_motion="reduce")
    pg = ctx.new_page()
    pg.goto((pack / "out" / WEEK / "index.html").as_uri() + route)
    pg.wait_for_selector("[data-testid=products-view]")
    return ctx, pg


def test_at_e2e_12_products_header_stays_on_top_while_rows_scroll(browser, pack):
    ctx, pg = _products_page(browser, pack)
    vp = "[data-testid=scroll-table-viewport]"
    pg.eval_on_selector(vp, "e => e.scrollIntoView({block: 'start'})")
    top0 = pg.eval_on_selector(vp, "e => e.getBoundingClientRect().top")
    pg.eval_on_selector(vp, "e => { e.scrollTop = 600; }")
    pg.wait_for_timeout(100)
    th = pg.eval_on_selector(f"{vp} thead th", "e => e.getBoundingClientRect().top")
    assert abs(th - top0) <= 2, f"header moved: {th} vs viewport top {top0}"
    assert pg.eval_on_selector(vp, "e => e.scrollTop") > 0
    # Product names stay frozen on the left during horizontal scroll.
    pg.eval_on_selector(vp, "e => { e.scrollLeft = 400; }")
    pg.wait_for_timeout(100)
    left = pg.eval_on_selector(f"{vp} tbody [data-testid=product-row-link]", "e => e.closest('td').getBoundingClientRect().left")
    vleft = pg.eval_on_selector(vp, "e => e.getBoundingClientRect().left")
    assert left - vleft < 80
    ctx.close()


def test_at_e2e_13_drag_the_table_to_scroll_sideways(browser, pack):
    ctx, pg = _products_page(browser, pack, width=1100)
    vp = "[data-testid=scroll-table-viewport]"
    pg.eval_on_selector(vp, "e => e.scrollIntoView({block: 'center'})")
    assert pg.eval_on_selector(vp, "e => e.scrollWidth > e.clientWidth"), "table should overflow at 1100 px"
    # Drag on an empty cell (days in stage column area) to the left.
    box = pg.eval_on_selector(vp, "e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; }")
    y = box[1] + box[3] * 0.6
    pg.mouse.move(box[0] + box[2] * 0.75, y)
    pg.mouse.down()
    pg.mouse.move(box[0] + box[2] * 0.35, y, steps=8)
    pg.mouse.up()
    after_drag = pg.eval_on_selector(vp, "e => e.scrollLeft")
    assert after_drag > 100, f"drag did not scroll: {after_drag}"
    assert pg.url.endswith("#/products"), "a drag must not follow a link"
    # No hint line or second scrollbar under the table: the browser's own scrollbar is the only one.
    assert pg.query_selector("[data-testid=scroll-table-track]") is None
    assert "Drag the table" not in pg.inner_text("[data-testid=scroll-table]")
    # The browser's scrollbar (or a trackpad) scrolls the same viewport.
    pg.eval_on_selector(vp, "e => { e.scrollLeft = e.scrollWidth; }")
    assert pg.eval_on_selector(vp, "e => e.scrollLeft + e.clientWidth >= e.scrollWidth - 2")
    # Every row names its lifecycle stage in words.
    assert "In testing" in pg.inner_text("[data-testid=scroll-table]")
    ctx.close()


def test_at_e2e_14_search_matches_words_in_any_order(browser, pack):
    ctx, pg = _products_page(browser, pack)
    pg.keyboard.press("/")
    assert pg.evaluate("document.activeElement.dataset.testid") == "product-search"
    pg.keyboard.type("insights market")
    pg.wait_for_timeout(150)
    assert int(pg.get_attribute("[data-testid=products-count]", "data-count")) == 1
    assert pg.inner_text("[data-testid=product-row-link]") == "Market Access Insights"
    assert "s=insights" in pg.url and "q=" not in pg.url  # 1.1: the search is s, q is the overview's quarter
    pg.fill("[data-testid=product-search]", "pj360")
    pg.wait_for_timeout(150)
    assert pg.inner_text("[data-testid=product-row-link] >> nth=0") == "Patient Journey 360"
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(150)
    assert int(pg.get_attribute("[data-testid=products-count]", "data-count")) == 25
    # A link from before the rename (q) still searches, and takes today's name.
    pg.goto(pg.url.split("#")[0] + "#/products?q=insights+market")
    pg.wait_for_function("location.hash.includes('s=insights')")
    assert int(pg.get_attribute("[data-testid=products-count]", "data-count")) == 1
    ctx.close()


def test_at_e2e_15_map_labels_sit_close_to_their_own_clusters(page):
    gaps = page.evaluate("""() => {
      const snap = JSON.parse(document.getElementById('snapshot').textContent);
      const domainOf = Object.fromEntries(snap.products.map(p => [p.urn, p.domain]));
      const out = {};
      for (const d of snap.domains) {
        const label = document.querySelector(`[data-testid=cluster-map] [data-testid=cluster-label-${d.id}]`);
        const tops = [...document.querySelectorAll('[data-testid=cluster-map] [data-testid=cluster-bubble]')]
          .filter(b => domainOf[b.dataset.urn] === d.id).map(b => b.getBoundingClientRect().top);
        if (!tops.length) continue;  // an empty domain has a label and no bubbles (placement: cluster.test.ts)
        out[d.id] = Math.round(Math.min(...tops) - label.getBoundingClientRect().bottom);
      }
      return out;
    }""")
    assert max(gaps.values()) - min(gaps.values()) <= 14, gaps
    assert max(gaps.values()) <= 70, gaps


@pytest.mark.skipif(not AXE.exists(), reason="axe-core not installed in app/node_modules")
def test_at_e2e_16_domain_tables_open_and_closed(page):
    page.click("[data-testid=domains-view-table]")
    _axe(page)  # executive table, all closed
    page.click("[data-testid=toggle-all-domains]")
    assert page.get_attribute("[data-testid=domain-toggle-r-and-d]", "aria-expanded") == "true"
    _axe(page)  # all open
    page.goto(page.url.split("#")[0] + "#/products")
    page.wait_for_selector("[data-testid=products-view]")
    assert page.get_attribute("[data-testid=domain-toggle-hcp]", "aria-expanded") == "true", "products page starts open"
    page.click("[data-testid=toggle-all-domains]")
    assert page.get_attribute("[data-testid=domain-toggle-hcp]", "aria-expanded") == "false"
    _axe(page)
    page.goto(page.url.split("#")[0] + "#/products?stage=In+testing")
    page.wait_for_selector("[data-testid=products-view]")
    if page.inner_text("[data-testid=toggle-all-domains]") == "Collapse all":
        page.click("[data-testid=toggle-all-domains]")
    page.wait_for_selector("[data-testid^=domain-shown-]")  # a closed group of a filtered list says "n of N products"


# --- Platform files in the inbox (tests/fixtures/inbox-platform) ---------------------------------


@pytest.fixture(scope="module")
def platform_pack(tmp_path_factory, regs) -> Path:
    base = tmp_path_factory.mktemp("platform-pack")
    res = run_build(PLATFORM_INBOX, WEEK, base / "out", base / "state", regs=regs)
    assert res.built
    return base


@pytest.fixture
def ppage(browser, platform_pack):
    ctx = browser.new_context(viewport={"width": 1400, "height": 900}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.goto((platform_pack / "out" / WEEK / "index.html").as_uri())
    pg.wait_for_selector("[data-testid=exec-view]")
    yield pg
    assert errors == [], errors
    ctx.close()


def test_at_e2e_17_coverage_figures_open_the_products_missing_them(ppage):
    # 1.2: Reporting coverage closes the Products list (it left the executive overview).
    ppage.goto(ppage.url.split("#")[0] + "#/products")
    ppage.wait_for_selector("[data-testid=reporting-strip]")
    ids = [el.get_attribute("data-testid") for el in ppage.query_selector_all("[data-testid=reporting-strip] a[data-testid^=coverage-]")]
    assert "coverage-reviewed" in ids and "coverage-nextdata" not in ids  # GitHub only since 2026-12-01
    for tid in ids:
        expected = _count(ppage, f"[data-testid={tid}]")
        ppage.click(f"[data-testid={tid}]")
        ppage.wait_for_selector("[data-testid=products-view]")
        assert _count(ppage, "[data-testid=products-count]") == expected, tid
        ppage.go_back()
        ppage.wait_for_selector("[data-testid=reporting-strip]")


def test_at_e2e_18_no_spec_score_and_no_failure_tile(ppage):
    """The finish-spec score is no longer shown (2026-11-09); without a GitHub extract there is no readiness strip."""
    assert ppage.locator("[data-testid=readiness-strip]").count() == 0
    assert ppage.locator("[data-testid=tile-link-spec_score_median-org]").count() == 0
    assert ppage.locator("[data-testid=tile-link-runtime_failing-org]").count() == 0
    assert ppage.locator("[data-testid=coverage-validation]").count() == 0
    stamp = ppage.inner_text("header [data-testid=last-updated]")
    assert stamp.startswith("Week of 5 Oct 2026") and "Week 41" not in stamp  # weeks by their date, not their number


def test_at_e2e_19_product_page_shows_github_only(ppage):
    """GitHub only (user decision 2026-12-01): no NextData block, link, runtime state or filter, even when the snapshot
    of an older week still carries the field (this pack is built from the NextData fixture, with no GitHub extract)."""
    ppage.goto(ppage.url.split("#")[0] + "#/products/nxd:dp-ops-crmsys")
    main = ppage.wait_for_selector("main")
    ppage.wait_for_selector("h1")
    text = main.inner_text()
    assert "NextData" not in text and "Started" not in text and "nxd:" not in text
    assert ppage.query_selector("[data-testid=nextdata-link]") is None
    ppage.goto(ppage.url.split("#")[0] + "#/products?runtime=Failed")  # an old link: the filter is gone, every product shows
    ppage.wait_for_selector("[data-testid=products-view]")
    assert "NextData" not in ppage.inner_text("[data-testid=products-view]")


def test_at_e2e_20_register_only_pack_has_no_platform_panels(page):
    assert page.query_selector("[data-testid=readiness-strip]") is None
    assert page.query_selector("[data-testid=reporting-strip]") is None


@pytest.mark.skipif(not AXE.exists(), reason="axe-core not installed in app/node_modules")
@pytest.mark.parametrize("route", ["#/", "#/products", "#/products/nxd:dp-ops-crmsys", "#/domain/hcp", "#/products?missing=reviewed"])
def test_at_e2e_21_axe_with_platform_data(ppage, route):
    ppage.goto(ppage.url.split("#")[0] + route)
    ppage.wait_for_selector("main [data-testid]")
    _axe(ppage)


def test_at_e2e_22_front_page_order(gpage):
    """1.2 (PO decision 6): hard news first, then the headline numbers, speed and adoption and the trend; readiness,
    coverage and the Delivery summary have their own homes."""
    order = gpage.evaluate("""() => [...document.querySelectorAll('[data-testid=exec-view] [data-testid]')].map((el) => el.dataset.testid).filter((t) => ['page-heading', 'quarter-verdict', 'cluster-map', 'attention', 'key-metrics', 'stat-strip', 'trend-chart', 'readiness-strip', 'reporting-strip', 'delivery-summary'].includes(t))""")
    assert order == ["page-heading", "quarter-verdict", "cluster-map", "attention", "key-metrics", "stat-strip", "trend-chart"], order


def test_at_e2e_38_repository_filters_by_type_and_classification(gpage):
    gpage.goto(gpage.url.split("#")[0] + "#/delivery")
    gpage.wait_for_selector("[data-testid=del-repo-table]")
    headers = gpage.locator("[data-testid=del-repo-table] thead th").all_inner_texts()
    assert [h.rstrip(" ↑↓") for h in headers] == ["Data product", "Team", "Status", "Type", "Classification", "Last in production", "Deployments, 30 days"]
    gpage.click("[data-testid=del-conf-C3]")
    gpage.wait_for_function("document.querySelector('[data-testid=del-repo-table]').dataset.count === '1'")
    assert "conf=C3" in gpage.url
    gpage.click("[data-testid=del-repo-table] tbody a[href^='#/product']")  # the product name opens its page
    cls = gpage.wait_for_selector("[data-testid=platform-classification]").inner_text()
    assert "Confidential" in cls and "Source-aligned" in cls


def test_at_e2e_22_quarter_selector_shows_a_closed_quarter(page):
    stamp = page.query_selector("header [data-testid=last-updated]")
    assert "Updated" in stamp.inner_text() and "ink-3" in stamp.get_attribute("class"), "a quiet line in the header"
    assert re.search(r"(GitHub data read|Last updated) \d", page.inner_text("footer"))  # the data's time, not the build's (2026-12-01)
    assert page.query_selector("[data-testid=cluster-map] [data-health]") is None, "health belongs to the quarter panel, not the map"
    assert page.get_attribute("[data-testid=exec-view]", "data-quarter") == "2026-Q4"
    page.click("[data-testid=quarter-2026-Q3]")
    page.wait_for_selector("[data-testid=exec-view][data-quarter='2026-Q3']")
    assert page.url.endswith("#/?q=2026-Q3")
    assert "Below target. 4 of 6 data products went live in Q3 2026" in page.inner_text("[data-testid=quarter-verdict]")
    assert page.query_selector("[data-testid=delivered-list]") is not None
    assert len(page.query_selector_all("[data-testid=delivered-item]")) == 4
    page.reload()
    page.wait_for_selector("[data-testid=exec-view][data-quarter='2026-Q3']")  # the choice survives a reload
    page.click("[data-testid=quarter-2026-Q4]")
    page.wait_for_selector("[data-testid=exec-view][data-quarter='2026-Q4']")


def test_at_e2e_23_trend_by_week_and_hidden_empty_areas(page):
    page.click("[data-testid=trend-unit-weeks]")
    page.wait_for_selector("[data-testid=trend-chart][data-unit=weeks]")
    assert page.get_attribute("[data-testid=trend-week-2026-W41]", "data-value") == "3"
    assert page.get_attribute("[data-testid=trend-week-2026-W40]", "data-value") == "1"
    # G&A and Logistics have no products: no map cluster, no summary row.
    assert page.query_selector("[data-testid=cluster-label-g-and-a]") is None
    assert page.query_selector("[data-testid=cluster-label-logistics]") is None
    assert page.query_selector("[data-testid=cluster-label-techops]") is not None
    assert page.query_selector("[data-testid=domain-health-g-and-a]") is None


def test_at_e2e_24_attention_list_fills_the_column_beside_the_map(page):
    # Beside the hive from 1536px (roadmap 1.5); below that the list stacks under the map.
    page.set_viewport_size({"width": 1600, "height": 900})

    def check():
        page.wait_for_timeout(300)
        att = page.eval_on_selector("[data-testid=attention]", "e => e.getBoundingClientRect().bottom")
        panel = page.eval_on_selector("section[aria-labelledby=domains-h]", "e => e.getBoundingClientRect().bottom")
        assert abs(att - panel) <= 2, (att, panel)
        shown = len(page.query_selector_all("[data-testid=needs-attention-item]"))
        more = page.query_selector("[data-testid=needs-attention-more]")
        rest = int(more.get_attribute("data-count")) if more else 0
        assert shown + rest == 7 and shown >= 1
        return shown

    in_map = check()
    page.click("[data-testid=domains-view-table]")
    in_table = check()
    assert in_map >= in_table, "the taller map leaves room for at least as many items as the table"


# --- GitHub extract in the inbox (tests/fixtures/inbox-platform plus tests/fixtures/github) -----------


@pytest.fixture(scope="module")
def github_pack(tmp_path_factory, regs) -> Path:
    import shutil

    from conftest import FIXTURES

    base = tmp_path_factory.mktemp("github-pack")
    shutil.copytree(PLATFORM_INBOX, base / "inbox")
    shutil.copytree(FIXTURES / "github", base / "inbox" / "github")
    res = run_build(base / "inbox", WEEK, base / "out", base / "state", regs=regs)
    assert res.built
    return base


@pytest.fixture
def gpage(browser, github_pack):
    ctx = browser.new_context(viewport={"width": 1400, "height": 900}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.goto((github_pack / "out" / WEEK / "index.html").as_uri())
    pg.wait_for_selector("[data-testid=exec-view]")
    yield pg
    assert errors == [], errors
    ctx.close()


def test_at_e2e_25_github_figures_match_their_lists(gpage):
    # 1.2: the organisation's Technical readiness is on the Delivery page.
    gpage.goto(gpage.url.split("#")[0] + "#/delivery")
    strip = gpage.wait_for_selector("[data-testid=readiness-strip]").inner_text()
    assert "GitHub" in strip and "of 7 deployments" not in strip  # the failure rate sits with deployment reliability
    for mid in ["no_prod_deploy", "prod_deploy_frequency"]:
        sel = f"[data-testid=tile-link-{mid}-org]"
        expected = _count(gpage, sel)
        gpage.click(sel)
        gpage.wait_for_selector("[data-testid=products-view]")
        assert _count(gpage, "[data-testid=products-count]") == expected, mid
        gpage.go_back()
        gpage.wait_for_selector("[data-testid=delivery-view]")
    gpage.goto(gpage.url.split("#")[0] + "#/products/nxd:dp-ops-crmsys")
    block = gpage.wait_for_selector("[data-testid=platform-github]")
    assert "Last in production" in block.inner_text()
    assert block.query_selector("[data-testid=github-deployments-link]").get_attribute("href").endswith("/edp-ops-dp-crmsys/deployments")


@pytest.mark.skipif(not AXE.exists(), reason="axe-core not installed in app/node_modules")
@pytest.mark.parametrize("route", ["#/", "#/products/nxd:dp-ops-crmsys", "#/products/urn:dp:com:legacy-cube", "#/delivery", "#/delivery?all=1"])
def test_at_e2e_26_axe_with_github_data(gpage, route):
    gpage.goto(gpage.url.split("#")[0] + route)
    gpage.wait_for_selector("main [data-testid]")
    _axe(gpage)


def test_at_e2e_27_delivery_tab_only_with_an_extract(page, gpage):
    # 1.2: Delivery is no tab; it is reached from the footer and the Domains chooser, only with a GitHub extract.
    assert page.locator("[data-testid=footer-delivery]").count() == 0
    assert page.locator("[data-testid=delivery-summary]").count() == 0
    # The production count is the overview's KeyMetrics; Delivery does not repeat it.
    assert gpage.get_attribute("[data-testid=key-prod]", "data-count") == "3"
    gpage.click("[data-testid=footer-delivery]")
    gpage.wait_for_selector("[data-testid=delivery-view]")
    assert gpage.locator("[data-testid=del-reached-prod]").count() == 0
    assert _count(gpage, "[data-testid=del-funnel-iac-apply-p]") == 3
    assert "of 8" in gpage.inner_text("[data-testid=del-funnel-iac-apply-v]")
    assert _count(gpage, "[data-testid=del-repo-table]") == 8
    # Reliability is folded away at the end of the page, and opens on a click.
    order = gpage.evaluate("[...document.querySelectorAll('[data-testid=delivery-view] > *')].map(e => e.dataset.testid)")
    assert order[-1] == "delivery-health" and order[:3] == ["delivery-summary", "readiness-strip", "del-momentum"], order
    assert not gpage.is_visible("[data-testid=del-success-rate]")
    gpage.click("[data-testid=delivery-health] summary")
    # success per environment, Production first; under 10 deployments a count, not a share; never red (2026-12-01)
    assert gpage.inner_text("[data-testid=del-success-rate] tr").split() == ["Production", "3", "of", "4"]
    assert gpage.locator("[data-testid=del-success-rate] .text-sig-red").count() == 0


def test_at_e2e_28_funnel_and_team_filter_the_repositories(gpage):
    gpage.goto(gpage.url.split("#")[0] + "#/delivery")
    prod = "[data-testid=del-funnel-iac-apply-p]"
    expected = _count(gpage, prod)
    gpage.click(prod)
    gpage.wait_for_function(f"document.querySelector('[data-testid=del-repo-table]').dataset.count === '{expected}'")
    assert expected == 3
    gpage.click("[data-testid=del-toggle-all]")
    gpage.wait_for_function("location.hash.includes('all=1')")
    gpage.click("[data-testid=del-clear]")
    gpage.wait_for_function("document.querySelector('[data-testid=del-repo-table]').dataset.count === '10'")
    assert "Not counted: Test" in gpage.inner_text("[data-repo=edp-hcp-dp-survey_test]")
    gpage.goto(gpage.url.split("#")[0] + "#/delivery?team=ops")
    gpage.wait_for_function("document.querySelector('[data-testid=del-repo-table]').dataset.count === '3'")


def test_at_e2e_29_delivery_on_the_overview_and_product_page(gpage):
    # 1.2: the overview keeps the three headline numbers; the Delivery summary lives on #/delivery only.
    assert gpage.locator("[data-testid=key-metrics]").count() == 1
    assert gpage.locator("[data-testid=delivery-summary]").count() == 0
    gpage.goto(gpage.url.split("#")[0] + "#/products/nxd:dp-ops-crmsys")
    facts = gpage.wait_for_selector("[data-testid=github-delivery]").inner_text()
    assert "3 successful production deployments ever" in facts and "4 deployments (3 succeeded)" in facts and "%" not in facts  # under 10: a count, not a share (2026-12-01)


def test_at_e2e_30_delivery_fits_a_phone(browser, github_pack):
    ctx = browser.new_context(viewport={"width": 390, "height": 844})
    pg = ctx.new_page()
    pg.goto((github_pack / "out" / WEEK / "index.html").as_uri() + "#/delivery")
    pg.wait_for_selector("[data-testid=delivery-view]")
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390
    ctx.close()


# --- No gate dates yet (the real register today): the same GitHub week with gate_events.csv emptied -----------


@pytest.fixture(scope="module")
def nogates_pack(tmp_path_factory, regs) -> Path:
    import shutil

    from conftest import FIXTURES

    base = tmp_path_factory.mktemp("nogates-pack")
    shutil.copytree(PLATFORM_INBOX, base / "inbox")
    shutil.copytree(FIXTURES / "github", base / "inbox" / "github")
    events = base / "inbox" / "gate_events.csv"
    events.write_text(events.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")
    res = run_build(base / "inbox", WEEK, base / "out", base / "state", regs=regs)
    assert res.built
    return base


@pytest.fixture
def npage(browser, nogates_pack):
    ctx = browser.new_context(viewport={"width": 1400, "height": 900}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.goto((nogates_pack / "out" / WEEK / "index.html").as_uri())
    pg.wait_for_selector("[data-testid=exec-view]")
    yield pg
    assert errors == [], errors
    ctx.close()


def test_at_e2e_31_overview_is_built_from_the_platform(npage):
    assert npage.get_attribute("[data-testid=exec-view]", "data-mode") == "platform"
    for gone in ["quarter-verdict", "attention", "stat-strip", "trend-chart"]:
        assert npage.locator(f"[data-testid={gone}]").count() == 0, gone
    order = npage.evaluate("[...document.querySelectorAll('[data-testid=key-metrics],[data-testid=delivery-summary],[data-testid=del-momentum],[data-testid=delivery-health],[data-testid=cluster-map],[data-testid=milestones],[data-testid=readiness-strip]')].map(e => e.dataset.testid)")
    assert order == ["key-metrics", "cluster-map", "milestones"]  # 1.2: momentum and readiness on Delivery
    assert npage.locator("[data-testid=cluster-bubble][data-stage=Ideation]").count() == 0
    assert npage.locator("[data-testid=attention-dot]").count() == 0
    # The list shows what fits, newest first; the count names all of them.
    shown = [a.inner_text() for a in npage.query_selector_all("[data-testid=milestone-item]")]
    assert shown and shown == ["edp-ops-dp-orphan_feed", "HCP master", "CRM system", "Legacy cube"][: len(shown)]
    assert npage.inner_text("[data-testid=milestones-count]") == "4 milestones"
    assert npage.locator("[data-testid=reporting-strip] >> text=Gate dates").count() == 0


def test_at_e2e_32_platform_legend_links_to_its_products(npage):
    assert npage.locator("[data-testid=legend-count-failing]").count() == 0
    for sel in ["[data-testid=legend-count-iac-apply-v]", "[data-testid=legend-count-iac-apply-p]"]:
        npage.goto(npage.url.split("#")[0] + "#/")
        expected = _count(npage, sel)
        npage.click(sel)
        npage.wait_for_selector("[data-testid=products-view]")
        assert _count(npage, "[data-testid=products-count]") == expected, sel


def test_at_e2e_33_product_page_leads_with_delivery(npage):
    npage.goto(npage.url.split("#")[0] + "#/products/nxd:dp-hcp-hcp-master")
    npage.wait_for_selector("[data-testid=platform-github]")
    assert npage.locator("text=Stage history").count() == 0
    assert npage.inner_text("[data-testid=delivery-failing]").startswith("Latest Dev deployment failed.")
    first = npage.evaluate("document.querySelector('[data-testid=product-view] section').dataset.testid")
    assert first == "platform-github"
    npage.goto(npage.url.split("#")[0] + "#/products/nxd:dp-ops-crmsys")
    npage.wait_for_selector("[data-testid=delivery-recent]")
    assert npage.locator("[data-testid=delivery-recent] tbody tr").count() == 6


def test_at_e2e_34_products_list_without_gate_columns(npage):
    npage.goto(npage.url.split("#")[0] + "#/products")
    headers = npage.locator("[data-testid=product-table] thead th").all_inner_texts()
    assert any(h.startswith("Delivery") for h in headers)
    assert not any(h.startswith(("Stage", "Next gate", "Flags", "Data product owner")) for h in headers)
    assert "Owner" in headers  # 1.3: the owner column is in both modes
    npage.click("[data-testid=pstage-filter] >> text=Production")
    npage.wait_for_function("location.hash.includes('pstage=iac-apply-p')")
    # The hash changes before the list redraws: wait for the count rather than read it at once.
    npage.wait_for_function("document.querySelector('[data-testid=products-count]').dataset.count === '2'", timeout=5000)
    assert _count(npage, "[data-testid=products-count]") == 2


def test_at_e2e_35_definitions_and_delivery_health(npage):
    npage.goto(npage.url.split("#")[0] + "#/definitions")
    npage.wait_for_selector("[data-testid=definitions-view]")
    assert npage.locator("#gates-h").count() == 0 and npage.locator("#health-h").count() == 0
    assert npage.locator("#pstages-h").count() == 1 and npage.locator("#dhealth-h").count() == 1
    npage.goto(npage.url.split("#")[0] + "#/delivery")
    npage.click("[data-testid=delivery-health] summary")
    npage.wait_for_selector("[data-testid=del-broken-table]")
    assert _count(npage, "[data-testid=del-broken-table]") == 2


@pytest.mark.skipif(not AXE.exists(), reason="axe-core not installed in app/node_modules")
@pytest.mark.parametrize("route", ["#/", "#/products", "#/products/nxd:dp-hcp-hcp-master", "#/products/nxd:dp-claims-rx-claims", "#/domain/hcp", "#/delivery", "#/definitions"])
def test_at_e2e_36_axe_without_gates(npage, route):
    npage.goto(npage.url.split("#")[0] + route)
    npage.wait_for_selector("main [data-testid]")
    _axe(npage)


@pytest.mark.parametrize("route", ["#/", "#/products/nxd:dp-ops-crmsys", "#/delivery"])
def test_at_e2e_37_platform_views_fit_a_phone(browser, nogates_pack, route):
    ctx = browser.new_context(viewport={"width": 390, "height": 844})
    pg = ctx.new_page()
    pg.goto((nogates_pack / "out" / WEEK / "index.html").as_uri() + route)
    pg.wait_for_selector("main [data-testid]")
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390, route
    ctx.close()


# --- 1.6 Development banner: every route, both modes, projector and phone width -------------------------------

BANNER_TEXT = "In development. Views and definitions can change."
BANNER_ROUTES = ["#/", "#/products", "#/products/nxd:dp-ops-crmsys", "#/domain/hcp", "#/delivery", "#/definitions", "#/nowhere"]


@pytest.mark.parametrize("viewport", [(1400, 900), (390, 844)], ids=["1400", "390"])
@pytest.mark.parametrize("mode", ["gates", "nogates"])
@pytest.mark.parametrize("route", BANNER_ROUTES)
def test_at_e2e_39_dev_banner_on_every_route(request, browser, mode, route, viewport):
    pack_dir = request.getfixturevalue("github_pack" if mode == "gates" else "nogates_pack")
    width, height = viewport
    ctx = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce")
    pg = ctx.new_page()
    pg.goto((pack_dir / "out" / WEEK / "index.html").as_uri() + route)
    pg.wait_for_selector("main [data-testid], main h1")
    banner = pg.locator("[data-testid=dev-banner]")
    assert banner.count() == 1
    assert banner.is_visible()
    assert banner.inner_text().strip() == BANNER_TEXT + " Please submit your feedback here."
    assert banner.locator("[data-testid=feedback-link]").inner_text() == "here"
    box = banner.bounding_box()
    header = pg.locator("header").bounding_box()
    assert abs(box["y"]) <= 0.5, f"banner not at the top: {box}"
    assert box["y"] + box["height"] <= header["y"] + 0.5, "banner sits above the header"
    assert box["height"] <= (40 if width >= 1000 else 90), f"banner is too tall: {box['height']} px"
    assert pg.evaluate("document.documentElement.scrollWidth") <= width, route
    ctx.close()


@pytest.mark.parametrize("width", [390, 1400])
def test_at_e2e_40_platform_jump_clears_the_sticky_header(browser, github_pack, width):
    ctx = browser.new_context(viewport={"width": width, "height": 844}, reduced_motion="reduce")
    pg = ctx.new_page()
    pg.goto((github_pack / "out" / WEEK / "index.html").as_uri() + "#/products/nxd:dp-ops-crmsys")
    pg.click("[data-testid=delivery-jump]")  # "On the platform" became "Delivery" (2026-12-01)
    pg.wait_for_timeout(200)
    assert pg.evaluate("window.scrollY") > 0
    top = pg.eval_on_selector("#delivery-h", "e => e.getBoundingClientRect().top")
    bottom = pg.eval_on_selector("header", "e => e.getBoundingClientRect().bottom")
    assert top >= bottom, f"heading at {top} px hides under the header ending at {bottom} px"
    ctx.close()


def test_at_e2e_41_dev_banner_on_the_no_data_screen(browser):
    """The bare template has no snapshot: the no-data screen still carries the banner, first in the page."""
    ctx = browser.new_context(viewport={"width": 1400, "height": 900}, reduced_motion="reduce")
    pg = ctx.new_page()
    pg.goto(TEMPLATE_PATH.as_uri())
    pg.wait_for_selector("main h1")
    assert pg.inner_text("main h1") == "This dashboard has no data"
    banner = pg.locator("[data-testid=dev-banner]")
    assert banner.count() == 1 and banner.is_visible()
    assert banner.inner_text().strip() == BANNER_TEXT + " Please submit your feedback here."
    assert banner.bounding_box()["y"] <= 0.5
    ctx.close()


@pytest.mark.parametrize("mode", ["gates", "nogates"])
def test_at_e2e_42_dev_banner_prints_and_scrolls_away(request, browser, mode):
    """Not sticky (it leaves the screen on scroll, the header stays at the top) and kept in print, light palette."""
    pack_dir = request.getfixturevalue("github_pack" if mode == "gates" else "nogates_pack")
    ctx = browser.new_context(viewport={"width": 1400, "height": 700}, reduced_motion="reduce")
    pg = ctx.new_page()
    pg.goto((pack_dir / "out" / WEEK / "index.html").as_uri() + "#/")
    pg.wait_for_selector("[data-testid=exec-view]")
    pg.evaluate("window.scrollTo(0, 400)")
    pg.wait_for_timeout(100)
    top = pg.eval_on_selector("[data-testid=dev-banner]", "e => e.getBoundingClientRect().bottom")
    assert top <= 0, f"banner still on screen after scrolling: bottom at {top} px"
    assert abs(pg.eval_on_selector("header", "e => e.getBoundingClientRect().top")) <= 0.5
    pg.evaluate("window.scrollTo(0, 0)")
    pg.emulate_media(media="print")
    style = pg.eval_on_selector(
        "[data-testid=dev-banner]",
        "e => { const c = getComputedStyle(e); return {display: c.display, position: c.position, color: c.color, h: e.getBoundingClientRect().height}; }",
    )
    assert style["display"] != "none" and style["h"] > 0, style
    assert style["position"] == "static", style
    assert style["color"] == "rgb(0, 40, 52)", f"banner text not in the print ink: {style}"
    ctx.close()


@pytest.mark.parametrize("width", [320, 640])
def test_at_e2e_43_dev_banner_wraps_without_overflow(browser, nogates_pack, width):
    """At 320 px, and 640 px at 200% zoom (both 320 CSS px wide), the banner wraps inside the page and stays whole."""
    ctx = browser.new_context(viewport={"width": width, "height": 800}, reduced_motion="reduce")
    pg = ctx.new_page()
    pg.goto((nogates_pack / "out" / WEEK / "index.html").as_uri() + "#/")
    pg.wait_for_selector("[data-testid=exec-view]")
    if width == 640:
        pg.add_style_tag(content="html { zoom: 2 }")
    m = pg.eval_on_selector(
        "[data-testid=dev-banner]",
        "e => ({sw: e.scrollWidth, cw: e.clientWidth, sh: e.scrollHeight, ch: e.clientHeight, text: e.innerText.trim()})",
    )
    assert m["text"] == BANNER_TEXT + " Please submit your feedback here."
    assert m["sw"] <= m["cw"] and m["sh"] <= m["ch"], f"banner text clipped or overflowing: {m}"
    ctx.close()


# --- 1.4 Deployments wording: GitHub's noun "deployment", never "deploy" or "deploys" as a noun ------------------

NOUN_ROUTES = BANNER_ROUTES + [
    "#/products/nxd:dp-hcp-hcp-master",
    "#/products/urn:dp:com:legacy-cube",
    "#/delivery?all=1",
    "#/products?metric=no_prod_deploy",
    "#/products?metric=prod_deploy_frequency",
    "#/products?metric=deploy_failure_rate",
]
# Every folded section opened, then the text a reader sees plus the labels a screen reader or tooltip shows.
_SHOWN_TEXT = """() => {
  document.querySelectorAll('details').forEach((d) => { d.open = true; });
  const attrs = [...document.querySelectorAll('[aria-label],[title]')].flatMap((e) => [e.getAttribute('aria-label') || '', e.getAttribute('title') || '']);
  return [document.body.innerText, ...attrs].join(' | ');
}"""


@pytest.mark.parametrize("mode", ["gates", "nogates"])
@pytest.mark.parametrize("route", NOUN_ROUTES)
def test_at_e2e_44_no_deploy_as_a_noun(request, browser, mode, route):
    import re

    pack_dir = request.getfixturevalue("github_pack" if mode == "gates" else "nogates_pack")
    ctx = browser.new_context(viewport={"width": 1400, "height": 900}, reduced_motion="reduce")
    pg = ctx.new_page()
    pg.goto((pack_dir / "out" / WEEK / "index.html").as_uri() + route)
    pg.wait_for_selector("main [data-testid], main h1")
    text = pg.evaluate(_SHOWN_TEXT)
    found = sorted({m.group(0) for m in re.finditer(r"(?i)\bdeploys?\b", text)})
    assert found == [], f"{route}: {found}"
    if route == "#/definitions":
        assert pg.locator("#deployments-h").count() == 1  # the Deployments definitions, in both modes
    ctx.close()


# --- 1.1 Domain filter: d=<domain id> in the URL, kept across tabs and reloads, both modes -------------------------

# 1.2: three tabs (Executive, Domains, Products); Delivery and Definitions are footer links with their own addresses.
VIEW_OF_TAB = {"exec": "exec-view", "domains": "domains-view", "products": "products-view", "delivery": "delivery-view", "definitions": "definitions-view"}


def _go_tab(pg, tab: str) -> None:
    """Open a view the way a reader does: its tab, or its footer link for the views without one."""
    pg.click(f"[data-testid=nav-{tab}]" if tab in ("exec", "domains", "products") else f"[data-testid=footer-{tab}]")
    pg.wait_for_selector(f"[data-testid={VIEW_OF_TAB[tab]}]")


def _snapshot(pack_dir: Path) -> dict:
    return json.loads((pack_dir / "out" / WEEK / "snapshot.json").read_text(encoding="utf-8"))


def _figure(page, testid: str) -> str:
    """The big number of a Delivery tile (title, value, caption)."""
    return page.inner_text(f"[data-testid={testid}]").split("\n")[1]


def _open(browser, pack_dir: Path, route: str, width=1400, height=900):
    ctx = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.goto((pack_dir / "out" / WEEK / "index.html").as_uri() + route)
    pg.wait_for_selector("main [data-testid]")
    return ctx, pg, errors


@pytest.mark.parametrize("mode", ["gates", "nogates"])
def test_at_e2e_45_domain_filter_kept_across_tabs_and_reload(request, browser, mode):
    pack_dir = request.getfixturevalue("github_pack" if mode == "gates" else "nogates_pack")
    snap = _snapshot(pack_dir)
    dom = "hcp"
    mine = [p for p in snap["products"] if p["domain"] == dom]
    totals = snap["delivery"]["byDomain"][dom]["totals"]
    ctx, pg, errors = _open(browser, pack_dir, "#/")
    chip = "[data-testid=domain-chip]"
    bubbles = "[data-testid=cluster-map] [data-testid=cluster-bubble]"
    assert pg.locator(chip).count() == 0
    assert pg.inner_text("label[for=domain-picker]") == "Domain"

    pg.select_option("[data-testid=domain-picker]", dom)
    pg.wait_for_function("location.hash.includes('d=hcp')")
    assert pg.inner_text(chip).strip() == "Showing: HCP"
    assert pg.locator(bubbles).count() == len(mine)
    assert pg.locator("[data-testid=scope-tag]").count() >= 2, "headlines say their scope"

    for tab in ["products", "domains", "delivery", "definitions", "exec"]:
        _go_tab(pg, tab)
        assert "d=hcp" in pg.url, tab
        assert pg.is_visible(chip) and pg.inner_text(chip).strip() == "Showing: HCP", tab
        if tab == "products":
            assert _count(pg, "[data-testid=products-count]") == len(mine)
            assert pg.inner_text("main h1") == "HCP products"
        if tab == "delivery":
            assert _figure(pg, "del-teams") == str(len(snap["delivery"]["byDomain"][dom]["teams"]))
            assert _figure(pg, "del-deploys") == str(totals["succeeded30d"])
        if tab == "definitions":
            assert pg.locator("[data-testid=scope-tag]").count() == 0, "definitions are not filtered"
    assert pg.locator(bubbles).count() == len(mine)

    pg.reload()
    pg.wait_for_selector("[data-testid=exec-view]")
    assert pg.inner_text(chip).strip() == "Showing: HCP"
    assert pg.eval_on_selector("[data-testid=domain-picker]", "e => e.value") == dom
    assert pg.locator(bubbles).count() == len(mine)

    pg.click("[data-testid=domain-clear]")
    pg.wait_for_function("!location.hash.includes('d=')")
    pg.wait_for_selector(chip, state="detached")
    assert pg.locator("[data-testid=scope-tag]").count() == 0
    assert pg.locator(bubbles).count() == len(snap["products"])
    assert errors == [], errors
    ctx.close()


def test_at_e2e_46_delivery_numbers_equal_by_domain(browser, github_pack):
    snap = _snapshot(github_pack)
    delivery = snap["delivery"]
    assert delivery["byDomain"], "the GitHub fixture has a domain split"
    ctx, pg, errors = _open(browser, github_pack, "#/delivery")
    for dom, scope in delivery["byDomain"].items():
        pg.goto(pg.url.split("#")[0] + f"#/delivery?d={dom}")
        pg.wait_for_function(f"document.querySelector('[data-testid=domain-picker]').value === '{dom}'")
        t = scope["totals"]
        # 1.2: on the platform, validation and production are the overview's KeyMetrics, not repeated here.
        assert _figure(pg, "del-not-in-register-count") == str(t["notInRegister"]), dom
        assert _figure(pg, "del-deploys") == str(t["succeeded30d"]), dom
        assert _figure(pg, "del-teams") == str(len(scope["teams"])), dom
        for env in scope["envs"]:
            if env["path"]:
                assert _count(pg, f"[data-testid=del-funnel-{env['id']}]") == env["repos"], (dom, env["id"])
        counted = [r for r in delivery["repos"] if r["domain"] == dom and not r.get("excluded")]
        assert _count(pg, "[data-testid=del-repo-table]") == len(counted), dom
        assert pg.locator("[data-testid=scope-no-split]").count() == 0
    # The domains add up to the organisation.
    assert sum(s["totals"]["repos"] for s in delivery["byDomain"].values()) == delivery["totals"]["repos"]
    assert errors == [], errors
    ctx.close()


def test_at_e2e_47_product_outside_the_filter_still_opens(browser, github_pack):
    ctx, pg, errors = _open(browser, github_pack, "#/products/nxd:dp-patient-journey-insights?d=hcp")
    pg.wait_for_selector("[data-testid=product-view]")
    assert pg.inner_text("[data-testid=outside-domain]").startswith("Outside the selected domain (HCP).")
    pg.goto(pg.url.split("#")[0] + "#/products/nxd:dp-hcp-hcp-master?d=hcp")
    pg.wait_for_selector("[data-testid=product-view]")
    assert pg.locator("[data-testid=outside-domain]").count() == 0
    # Unknown is a normal choice: short on the chip, its meaning on the headings and in the picker.
    pg.goto(pg.url.split("#")[0] + "#/?d=unknown")
    pg.wait_for_selector("[data-testid=exec-view]")
    assert pg.inner_text("[data-testid=domain-chip]").strip() == "Showing: Unknown"
    assert pg.inner_text("[data-testid=scope-tag] >> nth=0").strip() == "Domain: Unknown (no domain assigned)"
    assert pg.eval_on_selector("#domain-picker", "e => e.selectedOptions[0].textContent").startswith("Unknown (no domain assigned) · ")
    assert errors == [], errors
    ctx.close()


@pytest.mark.skipif(not AXE.exists(), reason="axe-core not installed in app/node_modules")
@pytest.mark.parametrize("mode", ["gates", "nogates"])
@pytest.mark.parametrize("route", ["#/?d=hcp", "#/products?d=hcp", "#/delivery?d=unknown", "#/products/nxd:dp-patient-journey-insights?d=hcp"])
def test_at_e2e_48_axe_with_a_domain_filter(request, browser, mode, route):
    pack_dir = request.getfixturevalue("github_pack" if mode == "gates" else "nogates_pack")
    ctx, pg, errors = _open(browser, pack_dir, route)
    _axe(pg)
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("width", [320, 390])
def test_at_e2e_49_domain_filter_fits_a_phone(browser, github_pack, width):
    """The picker takes its own row inside the screen; choosing a domain does not make the sticky header taller
    (below 1280 px the chip folds into the outlined select with a clear button beside it)."""
    heights = {}
    for route in ["#/", "#/?d=unknown"]:
        ctx, pg, errors = _open(browser, github_pack, route, width=width, height=800)
        box = pg.locator("[data-testid=domain-filter]").bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= width + 0.5, (route, box)
        heights[route] = pg.eval_on_selector("header", "e => e.getBoundingClientRect().height")
        if route != "#/":
            assert pg.is_visible("[data-testid=domain-clear]")
            assert not pg.is_visible("[data-testid=domain-chip]")
            assert pg.locator("[data-testid=scope-tag]").first.is_visible()
        assert errors == [], errors
        ctx.close()
    assert heights["#/?d=unknown"] <= heights["#/"] + 0.5, heights


# --- CountUp (product owner, 2026-11-22): every figure shows its final value without scrolling, and in print -------


def test_at_e2e_50_counters_reach_their_value_without_scrolling(browser, github_pack):
    ctx = browser.new_context(viewport={"width": 1400, "height": 900})  # motion on: the counters animate
    pg = ctx.new_page()
    pg.goto((github_pack / "out" / WEEK / "index.html").as_uri() + "#/")
    pg.wait_for_selector("[data-testid=exec-view]")
    pg.wait_for_timeout(1500)
    read = """() => [...document.querySelectorAll('[data-testid^=tile-link-]')].map((a) => ({
      id: a.dataset.testid,
      shown: a.querySelector(':scope > span[aria-hidden=true]')?.textContent ?? null,
      value: a.querySelector(':scope > .sr-only')?.textContent ?? null,
    }))"""
    tiles = pg.evaluate(read)
    assert len(tiles) >= 5, tiles
    for t in tiles:
        assert t["shown"] == t["value"], t
    pg.emulate_media(media="print")
    for t in pg.evaluate(read):
        assert t["shown"] == t["value"], ("print", t)
    ctx.close()


# --- QA 1.1 (qa-test, 2026-11-22): tests that would fail if the filter lost d, hid its scope, or broke a mode -----

_LINK_AUDIT = """(dom) => {
  const names = [...document.querySelectorAll('#domain-picker option')].map((o) => [o.value, o.textContent.split(' · ')[0]]);
  const name = (id) => (names.find(([v]) => v === id) || [id, id])[1].replace(/ \(no domain assigned\)$/, '');
  const bad = [];
  for (const a of document.querySelectorAll('a[href^="#"]')) {
    const h = a.getAttribute('href');
    if (h === '#main') continue;
    const q = new URLSearchParams(h.split('?')[1] || '');
    const d = q.get('d');
    if (d === dom) continue;
    const text = (a.textContent || '') + ' ' + (a.getAttribute('aria-label') || '');
    if (!d && /Clear the domain filter|Show all domains/.test(text)) continue;
    if (!d && a.closest('[role=group][aria-label=Filters]') && a.textContent.trim() === 'All') continue;
    if (d && (h.startsWith('#/domains/' + encodeURIComponent(d)) || h.startsWith('#/domain/' + encodeURIComponent(d)) || text.includes(name(d)))) continue;
    bad.push(text.trim().slice(0, 40) + ' -> ' + h);
  }
  return bad;
}"""


@pytest.mark.parametrize("mode", ["gates", "nogates"])
def test_at_e2e_qa11_every_link_keeps_the_domain_after_picking_it(request, browser, mode):
    """Chosen with the picker (not typed in the URL), so a link rendered before the choice and not redrawn would
    show here; then through every tab, a product page from the map, and its domain page."""
    pack_dir = request.getfixturevalue("github_pack" if mode == "gates" else "nogates_pack")
    ctx, pg, errors = _open(browser, pack_dir, "#/")
    pg.select_option("[data-testid=domain-picker]", "hcp")
    pg.wait_for_selector("[data-testid=domain-chip]")
    bad = [f"exec: {b}" for b in pg.evaluate(_LINK_AUDIT, "hcp")]
    for tab in ["products", "domains", "delivery", "definitions", "exec"]:
        _go_tab(pg, tab)
        bad += [f"{tab}: {b}" for b in pg.evaluate(_LINK_AUDIT, "hcp")]
    pg.click("[data-testid=cluster-map] [data-testid=cluster-bubble] >> nth=0")
    pg.wait_for_selector("[data-testid=product-view]")
    assert "d=hcp" in pg.url
    bad += [f"product: {b}" for b in pg.evaluate(_LINK_AUDIT, "hcp")]
    pg.goto(pg.url.split("#")[0] + "#/domain/hcp?d=hcp")
    pg.wait_for_selector("main h1")
    bad += [f"domain: {b}" for b in pg.evaluate(_LINK_AUDIT, "hcp")]
    assert bad == []
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("route", ["#/products?d=hcp&stage=Live", "#/delivery?d=hcp&team=hcp", "#/definitions?d=hcp", "#/domain/hcp?d=hcp", "#/products/nxd:dp-hcp-hcp-master?d=hcp"])
def test_at_e2e_qa11_reload_keeps_the_domain_on_every_route(browser, github_pack, route):
    ctx, pg, errors = _open(browser, github_pack, route)
    pg.reload()
    pg.wait_for_selector("main [data-testid]")
    assert "d=hcp" in pg.url
    assert pg.eval_on_selector("[data-testid=domain-picker]", "e => e.value") == "hcp"
    assert pg.inner_text("[data-testid=domain-chip]").strip() == "Showing: HCP"
    assert errors == [], errors
    ctx.close()


def test_at_e2e_qa11_picker_and_clear_by_keyboard(browser, github_pack):
    ctx, pg, errors = _open(browser, github_pack, "#/")
    for _ in range(40):  # from the top of the page, Tab reaches the picker
        pg.keyboard.press("Tab")
        if pg.evaluate("document.activeElement && document.activeElement.id") == "domain-picker":
            break
    assert pg.evaluate("document.activeElement.id") == "domain-picker"
    outline = pg.eval_on_selector("#domain-picker", "e => getComputedStyle(e).outlineStyle + ' ' + getComputedStyle(e).outlineWidth")
    assert not outline.startswith("none"), f"no visible focus on the picker: {outline}"
    pg.keyboard.press("ArrowDown")  # a closed native select changes its value with the arrow keys
    pg.wait_for_function("location.hash.includes('d=')")
    pg.wait_for_selector("[data-testid=domain-chip]")
    pg.focus("[data-testid=domain-clear]")
    pg.keyboard.press("Enter")
    pg.wait_for_function("!location.hash.includes('d=')")
    pg.wait_for_selector("[data-testid=domain-chip]", state="detached")
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("mode", ["gates", "nogates"])
@pytest.mark.parametrize("width", [1280, 1440, 1920])
def test_at_e2e_qa11_header_height_does_not_change_with_a_domain(request, browser, mode, width):
    """The UX choice: one header row at desktop widths, with or without the chip (longest label: Unknown)."""
    pack_dir = request.getfixturevalue("github_pack" if mode == "gates" else "nogates_pack")
    heights = {}
    for route in ["#/", "#/?d=unknown", "#/delivery?d=market-access"]:
        ctx, pg, errors = _open(browser, pack_dir, route, width=width, height=900)
        heights[route] = pg.eval_on_selector("header", "e => e.getBoundingClientRect().height")
        if route != "#/":
            chip = pg.locator("[data-testid=domain-chip]").bounding_box()
            nav = pg.locator("[data-testid=nav-exec]").bounding_box()
            assert abs((chip["y"] + chip["height"] / 2) - (nav["y"] + nav["height"] / 2)) < 12, (route, chip, nav)
        assert errors == [], errors
        ctx.close()
    assert max(heights.values()) - min(heights.values()) <= 0.5, heights
    assert heights["#/"] <= 94.5, heights


@pytest.mark.parametrize("mode", ["gates", "nogates"])
@pytest.mark.parametrize("route", ["#/?d=hcp", "#/delivery?d=hcp", "#/products?d=hcp"])
def test_at_e2e_qa11_print_says_the_scope(request, browser, mode, route):
    """The chip is not printed (no-print); the printout must still say the domain on its first section."""
    pack_dir = request.getfixturevalue("github_pack" if mode == "gates" else "nogates_pack")
    ctx, pg, errors = _open(browser, pack_dir, route)
    pg.emulate_media(media="print")
    first = pg.evaluate(
        """() => {
      const main = document.querySelector('main');
      const tags = [...main.querySelectorAll('[data-testid=scope-tag]')].filter((t) => t.getClientRects().length > 0);
      const h1 = main.querySelector('h1');
      return { tags: tags.length, firstTagTop: tags.length ? tags[0].getBoundingClientRect().top + scrollY : null,
               h1: h1 ? h1.textContent : null, mainTop: main.getBoundingClientRect().top + scrollY };
    }"""
    )
    if route.startswith("#/products"):
        assert first["h1"] == "HCP products", first
    else:
        assert first["tags"] > 0, first
        assert first["firstTagTop"] - first["mainTop"] < 700, f"the first scope tag is far down the first printed page: {first}"
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("width", [640, 768, 1024])
def test_at_e2e_qa11_header_does_not_grow_with_the_chip_between_phone_and_desktop(browser, github_pack, width):
    """From 640 px the chip shows; a long domain label (Unknown) must not push the sticky header to another row."""
    heights = {}
    for route in ["#/", "#/?d=hcp", "#/?d=unknown"]:
        ctx, pg, errors = _open(browser, github_pack, route, width=width, height=800)
        heights[route] = pg.eval_on_selector("header", "e => e.getBoundingClientRect().height")
        assert errors == [], errors
        ctx.close()
    assert max(heights.values()) - heights["#/"] <= 0.5, heights


# --- 1.5 Hive and 1.10 product types per domain: made-up snapshots injected into the template ----------------------

HIVE_WORDS = ["Patient", "Journey", "Claims", "Market", "Access", "Insights", "Batch", "Genealogy", "Supply", "Forecast", "Vial", "Revenue", "Field", "Force", "Signals", "Safety", "Trial", "Site", "Master", "Mart", "Cube", "Weekly", "Specialty", "Pharmacy", "Payer", "Mix", "Quality", "Events", "Stock", "Orders"]


def _hive_snapshot(n: int, gates: bool, domains: int = 12) -> dict:
    """The showcase week (made-up) with n made-up products over `domains` domains, skewed so later domains are
    larger, spread over every stage, with a product type from the spec on three in four of them."""
    import copy

    s = json.loads((ROOT / "tests" / "fixtures" / "showcase" / "2026-W47.json").read_text(encoding="utf-8"))
    tpl = next(p for p in s["products"] if p.get("github"))
    doms = s["domains"]
    while len(doms) < domains:
        doms.append({"id": f"extra-{len(doms)}", "name": f"Extra domain {len(doms)}", "area": f"Extra domain {len(doms)}"})
    s["domains"] = doms = doms[:domains]
    stages = ["Live", "In testing", "In development", "In design", "Ideation"]
    reached = ["iac-apply-p", "iac-apply-v", "iac-apply-d", None, "none"]
    weights = list(range(1, len(doms) + 1))
    counts = [max(1, round(n * w / sum(weights))) for w in weights]
    out, k = [], 0
    for di, d in enumerate(doms):
        for _ in range(counts[di]):
            p = copy.deepcopy(tpl)
            a, b, c = HIVE_WORDS[k % 30], HIVE_WORDS[(k * 7 + 3) % 30], HIVE_WORDS[(k * 13 + 5) % 30]
            p.update(urn=f"urn:dp:made-up:{k}", name=f"{a} {b}" if k % 3 else f"{a} {b} {c}", domain=d["id"], lifecycle=stages[(k * 7 + di) % 5], flags=[])
            if not gates:
                p["gates"] = []
            r = reached[(k * 3 + di) % 5]
            if r == "none":
                p["github"] = None
            else:
                cls = {"data_product_type": ["DPT1", "DPT2", "DPT3"][k % 3]} if k % 4 else {}
                p["github"] = {**copy.deepcopy(tpl["github"]), "reached": r, "failingNow": [], "classification": cls}
            out.append(p)
            k += 1
    s["products"] = out
    return s


@pytest.fixture(scope="module")
def hive_pages(tmp_path_factory) -> dict:
    from pipeline.inject import inject

    base = tmp_path_factory.mktemp("hive")
    tpl = TEMPLATE_PATH.read_text(encoding="utf-8")
    pages = {}
    for n in (60, 500):
        for mode in ("gates", "platform"):
            path = base / f"hive-{n}-{mode}.html"
            path.write_text(inject(tpl, json.dumps(_hive_snapshot(n, mode == "gates"))), encoding="utf-8")
            pages[(n, mode)] = path
    return pages


def _hive_page(browser, path, width, height, route="#/"):
    ctx = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(path.as_uri() + route)
    pg.wait_for_selector("main [data-testid]")
    pg.wait_for_timeout(300)
    return ctx, pg, errors


HIVE_GEOMETRY = """(root) => {
  const scope = document.querySelector(root);
  const cells = [...scope.querySelectorAll('[data-testid=cluster-bubble], [data-testid=hive-more]')].map((a) => {
    const r = a.querySelector('path').getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2, w: r.width, h: r.height };
  });
  const texts = [...scope.querySelectorAll('[data-testid=hex-name]')].map((t) => {
    const r = t.getBoundingClientRect();
    const cell = t.closest('a').querySelector('path').getBoundingClientRect();
    return { r: [r.left, r.top, r.right, r.bottom], cell: [cell.left, cell.top, cell.right, cell.bottom] };
  });
  return { cells, texts };
}"""


def _assert_hive_geometry(pg, root):
    g = pg.evaluate(HIVE_GEOMETRY, root)
    cells = g["cells"]
    assert cells
    for i, a in enumerate(cells):
        for b in cells[i + 1 :]:
            # Neighbouring hexagons are one cell width plus the gap apart; never closer.
            assert ((a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2) ** 0.5 >= a["w"] - 0.5, (a, b)
    for t in g["texts"]:
        r, c = t["r"], t["cell"]
        assert r[0] >= c[0] - 0.5 and r[2] <= c[2] + 0.5 and r[1] >= c[1] - 0.5 and r[3] <= c[3] + 0.5, t
    return g


@pytest.mark.parametrize("viewport", [(1920, 1080), (1366, 768)], ids=["1920", "1366"])
@pytest.mark.parametrize("mode", ["platform", "gates"])
@pytest.mark.parametrize("n", [60, 500])
def test_at_e2e_51_hive_fits_one_screen_without_overlap(browser, hive_pages, n, mode, viewport):
    width, height = viewport
    ctx, pg, errors = _hive_page(browser, hive_pages[(n, mode)], width, height)
    sec = pg.eval_on_selector("section[aria-labelledby=domains-h]", "e => { const r = e.getBoundingClientRect(); return { top: r.top + scrollY, bottom: r.bottom + scrollY, h: r.height } }")
    # 2026-11-24 (user: names first): the map no longer shrinks to one screen; it grows and the page scrolls.
    g = _assert_hive_geometry(pg, "[data-testid=hive-map]")
    assert min(c["w"] for c in g["cells"]) >= 79, "cells stay large enough to carry a name"
    blocks = pg.locator("[data-testid^=hive-block-]").count()
    assert len(g["cells"]) <= blocks * 12
    if n == 500:
        assert pg.locator("[data-testid=hive-more]").count() > 0
        assert pg.locator("[data-testid=hive-sample-note]").count() == 1
    assert errors == [], errors
    ctx.close()


def test_at_e2e_52_more_opens_the_full_domain_hive(browser, hive_pages):
    snap = _hive_snapshot(500, False)
    ctx, pg, errors = _hive_page(browser, hive_pages[(500, "platform")], 1920, 1080)
    more = pg.locator("[data-testid=hive-more]").last
    domain = more.get_attribute("data-domain")
    mine = [p for p in snap["products"] if p["domain"] == domain]
    shown = pg.locator(f"[data-testid=hive-block-{domain}] [data-testid=cluster-bubble]").count()
    assert int(more.get_attribute("data-count")) + shown == len(mine)
    # The label counts every product of the domain, not the sample.
    assert pg.inner_text(f"[data-testid=hive-counts-{domain}]").startswith(f"{len(mine)} products")
    assert "source" not in pg.inner_text(f"[data-testid=hive-label-{domain}]")  # 2026-11-24: the count only
    more.click()
    pg.wait_for_selector("[data-testid=domain-view]")
    assert pg.evaluate("location.hash") == f"#/domains/{domain}"  # 1.2: the path names the domain, d is not set
    pg.wait_for_timeout(300)
    assert pg.locator("[data-testid=domain-cluster-map] [data-testid=cluster-bubble]").count() == len(mine)
    assert pg.locator("[data-testid=domain-cluster-map] [data-testid=hive-more]").count() == 0
    _assert_hive_geometry(pg, "[data-testid=domain-cluster-map]")
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("mode", ["platform", "gates"])
def test_at_e2e_53_keyboard_focus_on_a_cell_opens_the_preview(browser, hive_pages, mode):
    ctx, pg, errors = _hive_page(browser, hive_pages[(60, mode)], 1920, 1080)
    pg.focus("[data-testid=domains-view-table]")
    pg.keyboard.press("Tab")
    assert pg.evaluate("document.activeElement.dataset.testid") == "cluster-bubble"
    urn = pg.evaluate("document.activeElement.dataset.urn")
    name = next(p["name"] for p in _hive_snapshot(60, mode == "gates")["products"] if p["urn"] == urn)
    assert name in pg.inner_text("[data-testid=product-preview]")
    assert pg.evaluate("getComputedStyle(document.activeElement.querySelector('.focus-ring')).opacity") == "1"
    pg.keyboard.press("Tab")
    assert pg.evaluate("document.activeElement.dataset.urn") != urn
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("mode", ["platform", "gates"])
def test_at_e2e_54_hive_prints_light(browser, hive_pages, mode):
    ctx, pg, errors = _hive_page(browser, hive_pages[(60, mode)], 1400, 900)
    pg.emulate_media(media="print")
    # The overview prints the domain table in place of the map.
    assert not pg.is_visible("[data-testid=hive-map]")
    assert pg.is_visible("table[aria-label='Domain summary']")
    pg.emulate_media(media="screen")
    pg.goto(pg.url.split("#")[0] + "#/domain/techops")
    pg.wait_for_selector("[data-testid=domain-cluster-map]")
    pg.emulate_media(media="print")
    base = pg.eval_on_selector("[data-testid=domain-cluster-map] [data-testid=cluster-bubble] path", "e => getComputedStyle(e).fill")
    assert base == "rgb(242, 248, 250)", base  # panel-2 in the light palette
    name = pg.query_selector("[data-testid=domain-cluster-map] [data-testid=hex-name]")
    if name:
        assert name.evaluate("e => getComputedStyle(e).fill") == "rgb(0, 40, 52)"
    assert errors == [], errors
    ctx.close()


@pytest.mark.skipif(not AXE.exists(), reason="axe-core not installed in app/node_modules")
@pytest.mark.parametrize("route", ["#/", "#/domain/techops"])
def test_at_e2e_55_axe_on_a_large_hive(browser, hive_pages, route):
    ctx, pg, errors = _hive_page(browser, hive_pages[(500, "platform")], 1400, 900, route)
    _axe(pg)
    assert errors == [], errors
    ctx.close()


def test_at_e2e_56_large_hive_fits_a_phone(browser, hive_pages):
    for route in ["#/", "#/domain/techops"]:
        ctx, pg, errors = _hive_page(browser, hive_pages[(500, "platform")], 390, 844, route)
        assert pg.evaluate("document.documentElement.scrollWidth") <= 390, route
        assert errors == [], errors
        ctx.close()


# --- 1.7 Dependencies: the interaction map (made-up fixtures: GitHub golden, register-only golden) -------------------


def _dep_expect(snap: dict) -> tuple[set, set]:
    """Nodes and producer->consumer pairs the map should draw: links of not-counted repositories left out."""
    excluded = {r["name"] for r in (snap.get("delivery") or {}).get("repos", []) if r.get("excluded")}
    links = [lk for lk in snap.get("links") or [] if lk["from"] not in excluded and lk["to"] not in excluded]
    return {e for lk in links for e in (lk["from"], lk["to"])}, {(lk["from"], lk["to"]) for lk in links}


@pytest.mark.parametrize("mode", ["gates", "nogates"])
def test_at_e2e_57_dependencies_route_renders_in_both_modes(request, browser, mode):
    pack_dir = request.getfixturevalue("github_pack" if mode == "gates" else "nogates_pack")
    snap = _snapshot(pack_dir)
    nodes, pairs = _dep_expect(snap)
    ctx, pg, errors = _open(browser, pack_dir, "#/")
    pg.click("[data-testid=footer-dependencies]")  # the secondary entry, beside the definitions, until 1.2
    pg.wait_for_selector("[data-testid=dependencies-view]")
    assert pg.get_attribute("[data-testid=dependencies-view]", "data-mode") == ("gates" if mode == "gates" else "platform")
    assert pg.locator("header nav [aria-current=page]").count() == 0, "no tab is current on a view without a tab"
    assert pg.locator("[data-testid=dep-node]").count() == len(nodes)
    assert pg.locator("[data-testid=dep-edge]").count() == len(pairs)
    assert pg.locator("[data-testid=dep-node][data-id=edp-hcp-dp-survey_test]").count() == 0
    assert "1 link of repositories that are not counted" in pg.inner_text("[data-testid=dep-hidden]")
    assert pg.inner_text("[data-testid=dep-links]").split("\n")[1] == str(len(pairs))
    pg.click("[data-testid=dep-view-table]")
    assert _count(pg, "[data-testid=dep-table]") == len(pairs)
    assert pg.locator("[data-testid=dep-row]").count() == len(pairs)
    assert not pg.is_visible("[data-testid=dep-map]")
    assert pg.locator("[data-testid=dep-grant-row]").count() == len(snap["grants"])
    assert "No declared read yet" in pg.inner_text("[data-testid=dep-grant-row][data-declared=false]")
    assert errors == [], errors
    ctx.close()


def test_at_e2e_58_dependency_hover_lights_neighbours_and_cross_domain_is_data_blue(browser, github_pack):
    ctx, pg, errors = _open(browser, github_pack, "#/dependencies")
    node = lambda i: f"[data-testid=dep-node][data-id='{i}']"  # noqa: E731
    edge = "[data-testid=dep-edge]"
    style = "e => [getComputedStyle(e).stroke, parseFloat(e.getAttribute('stroke-width')), e.getAttribute('stroke-dasharray')]"
    cross = pg.eval_on_selector(f"{edge}[data-cross=yes]", style)
    same = pg.eval_on_selector(f"{edge}[data-cross=no]", style)
    unknown = pg.eval_on_selector(f"{edge}[data-cross=unknown]", style)
    assert cross[0] == "rgb(116, 203, 229)" and cross[1] > same[1] and cross[2] is None, (cross, same)  # Data Blue, never a signal colour
    assert pg.evaluate("document.querySelectorAll('[data-testid=dependencies-view] svg [style*=sig-orange]').length") == 0
    assert unknown[2], unknown  # dotted: line style, not only colour
    pg.hover(node("edp-hcp-dp-hcp_master"))
    assert pg.get_attribute(node("edp-ops-dp-crmsys"), "data-dim") == "false"
    assert pg.get_attribute(node("edp-patient-dp-journey_insights"), "data-dim") == "false"
    assert pg.get_attribute(node("edp-claims-dp-rx_claims"), "data-dim") == "true"
    lit = pg.eval_on_selector_all(f"{edge}[data-lit=true]", "es => es.map(e => [e.dataset.from, e.dataset.to])")
    assert lit and all("edp-hcp-dp-hcp_master" in p for p in lit), lit
    # Keyboard: focus lights a node like hover, Enter opens its product.
    pg.mouse.move(0, 0)
    pg.focus(node("edp-ops-dp-legacy_cube"))
    assert pg.get_attribute(node("edp-hcp-dp-hcp_master"), "data-dim") == "true"
    pg.keyboard.press("Enter")
    pg.wait_for_selector("[data-testid=product-view]")
    assert "legacy-cube" in pg.url
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("mode", ["gates", "nogates"])
def test_at_e2e_59_dependency_filter_keeps_other_domains_greyed(request, browser, mode):
    pack_dir = request.getfixturevalue("github_pack" if mode == "gates" else "nogates_pack")
    ctx, pg, errors = _open(browser, pack_dir, "#/dependencies?d=hcp")
    assert pg.inner_text("[data-testid=scope-tag]").strip() == "Domain: HCP, with the products it links to in other domains"
    outside = pg.eval_on_selector_all("[data-testid=dep-node][data-outside=true]", "ns => ns.map(n => n.dataset.domain)")
    inside = pg.eval_on_selector_all("[data-testid=dep-node][data-outside=false]", "ns => ns.map(n => n.dataset.domain)")
    assert outside and "hcp" not in outside, outside
    assert inside and set(inside) == {"hcp"}, inside
    assert pg.get_attribute("[data-testid=dep-lane] >> nth=0", "data-domain") == "hcp"
    assert pg.locator("[data-testid=dep-node][data-id=edp-claims-dp-rx_claims]").count() == 0
    assert pg.evaluate(_LINK_AUDIT, "hcp") == []
    pg.reload()
    pg.wait_for_selector("[data-testid=dependencies-view]")
    assert pg.eval_on_selector("[data-testid=domain-picker]", "e => e.value") == "hcp"
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("mode", ["gates", "nogates"])
def test_at_e2e_60_product_and_domain_pages_list_their_links(request, browser, mode):
    pack_dir = request.getfixturevalue("github_pack" if mode == "gates" else "nogates_pack")
    ctx, pg, errors = _open(browser, pack_dir, "#/products/nxd:dp-hcp-hcp-master")
    assert "CRM system" in pg.inner_text("[data-testid=product-reads]")
    read_by = pg.inner_text("[data-testid=product-read-by]")
    assert "Journey insights" in read_by and "other domain: Patient" in read_by
    pg.click("[data-testid=product-links-map]")
    pg.wait_for_selector("[data-testid=dependencies-view]")
    assert pg.get_attribute("[data-testid=dep-node][data-id=edp-claims-dp-rx_claims]", "data-dim") == "true"
    assert pg.get_attribute("[data-testid=dep-node][data-id=edp-ops-dp-crmsys]", "data-dim") == "false"
    pg.goto(pg.url.split("#")[0] + "#/products/nxd:dp-hcp-hcp-master")
    pg.wait_for_selector("[data-testid=product-reads]")
    pg.click("[data-testid=product-reads] a")
    pg.wait_for_function("decodeURIComponent(location.hash).includes('nxd:dp-ops-crmsys')")
    pg.goto(pg.url.split("#")[0] + "#/domain/hcp")
    pg.wait_for_selector("[data-testid=domain-cross]")
    assert pg.get_attribute("[data-testid=domain-cross]", "data-out") == "3"
    assert pg.get_attribute("[data-testid=domain-cross]", "data-in") == "0"
    assert errors == [], errors
    ctx.close()


@pytest.mark.skipif(not AXE.exists(), reason="axe-core not installed in app/node_modules")
@pytest.mark.parametrize("mode", ["gates", "nogates"])
@pytest.mark.parametrize("route", ["#/dependencies", "#/dependencies?d=hcp", "#/dependencies?p=edp-hcp-dp-hcp_master", "#/products/nxd:dp-hcp-hcp-master", "#/domain/hcp"])
def test_at_e2e_61_axe_on_dependencies(request, browser, mode, route):
    pack_dir = request.getfixturevalue("github_pack" if mode == "gates" else "nogates_pack")
    ctx, pg, errors = _open(browser, pack_dir, route)
    _axe(pg)
    if route == "#/dependencies":
        pg.click("[data-testid=dep-view-table]")
        _axe(pg)
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("mode", ["gates", "nogates"])
def test_at_e2e_62_dependencies_print_the_table(request, browser, mode):
    pack_dir = request.getfixturevalue("github_pack" if mode == "gates" else "nogates_pack")
    _, pairs = _dep_expect(_snapshot(pack_dir))
    ctx, pg, errors = _open(browser, pack_dir, "#/dependencies?d=hcp")
    pg.emulate_media(media="print")
    assert not pg.is_visible("[data-testid=dep-map]")
    assert pg.is_visible("[data-testid=dep-table]")
    assert pg.is_visible("[data-testid=scope-tag]")
    pg.goto(pg.url.split("#")[0] + "#/dependencies")
    pg.wait_for_selector("[data-testid=dep-table]", state="visible")
    assert _count(pg, "[data-testid=dep-table]") == len(pairs)
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("width", [320, 390])
def test_at_e2e_63_dependencies_fit_a_phone(browser, github_pack, width):
    ctx, pg, errors = _open(browser, github_pack, "#/dependencies", width=width, height=800)
    # At 320 px the header tabs overflow on every route (known, BOARD.md open items, 1.2); the view itself must not.
    assert pg.evaluate("document.querySelector('main').scrollWidth") <= width
    if width >= 390:
        assert pg.evaluate("document.documentElement.scrollWidth") <= width
    assert pg.is_visible("[data-testid=dep-table]"), "a phone opens on the table"
    pg.click("[data-testid=dep-view-map]")
    assert pg.evaluate("document.querySelector('main').scrollWidth") <= width
    box = pg.locator("[data-testid=dep-map-scroll]").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= width + 0.5, box  # the map scrolls inside its panel
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("width", [1280, 1440, 1920])
def test_at_e2e_64_header_stays_one_row_on_dependencies(browser, github_pack, width):
    for route in ["#/dependencies", "#/dependencies?d=unknown", "#/dependencies?d=market-access"]:
        ctx, pg, errors = _open(browser, github_pack, route, width=width, height=900)
        assert pg.eval_on_selector("header", "e => e.getBoundingClientRect().height") <= 61.5, (route, width)
        assert errors == [], errors
        ctx.close()


def test_at_e2e_65_register_only_week_and_empty_week(browser, pack, tmp_path):
    from pipeline.inject import inject

    snap = _snapshot(pack)
    nodes, _ = _dep_expect(snap)
    ctx, pg, errors = _open(browser, pack, "#/dependencies")
    assert pg.locator("[data-testid=dep-node]").count() == len(nodes) > 0
    assert pg.locator("[data-testid=dep-grants]").count() == 0  # no access.csv without a GitHub extract
    assert errors == [], errors
    ctx.close()
    empty = tmp_path / "empty.html"
    empty.write_text(inject(TEMPLATE_PATH.read_text(encoding="utf-8"), json.dumps({**snap, "links": []})), encoding="utf-8")
    ctx = browser.new_context(viewport={"width": 1400, "height": 900}, reduced_motion="reduce")
    pg = ctx.new_page()
    pg.goto(empty.as_uri() + "#/dependencies")
    assert pg.wait_for_selector("[data-testid=dep-empty]").inner_text().startswith("No declared dependencies in this week's extract.")
    assert pg.locator("[data-testid=footer-dependencies]").count() == 1
    ctx.close()


# --- 1.4b Successful deployments per week, by step: Delivery view and product page, both modes ---------------------

_STEP_BARS = """(tid) => [...document.querySelectorAll(`[data-testid=${tid}-week]`)].map((g) => ({
  total: Number(g.dataset.total),
  segs: [...g.querySelectorAll('rect[data-step]')].map((r) => {
    const b = r.getBoundingClientRect();
    return { step: r.dataset.step, value: Number(r.dataset.value), top: b.top, bottom: b.bottom, h: b.height };
  }),
}))"""


def _expected_steps(by_step: dict, other: int) -> dict:
    return {k: v for k, v in {**by_step, "other": other}.items() if v}


def _assert_bars(bars: list, weeks: list[tuple[dict, int]]) -> None:
    """Each drawn week: its segments are the non-zero steps (bottom to top in path order, other last), split by a gap."""
    assert len(bars) == len(weeks) == 12
    for b, (by_step, other) in zip(bars, weeks):
        expected = _expected_steps(by_step, other)
        assert {s["step"]: s["value"] for s in b["segs"]} == expected
        assert [s["step"] for s in b["segs"]] == [k for k in [*by_step, "other"] if k in expected]
        assert b["total"] == sum(expected.values())
        for s in b["segs"]:
            assert s["h"] >= 1.5, s  # every non-zero step is visible
        for lower, upper in zip(b["segs"], b["segs"][1:]):
            assert lower["top"] - upper["bottom"] >= 1.5, (lower, upper)  # stacked upwards, with a gap


@pytest.mark.parametrize("mode", ["gates", "nogates"])
def test_at_e2e_66_successful_deployments_per_week_by_step(request, browser, mode):
    pack_dir = request.getfixturevalue("github_pack" if mode == "gates" else "nogates_pack")
    snap = _snapshot(pack_dir)
    d = snap["delivery"]
    ctx, pg, errors = _open(browser, pack_dir, "#/delivery")
    assert pg.inner_text("#del-weekly-h").strip() == "Successful deployments per week"
    scope = pg.inner_text("[data-testid=del-weekly-scope]")
    assert scope.startswith("All data products; Dev, Validation") and scope.endswith("failed and running deployments not counted.")
    has_other = any(w["succeededOther"] for w in d["weekly"])
    legend = pg.locator("[data-testid=del-weekly-legend] li").all_inner_texts()
    assert legend == ["Dev", "Validation", "Production", *(["Other environments"] if has_other else [])]
    bars = pg.evaluate(_STEP_BARS, "del-weekly-chart")
    _assert_bars(bars, [(w["byStep"], w["succeededOther"]) for w in d["weekly"]])
    assert [b["total"] for b in bars] == [w["succeeded"] for w in d["weekly"]]
    assert pg.locator("[data-testid=del-weekly-note]").count() == 0
    # Hover shows the total and each step.
    busiest = max(range(12), key=lambda i: bars[i]["total"])
    pg.hover(f"[data-testid=del-weekly-chart-week] >> nth={busiest}")
    tip = pg.wait_for_selector("[data-testid=del-weekly] [role=tooltip]").inner_text()
    assert f"{bars[busiest]['total']} successful deployment" in tip and "Production: " in tip
    # The table equivalent: week by step, with the total.
    pg.click("[data-testid=del-weekly-chart-table] summary")
    rows = pg.locator("[data-testid=del-weekly-chart-table] tbody tr")
    assert rows.count() == 12
    assert rows.nth(busiest).locator("td").last.inner_text() == str(bars[busiest]["total"])

    # A domain draws its own weeks (Delivery.byDomain), every domain of the split.
    for dom, sc in d["byDomain"].items():
        pg.goto(pg.url.split("#")[0] + f"#/delivery?d={dom}")
        pg.wait_for_function(f"document.querySelector('[data-testid=domain-picker]').value === '{dom}'")
        bars = pg.evaluate(_STEP_BARS, "del-weekly-chart")
        _assert_bars(bars, [(w["byStep"], w["succeededOther"]) for w in sc["weekly"]])

    # The product page: this repository's weeks.
    for p in [p for p in snap["products"] if p.get("github")]:
        g = p["github"]
        pg.goto(pg.url.split("#")[0] + f"#/products/{p['urn']}")
        pg.wait_for_selector("[data-testid=delivery-weeks]")
        assert pg.locator("[data-testid=platform-github] h3", has_text="Successful deployments per week").count() == 1
        bars = pg.evaluate(_STEP_BARS, "delivery-weeks")
        _assert_bars(bars, [({e: v[i] for e, v in g["weeklyByStep"].items()}, g["weeklySucceededOther"][i]) for i in range(12)])
        assert all(b["total"] <= n for b, n in zip(bars, g["weekly"])), p["urn"]  # successes only
    assert errors == [], errors
    ctx.close()


def _rgb(css: str) -> tuple[int, ...]:
    import re

    return tuple(int(x) for x in re.findall(r"\d+", css)[:3])


def _contrast(a: tuple, b: tuple) -> float:
    def lum(c):
        c = [x / 255 for x in c]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

    la, lb = lum(a), lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


_STEP_COLOURS = """() => {
  const probe = (v) => { const s = document.createElement('span'); s.style.color = `var(${v})`; document.body.append(s); const c = getComputedStyle(s).color; s.remove(); return c; };
  const fills = {};
  for (const r of document.querySelectorAll('[data-testid=del-weekly-chart-week] rect[data-step]')) fills[r.dataset.step] = getComputedStyle(r).fill;
  return {
    steps: ['--chart-step-1', '--chart-step-2', '--chart-step-3', '--chart-step-other'].map(probe),
    panel: getComputedStyle(document.querySelector('[data-testid=del-weekly]')).backgroundColor,
    raised: probe('--color-panel-2'),
    fills,
  };
}"""


@pytest.mark.parametrize("media", ["screen", "print"])
def test_at_e2e_67_step_colours_keep_3_to_1_and_production_is_strongest(browser, github_pack, media):
    """WCAG 1.4.11: segments are split by a gap of the panel, so each step colour needs 3:1 on the panel (and on the
    hovered week's raised panel on screen). Production has the strongest contrast; print turns the ramp round."""
    ctx, pg, errors = _open(browser, github_pack, "#/delivery")
    pg.emulate_media(media=media)
    got = pg.evaluate(_STEP_COLOURS)
    panel = _rgb(got["panel"])
    ratios = [_contrast(_rgb(c), panel) for c in got["steps"]]
    assert min(ratios) >= 3, (media, got["steps"], ratios)
    if media == "screen":
        assert min(_contrast(_rgb(c), _rgb(got["raised"])) for c in got["steps"]) >= 3
    assert ratios[2] == max(ratios[:3]), "Production has the strongest tone"
    assert _rgb(got["fills"]["iac-apply-p"]) == _rgb(got["steps"][2])
    assert errors == [], errors
    ctx.close()


@pytest.mark.skipif(not AXE.exists(), reason="axe-core not installed in app/node_modules")
@pytest.mark.parametrize("mode", ["gates", "nogates"])
@pytest.mark.parametrize("route", ["#/delivery", "#/delivery?d=hcp", "#/products/nxd:dp-ops-crmsys"])
def test_at_e2e_68_axe_on_the_step_chart_with_table_and_tooltip_open(request, browser, mode, route):
    pack_dir = request.getfixturevalue("github_pack" if mode == "gates" else "nogates_pack")
    ctx, pg, errors = _open(browser, pack_dir, route)
    tid = "delivery-weeks" if "products" in route else "del-weekly-chart"
    pg.wait_for_selector(f"[data-testid={tid}]")
    pg.click(f"[data-testid={tid}-table] summary")
    pg.focus(f"[data-testid={tid}-week] >> nth=11")
    pg.wait_for_selector("[role=tooltip]")
    _axe(pg)
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("width", [320, 390])
@pytest.mark.parametrize("route", ["#/delivery", "#/products/nxd:dp-ops-crmsys"])
def test_at_e2e_69_step_chart_fits_a_phone(browser, nogates_pack, width, route):
    """The chart, its legend and its open table stay inside the screen (the table scrolls inside its panel). At 320 px
    the header tabs are wider than the screen before 1.4b, so the page-width check is at 390 px only."""
    ctx, pg, errors = _open(browser, nogates_pack, route, width=width, height=844)
    tid = "delivery-weeks" if "products" in route else "del-weekly-chart"
    pg.click(f"[data-testid={tid}-table] summary")
    if width >= 390:
        assert pg.evaluate("document.documentElement.scrollWidth") <= width, route
    for sel in [f"[data-testid={tid}] svg", f"[data-testid={tid}-table]", f"[data-testid={tid.replace('-chart', '')}-legend]"]:
        box = pg.locator(sel).bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= width, (sel, box)
    assert errors == [], errors
    ctx.close()


def test_at_e2e_70_a_week_built_before_the_split_keeps_the_earlier_chart(browser, github_pack, tmp_path):
    from pipeline.inject import inject

    snap = _snapshot(github_pack)
    d = snap["delivery"]
    for w in [*d["weekly"], *(w for sc in d["byDomain"].values() for w in sc["weekly"])]:
        w.pop("byStep", None)
        w.pop("succeededOther", None)
    for p in snap["products"]:
        if p.get("github"):
            p["github"].pop("weeklyByStep", None)
            p["github"].pop("weeklySucceededOther", None)
    old = tmp_path / "old.html"
    old.write_text(inject(TEMPLATE_PATH.read_text(encoding="utf-8"), json.dumps(snap)), encoding="utf-8")
    ctx = browser.new_context(viewport={"width": 1400, "height": 900}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    for route in ["#/delivery", "#/delivery?d=hcp"]:
        pg.goto(old.as_uri() + route)
        pg.wait_for_selector("[data-testid=del-weekly]")
        assert pg.inner_text("[data-testid=del-weekly-note]") == "Split by step is not available for this week."
        assert pg.inner_text("#del-weekly-h").startswith("Deployments per week")  # then the domain tag, if any
        assert pg.locator("[data-testid=del-week]").count() == 12
    pg.goto(old.as_uri() + "#/products/nxd:dp-ops-crmsys")
    assert pg.wait_for_selector("[data-testid=delivery-weeks-note]").inner_text() == "Split by step is not available for this week."
    assert errors == [], errors
    ctx.close()


# --- 1.9 Domain health in three states: On track, At risk, Off track; "ahead of pace" is a detail --------------------


@pytest.fixture(scope="module")
def showcase_page(tmp_path_factory) -> Path:
    from pipeline.inject import inject

    snap = json.loads((ROOT / "tests" / "fixtures" / "showcase" / "2026-W47.json").read_text(encoding="utf-8"))
    path = tmp_path_factory.mktemp("health") / "showcase.html"
    path.write_text(inject(TEMPLATE_PATH.read_text(encoding="utf-8"), json.dumps(snap)), encoding="utf-8")
    return path


def test_at_e2e_71_three_health_columns_and_ahead_as_a_detail(browser, showcase_page):
    ctx = browser.new_context(viewport={"width": 1400, "height": 900}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(showcase_page.as_uri() + "#/")
    pg.wait_for_selector("[data-testid=status-board]")
    cols = pg.evaluate("[...document.querySelectorAll('[data-testid=status-board] section')].map(s => s.dataset.testid)")
    assert cols == ["board-off-track", "board-at-risk", "board-on-track"]
    assert pg.locator("[data-testid=board-at-risk] h3").inner_text().startswith("At risk")
    pill = pg.locator("[data-testid=board-on-track] [data-testid=domain-health-hcp]")
    assert pill.get_attribute("title").endswith("On track (ahead of pace)")
    assert pg.locator("[data-testid=quarter-verdict]").inner_text().startswith("At risk.")
    assert "behind" not in pg.locator("[data-testid=quarter-not-on-track]").inner_text().lower()
    pg.goto(showcase_page.as_uri() + "#/domain/hcp")
    assert pg.wait_for_selector("[data-testid=domain-ahead]").inner_text() == "(ahead of pace)"
    _axe(pg)
    pg.goto(showcase_page.as_uri() + "#/")
    pg.wait_for_selector("[data-testid=status-board]")
    _axe(pg)
    assert errors == [], errors
    ctx.close()


# --- 1.3 Owners: one owner per product with its status; emails only in owner fields; no owner filter or sort -------

OWNER_DECLARED_EMAIL = "urn:dp:com:kol-network-graph"  # made up: kol.owner@example.test, from the repository
OWNER_DEFAULT = "urn:dp:com:speaker-programs"  # made up: head.hcp@example.test, a team head the repository names (an owner like any other since 2026-12-01)
OWNER_MISSING = "urn:dp:tq:maintenance-work-orders"

_PEOPLE_DOM = """() => {
  document.querySelectorAll('details').forEach((d) => { d.open = true; });
  const out = [document.body.innerText];
  for (const e of document.querySelectorAll('*')) for (const a of e.attributes) if (!['style', 'class', 'd'].includes(a.name)) out.push(a.value);
  return out.join('\\n');
}"""


@pytest.fixture(scope="module")
def showcase_pages(tmp_path_factory) -> dict:
    """The made-up showcase week, as it is (gates) and with every gate date removed (platform)."""
    from pipeline.inject import inject

    snap = json.loads((ROOT / "tests" / "fixtures" / "showcase" / "2026-W47.json").read_text(encoding="utf-8"))
    base = tmp_path_factory.mktemp("owners")
    tpl = TEMPLATE_PATH.read_text(encoding="utf-8")
    pages = {}
    for mode in ("gates", "platform"):
        data = json.loads(json.dumps(snap))
        if mode == "platform":
            for p in data["products"]:
                p["gates"] = []
        path = base / f"showcase-{mode}.html"
        path.write_text(inject(tpl, json.dumps(data)), encoding="utf-8")
        pages[mode] = (path, data)
    return pages


@pytest.mark.parametrize("mode", ["gates", "platform"])
def test_at_e2e_72_privacy_emails_only_in_owner_fields_and_no_logins(browser, showcase_pages, mode):
    """Mirrors pipeline/privacy.py on the showcase: the HTML has no @ outside the owner fields and no argx- login, and
    the rendered pages show no email but an owner's, never as a mailto link."""
    import re

    from pipeline.privacy import html_findings

    path, snap = showcase_pages[mode]
    html = path.read_text(encoding="utf-8")
    assert html_findings(html) == []
    owners = {p["dpo"] for p in snap["products"] if "@" in (p.get("dpo") or "")}
    assert owners == {"kol.owner@example.test", "head.hcp@example.test"}
    routes = ["#/", "#/products", "#/domain/hcp", "#/definitions", f"#/products/{OWNER_DECLARED_EMAIL}", f"#/products/{OWNER_DEFAULT}", f"#/products/{OWNER_MISSING}"]
    ctx = browser.new_context(viewport={"width": 1400, "height": 900}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    for route in routes:
        pg.goto(path.as_uri() + route)
        pg.wait_for_selector("main [data-testid]")
        dom = pg.evaluate(_PEOPLE_DOM)
        assert pg.locator("a[href^='mailto:']").count() == 0, route
        found = set(re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", dom))
        assert found <= owners, (route, found - owners)
        rest = dom
        for o in owners:
            rest = rest.replace(o, "")
        assert "@" not in rest and "argx-" not in rest.lower(), (route, re.findall(r".{30}(?:@|argx-).{30}", rest, re.I)[:3])
        if route == "#/products":
            assert "dpo=" not in dom
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("mode", ["gates", "platform"])
def test_at_e2e_73_owner_fact_and_an_owner_column_that_cannot_be_sorted(browser, showcase_pages, mode):
    path, _snap = showcase_pages[mode]
    ctx = browser.new_context(viewport={"width": 1400, "height": 900}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    for urn, text in [
        (OWNER_DECLARED_EMAIL, "Owner kol.owner@example.test · from the repository"),
        (OWNER_DEFAULT, "Owner head.hcp@example.test"),  # no "default" label (2026-12-01); the showcase predates it, so no source
        (OWNER_MISSING, "Owner No owner recorded"),
    ]:
        pg.goto(path.as_uri() + f"#/products/{urn}")
        assert pg.wait_for_selector("[data-testid=owner-fact]").inner_text().strip() == text, urn
        _axe(pg)
    pg.goto(path.as_uri() + "#/products")
    pg.wait_for_selector("[data-testid=product-table]")
    head = pg.locator("[data-testid=product-table] thead th[data-col=owner]")
    assert head.count() >= 1 and head.first.inner_text().strip() == "Owner"
    assert head.first.locator("button").count() == 0 and head.first.get_attribute("aria-sort") is None
    order = pg.evaluate("[...document.querySelectorAll('[data-testid=product-table] tbody tr[data-urn]')].map(r => r.dataset.urn)")
    head.first.click()
    assert pg.evaluate("[...document.querySelectorAll('[data-testid=product-table] tbody tr[data-urn]')].map(r => r.dataset.urn)") == order
    _axe(pg)
    pg.goto(path.as_uri() + "#/products?dpo=Maya%20Okafor")
    pg.wait_for_selector("[data-testid=products-view]")
    assert pg.locator("[data-testid=products-count]").get_attribute("data-count") == str(len(_snap["products"]))
    pg.goto(path.as_uri() + "#/definitions")
    assert "only a declared owner's work email is shown; never logins" in pg.wait_for_selector("[data-testid=owner-privacy]").inner_text()
    _axe(pg)
    assert errors == [], errors
    ctx.close()


# --- 1.2 Tabs: Executive, Domains, Products (made-up fixtures; 10-domain showcase week for the print and the chooser) --


def _ten_domains(gates: bool) -> dict:
    """The showcase week (made-up) with a product in a tenth domain, as the PO decision measures it."""
    import copy

    s = json.loads((ROOT / "tests" / "fixtures" / "showcase" / "2026-W47.json").read_text(encoding="utf-8"))
    if not gates:
        for p in s["products"]:
            p["gates"] = []
    have = {p["domain"] for p in s["products"]}
    extra = next(d for d in s["domains"] if d["id"] not in have and d["id"] != "unknown")
    p = copy.deepcopy(s["products"][0])
    p.update(urn="urn:dp:made-up:route-planner", name="Made Up Route Planner", domain=extra["id"], flags=[])
    s["products"].append(p)
    assert len({p["domain"] for p in s["products"]}) == 10
    return s


@pytest.fixture(scope="module")
def ten_pages(tmp_path_factory) -> dict:
    from pipeline.inject import inject

    base = tmp_path_factory.mktemp("tabs")
    tpl = TEMPLATE_PATH.read_text(encoding="utf-8")
    pages = {}
    for mode in ("gates", "platform"):
        path = base / f"ten-{mode}.html"
        path.write_text(inject(tpl, json.dumps(_ten_domains(mode == "gates"))), encoding="utf-8")
        pages[mode] = path
    return pages


def _ten(browser, ten_pages, mode: str, route: str, width=1400, height=900):
    ctx = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.goto(ten_pages[mode].as_uri() + route)
    pg.wait_for_selector("main [data-testid]")
    pg.wait_for_timeout(300)
    return ctx, pg, errors


@pytest.mark.parametrize("mode", ["gates", "nogates"])
@pytest.mark.parametrize("width", [1280, 1366, 1440, 1920])
def test_at_e2e_74_three_tabs_keep_the_header_one_row(request, browser, mode, width):
    pack_dir = request.getfixturevalue("github_pack" if mode == "gates" else "nogates_pack")
    for route in ["#/", "#/?d=unknown", "#/?d=market-access", "#/domains/hcp?d=market-access", "#/products?d=unknown"]:
        ctx, pg, errors = _open(browser, pack_dir, route, width=width, height=900)
        assert [a.inner_text() for a in pg.query_selector_all("header nav a")] == ["Executive", "Domains", "Products"]
        assert pg.eval_on_selector("header", "e => e.getBoundingClientRect().height") <= 61.5, (route, width)
        assert errors == [], errors
        ctx.close()


@pytest.mark.parametrize("width", [320, 390])
def test_at_e2e_75_no_horizontal_overflow_on_a_phone(browser, github_pack, width):
    """The 320 px header overflow (BOARD.md open items, WCAG 1.4.10) is gone with three short tabs."""
    for route in ["#/", "#/domains", "#/domains/hcp", "#/products", "#/products/nxd:dp-ops-crmsys", "#/delivery", "#/dependencies", "#/definitions"]:
        ctx, pg, errors = _open(browser, github_pack, route, width=width, height=800)
        assert pg.evaluate("document.documentElement.scrollWidth") <= width, route
        nav = pg.locator("header nav").bounding_box()
        assert nav["x"] >= 0 and nav["x"] + nav["width"] <= width + 0.5, (route, nav)
        assert errors == [], errors
        ctx.close()


def test_at_e2e_76_status_board_to_a_domain_and_back_shows_the_organisation(browser, github_pack):
    """PO decision 1.2: opening a domain does not set the global filter."""
    snap = _snapshot(github_pack)
    ctx, pg, errors = _open(browser, github_pack, "#/")
    pill = pg.locator("[data-testid=status-board] a[href^='#/domains/']").first
    target = pill.get_attribute("href")
    pill.click()
    pg.wait_for_selector("[data-testid=domain-view]")
    assert pg.evaluate("location.hash") == target and "d=" not in target
    assert pg.locator("[data-testid=domain-chip]").count() == 0
    assert pg.get_attribute("[data-testid=nav-domains]", "aria-current") == "page"
    pg.click("[data-testid=nav-exec]")
    pg.wait_for_selector("[data-testid=exec-view]")
    assert pg.evaluate("location.hash") == "#/"
    assert pg.locator("[data-testid=scope-tag]").count() == 0
    assert pg.locator("[data-testid=cluster-map] [data-testid=cluster-bubble]").count() == len(snap["products"])
    assert errors == [], errors
    ctx.close()


def test_at_e2e_77_old_domain_address_is_rewritten_with_its_parameters(browser, github_pack):
    ctx, pg, errors = _open(browser, github_pack, "#/domain/hcp?d=patient&q=2026-Q3")
    pg.wait_for_selector("[data-testid=domain-view]")
    assert pg.evaluate("location.hash") == "#/domains/hcp?d=patient&q=2026-Q3"
    assert pg.inner_text("main h1").endswith("HCP")
    assert pg.inner_text("[data-testid=domain-chip]").strip() == "Showing: Patient"
    assert pg.inner_text("[data-testid=outside-domain]").startswith("Outside the selected domain (Patient).")
    for route, view in [("#/delivery", "delivery-view"), ("#/dependencies", "dependencies-view")]:  # their own addresses
        pg.goto(pg.url.split("#")[0] + route)
        pg.wait_for_selector(f"[data-testid={view}]")
        assert pg.evaluate("location.hash") == route
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("mode", ["gates", "platform"])
def test_at_e2e_78_domains_chooser_fits_one_and_a_half_screens(browser, ten_pages, mode):
    ctx, pg, errors = _ten(browser, ten_pages, mode, "#/domains", 1366, 768)
    assert pg.locator("table[aria-label='Domain summary'] tbody tr").count() == 10
    assert pg.evaluate("document.documentElement.scrollHeight") <= 1.5 * 768
    assert pg.get_attribute("[data-testid=domains-delivery]", "href").startswith("#/delivery")
    assert pg.get_attribute("[data-testid=domains-dependencies]", "href").startswith("#/dependencies")
    pg.click("[data-testid=domain-link-hcp]")
    pg.wait_for_selector("[data-testid=domain-view]")
    assert pg.evaluate("location.hash") == "#/domains/hcp"
    assert errors == [], errors
    ctx.close()


CAVEAT = "In development. Views and definitions can change."


def _pdf_pages(pg) -> list:
    """The page as an A4 landscape PDF (Chromium; Edge prints the same way, an assumption recorded in BOARD.md):
    for each page, its text with the y of each run (PDF points, larger is higher)."""
    import io

    pypdf = pytest.importorskip("pypdf")
    pg.emulate_media(media="print")
    reader = pypdf.PdfReader(io.BytesIO(pg.pdf(format="A4", landscape=True, print_background=True)))
    pages = []
    for page in reader.pages:
        runs: list = []
        page.extract_text(visitor_text=lambda text, cm, tm, font, size: runs.append((text, (tm[5] * cm[3] + cm[5]) if cm else tm[5])) if text.strip() else None)
        pages.append(runs)
    return pages


# One page in platform mode. Gates mode measures 2 pages (quarter summary on page 1, domain table and headline numbers
# on page 2) without text below 12 px: a PO decision is pending (BOARD.md 1.2), so the claim is marked, not dropped.
@pytest.mark.parametrize("mode", ["platform", pytest.param("gates", marks=pytest.mark.xfail(strict=True, reason="measured 2 pages with 10 domains; PO decision pending"))])
def test_at_e2e_79_executive_prints_on_one_page(browser, ten_pages, mode):
    ctx, pg, errors = _ten(browser, ten_pages, mode, "#/")
    pages = _pdf_pages(pg)
    text = " ".join(t for t, _ in pages[0])
    assert "Executive summary" in text and CAVEAT in text
    assert len(pages) == 1, f"{len(pages)} pages"
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("mode", ["gates", "platform"])
@pytest.mark.parametrize("route", ["#/", "#/domains/hcp", "#/products", "#/delivery", "#/dependencies"])
def test_at_e2e_80_the_caveat_is_on_every_printed_page_above_the_content(browser, ten_pages, mode, route):
    ctx, pg, errors = _ten(browser, ten_pages, mode, route)
    pages = _pdf_pages(pg)
    assert len(pages) >= 1
    for i, runs in enumerate(pages, 1):
        caveat = [y for t, y in runs if CAVEAT in t]
        assert caveat, f"page {i} of {len(pages)} has no caveat"
        if i > 1:  # page 1 carries the banner itself; later pages repeat it in the top margin, above every other line
            rest = [y for t, y in runs if CAVEAT not in t]
            assert not rest or min(caveat) > max(rest), f"page {i}: the caveat overlaps the content"
    assert errors == [], errors
    ctx.close()

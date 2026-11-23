"""QA for roadmap 1.4b (successful deployments per week by step) and 1.9 (health in three states) in the built
template, from file:// in Chromium. Made-up snapshots only: the showcase week, a copy with the 1.4b fields removed
(a week built before the split) and a copy with the legacy fourth health state "ahead"."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest

from pipeline import ROOT, TEMPLATE_PATH
from test_dashboard import AXE, _axe, browser  # noqa: F401 (fixture)

pytestmark = pytest.mark.skipif(not TEMPLATE_PATH.exists(), reason="app/dist/template.html not built")


def _showcase() -> dict:
    return json.loads((ROOT / "tests" / "fixtures" / "showcase" / "2026-W47.json").read_text(encoding="utf-8"))


def _old_week(s: dict) -> dict:
    s = copy.deepcopy(s)
    d = s["delivery"]
    for w in [*d["weekly"], *(w for sc in d["byDomain"].values() for w in sc["weekly"])]:
        w.pop("byStep", None)
        w.pop("succeededOther", None)
    for p in s["products"]:
        if p.get("github"):
            p["github"].pop("weeklyByStep", None)
            p["github"].pop("weeklySucceededOther", None)
    return s


def _legacy(s: dict) -> dict:
    s = copy.deepcopy(s)
    for h in s["health"]:
        if h.pop("ahead", None):
            h["status"] = "ahead"
    return s


def _page(tmp: Path, name: str, snap: dict) -> Path:
    from pipeline.inject import inject

    path = tmp / f"{name}.html"
    path.write_text(inject(TEMPLATE_PATH.read_text(encoding="utf-8"), json.dumps(snap)), encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def pages(tmp_path_factory) -> dict[str, Path]:
    tmp = tmp_path_factory.mktemp("qa-steps-health")
    s = _showcase()
    return {"current": _page(tmp, "current", s), "old": _page(tmp, "old", _old_week(s)), "legacy": _page(tmp, "legacy", _legacy(s))}


def _go(browser, path: Path, route: str, width=1400, height=900, media=None):
    ctx = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    if media:
        pg.emulate_media(media=media)
    pg.goto(path.as_uri() + route)
    pg.wait_for_selector("main [data-testid]")
    return ctx, pg, errors


def _product_with_repo() -> str:
    return next(p["urn"] for p in _showcase()["products"] if p.get("github") and any(sum(v) for v in p["github"]["weeklyByStep"].values()))


# --- 1.4b ---------------------------------------------------------------------------------------------------------


def test_qa_e2e_14b_01_showcase_bars_tooltip_and_table_match_every_week(browser, pages):
    s = _showcase()
    weeks = s["delivery"]["weekly"]
    ctx, pg, errors = _go(browser, pages["current"], "#/delivery")
    pg.wait_for_selector("[data-testid=del-weekly-chart]")
    pg.click("[data-testid=del-weekly-chart-table] summary")
    rows = pg.locator("[data-testid=del-weekly-chart-table] tbody tr")
    has_other = any(w["succeededOther"] for w in weeks)
    labels = pg.locator("[data-testid=del-weekly-legend] li").all_inner_texts()
    for i, w in enumerate(weeks):
        want = [*w["byStep"].values(), *([w["succeededOther"]] if has_other else [])]
        cells = [int(c) for c in rows.nth(i).locator("td").all_inner_texts()]
        assert cells == [*want, w["succeeded"]], w["week"]
        pg.hover(f"[data-testid=del-weekly-chart-week] >> nth={i}")
        tip = pg.wait_for_selector("[data-testid=del-weekly] [role=tooltip]").inner_text()
        for label, v in zip(labels, want):
            assert f"{label}: {v}" in tip, (w["week"], label, tip)
    assert errors == [], errors
    ctx.close()


def test_qa_e2e_14b_02_print_shows_the_chart_production_darkest(browser, pages):
    ctx, pg, errors = _go(browser, pages["current"], "#/delivery", media="print")
    chart = pg.locator("[data-testid=del-weekly-chart] svg")
    assert chart.is_visible()
    fills = pg.evaluate("""() => {
      const out = {};
      for (const r of document.querySelectorAll('[data-testid=del-weekly-chart-week] rect[data-step]')) out[r.dataset.step] = getComputedStyle(r).fill;
      return out;
    }""")

    def lum(css):
        c = [int(x) / 255 for x in re.findall(r"\d+", css)[:3]]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

    path = [k for k in ("iac-apply-d", "iac-apply-v", "iac-apply-p") if k in fills]
    assert "iac-apply-p" in path
    assert lum(fills["iac-apply-p"]) == min(lum(fills[k]) for k in path), fills
    assert errors == [], errors
    ctx.close()


@pytest.mark.parametrize("which", ["current", "old"])
@pytest.mark.parametrize("route", ["#/delivery", "product"])
def test_qa_e2e_14b_03_phone_390_both_charts(browser, pages, which, route):
    r = f"#/products/{_product_with_repo()}" if route == "product" else route
    ctx, pg, errors = _go(browser, pages[which], r, width=390, height=844)
    sel = "[data-testid=delivery-weeks]" if route == "product" else "[data-testid=del-weekly]"
    pg.wait_for_selector(sel)
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390, (which, r)
    box = pg.locator(sel).bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 390, (which, r, box)
    assert errors == [], errors
    ctx.close()


@pytest.mark.skipif(not AXE.exists(), reason="axe-core not installed in app/node_modules")
@pytest.mark.parametrize("route", ["#/delivery", "product"])
def test_qa_e2e_14b_04_axe_on_the_old_week_fallback(browser, pages, route):
    r = f"#/products/{_product_with_repo()}" if route == "product" else route
    ctx, pg, errors = _go(browser, pages["old"], r)
    note = "[data-testid=delivery-weeks-note]" if route == "product" else "[data-testid=del-weekly-note]"
    assert pg.wait_for_selector(note).inner_text() == "Split by step is not available for this week."
    _axe(pg)
    assert errors == [], errors
    ctx.close()


# --- 1.9 ----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("which", ["current", "legacy"])
def test_qa_e2e_19_01_board_and_words_with_a_legacy_snapshot(browser, pages, which):
    ctx, pg, errors = _go(browser, pages[which], "#/")
    pg.wait_for_selector("[data-testid=status-board]")
    cols = pg.evaluate("[...document.querySelectorAll('[data-testid=status-board] section')].map(s => s.dataset.testid)")
    assert cols == ["board-off-track", "board-at-risk", "board-on-track"]
    assert pg.locator("[data-testid=board-on-track] [data-testid=domain-health-hcp]").get_attribute("title").endswith("On track (ahead of pace)")
    body = pg.inner_text("body")
    assert not re.search(r"\bBehind\b|\bAhead\b", body), re.findall(r".{0,40}(?:Behind|Ahead).{0,40}", body)
    if AXE.exists():
        _axe(pg)
    for dom in ("techops", "market-access", "hcp"):
        pg.goto(pages[which].as_uri() + f"#/domain/{dom}")
        pg.wait_for_selector("[data-testid=domain-view]")
        body = pg.inner_text("body")
        assert not re.search(r"\bBehind\b|\bAhead\b", body), (dom, re.findall(r".{0,40}(?:Behind|Ahead).{0,40}", body))
    if AXE.exists():
        _axe(pg)
    assert errors == [], errors
    ctx.close()


def test_qa_e2e_19_02_showcase_html_has_no_login_or_email(pages):
    """Privacy scan of the injected showcase page (the 1.9 data commit also changed seed_register's DPO names).
    ProductRow.dpo is left out: since the 1.3 user decision of 2026-11-23 it may hold a declared owner's work email
    (made up in this fixture); that conflicts with the CLAUDE.md guardrail and is reported, not tested, here."""
    html = pages["current"].read_text(encoding="utf-8")
    s = _showcase()
    for p in s["products"]:
        p.pop("dpo", None)
    snap = json.dumps(s)
    assert "argx-" not in snap
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", snap), re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", snap)[:5]
    assert "argx-" not in html

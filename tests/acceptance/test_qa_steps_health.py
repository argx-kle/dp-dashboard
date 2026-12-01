"""Independent QA of roadmap 1.4b (successful deployments per week by step) and 1.9 (health in three states).

Each test recomputes the figure from first principles, without the pipeline function under test, so it would fail
if the decision were implemented wrongly. Fixtures are made up: the GitHub fixture extract (tests/fixtures/github)
plus rows written here, and the golden / showcase snapshots.
"""

from __future__ import annotations

import copy
import csv
import json
import math
import shutil
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
from pathlib import Path

import pytest

from conftest import FIXTURES, PLATFORM_INBOX, WEEK
from pipeline.build import run_build
from pipeline.changes import compute_changes
from pipeline.health import health_status, is_ahead


@pytest.fixture(scope="module", autouse=True)
def _other_environments_counted():
    """These tests cover how environments off the promotion path are counted ("Other environments"). The shipped
    build counts the path only (pipeline/build.py PATH_ONLY, user decision 2026-12-01; tests/acceptance/test_github_only.py)."""
    import pipeline.build as build

    before = build.PATH_ONLY
    build.PATH_ONLY = False
    yield
    build.PATH_ONLY = before

AS_OF = date(2026, 10, 9)  # Friday of 2026-W41
STEPS = ["iac-apply-d", "iac-apply-v", "iac-apply-p"]
TERMINAL = {"success", "failure", "error"}

# --- 1.4b ----------------------------------------------------------------------------------------------------------

# (repo, id, environment, created_at, [(state, at), ...]) appended to the fixture extract. Made up.
EXTRA = [
    # off the path, success: "Other environments", HCP, week of 28 Sep
    ("edp-hcp-dp-hcp_master", "9101", "nxd-dev", "2026-09-29T10:00:00Z", [("success", "2026-09-29T10:05:00Z")]),
    # +14:00 on Monday 5 Oct is Sunday 4 Oct 15:00 UTC: week of 28 Sep
    ("edp-hcp-dp-hcp_master", "9102", "iac-apply-v", "2026-10-05T05:00:00+14:00", [("success", "2026-10-05T05:05:00+14:00")]),
    # -12:00 on Sunday 4 Oct is Monday 5 Oct 01:00 UTC: week of 5 Oct
    ("edp-hcp-dp-hcp_master", "9103", "iac-apply-p", "2026-10-04T13:00:00-12:00", [("success", "2026-10-04T13:05:00-12:00")]),
    # success, then superseded (inactive): still a success
    ("edp-patient-dp-journey_insights", "9104", "iac-apply-v", "2026-10-06T10:00:00Z", [("success", "2026-10-06T10:05:00Z"), ("inactive", "2026-10-07T10:00:00Z")]),
    # success, then a later failure on the same deployment: the latest result is failure, not counted
    ("edp-patient-dp-journey_insights", "9105", "iac-apply-p", "2026-10-06T11:00:00Z", [("success", "2026-10-06T11:05:00Z"), ("failure", "2026-10-06T12:00:00Z")]),
    # error then success (re-run): latest is success, counted
    ("edp-patient-dp-journey_insights", "9106", "iac-apply-d", "2026-10-07T11:00:00Z", [("error", "2026-10-07T11:05:00Z"), ("success", "2026-10-07T12:00:00Z")]),
    # still running: not counted
    ("edp-patient-dp-journey_insights", "9107", "iac-apply-p", "2026-10-08T11:00:00Z", [("in_progress", "2026-10-08T11:05:00Z")]),
    # unknown domain, success in Validation
    ("edp-ops-dp-orphan_feed", "9108", "iac-apply-v", "2026-10-07T09:00:00Z", [("success", "2026-10-07T09:05:00Z")]),
    # a tooling repository: never counted
    ("edp-nxd-dp-template", "9109", "iac-apply-p", "2026-10-07T09:00:00Z", [("success", "2026-10-07T09:05:00Z")]),
    # last second of the as-of Friday (in), and the next Saturday (after the as-of date, out)
    ("edp-ops-dp-crmsys", "9110", "iac-apply-d", "2026-10-09T23:59:59Z", [("success", "2026-10-09T23:59:59Z")]),
    ("edp-ops-dp-crmsys", "9111", "iac-apply-d", "2026-10-10T00:00:00Z", [("success", "2026-10-10T00:05:00Z")]),
    # one day before the first of the twelve weeks (Sunday 19 Jul): out of the chart
    ("edp-ops-dp-crmsys", "9112", "iac-apply-p", "2026-07-19T10:00:00Z", [("success", "2026-07-19T10:05:00Z")]),
    # the first day of the twelve weeks (Monday 20 Jul): in
    ("edp-ops-dp-crmsys", "9113", "iac-apply-p", "2026-07-20T00:00:00Z", [("success", "2026-07-20T00:05:00Z")]),
    # off the path, unknown domain, failure: not counted anywhere
    ("edp-ops-dp-orphan_feed", "9114", "nxd-dev", "2026-10-07T09:00:00Z", [("failure", "2026-10-07T09:05:00Z")]),
]


def _utc(t: str) -> datetime:
    return datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone(timezone.utc)


def _mondays() -> list[date]:
    last = AS_OF - timedelta(days=AS_OF.weekday())
    return [last - timedelta(weeks=11 - i) for i in range(12)]


@pytest.fixture(scope="module")
def extract_and_snap(tmp_path_factory):
    base = tmp_path_factory.mktemp("qa-14b")
    inbox = base / "inbox"
    shutil.copytree(PLATFORM_INBOX, inbox)
    shutil.copytree(FIXTURES / "github", inbox / "github")
    gh = inbox / "github"
    with (gh / "deployments.csv").open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        for repo, i, env, at, _ in EXTRA:
            w.writerow([repo, i, env, "False", f"s{i}", at])
    with (gh / "deployment_statuses.csv").open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        for repo, i, _env, _at, statuses in EXTRA:
            for state, t in statuses:
                w.writerow([repo, i, state, t, "GraphQL"])
    res = run_build(inbox, WEEK, base / "out", base / "state", template_path=base / "none")
    assert res.built, [i.message for i in res.check.blockers]
    return gh, res.snapshot


def _recompute(gh: Path) -> dict[str, dict[str, list[int]]]:
    """Per repository: successes per week per environment, straight from the CSV rows (latest terminal status by
    time; inactive, queued and in_progress ignored; UTC Monday-to-Sunday weeks; up to the as-of date)."""
    with (gh / "deployments.csv").open(encoding="utf-8") as f:
        deps = list(csv.DictReader(f))
    with (gh / "deployment_statuses.csv").open(encoding="utf-8") as f:
        sts = list(csv.DictReader(f))
    last: dict[tuple[str, str], tuple[datetime, str]] = {}
    for s in sts:
        if s["state"] not in TERMINAL:
            continue
        k, t = (s["repo_name"], s["deployment_id"]), _utc(s["created_at"])
        if k not in last or t >= last[k][0]:
            last[k] = (t, s["state"])
    mondays = _mondays()
    out: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0] * 12))
    for d in deps:
        k = (d["repo_name"], d["deployment_id"])
        if last.get(k, (None, "pending"))[1] != "success":
            continue
        day = _utc(d["created_at"]).date()
        if day > AS_OF:
            continue
        for i, m in enumerate(mondays):
            if m <= day < m + timedelta(days=7):
                out[d["repo_name"]][d["environment"]][i] += 1
    return out


def _split(per_env: dict[str, list[int]]) -> tuple[dict[str, list[int]], list[int]]:
    by = {e: list(per_env.get(e, [0] * 12)) for e in STEPS}
    other = [sum(v[i] for e, v in per_env.items() if e not in STEPS) for i in range(12)]
    return by, other


def _add(a: tuple[dict, list], b: tuple[dict, list]) -> tuple[dict, list]:
    return {e: [x + y for x, y in zip(a[0][e], b[0][e])] for e in STEPS}, [x + y for x, y in zip(a[1], b[1])]


def _scope_series(weeks: list[dict]) -> tuple[dict[str, list[int]], list[int]]:
    return {e: [w["byStep"][e] for w in weeks] for e in STEPS}, [w["succeededOther"] for w in weeks]


ZERO = ({e: [0] * 12 for e in STEPS}, [0] * 12)


def test_qa_14b_01_weeks_are_the_twelve_utc_mondays(extract_and_snap):
    _, s = extract_and_snap
    starts = [w["start"] for w in s["delivery"]["weekly"]]
    assert starts == [m.isoformat() for m in _mondays()]
    for sc in s["delivery"]["byDomain"].values():
        assert [w["start"] for w in sc["weekly"]] == starts


def test_qa_14b_02_org_bars_equal_recomputation_from_rows(extract_and_snap):
    gh, s = extract_and_snap
    rows = _recompute(gh)
    counted = {r["name"] for r in s["delivery"]["repos"] if not r.get("excluded")}
    assert "edp-nxd-dp-template" not in counted
    want = ZERO
    for repo in counted:
        want = _add(want, _split(rows.get(repo, {})))
    assert _scope_series(s["delivery"]["weekly"]) == want
    # spot checks on the hand-made rows
    w41 = s["delivery"]["weekly"][-1]
    w40 = s["delivery"]["weekly"][-2]
    assert w40["succeededOther"] >= 1  # 9101 in nxd-dev
    assert w41["succeededOther"] == 0  # 9114 failed off the path
    assert s["delivery"]["weekly"][0]["byStep"]["iac-apply-p"] == 1  # 9113 on Monday 20 Jul; 9112 the day before is out


def test_qa_14b_03_each_domain_equals_recomputation_and_domains_sum_to_org(extract_and_snap):
    gh, s = extract_and_snap
    rows = _recompute(gh)
    by_domain: dict[str, tuple] = defaultdict(lambda: ZERO)
    for r in s["delivery"]["repos"]:
        if not r.get("excluded"):
            by_domain[r["domain"]] = _add(by_domain[r["domain"]], _split(rows.get(r["name"], {})))
    got = {dom: _scope_series(sc["weekly"]) for dom, sc in s["delivery"]["byDomain"].items()}
    assert set(got) == set(by_domain), "every domain with a counted repository, no more"
    for dom in got:
        assert got[dom] == by_domain[dom], dom
    total = ZERO
    for v in got.values():
        total = _add(total, v)
    assert total == _scope_series(s["delivery"]["weekly"])
    for dom, sc in s["delivery"]["byDomain"].items():  # and the domain's succeeded/prodSuccess agree with its split
        for w in sc["weekly"]:
            assert sum(w["byStep"].values()) + w["succeededOther"] == w["succeeded"], (dom, w["week"])
            assert w["byStep"]["iac-apply-p"] == w["prodSuccess"], (dom, w["week"])


def test_qa_14b_04_each_product_equals_recomputation(extract_and_snap):
    gh, s = extract_and_snap
    rows = _recompute(gh)
    products = [p for p in s["products"] if p.get("github")]
    assert len(products) >= 3
    for p in products:
        g = p["github"]
        by, other = _split(rows.get(g["repo"], {}))
        assert g["weeklyByStep"] == by, p["urn"]
        assert g["weeklySucceededOther"] == other, p["urn"]


def test_qa_14b_05_failures_errors_running_and_superseded(extract_and_snap):
    """The hand-made rows land exactly where the rules say (journey_insights, week of 5 Oct)."""
    _, s = extract_and_snap
    g = next(p["github"] for p in s["products"] if p.get("github", {}).get("repo") == "edp-patient-dp-journey_insights")
    # 9104 success then inactive: Validation 1; 9105 success then failure: Production 0; 9106 error then success: Dev 1;
    # 9107 still running: not counted
    assert {e: v[-1] for e, v in g["weeklyByStep"].items()} == {"iac-apply-d": 1, "iac-apply-v": 1, "iac-apply-p": 0}


def test_qa_14b_06_path_envs_in_the_snapshot_are_the_step_keys(extract_and_snap):
    """The app orders and colours segments by Delivery.envs[path]; a step key not on that list would be drawn after
    Production in the strongest tone."""
    _, s = extract_and_snap
    path = [e["id"] for e in s["delivery"]["envs"] if e.get("path")]
    for w in s["delivery"]["weekly"]:
        assert list(w["byStep"]) == path


def _lum(h: str) -> float:
    c = [int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _ratio(a: str, b: str) -> float:
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def test_qa_14b_07_step_colours_3_to_1_and_production_strongest_screen_and_print():
    import re

    css = (Path(__file__).resolve().parents[2] / "app" / "src" / "styles" / "tokens.css").read_text(encoding="utf-8")
    at = css.index("@media print")
    parse = lambda part: dict(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})", part))  # noqa: E731
    screen = parse(css[:at])
    printed = {**screen, **parse(css[at:])}
    steps = ["--chart-step-1", "--chart-step-2", "--chart-step-3", "--chart-step-other"]
    for media, v, panels in (("screen", screen, ["--color-panel", "--color-panel-2"]), ("print", printed, ["--color-panel"])):
        for p in panels:
            for s in steps:
                assert _ratio(v[s], v[p]) >= 3, (media, s, p, round(_ratio(v[s], v[p]), 2))
        r = [_ratio(v[s], v["--color-panel"]) for s in steps[:3]]
        assert r[0] < r[1] < r[2], (media, "Dev < Validation < Production in contrast", r)


# --- 1.9 -----------------------------------------------------------------------------------------------------------


def _first_principles(certified: int, target: int, day: int, days: int) -> tuple[str, bool]:
    """ADR-003 revision 2026-11-23 from its words: expected = target x day/days to the nearest whole product, halves
    up (exact arithmetic); On track at >= 90% of expected, At risk 70-89%, Off track < 70%; nothing due -> On track;
    ahead of pace at >= 110% or something certified while nothing was due."""
    expected = math.floor(Fraction(target * day, days) + Fraction(1, 2))
    if expected == 0:
        return "on-track", certified > 0
    pace = Fraction(certified, expected)
    status = "on-track" if pace >= Fraction(9, 10) else "at-risk" if pace >= Fraction(7, 10) else "off-track"
    return status, pace >= Fraction(11, 10)


QUARTER_DAYS = (90, 91, 92)  # Q1 of a common year, Q2, Q3 / Q4


def test_qa_19_01_pipeline_matches_first_principles_on_real_quarter_days():
    wrong = []
    for days in QUARTER_DAYS:
        for day in range(1, days + 1):
            for target in range(0, 61):
                for certified in range(0, target + 4):
                    want = _first_principles(certified, target, day, days)
                    got = (health_status(certified, target, day / days), is_ahead(certified, target, day / days))
                    if got != want:
                        wrong.append((days, day, target, certified, want, got))
    assert not wrong, f"{len(wrong)} cases differ, first: {wrong[:5]}"


def test_qa_19_02_boundaries_at_exact_percentages():
    """90%, 70% and 110% of an expected count that is not a nice number."""
    for expected in (10, 20, 30, 50, 70, 100):
        # elapsed 1.0 so expected == target
        for certified in range(0, 2 * expected):
            want = _first_principles(certified, expected, 1, 1)
            assert (health_status(certified, expected, 1.0), is_ahead(certified, expected, 1.0)) == want, (certified, expected)


def _snapshot_health_ok(snap: dict) -> None:
    start = {1: 1, 2: 4, 3: 7, 4: 10}
    q = snap["quarter"]
    year, n = int(q[:4]), int(q[-1])
    qs = date(year, start[n], 1)
    qe = (date(year + (n == 4), start[n % 4 + 1] if n < 4 else 1, 1)) - timedelta(days=1)
    days = (qe - qs).days + 1
    day = (date.fromisoformat(snap["asOfDate"]) - qs).days + 1
    checked = 0
    for h in snap["health"]:
        if h["quarter"] != q or h["target"] is None:
            continue
        status, ahead = _first_principles(h["certified"], h["target"], day, days)
        assert (h["status"], h["ahead"]) == (status, ahead), h["scope"]
        checked += 1
    assert checked >= 2


def test_qa_19_03_golden_and_showcase_health_from_first_principles(golden_snapshot):
    _snapshot_health_ok(golden_snapshot)
    _snapshot_health_ok(json.loads((FIXTURES / "showcase" / "2026-W47.json").read_text(encoding="utf-8")))


def _legacy(snapshot: dict) -> dict:
    old = copy.deepcopy(snapshot)
    for h in old["health"]:
        if h.pop("ahead", None):
            h["status"] = "ahead"
    return old


def test_qa_19_04_legacy_ahead_then_a_real_change_is_still_reported(golden_snapshot):
    """No fake change for Ahead -> On track, but a domain that really became at risk since the legacy week is news."""
    previous = _legacy(golden_snapshot)
    previous["weekId"] = "2026-W40"
    current = copy.deepcopy(golden_snapshot)
    m = next(m for m in current["metrics"] if m["id"] == "certified_qtd" and m["scope"] == "hcp")
    assert m.get("flag") != "BEHIND"
    m["flag"] = "BEHIND"
    lines = compute_changes(current, previous)
    assert any("HCP" in line for line in lines), lines


def test_qa_19_05_no_four_state_wording_in_docs_and_design():
    root = Path(__file__).resolve().parents[2]
    hits = []
    for rel in ("DESIGN.md", "PRODUCT.md", "README.md", "docs/metric-definitions.md", "registry/flags.yaml"):
        for n, line in enumerate((root / rel).read_text(encoding="utf-8").splitlines(), 1):
            low = line.lower()
            if "ahead, on track" in low or "on track, behind" in low or "behind badge" in low or 'orange means "behind"' in low or "orange, which means \"behind\"" in low:
                hits.append(f"{rel}:{n}")
    assert not hits, hits

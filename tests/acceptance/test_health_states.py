"""AT-HEALTH3: domain health in three states (roadmap 1.9; ADR-003 revision 2026-11-23; docs/metric-definitions.md,
"Domain health"). Ahead and On track -> On track, Behind (at-risk) -> At risk, Off track -> Off track; the pace
forecast and the "ahead of pace" detail stay."""

from __future__ import annotations

import copy

import pytest

from pipeline.changes import compute_changes
from pipeline.health import expected_by_today, health_status, is_ahead
from pipeline.snapshot import validate

MAPPING = {"ahead": "on-track", "on-track": "on-track", "at-risk": "at-risk", "off-track": "off-track"}


def _four_state(certified: int, target: int, elapsed: float) -> str:
    """The rule before 2026-11-23 (ADR-003 round 2 and round 4), kept here only to prove the mapping."""
    expected = expected_by_today(target, elapsed)
    if expected == 0:
        return "ahead" if certified > 0 else "on-track"
    pace = certified / expected
    return "ahead" if pace >= 1.10 else "on-track" if pace >= 0.90 else "at-risk" if pace >= 0.70 else "off-track"


@pytest.mark.parametrize(
    "certified, target, elapsed, status, ahead",
    [
        (69, 100, 1.0, "off-track", False),  # 69%: below the at-risk floor
        (70, 100, 1.0, "at-risk", False),  # 70% is the floor of At risk
        (89, 100, 1.0, "at-risk", False),  # 89%: still At risk
        (90, 100, 1.0, "on-track", False),  # 90% is the floor of On track
        (109, 100, 1.0, "on-track", False),  # 109%: on track, not ahead
        (110, 100, 1.0, "on-track", True),  # 110%: on track, ahead of pace (was the Ahead state)
        (8, 18, 0.5, "at-risk", False),  # 8 of 9 expected = 89%
        (0, 2, 0.2, "on-track", False),  # nothing due, nothing certified
        (1, 2, 0.2, "on-track", True),  # nothing due, one certified early
        (0, 0, 0.5, "on-track", False),  # a target of 0 works the same way
    ],
)
def test_at_health3_01_three_states_and_their_boundaries(certified, target, elapsed, status, ahead):
    assert health_status(certified, target, elapsed) == status
    assert is_ahead(certified, target, elapsed) is ahead


def test_at_health3_02_mapping_moves_no_boundary():
    """Every case on a grid lands where the mapping sends its four-state verdict; ahead is exactly the old Ahead."""
    for target in range(0, 25):
        for step in range(0, 101):
            elapsed = step / 100
            for certified in range(0, target + 6):
                old = _four_state(certified, target, elapsed)
                assert health_status(certified, target, elapsed) == MAPPING[old], (certified, target, elapsed)
                assert is_ahead(certified, target, elapsed) is (old == "ahead"), (certified, target, elapsed)


def test_at_health3_03_ahead_only_where_it_applies():
    assert is_ahead(5, None, 0.5) is None and health_status(5, None, 0.5) == "no-target"
    assert is_ahead(5, 4, 1.0, closed=True) is None and health_status(5, 4, 1.0, closed=True) == "above-target"


def test_at_health3_04_pipeline_writes_no_fourth_state(golden_snapshot):
    assert not [h for h in golden_snapshot["health"] if h["status"] == "ahead"]
    for h in golden_snapshot["health"]:
        if h["quarter"] == golden_snapshot["quarter"] and h["target"] is not None:
            assert isinstance(h["ahead"], bool), h["scope"]
            assert h["status"] == "on-track" or not h["ahead"]
        else:
            assert "ahead" not in h


def _legacy(snapshot: dict) -> dict:
    """The same week as an approved snapshot written before 2026-11-23: four states, no `ahead` field."""
    old = copy.deepcopy(snapshot)
    for h in old["health"]:
        if h.pop("ahead", None):
            h["status"] = "ahead"
    return old


def test_at_health3_05_old_snapshots_still_validate(golden_snapshot):
    old = _legacy(golden_snapshot)
    assert any(h["status"] == "ahead" for h in old["health"]), "the golden week has domains ahead of pace"
    assert validate(old) == []


def test_at_health3_06_ahead_to_on_track_is_no_change(golden_snapshot):
    """The "what changed" note compares the BEHIND flag, not the health word: Ahead becoming On track is not news."""
    previous = _legacy(golden_snapshot)
    previous["weekId"] = "2026-W40"
    assert compute_changes(golden_snapshot, previous) == ["No certifications or flag changes since 2026-W40."]

"""Domain health: will a domain, and the organisation, hit its quarterly target.

Definitions: docs/metric-definitions.md, section "Domain health". Health is a forecast against the pace expected by
today, not the share of the final target: expected = target x share of the quarter elapsed; pace = certified /
expected. Three states (ADR-003 revision 2026-11-23, the roadmap's On Track / At Risk / Off Track): on-track at 90% of
pace or more, at-risk 70% to 89%, off-track below 70%. Pace at 110% or more is still a signal: `ahead` on the item, not a
state. A closed quarter is a result instead: above, met or below its target.
"""

from __future__ import annotations

import math
from fractions import Fraction

from pipeline.context import MetricContext, ProductCtx
from pipeline.contracts import HealthItem
from pipeline.dates import quarter_bounds
from pipeline.metrics.headline import certified_in_quarter, is_forecast

AHEAD, ON_TRACK, AT_RISK = 1.10, 0.90, 0.70


def elapsed_share(ctx: MetricContext) -> float:
    """Days from the quarter start to the as-of date, inclusive, over the days in the quarter."""
    start, end = quarter_bounds(ctx.quarter)
    days = (end - start).days + 1
    return max(0.0, min(1.0, ((ctx.as_of - start).days + 1) / days))


def is_late(ctx: MetricContext, pc: ProductCtx) -> bool:
    """Not yet live, go-live due by the quarter end, but not on plan: its next gate is overdue or its date passed."""
    if ctx.closed or not pc.d.active or pc.d.first_g4 is not None or pc.p.planned_ga_date is None:
        return False
    _, end = quarter_bounds(ctx.quarter)
    return pc.p.planned_ga_date <= end and not is_forecast(ctx, pc)


def expected_by_today(target: int, elapsed: float) -> int:
    """Target x share of the quarter elapsed, to the nearest whole product (halves round up), so anyone can check
    the verdict from the numbers on screen."""
    # Exact arithmetic: elapsed is days elapsed / days in the quarter, so a float half (46 x 13/92 = 6.5) rounded down.
    return math.floor(target * Fraction(elapsed).limit_denominator(1000) + Fraction(1, 2))


def health_status(certified: int, target: int | None, elapsed: float, closed: bool = False) -> str:
    if target is None:
        return "no-target"
    if closed:
        return "above-target" if certified > target else "met-target" if certified == target else "below-target"
    expected = expected_by_today(target, elapsed)
    if expected == 0:  # nothing due yet: on track, whether or not something was delivered early
        return "on-track"
    pace = certified / expected
    if pace >= ON_TRACK:
        return "on-track"
    if pace >= AT_RISK:
        return "at-risk"
    return "off-track"


def is_ahead(certified: int, target: int | None, elapsed: float, closed: bool = False) -> bool | None:
    """The detail behind "On track (ahead of pace)": pace at 110% or more, or something certified while nothing was
    due yet. None where it does not apply: no target, or a closed quarter."""
    if target is None or closed:
        return None
    expected = expected_by_today(target, elapsed)
    if expected == 0:
        return certified > 0
    return certified / expected >= AHEAD


def scope_health(ctx: MetricContext, scope: str) -> HealthItem:
    products = ctx.scoped(scope)
    certified = int(certified_in_quarter(ctx, scope).value or 0)
    target = ctx.target(scope)
    elapsed = 1.0 if ctx.closed else elapsed_share(ctx)
    expected = expected_by_today(target, elapsed) if target is not None else None
    late = sorted(pc.urn for pc in products if is_late(ctx, pc))
    return HealthItem(
        quarter=ctx.quarter,
        scope=scope,
        status=health_status(certified, target, elapsed, ctx.closed),
        ahead=is_ahead(certified, target, elapsed, ctx.closed),
        certified=certified,
        target=target,
        expected=expected,
        pace=round(certified / expected, 3) if expected else None,
        elapsed=round(elapsed, 4),
        forecast=sum(1 for pc in products if is_forecast(ctx, pc)),
        late=len(late),
        lateUrns=late,
    )


def compute_health(ctx: MetricContext) -> list[HealthItem]:
    return [scope_health(ctx, scope) for scope in ["org", *ctx.domains.ids]]

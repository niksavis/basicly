from __future__ import annotations

from typing import TYPE_CHECKING

from orch_pace import plan

if TYPE_CHECKING:
    from orch_pace.snapshot import Window

COST_SHORT, COST_LONG = 30.0, 4.0
FIVE_S, WEEK_S = plan.LENGTH_S["five_hour"], plan.LENGTH_S["seven_day"]


def _at(marks: list[tuple[float, float]], moment: float) -> float:
    before = [used for stamp, used in marks if stamp <= moment]
    return before[-1] if before else marks[0][1]


def price(five: Window, seven: Window, start: float) -> float | None:
    mine = [r for r in plan.readings(five) if r[0] >= start]
    if not mine:
        return None
    rise = plan.number(five, "used_percentage") - mine[0][1]
    points = plan.number(seven, "used_percentage") - _at(plan.readings(seven), mine[0][0])
    return points * 100 / rise if rise >= COST_SHORT and points >= COST_LONG else None


def lowered(
    five: Window | None, seven: Window | None, guard: float, now: int
) -> tuple[float, bool]:
    if five is None or seven is None or not plan.readings(seven):
        return plan.CLOSE_AT, False
    start = plan.number(five, "resets_at") - FIVE_S
    resets = plan.number(seven, "resets_at")
    begun = _at(plan.readings(seven), start)
    over = min(start + FIVE_S, resets) <= now
    if over or resets - WEEK_S > start or begun < guard:
        return plan.CLOSE_AT, False
    cost = price(five, seven, start)
    if cost is None:
        return plan.CLOSE_AT, False
    recent = now - plan.number(seven, "read_at") <= plan.STALE_S
    measured = recent and plan.rate("five_hour", five, now)[0] is not None
    left, fit = 100 - begun, max(1.0, (resets - start) / FIVE_S)
    full, even = min(100.0, left * 100 / cost), min(100.0, left * 100 / fit / cost)
    return full - (full - even) * (begun - guard) / max(100 - guard, 1.0), measured

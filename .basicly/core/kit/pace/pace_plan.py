from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pace_windows import CLOCK_S, Reading, Window, is_long

if TYPE_CHECKING:
    from pace_settings import Settings

HOUR_S = 3600
RECENT_S = 1800
MIN_SPAN_S = 900
LEAST_S = HOUR_S
SPAN_PARTS = 3
LOW, HIGH = 0.95, 1.05
COST_SHORT, COST_LONG = 30.0, 4.0
YOUNG_SHORT = 10
YOUNG_LONG = 7
START, STEADY, FEWER, HOLD, FINISH = "start", "steady", "fewer", "hold", "finish"
ADVICE = (START, STEADY, FEWER, HOLD, FINISH)
RECENT = "last 30 min"
AVERAGE = "window average"
PAST_RESET = "past-reset"
OLD_READING = "old-reading"
CLOCK = "clock"
NO_RESET = "no-reset-time"
TOO_YOUNG = "too-young"


@dataclass(frozen=True)
class Target:
    percent: float
    begun: float | None = None
    price: float | None = None
    fit: float | None = None
    full: float | None = None
    even: float | None = None
    weight: float | None = None


@dataclass(frozen=True)
class Beside:
    measured: bool = False


@dataclass(frozen=True)
class Pace:
    window: Window
    used: float | None = None
    burn: float | None = None
    basis: str | None = None
    projected: float | None = None
    advice: str | None = None
    reason: str | None = None
    by_speed: bool = False
    allowed: float | None = None
    over: bool = False
    goal: Target | None = None

    @property
    def long(self) -> bool:
        return is_long(self.window.minutes)


@dataclass(frozen=True)
class Decision:
    advice: str | None = None
    by: Pace | None = None
    binding: tuple[Pace, ...] = ()
    blocked: Pace | None = None
    crowd: Pace | None = None


def young_s(minutes: int) -> int:
    return minutes * 60 // (YOUNG_LONG if is_long(minutes) else YOUNG_SHORT)


def last_half_hour(readings: tuple[Reading, ...], now: int) -> list[Reading]:
    edge = float(now - RECENT_S)
    recent = [r for r in readings if r[0] >= edge]
    before = [r for r in readings if r[0] < edge]
    if not recent or not before:
        return recent
    (old_at, old), (new_at, new) = before[-1], recent[0]
    return [(edge, old + (new - old) * (edge - old_at) / (new_at - old_at)), *recent]


def rate(window: Window, now: int) -> tuple[float | None, str | None]:
    if not is_long(window.minutes):
        recent = last_half_hour(window.readings, now)
        if recent and recent[-1][0] - recent[0][0] >= MIN_SPAN_S:
            taken = recent[-1][0] - recent[0][0]
            return (recent[-1][1] - recent[0][1]) * HOUR_S / taken, RECENT
    if window.minutes is None or window.resets_at is None:
        return None, None
    elapsed = now - (window.resets_at - window.minutes * 60)
    if elapsed < young_s(window.minutes):
        return None, None
    return window.used * HOUR_S / elapsed, AVERAGE


def stop_at(long: bool, settings: Settings) -> float:
    return min(settings.weekly_stop if long else settings.wrap_up, settings.target)


def last_burn(window: Window, burn: float | None, settings: Settings) -> float | None:
    edge = window.read_at - settings.save_s
    recent = [r for r in window.readings if edge <= r[0] <= window.read_at]
    taken = recent[-1][0] - recent[0][0] if recent else 0
    if taken * SPAN_PARTS < settings.save_s:
        return burn
    return (recent[-1][1] - recent[0][1]) * HOUR_S / taken


def near_limit(window: Window, burn: float | None, now: int, settings: Settings) -> bool:
    if not burn or burn < 0:
        return False
    left_s = (settings.target - window.used) * HOUR_S / burn - (now - window.read_at)
    if window.resets_at is not None and window.resets_at - now < left_s:
        return False
    return left_s <= settings.save_s


def at(readings: tuple[Reading, ...], moment: float, used: float) -> float:
    before = [r[1] for r in readings if r[0] <= moment]
    return before[-1] if before else readings[0][1] if readings else used


def cost(short: Window, long: Window, start: float) -> float | None:
    mine = [r for r in short.readings if r[0] >= start]
    if not mine or not long.readings:
        return None
    rise = short.used - mine[0][1]
    points = long.used - at(long.readings, mine[0][0], long.used)
    return points * 100 / rise if rise >= COST_SHORT and points >= COST_LONG else None


def target(short: Window, long: Window | None, settings: Settings) -> Target:
    most = settings.target
    if long is None or None in {short.minutes, short.resets_at, long.minutes, long.resets_at}:
        return Target(most)
    length = (short.minutes or 0) * 60
    start = (short.resets_at or 0) - length
    resets = long.resets_at or 0
    if resets - (long.minutes or 0) * 60 > start:
        return Target(most, 0.0)
    begun = at(long.readings, start, long.used)
    price = cost(short, long, start) if begun >= settings.weekly_guard else None
    if price is None:
        return Target(most, begun)
    left, fit = 100 - begun, max(1.0, (resets - start) / length)
    full, even = min(most, left * 100 / price), min(most, left * 100 / fit / price)
    weight = (begun - settings.weekly_guard) / max(100 - settings.weekly_guard, 1.0)
    return Target(full - (full - even) * weight, begun, price, fit, full, even, weight)


def advise(used: float, projected: float | None, goal: float, settings: Settings) -> str:
    if used >= settings.hold:
        return HOLD
    level = used if projected is None else projected
    if level < LOW * goal:
        return START
    return FEWER if level > HIGH * goal else STEADY


def advise_beside(used: float, measured: bool, settings: Settings) -> str:
    if used >= stop_at(True, settings):
        return FINISH
    return STEADY if used >= settings.hold and not measured else START


def sessions_fit(p: Pace, working: int) -> int | None:
    if not (p.over and working and p.burn and p.allowed is not None):
        return None
    return max(1, int(working * p.allowed / p.burn))


def room(p: Pace) -> float:
    return (p.allowed or 0.0) / p.burn if p.burn else 0.0


def unusable(window: Window, now: int, max_age_s: int) -> str | None:
    if window.resets_at is not None and window.resets_at <= now:
        return PAST_RESET
    if window.read_at > now + CLOCK_S:
        return CLOCK
    return OLD_READING if now - window.read_at > max_age_s else None


def within_hour(window: Window, now: int) -> bool:
    return now - window.read_at <= LEAST_S


def leading(windows: list[Window], now: int, max_age_s: int) -> Window | None:
    counted = []
    for window in windows:
        reason = unusable(window, now, max_age_s)
        if is_long(window.minutes) and (
            reason is None or (reason == OLD_READING and within_hour(window, now))
        ):
            counted.append(window)
    return max(counted, key=lambda w: w.used, default=None)


def paces(windows: list[Window], now: int, max_age_s: int, settings: Settings) -> list[Pace]:
    long = leading(windows, now, max_age_s)
    alone = all(is_long(w.minutes) for w in windows)
    goals = [
        (Target(settings.target) if alone else None)
        if is_long(w.minutes)
        else target(w, long, settings)
        for w in windows
    ]
    costs = [
        goal.price is not None and rate(w, now)[0] is not None
        for w, goal in zip(windows, goals, strict=True)
        if goal and not is_long(w.minutes) and unusable(w, now, max_age_s) is None
    ]
    recent = long is not None and unusable(long, now, max_age_s) is None
    measured = recent and bool(costs) and all(costs)
    return [
        pace(w, now, max_age_s, settings, goal or Beside(measured and w is long))
        for w, goal in zip(windows, goals, strict=True)
    ]


def pace(
    window: Window,
    now: int,
    max_age_s: int,
    settings: Settings,
    goal: Target | Beside,
) -> Pace:
    reason = unusable(window, now, max_age_s)
    if reason is not None:
        return Pace(window, reason=reason)
    burn, basis = rate(window, now)
    projected = allowed = None
    if window.resets_at is None:
        reason = NO_RESET
    elif burn is None:
        reason = TOO_YOUNG
    else:
        hours = (window.resets_at - now) / HOUR_S
        projected = window.used + burn * hours
        allowed = max(0.0, goal.percent - window.used) / hours if isinstance(goal, Target) else None
    used, long = window.used, is_long(window.minutes)
    stop = stop_at(long, settings)
    if isinstance(goal, Beside):
        advice = advise_beside(used, goal.measured, settings)
        return Pace(window, used, burn, basis, projected, advice, reason)
    over = projected is not None and projected > HIGH * goal.percent
    near = not long and near_limit(window, last_burn(window, burn, settings), now, settings)
    advice = FINISH if near or used >= stop else advise(used, projected, goal.percent, settings)
    by_speed = near if used >= settings.hold else near or projected is not None
    by_speed = by_speed and used < stop
    return Pace(window, used, burn, basis, projected, advice, reason, by_speed, allowed, over, goal)


def at_least(p: Pace, now: int, settings: Settings) -> str | None:
    if p.reason != OLD_READING or not within_hour(p.window, now):
        return None
    if p.long:
        least = advise_beside(p.window.used, False, settings)
        return None if least == START else least
    ended = p.window.resets_at is not None and p.window.used >= stop_at(False, settings)
    return FINISH if ended else None


def hidden(p: Pace, now: int, settings: Settings) -> bool:
    running = p.reason in {OLD_READING, CLOCK} and p.window.resets_at is not None
    if not running or not p.long:
        return running
    counts = p.reason == OLD_READING and within_hour(p.window, now)
    return p.window.used >= settings.weekly_guard and not counts


def decide(paces: list[Pace], now: int, settings: Settings) -> Decision:
    known = [p for p in paces if p.used is not None]
    short = [p for p in known if not p.long]
    guarded = [p for p in known if p.long and (p.used or 0.0) >= settings.weekly_guard]
    binding = [*short, *guarded] if short else known
    if not binding:
        return Decision()
    found = [(p.advice or START, p) for p in binding]
    found += [(least, p) for p in paces if (least := at_least(p, now, settings)) is not None]
    advice, by = max(found, key=lambda pair: ADVICE.index(pair[0]))
    counted = tuple(p for _, p in found)
    blocked = next((p for p in paces if hidden(p, now, settings)), None)
    if advice == START and blocked is not None:
        return Decision(binding=counted, blocked=blocked)
    crowd = min((p for p in counted if p.over), key=room, default=None)
    return Decision(advice, by, counted, crowd=crowd)

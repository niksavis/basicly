from __future__ import annotations

import shlex
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pace_hosts
import pace_plan as plan
from pace_text import UNKNOWN, advice_line, when
from pace_windows import CYCLE_APART_S, DAY_MIN, label

if TYPE_CHECKING:
    from collections.abc import Callable

    from pace_plan import Pace
    from pace_text import Host

SCHEMA = "basicly.pace.resume.v1"
NO_SOURCE = "no-source"
NO_SHORT = "no-short-window"
WEEKLY = "weekly-window"
WHY = {
    NO_SOURCE: "the host has no reading on this machine",
    NO_SHORT: "the host reports no window of at most one day",
    WEEKLY: "a window longer than one day also stops the work",
    plan.NO_RESET: "the host gave no reset time",
    plan.PAST_RESET: "the window is over and has no newer reading",
}
MINUTE_S = 60
EARLY_MINUTES = (0, 30)
GRACE_S = 10
AGAIN_S = 5
LATE_S = 300
STEP_S = 30
FARTHEST_S = DAY_MIN * 60 + CYCLE_APART_S
GO_ON, NOT_YET = 0, 3


def find(host: Host, now: int) -> tuple[Pace | None, str | None]:
    if not host.paces:
        return None, NO_SOURCE
    stops = [p for p in host.decision.binding if p.advice != plan.START]
    if any(p.long for p in stops):
        return None, WEEKLY
    short = [p for p in host.paces if not p.long]
    if not short:
        return None, NO_SHORT
    live = [p for p in short if (p.window.resets_at or 0) > now]
    if not live:
        over = any(p.window.resets_at is not None for p in short)
        return None, plan.PAST_RESET if over else plan.NO_RESET
    return max([p for p in live if p in stops] or live, key=lambda p: p.window.resets_at or 0), None


def resume_at(resets_at: int) -> int:
    full = -(-resets_at // MINUTE_S) * MINUTE_S
    return full + MINUTE_S if time.localtime(full).tm_min in EARLY_MINUTES else full


def cron(epoch: int) -> str:
    at = time.localtime(epoch)
    return f"{at.tm_min} {at.tm_hour} {at.tm_mday} {at.tm_mon} *"


def command(host: str, resets_at: int, platform: str = sys.platform) -> str:
    parts = [pace_hosts.interpreter(), (Path(__file__).resolve().parent / "cli.py").as_posix()]
    quoted = [f'"{p}"' if " " in p else p for p in parts]
    if platform != "win32":
        quoted = [shlex.quote(p) for p in parts]
    return " ".join([*quoted, f"resume --host {host} --wait {resets_at}"])


def ask(host: str, resets_at: int) -> str:
    run = command(host, resets_at)
    start = "resume: if work is left for after the reset, save its state and "
    if host == "claude":
        return (
            f'{start}plan one resume now: CronCreate with cron "{cron(resume_at(resets_at))}", '
            f"recurring false, and a prompt that first runs `{run}` and, on exit 0, goes on with "
            "the saved work. Without work left, plan none"
        )
    return (
        f"{start}then run `{run}`. It ends after the reset. On exit 0 go on with the saved work. "
        "Without work left, do not run it"
    )


def note(host: Host, noted: object, now: int) -> tuple[str, int | None]:
    kept = noted if isinstance(noted, int) else None
    chosen = host.decision
    if chosen.advice in {None, plan.START}:
        return "", kept
    found, _ = find(host, now)
    resets = found.window.resets_at if found is not None else None
    if resets is None or (kept is not None and abs(resets - kept) <= CYCLE_APART_S):
        return "", kept
    return ask(host.name, resets), resets


def document(host: Host, now: int) -> dict[str, Any]:
    found, reason = find(host, now)
    resets = found.window.resets_at if found is not None else None
    at = None if resets is None else resume_at(resets)
    return {
        "schema": SCHEMA,
        "host": host.name,
        "state": UNKNOWN if resets is None else "known",
        "reason": reason,
        "window": None if found is None else label(found.window.minutes),
        "resets_at": resets,
        "resets_at_utc": None
        if resets is None
        else datetime.fromtimestamp(resets, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "resume_at": at,
        "cron": None if at is None else cron(at),
    }


def text(host: Host, now: int) -> str:
    found, reason = find(host, now)
    if found is None or found.window.resets_at is None:
        return f"{host.name}: {UNKNOWN}: {WHY[reason or NO_SOURCE]}\n"
    resets = found.window.resets_at
    return (
        f"{host.name}: the {label(found.window.minutes)} window resets at {when(resets, now)}\n"
        f"{ask(host.name, resets)}\n"
    )


def runs(host: Host, until: int, now: int) -> bool:
    ends = [p.window.resets_at for p in host.paces if not p.long and p.window.resets_at is not None]
    return any(end > now and abs(end - until) <= CYCLE_APART_S for end in ends)


def wait(
    until: int,
    look: Callable[[int], Host],
    clock: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[int, str]:
    while (left := until + GRACE_S - clock()) > 0:
        sleep(min(left, STEP_S))
    end = clock() + LATE_S
    while runs(host := look(int(clock())), until, int(clock())):
        if clock() >= end:
            return NOT_YET, f"{host.name}: the window still runs, its reset moved\n"
        sleep(AGAIN_S)
    over = f"{host.name}: the window that ended at {when(until, int(clock()))} is over"
    if host.decision.advice in {None, plan.START}:
        return GO_ON, f"{over}; go on with the saved work\n"
    return NOT_YET, f"{over}, but do not go on yet\n{advice_line(host)}\n"

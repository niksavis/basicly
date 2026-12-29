from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

FREE = 100
LIMITS: Mapping[str, float] = {
    "one_claim_s": 1.0,
    "claims_s": 10.0,
    "claims_answer_s": 30.0,
    "claims_refused": 0,
    "claims_lost": 0,
    "same_claim_wrong": 0,
}


@dataclass(frozen=True)
class Ended:
    code: int
    seconds: float
    answer: str


@dataclass(frozen=True)
class Runs:
    alone: Callable[[Sequence[str]], Ended]
    before: Callable[[Sequence[str]], Ended] | None
    at_once: Callable[[Sequence[tuple[str, ...]]], list[Ended]]
    stored: Callable[[Sequence[str]], Mapping[str, int]]


def _said(one: Ended) -> dict[str, object]:
    try:
        said = json.loads(one.answer[one.answer.index("{") :])
    except ValueError:
        return {}
    return said if isinstance(said, dict) else {}


def _landed(one: Ended) -> bool:
    return one.code == 0 and bool(_said(one).get("claim"))


def refused(ended: Sequence[Ended]) -> int:
    return sum(not _landed(one) for one in ended)


def lost(ended: Sequence[Ended], stored: Mapping[str, int]) -> int:
    landed = [str(_said(one).get("claim")) for one in ended if _landed(one)]
    doubled = len(landed) - len(set(landed))
    return doubled + sum(stored.get(name) != 1 for name in landed)


def same_wrong(ended: Sequence[Ended], sessions: Sequence[str]) -> int:
    told = list(zip(ended, sessions, strict=True))
    winners = [session for one, session in told if _landed(one)]
    if len(winners) != 1:
        return len(ended)
    wrong = 0
    for one, session in told:
        holder = _said(one).get("holder")
        named = isinstance(holder, dict) and holder.get("session") == winners[0]
        full = isinstance(holder, dict) and bool(holder.get("name") and holder.get("writer"))
        wrong += session != winners[0] and not (one.code == 3 and named and full)
    return wrong


def _each(ended: Sequence[Ended]) -> list[str]:
    return [f"{one.seconds} s, exit {one.code}, {_said(one).get('timing')}" for one in ended]


def _claim(number: int, session: str) -> tuple[str, ...]:
    return ("claim", f"load-{number:05d}", "--session", session)


def report(runs: Runs, records: int, sessions: int) -> tuple[dict[str, object], list[Ended]]:
    top = min(records, FREE)
    before = runs.before(_claim(top - 1, "before")) if runs.before else None
    alone = runs.alone(_claim(top - 2, "alone"))
    many = runs.at_once([_claim(top - 4 - n, f"many-{n}") for n in range(sessions)])
    names = [f"same-{n}" for n in range(sessions)]
    same = runs.at_once([_claim(top - 3, name) for name in names])
    longest = max(one.seconds for one in many)
    ended = [alone, *many, *same]
    made = [str(_said(one).get("claim")) for one in ended if _landed(one)]
    found: dict[str, object] = {
        "one_claim_s": None if refused([alone]) else alone.seconds,
        "one_claim_before_s": before.seconds if before and not before.code else None,
        "claims_s": longest,
        "claims_answer_s": max(longest, *(one.seconds for one in same)),
        "claims_refused": refused([alone, *many]),
        "claims_lost": lost(ended, runs.stored(made)),
        "same_claim_wrong": same_wrong(same, names),
        "each_claim_alone": _each([alone, *([before] if before else [])]),
        "each_claim_at_once": _each(many),
        "each_same_claim": _each(same),
    }
    return found, [alone, *([before] if before else []), *many]


def start(kit: Callable[..., Ended], starter: Sequence[str]) -> tuple[dict[str, object], Ended]:
    record, asked = "load-00000", "The start is measured."
    check = {"criterion": asked, "command": ["measure"], "expected": asked}
    kit("update", record, "--field", f"acceptance_criteria={asked}")
    kit("review", record, "--evidence", json.dumps({"checks": [check]}))
    kit("claim", record, "--session", "starter")
    ended = kit("update", record, "--status", "in_progress", starter=starter)
    lock = None if ended.code else float(ended.answer.rstrip().rpartition("\n")[2])
    return {"start_s": None if ended.code else ended.seconds, "start_lock_s": lock}, ended

from __future__ import annotations

import json
from typing import Any

import pytest

from tests.test_tracker_speed import tracker_speed

claim_speed = tracker_speed.claim_speed
NAMES = ["s0", "s1", "s2"]


def _ended(code: int, **said: Any) -> Any:
    return claim_speed.Ended(code, 0.5, "a notice line\n" + json.dumps(said))


def _lost(session: str, name: str = "Bench") -> Any:
    return _ended(3, holder={"writer": "w1", "session": session, "name": name})


WON = _ended(0, claim="e1")


def test_one_winner_that_every_other_answer_names_is_right() -> None:
    assert claim_speed.same_wrong([_lost("s1"), WON, _lost("s1")], NAMES) == 0


@pytest.mark.parametrize(
    ("ended", "wrong"),
    [
        ([WON, WON, _lost("s0")], 3),
        ([_lost("s1"), _lost("s1"), _lost("s1")], 3),
        ([WON, _lost("s2"), _lost("s0")], 1),
        ([WON, _lost("s0", ""), _lost("s0")], 1),
        ([WON, _ended(4, unsettled="no answer"), _lost("s0")], 1),
        ([WON, claim_speed.Ended(1, 0.5, "Traceback"), _lost("s0")], 1),
    ],
)
def test_a_second_holder_or_an_answer_without_the_holder_counts(
    ended: list[Any], wrong: int
) -> None:
    assert claim_speed.same_wrong(ended, NAMES) == wrong


def test_a_claim_without_a_clear_yes_is_refused() -> None:
    ended = [WON, _ended(4), claim_speed.Ended(0, 0.5, "no json"), _ended(0, claim="")]

    assert claim_speed.refused(ended) == 3


def test_a_landed_claim_must_be_in_the_store_exactly_once() -> None:
    ended = [WON, _ended(0, claim="e2"), _ended(0, claim="e3"), _ended(3)]

    assert claim_speed.lost(ended, {"e1": 1, "e2": 2}) == 2


def test_two_answers_with_one_claim_count_as_one_lost_claim() -> None:
    assert claim_speed.lost([WON, WON, _ended(0, claim="e2")], {"e1": 1, "e2": 1}) == 1


def test_a_claim_that_the_shared_store_does_not_hold_is_lost_also_for_one_task() -> None:
    runs = claim_speed.Runs(
        lambda argv: _ended(0, claim=argv[1]),
        None,
        lambda calls: [_ended(0, claim=argv[1]) for argv in calls],
        lambda names: {name: 1 for name in names if name != "load-00097"},
    )

    found, _asked = claim_speed.report(runs, 100, 1)

    assert (found["claims_refused"], found["claims_lost"]) == (0, 1)


def test_a_refused_single_claim_leaves_its_time_unmeasured() -> None:
    runs = claim_speed.Runs(
        lambda _argv: _ended(5),
        None,
        lambda calls: [_ended(0, claim=argv[1]) for argv in calls],
        lambda names: dict.fromkeys(names, 1),
    )

    found, _asked = claim_speed.report(runs, 100, 3)

    assert found["one_claim_s"] is None
    assert found["claims_refused"] == 1
    assert "one_claim_s was not measured" in tracker_speed.failures(found, ["one_claim_s"])

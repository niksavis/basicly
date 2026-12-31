from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.test_kit_vault_claim import _ask, _machine, bare, vault_claim

__all__ = ["bare"]
vault_clone = vault_claim.vault_clone
vault_fold = vault_claim.vault_fold
vault_record = vault_claim.vault_record
vault_sum = vault_clone.vault_sum
MINE = "acme-a1"
OTHER = "acme-a11"
OLD, DEAD = 1_000.0, 2_000.0


def _event(at: float, kind: str, record: str = MINE, session: str = "s1", **more: Any) -> dict:
    name = f"{kind}-{record}-{session}-{at}"
    held = {"at": at, "id": name, "kind": kind, "record": record, "session": session}
    return {**held, "writer": "w1", **more}


def _text(lines: list[dict]) -> str:
    return "".join(json.dumps(line, sort_keys=True) + "\n" for line in lines)


def _store(clone: Any, text: str, count: int) -> None:
    clone.folder.mkdir(parents=True, exist_ok=True)
    (clone.folder / vault_clone.EVENTS_NAME).write_text(text, encoding="utf-8", newline="\n")
    names = "".join(f"n{n}\n" for n in range(count))
    (clone.folder / vault_clone.VALID_NAME).write_text(names, encoding="utf-8", newline="\n")
    try:
        lines = [json.loads(line) for line in text.split("\n") if line]
    except json.JSONDecodeError:
        return
    if text != _text(lines):
        return
    plain = vault_sum.plain(lines)
    vault_sum.write(clone.folder, vault_sum.of("0" * 40, text.encode("utf-8"), plain=plain))
    (clone.folder / vault_clone.COVERS_NAME).write_text("0" * 40 + "\n", encoding="utf-8")


def _whole(clone: Any, record: str = MINE) -> Any:
    return vault_fold.fold(vault_clone.valid_events(clone)).records.get(record)


CLAIM = _event(OLD, "claim", payload={"name": "alex kim"})
OTHERS = [_event(OLD, "claim", OTHER, "s9"), _event(DEAD, "comment", OTHER, text=MINE)]
STORES = {
    "no line": [],
    "only others": OTHERS,
    "held": [*OTHERS, CLAIM],
    "a claim that ran out": [_event(1.0, "claim"), _event(DEAD, "comment", text="years later")],
    "released": [CLAIM, *OTHERS, _event(DEAD, "unassign")],
    "released by another session": [CLAIM, _event(DEAD, "unassign", session="s2")],
    "given to another": [CLAIM, _event(DEAD, "unassign", payload={"to": ["w2", "s2"]})],
    "claimed after a release": [
        CLAIM,
        _event(DEAD, "unassign"),
        _event(3e3, "claim", session="s2"),
    ],
    "second claim": [CLAIM, _event(DEAD, "claim", session="s2")],
    "taken from a dead session": [CLAIM, _event(DEAD, "take", session="s2")],
    "the same line twice": [CLAIM, _event(DEAD, "unassign"), CLAIM],
    "one id with two texts": [
        CLAIM,
        _event(DEAD, "unassign"),
        _event(3e3, "claim", session="s2", id=CLAIM["id"]),
    ],
    "own words": [
        _event(1.0, "config", "", payload={"statuses": ["open", "in review"]}),
        CLAIM,
        _event(DEAD, "status", payload={"status": "in review"}),
        _event(3e3, "status", payload={"status": "blocked"}),
    ],
    "a kind of a newer version": [CLAIM, _event(DEAD, "lease", fold=True)],
    "a ledger line": [CLAIM, _event(DEAD, "ledger", ledger={"record": MINE, "kind": "note"})],
    "a kind of a newer version on a used id": [
        CLAIM,
        _event(DEAD, "lease", fold=True, id=CLAIM["id"]),
    ],
    "an event without an id": [CLAIM, _event(DEAD, "unassign", id="")],
    "an event without an id beside a bare number": [
        {**CLAIM, "id": "1"},
        _event(DEAD, "unassign", id=""),
    ],
    "an event of another task without an id beside a bare number": [
        CLAIM,
        _event(DEAD, "comment", OTHER, id=""),
        _event(3e3, "unassign", id="1"),
    ],
    "a list as a kind": [CLAIM, {**CLAIM, "id": "k1", "kind": ["lease"], "fold": True}],
    "an object as a kind": [CLAIM, {**CLAIM, "id": "k1", "kind": {"claim": 1}}],
    "a number as an id beside the same id as a text": [
        _event(OLD, "claim", OTHER, id=3),
        _event(DEAD, "claim", id="3"),
    ],
}


@pytest.mark.parametrize("name", STORES)
def test_the_lines_of_a_task_give_the_same_holder_as_the_whole_store(
    tmp_path: Path, bare: Path, name: str
) -> None:
    clone, _state = _machine(tmp_path, bare, "m")
    _store(clone, _text(STORES[name]), len(STORES[name]))

    for record in (MINE, OTHER, "acme-a", "acme-none"):
        assert vault_record.state(clone, record) == _whole(clone, record)


def test_a_store_without_damage_is_not_read_whole(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, _state = _machine(tmp_path, bare, "m")
    _store(clone, _text(STORES["taken from a dead session"]), 2)
    monkeypatch.setattr(vault_clone, "valid_events", lambda _clone: pytest.fail("read whole"))

    assert vault_claim.holder(clone, MINE) == ("w1", "s2")


@pytest.mark.parametrize("changes", [4, 6, 60])
@pytest.mark.parametrize("form", ["plain", "twice", "two texts", "escaped", "in another task"])
def test_a_task_with_many_changes_is_not_read_whole(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, changes: int, form: str
) -> None:
    clone, _state = _machine(tmp_path, bare, "m")
    turns = [_event(OLD + n, ("claim", "unassign")[n % 2]) for n in range(changes)]
    last = _event(3e3, "claim", session="s7")
    named = {"twice": turns[0]["id"], "two texts": turns[0]["id"], "escaped": 'a "b" ' + chr(233)}
    last["id"] = named.get(form, last["id"])
    first = [_event(DEAD, "comment", OTHER, id=last["id"])] if form == "in another task" else []
    lines = [*OTHERS, *first, *turns, turns[0] if form == "twice" else last]
    _store(clone, _text(lines), len(lines))
    shown = _whole(clone)
    made: list[object] = []
    read = vault_clone.valid_events
    monkeypatch.setattr(vault_clone, "valid_events", lambda held: made.append(1) or read(held))

    assert vault_record.state(clone, MINE) == shown
    assert len(made) == (form in ("two texts", "in another task"))
    assert (shown.holder == ("w1", "s7")) == (form in ("plain", "escaped"))


@pytest.mark.parametrize("cut", ["start", "middle", "end"])
def test_a_broken_line_of_any_task_is_refused_as_before(
    tmp_path: Path, bare: Path, cut: str
) -> None:
    clone, _state = _machine(tmp_path, bare, "m")
    own, other = _text([CLAIM]), _text(OTHERS)
    text = {"start": own[9:] + other, "middle": own[:20] + other, "end": other + own[:20]}[cut]
    _store(clone, text, len(OTHERS) + 1)

    with pytest.raises(json.JSONDecodeError):
        _whole(clone)
    with pytest.raises(json.JSONDecodeError):
        vault_record.state(clone, MINE)


BREAKS = {
    "the quote of the name of the record field is gone": ('"record": "', '"record: "'),
    "a zero byte in the name of the record field": ('"record": "', f'"rec{chr(0)}rd": "'),
    "the id of the task lost its end": (f'"record": "{MINE}"', f'"record": "{MINE}'),
    "a comma is gone": (', "session"', ' "session"'),
    "a number starts with a zero": ('"at": ', '"at": 0'),
    "a line sign inside a text": ('"writer": "w1"', f'"writer": "w{chr(0x2028)}1"'),
    "a carriage return between two fields": (', "session"', f',{chr(13)} "session"'),
}


@pytest.mark.parametrize("name", BREAKS)
@pytest.mark.parametrize("hit", [MINE, OTHER])
def test_damage_inside_a_line_is_refused_as_before(
    tmp_path: Path, bare: Path, name: str, hit: str
) -> None:
    clone, _state = _machine(tmp_path, bare, "m")
    good, bad = BREAKS[name]
    lines = [_text([one]) for one in (*OTHERS, CLAIM, _event(DEAD, "comment"))]
    at = next(n for n, line in enumerate(lines) if f'"record": "{hit}"' in line)
    good, bad = good.replace(MINE, hit), bad.replace(MINE, hit)
    assert good in lines[at]
    lines[at] = lines[at].replace(good, bad, 1)
    _store(clone, "".join(lines), len(lines))

    with pytest.raises(json.JSONDecodeError):
        _whole(clone)
    with pytest.raises(json.JSONDecodeError):
        vault_record.state(clone, MINE)


def test_damage_between_two_reads_of_one_command_is_refused(tmp_path: Path, bare: Path) -> None:
    clone, _state = _machine(tmp_path, bare, "m")
    text = _text([CLAIM, *OTHERS])
    _store(clone, text, 3)
    assert vault_record.state(clone, MINE).holder == ("w1", "s1")
    more = _text([_event(DEAD, "unassign")])

    _store(clone, text + more, 4)
    assert vault_record.state(clone, MINE).holder is None
    broken = text.replace('"record": "', '"record"; "', 1) + more
    assert len(broken) == len(text + more)
    _store(clone, broken, 4)

    with pytest.raises(json.JSONDecodeError):
        vault_record.state(clone, MINE)


ESCAPED = {
    "record": [CLAIM],
    "kind": STORES["own words"],
    "id": [_event(OLD, "claim", OTHER, "s9", id=CLAIM["id"]), CLAIM],
}


@pytest.mark.parametrize("field", ESCAPED)
def test_a_field_that_another_writer_escaped_gives_the_same_holder(
    tmp_path: Path, bare: Path, field: str
) -> None:
    clone, _state = _machine(tmp_path, bare, "m")
    text, first = _text(ESCAPED[field]), ESCAPED[field][0][field][0]
    escaped = f'"{field}": "{chr(92)}u{ord(first):04x}'
    changed = text.replace(f'"{field}": "{first}', escaped, 1)
    assert escaped in changed
    _store(clone, changed, len(ESCAPED[field]))

    assert (_whole(clone) is None) == (field == "id")
    assert vault_record.state(clone, MINE) == _whole(clone)


def test_a_line_of_another_shape_is_read_alone(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, _state = _machine(tmp_path, bare, "m")
    deep = {"a": [{"b": [{"c": [{"d": chr(127)}]}]}], 'a "key"': 1e-7, "id": 5}
    named = _event(DEAD, "claim", f"acme-{chr(233)}1", "s3")
    _store(clone, _text([_event(OLD, "comment", OTHER, payload=deep), CLAIM, named]), 3)
    whole = {record: _whole(clone, record) for record in (MINE, OTHER, named["record"])}
    monkeypatch.setattr(vault_clone, "valid_events", lambda _clone: pytest.fail("read whole"))

    assert {record: vault_record.state(clone, record) for record in whole} == whole


def _aged(clone: Any, seconds: float) -> None:
    path = clone.folder / vault_clone.EVENTS_NAME
    at = path.stat().st_mtime_ns - int(seconds * 1e9)
    os.utime(path, ns=(at, at))


@pytest.mark.parametrize("wait", [(10.0, time.time, 1), (-10.0, time.time, 3), (10.0, None, 3)])
def test_a_claim_that_waits_reads_an_unchanged_store_once(
    tmp_path: Path,
    bare: Path,
    monkeypatch: pytest.MonkeyPatch,
    wait: tuple[float, Callable[[], float] | None, int],
) -> None:
    age, clock, reads = wait
    clone, _state = _machine(tmp_path, bare, "m")
    _store(clone, _text([CLAIM, *OTHERS]), 3)
    _aged(clone, age)
    made: list[object] = []
    lines = vault_record._lines
    monkeypatch.setattr(vault_record, "_lines", lambda *given: made.append(1) or lines(*given))

    shown = [vault_record.state(clone, MINE, clock) for _turn in range(3)]

    assert shown == [_whole(clone)] * 3
    assert len(made) == reads
    assert vault_record.state(clone, OTHER, clock) == _whole(clone, OTHER)


def test_only_the_wait_of_a_claim_uses_an_answer_again(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, _state = _machine(tmp_path, bare, "m")
    _store(clone, _text([CLAIM, *OTHERS]), 3)
    _aged(clone, 10.0)
    made: list[object] = []
    lines = vault_record._lines
    monkeypatch.setattr(vault_record, "_lines", lambda *given: made.append(1) or lines(*given))
    ask = SimpleNamespace(clone=clone, record=MINE, session="s2", clock=time.time)

    assert [vault_claim._decided(ask, "none", "w1") for _turn in range(3)] == [True] * 3
    assert len(made) == 1
    assert vault_claim.holder(clone, MINE) == ("w1", "s1")
    assert len(made) == 2


@pytest.mark.parametrize("form", ["one line more", "the same size", "another file", "gone"])
def test_a_changed_store_gives_a_new_answer(tmp_path: Path, bare: Path, form: str) -> None:
    clone, _state = _machine(tmp_path, bare, "m")
    first = _text([CLAIM, *OTHERS])
    _store(clone, first, 3)
    _aged(clone, 10.0)
    assert vault_record.state(clone, MINE, time.time).holder == ("w1", "s1")
    path = clone.folder / vault_clone.EVENTS_NAME
    changed = first.replace('"session": "s1"', '"session": "s2"')

    if form == "one line more":
        _store(clone, first + _text([_event(DEAD, "unassign")]), 4)
    elif form == "the same size":
        path.write_text(changed, encoding="utf-8", newline="\n")
    elif form == "another file":
        other = path.with_name("other")
        other.write_text(changed, encoding="utf-8", newline="\n")
        other.replace(path)
        _aged(clone, 5.0)
    else:
        path.unlink()
        (clone.folder / vault_clone.VALID_NAME).unlink()
        (clone.folder / vault_sum.NAME).unlink()

    assert vault_record.state(clone, MINE, time.time) == _whole(clone)
    held = {"one line more": None, "gone": None}.get(form, ("w1", "s2"))
    assert vault_claim.holder(clone, MINE, time.time) == held


@pytest.mark.parametrize("place", ["another machine", "the same machine"])
def test_a_claim_that_lands_just_before_the_lock_keeps_the_task(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, place: str
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    rival = (clone, state) if place == "the same machine" else _machine(tmp_path, bare, "rival")
    whole = vault_claim.vault_share.share
    landed: list[Any] = []

    def late(*args: Any, **options: Any) -> Any:
        if not landed:
            landed.append(None)
            landed[0] = vault_claim.claim(_ask(*rival, "rival", MINE))
        return whole(*args, **options)

    monkeypatch.setattr(vault_claim.vault_share, "share", late)

    shown = vault_claim.claim(_ask(clone, state, "s1", MINE))

    winners = [one["exit"] for one in (shown, landed[0])].count(vault_claim.LANDED)
    assert winners == 1
    held = _whole(clone).holder
    assert vault_record.state(clone, MINE) == _whole(clone)
    loser = landed[0] if shown["exit"] == vault_claim.LANDED else shown
    assert loser["exit"] == vault_claim.LOST
    assert loser["holder"]["session"] == held[1]


def test_a_whole_claim_reads_the_store_whole_no_time(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    vault_claim.claim(_ask(clone, state, "s1", OTHER))
    reads: list[object] = []
    whole = vault_clone.valid_events
    monkeypatch.setattr(vault_clone, "valid_events", lambda held: reads.append(1) or whole(held))

    won = vault_claim.claim(_ask(clone, state, "s1", MINE))
    lost = vault_claim.claim(_ask(clone, state, "s2", MINE))

    assert (won["exit"], lost["exit"]) == (vault_claim.LANDED, vault_claim.LOST)
    assert reads == []

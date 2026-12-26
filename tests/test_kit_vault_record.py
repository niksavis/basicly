from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_claim import _machine, bare, vault_claim

__all__ = ["bare"]
vault_clone = vault_claim.vault_clone
vault_fold = vault_claim.vault_fold
vault_record = vault_claim.vault_record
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


def _whole(clone: Any, record: str = MINE) -> Any:
    return vault_fold.fold(vault_clone.valid_events(clone)).records.get(record)


CLAIM = _event(OLD, "claim", payload={"name": "alex kim"})
OTHERS = [_event(OLD, "claim", OTHER, "s9"), _event(DEAD, "comment", OTHER, text=MINE)]
STORES = {
    "no line": [],
    "only others": OTHERS,
    "held": [*OTHERS, CLAIM],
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
    "an event without an id": [CLAIM, _event(DEAD, "unassign", id="")],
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

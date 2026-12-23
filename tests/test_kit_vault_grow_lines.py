from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_grow import (
    WANT,
    _read,
    _read_whole,
    _status,
    _write,
    bare,
    vault_grow,
    vault_pending,
    vault_queue,
    vault_view,
)
from tests.test_kit_vault_view import _carry, _ev, _machine, _push, _record

__all__ = ["bare"]
KNOWN, NEW, WAITING = "known", "new", "waiting"
A, B = "acme-a1", "acme-b2"
CLAIMED = {"kind": "claim", "record": B, "id": "held-b2", "payload": {"name": "bo"}}
ODD = f'{chr(0xE4)} {chr(0x2028)} "record": "{B}"'


def _held(record: str, name: str) -> dict[str, object]:
    payload = {
        "name": vault_view.events.HOLDER_FIELD,
        "value": name,
        vault_view.events.IMPORT_MARK_KEY: vault_view.HOLDER_ACTOR,
    }
    return _ev(record, vault_view.events.KIND_FIELD, payload, 4)


def _ledger(body: dict[str, object], **line: object) -> dict[str, object]:
    return {"kind": "ledger", "record": body["record"], "ledger": body, **line}


def _event(record: str, **changes: object) -> dict[str, object]:
    return {**_ev(record, "status", {"status": "blocked"}, 3), **changes}


FORMS: dict[str, dict[str, Any]] = {
    "claim": {"kind": "claim", "record": A, "payload": {"name": "ann"}},
    "claim of a held record": {**CLAIMED, "id": "late", "session": "s2"},
    "take": {"kind": "take", "record": B, "session": "s2", "payload": {"name": "cy"}},
    "unassign": {"kind": "unassign", "record": B, "payload": {}},
    "unassign to a person": {"kind": "unassign", "record": B, "payload": {"to": ["w9", "s9"]}},
    "status of the vault": {"kind": "status", "record": A, "payload": {"status": "closed"}},
    "config": {"kind": "config", "record": "", "payload": {"statuses": ["open", "done"]}},
    "claim-lost": {"kind": "claim-lost", "record": B, "payload": {"claim": "held-b2"}},
    "requeue": {"kind": "requeue", "payload": {"events": [CLAIMED, _ledger(_event(A))]}},
    "ended": {"kind": "ended", "record": "", "payload": {"reason": "moved"}},
    "link": {"kind": "link", "record": A, "payload": {"record": B}},
    "miss": {"kind": "miss", "record": A, "payload": {}},
    "newer kind": {"kind": "newer", "record": A, "fold": True, "payload": {}},
    "no record": {"kind": "status", "payload": {"status": "closed"}},
    "record that is no text": {"kind": "claim", "record": 5, "payload": {}},
    "ledger": _ledger(_event(A)),
    "ledger with other letters": _ledger(_ev(A, "comment", {"text": ODD}, 3)),
    "ledger of a new record": _ledger(_ev("acme-c3", "created", {"title": "c"})),
    "ledger of another project": _ledger(_ev("other-a1", "created", {"title": "o"})),
    "ledger without its body": {"kind": "ledger", "record": A},
    "ledger with a damaged body": _ledger({"id": "x", "record": A}),
    "ledger that names two records": _ledger(_event(B), record=A),
    "ledger with no record on the line": {"kind": "ledger", "ledger": _event(B)},
    "ledger id of another record": _ledger(_event(A, id=_record(B)[1]["id"])),
    "ledger id used twice": _ledger(_event(A, id=_record(A)[1]["id"])),
    "ledger id of the holder line": _ledger(_held(B, "bo")),
    "ledger id of another holder line": _ledger(_event(A, id=_held(B, "bo")["id"])),
    "line without an id": _ledger(_event(A), id=None),
    "line id of another line": _ledger(_event(A), id="held-b2"),
    "claim at a time of 401 digits": {"kind": "claim", "record": A, "at": 10**400},
    "claim of another project at such a time": {
        "kind": "claim",
        "record": "other-a1",
        "at": 10**400,
    },
}

SHORT = {
    "claim",
    "claim of a held record",
    "take",
    "unassign",
    "unassign to a person",
    "miss",
    "ledger",
    "ledger with other letters",
    "ledger of a new record",
    "ledger of another project",
    "ledger id used twice",
    "ledger id of the holder line",
}


def _place(clone: Any, line: dict[str, object], where: str) -> None:
    name = vault_queue.QUEUE_NAME if where == WAITING else vault_view.vault_clone.EVENTS_NAME
    whole = {"id": "form-1", "writer": "w1", "session": "s1", "at": 1.5, **line}
    text = json.dumps({key: value for key, value in whole.items() if value is not None})
    with (clone.folder / name).open("a", encoding="utf-8") as lines:
        lines.write(text + "\n")


@pytest.mark.parametrize("where", [KNOWN, NEW, WAITING])
@pytest.mark.parametrize("form", FORMS)
def test_each_form_of_a_line_in_each_place_is_shown_as_a_whole_build_shows_it(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, form: str, where: str
) -> None:
    grown, short = vault_grow.grown, []

    def noting(folder: Path, key: str, source: Any) -> Any:
        built = grown(folder, key, source)
        short.extend([built is not None] if key else [])
        return built

    monkeypatch.setattr(vault_grow, "grown", noting)
    _push(tmp_path, bare, "m1", _carry([*_record(A), *_record(B)]))
    clone, state = _machine(tmp_path, bare, "writer")
    _read(clone)
    _place(clone, CLAIMED, KNOWN)
    if where != KNOWN:
        _read(clone)
    short.clear()
    _place(clone, FORMS[form], where)
    assert _read(clone) == _read_whole(clone)
    for record in (A, B):
        _write(clone, state, _status(record, "closed", 5))
        assert _read(clone) == _read_whole(clone)
    assert {*short} == {form in SHORT}


PLAIN = {"id": "l9", "writer": "w1", "session": "s1", "at": 9.5, **_ledger(_event(A))}
LATE_CLAIM = {**PLAIN, "kind": "claim", "payload": {"name": "ann"}}
del LATE_CLAIM["ledger"]
ESCAPE = bytes([92]) + b"u00"


def _text(line: dict[str, object]) -> bytes:
    return json.dumps(line, sort_keys=True).encode()


def _without(name: str) -> dict[str, object]:
    return {key: value for key, value in PLAIN.items() if key != name}


ONE_POINT: dict[str, bytes] = {
    "a field more": _text({**PLAIN, "fold": True}),
    "a payload on a ledger line": _text({**PLAIN, "payload": {}}),
    "a ledger body on a claim": _text({**LATE_CLAIM, "ledger": _event(A)}),
    "another kind": _text({**LATE_CLAIM, "kind": "status"}),
    "a kind that is no text": _text({**PLAIN, "kind": ["ledger"]}),
    **{f"no {name}": _text(_without(name)) for name in sorted(PLAIN)},
    "an id that is no text": _text({**PLAIN, "id": ["l9"]}),
    "an empty id": _text({**PLAIN, "id": ""}),
    "an id with other letters": json.dumps(
        {**PLAIN, "id": chr(0xE4)}, sort_keys=True, ensure_ascii=False
    ).encode(),
    "a record that is no text": _text({**LATE_CLAIM, "record": 5}),
    "a record that is no record id": _text({**LATE_CLAIM, "record": "acme a1"}),
    "a body that is no object": _text({**PLAIN, "ledger": [A]}),
    "a body of another record": _text({**PLAIN, "ledger": {**_event(A), "record": B}}),
    "an event id of another record": _text({**PLAIN, "ledger": _event(A, id=f"{B}#ev-0123456789")}),
    "an event id without its record": _text({**PLAIN, "ledger": _event(A, id="ev-0123456789")}),
    "a known line id": _text({**PLAIN, "id": "l1"}),
    "a time of 401 digits": _text({**PLAIN, "at": 10**400}),
    "a time below zero": _text({**PLAIN, "at": -1}),
    "a time that is no number": _text({**PLAIN, "at": float("nan")}),
    "a time that is a text": _text({**PLAIN, "at": "9.5"}),
}
ONE_TEXT = {
    "an escaped letter in the id": _text(PLAIN).replace(b'"l9"', b'"' + ESCAPE + b'6c9"'),
    "an escaped letter in the record": ESCAPE.join([b"", b"61cme"]).join(
        _text(PLAIN).rsplit(b"acme", 1)
    ),
    "no spaces": json.dumps(PLAIN, sort_keys=True, separators=(",", ":")).encode(),
    "another order": json.dumps({"ledger": PLAIN["ledger"], **PLAIN}).encode(),
}


def _source(known: list[bytes], waiting: list[bytes]) -> Any:
    raw = b"".join(line + b"\n" for line in known)
    pending = [json.loads(line) for line in waiting]
    return vault_grow.Source(WANT, "shape", raw, pending, vault_pending.projection)


def _short_way(folder: Path, before: Any, after: Any) -> bool:
    built = vault_grow.whole(before)
    assert built.plain
    (folder / vault_view.events.INITIAL_LOG_NAME).write_bytes(built.data)
    (folder / vault_grow.STATE_NAME).write_text(vault_grow.state_of(before, built, "k"), "utf-8")
    return vault_grow.grown(folder, "k", after) is not None


@pytest.mark.parametrize("form", [*ONE_POINT, *ONE_TEXT])
def test_a_line_that_leaves_the_closed_list_in_one_point_takes_the_long_way(
    tmp_path: Path, form: str
) -> None:
    drafts = _carry([*_record(A), *_record(B)])
    line = {"writer": "w1", "session": "s1", "at": 1.5}
    known = [_text({**line, "id": f"l{at}", **draft}) for at, draft in enumerate(drafts)]
    odd = {**ONE_POINT, **ONE_TEXT}[form]
    before = _source(known, [])
    assert _short_way(
        tmp_path, before, _source([*known, _text(PLAIN)], [_text({**LATE_CLAIM, "id": "l10"})])
    )

    assert not _short_way(tmp_path, before, _source([*known, odd], []))
    assert not vault_grow.whole(_source([*known, odd], [])).plain
    if form in ONE_POINT:
        assert not _short_way(tmp_path, before, _source(known, [odd]))
        assert not vault_grow.whole(_source(known, [odd])).plain

from __future__ import annotations

import json
import shutil
import time
from functools import partial
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_share import _share
from tests.test_kit_vault_view import (
    WANT,
    _carry,
    _ev,
    _load,
    _machine,
    _push,
    _record,
    bare,
    vault_queue,
    vault_view,
)

vault_grow = _load("basicly_tracker_kit_vault_grow", "vault_grow.py")
vault_pending = _load("basicly_tracker_kit_vault_pending", "vault_pending.py")
__all__ = ["bare"]
EVERY = vault_view.Want("acme", all_projects=True)
CLAIM = {"kind": "claim", "record": "acme-a1", "payload": {"name": "ann"}}
UNASSIGN = {"kind": "unassign", "record": "acme-a1", "payload": {}}


def _numbered(monkeypatch: pytest.MonkeyPatch) -> list[set[str]]:
    seen: list[set[str]] = []
    real = vault_view.renumbered

    def noting(found: Any, holders: Any) -> Any:
        seen.append({event.record for event in found})
        return real(found, holders)

    monkeypatch.setattr(vault_view, "renumbered", noting)
    return seen


def _status(record: str, status: str, seq: int) -> list[dict[str, object]]:
    return _carry([_ev(record, "status", {"status": status}, seq)])


def _write(clone: Any, state: Path, drafts: list[dict[str, object]], session: str = "s1") -> None:
    origin = vault_queue.Origin(session, False, time.time)
    vault_queue.write(clone, drafts, state=state, origin=origin)


def _files(folder: Path) -> tuple[bytes, bytes]:
    return (
        (folder / vault_view.events.INITIAL_LOG_NAME).read_bytes(),
        (folder / vault_pending.PENDING_NAME).read_bytes(),
    )


def _read(clone: Any, want: Any = WANT) -> tuple[bytes, bytes]:
    return _files(vault_pending.present(clone, want, clock=time.time))


def _read_whole(clone: Any, want: Any = WANT) -> tuple[bytes, bytes]:
    folder = vault_pending.present(clone, want, clock=time.time)
    aside = folder.with_name("aside")
    folder.rename(aside)
    shown = _read(clone, want)
    shutil.rmtree(folder)
    aside.rename(folder)
    return shown


def test_one_write_and_its_share_number_only_the_written_record(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seeded = [*_record("acme-a1"), *_record("acme-b2"), *_record("acme-c3")]
    _push(tmp_path, bare, "m1", _carry(seeded))
    clone, state = _machine(tmp_path, bare, "writer")
    _read(clone)
    seen = _numbered(monkeypatch)

    _write(clone, state, _status("acme-a1", "closed", 3))
    _read(clone)
    assert seen == [{"acme-a1"}]

    _share(clone, state)
    _read(clone)
    assert seen == [{"acme-a1"}, {"acme-a1"}]

    _read(clone)
    assert len(seen) == 2


@pytest.mark.parametrize("want", [WANT, EVERY], ids=["one project", "all projects"])
def test_the_view_after_each_step_equals_a_view_built_from_nothing(
    tmp_path: Path, bare: Path, want: Any
) -> None:
    _push(tmp_path, bare, "m1", _carry([*_record("acme-a1"), *_record("acme-b2")]))
    clone, state = _machine(tmp_path, bare, "writer")
    _read(clone, want)

    def same() -> None:
        shown = _read(clone, want)
        assert _read_whole(clone, want) == shown

    steps: list[list[dict[str, object]]] = [
        [CLAIM],
        _status("acme-a1", "in_progress", 3),
        _carry(_record("acme-c3")),
        [UNASSIGN],
        _status("acme-b2", "closed", 3),
        _carry(_record("other-a1")),
    ]
    for drafts in steps:
        _write(clone, state, drafts)
        same()
    _push(tmp_path, bare, "m2", [*_status("acme-c3", "closed", 3), *_carry(_record("acme-d4"))])
    _share(clone, state)
    same()
    _write(clone, state, [CLAIM, *_status("acme-d4", "blocked", 3)])
    same()


def test_a_damaged_state_file_or_view_leads_to_a_whole_build(tmp_path: Path, bare: Path) -> None:
    _push(tmp_path, bare, "m1", _carry([*_record("acme-a1"), *_record("acme-b2")]))
    clone, state = _machine(tmp_path, bare, "writer")
    folder = vault_pending.present(clone, WANT, clock=time.time)
    note = folder / vault_grow.STATE_NAME
    log = folder / vault_view.events.INITIAL_LOG_NAME

    def cut_log() -> None:
        log.write_bytes(log.read_bytes()[20:])

    def with_a_field(name: str, value: object, damage: bool) -> None:
        held = json.loads(note.read_text(encoding="utf-8"))
        note.write_text(json.dumps({**held, name: value}), encoding="utf-8")
        if damage:
            log.write_bytes(log.read_bytes().replace(b"acme-b2", b"acme-b3"))

    def without_a_field() -> None:
        held = json.loads(note.read_text(encoding="utf-8"))
        del held["known"]
        note.write_text(json.dumps(held), encoding="utf-8")

    damages = [
        without_a_field,
        log.unlink,
        lambda: note.write_text("{", encoding="utf-8"),
        lambda: note.write_text("[]", encoding="utf-8"),
        note.unlink,
        cut_log,
        *(
            partial(with_a_field, name, value, name in {"key", "shape"})
            for name, value in (
                ("key", "another kit"),
                ("shape", "another view"),
                ("known", "3"),
                ("known", None),
                ("known", -1),
                ("pending", None),
                ("pending", [["acme-a1"]]),
                ("real_end", "x"),
                ("published_end", 5.5),
                ("published_end", -5),
            )
        ),
    ]
    for seq, damage in enumerate(damages, start=3):
        damage()
        _write(clone, state, _status("acme-a1", "closed" if seq % 2 else "open", seq))
        shown = _read(clone)
        assert _read_whole(clone) == shown
        assert json.loads(shown[1]) == ["acme-a1"]


def test_a_repeated_event_id_on_another_record_is_shown_once(tmp_path: Path, bare: Path) -> None:
    first = _record("acme-a1")
    _push(tmp_path, bare, "m1", _carry([*first, *_record("acme-b2")]))
    clone, state = _machine(tmp_path, bare, "writer")
    _read(clone)

    _write(clone, state, _carry([{**first[1], "record": "acme-b2"}]))
    shown = _read(clone)

    assert shown[0].count(str(first[1]["id"]).encode()) == 1
    assert _read_whole(clone) == shown


def test_many_waiting_lines_do_not_lead_to_a_whole_build(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _push(tmp_path, bare, "m1", _carry([*_record("acme-a1"), *_record("acme-b2")]))
    clone, state = _machine(tmp_path, bare, "writer")
    _read(clone)
    for seq in range(3, 63):
        _write(clone, state, _status("acme-a1", "closed" if seq % 2 else "open", seq))
    _write(clone, state, _carry(_record("other-z1")))
    _read(clone)
    seen = _numbered(monkeypatch)

    _write(clone, state, _status("acme-a1", "closed", 63))
    shown = _read(clone)

    assert seen == [{"acme-a1"}]
    assert _read_whole(clone) == shown


def test_an_event_id_that_two_records_already_share_does_not_change_the_numbers(
    tmp_path: Path, bare: Path
) -> None:
    first, second = _record("acme-a1"), _record("acme-b2")
    twice = {**first[1], "record": "acme-b2"}
    _push(tmp_path, bare, "m1", _carry([*first, *second, twice]))
    clone, state = _machine(tmp_path, bare, "writer")
    _read(clone)

    _write(clone, state, _status("acme-b2", "closed", 3))
    shown = _read(clone)

    assert _read_whole(clone) == shown


def test_a_line_id_that_another_record_already_used_is_shown_as_a_whole_build_shows_it(
    tmp_path: Path, bare: Path
) -> None:
    _push(tmp_path, bare, "m1", _carry([*_record("acme-a1"), *_record("acme-b2")]))
    clone, _state = _machine(tmp_path, bare, "writer")
    _read(clone)
    log = clone.folder / vault_view.vault_clone.EVENTS_NAME
    used = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
    later = {**_status("acme-b2", "closed", 3)[0], "id": used["id"]}
    with log.open("a", encoding="utf-8") as lines:
        lines.write(json.dumps(later) + "\n")

    shown = _read(clone)

    assert _read_whole(clone) == shown


def test_a_second_line_with_a_known_line_id_does_not_hide_its_event_later(
    tmp_path: Path, bare: Path
) -> None:
    _push(tmp_path, bare, "m1", _carry([*_record("acme-a1"), *_record("acme-b2")]))
    clone, _state = _machine(tmp_path, bare, "writer")
    log = clone.folder / vault_view.vault_clone.EVENTS_NAME
    _read(clone)
    line = {"id": "l1", "writer": "w1", "session": "s1", "at": 1.5}
    late = _status("acme-a1", "blocked", 4)[0]
    for known in ({**_status("acme-a1", "closed", 3)[0], **line}, {**late, **line}):
        with log.open("a", encoding="utf-8") as lines:
            lines.write(json.dumps(known, sort_keys=True) + "\n")
    assert b'"blocked"' not in _read(clone)[0]

    with log.open("a", encoding="utf-8") as lines:
        lines.write(json.dumps({**late, **line, "id": "l2"}, sort_keys=True) + "\n")
    shown = _read(clone)

    assert b'"blocked"' in shown[0]
    assert _read_whole(clone) == shown


def test_the_first_read_after_an_unfinished_fetch_shows_the_repaired_lines(
    tmp_path: Path, bare: Path
) -> None:
    _push(tmp_path, bare, "m1", _carry([*_record("acme-a1"), *_record("acme-b2")]))
    clone, _state = _machine(tmp_path, bare, "writer")
    full = _read(clone)
    log = clone.folder / vault_view.vault_clone.EVENTS_NAME
    log.write_bytes(b"".join(log.read_bytes().splitlines(keepends=True)[:-1]))
    assert _read(clone) != full

    (clone.folder / vault_view.vault_clone.COVERS_NAME).unlink()

    assert _read(clone) == full


def test_a_known_vault_line_that_changed_leads_to_a_whole_build(tmp_path: Path, bare: Path) -> None:
    _push(tmp_path, bare, "m1", _carry([*_record("acme-a1"), *_record("acme-b2")]))
    clone, state = _machine(tmp_path, bare, "writer")
    _read(clone)
    log = clone.folder / vault_view.vault_clone.EVENTS_NAME
    log.write_bytes(log.read_bytes().replace(b"acme-b2", b"acme-b3"))

    _write(clone, state, _status("acme-a1", "closed", 3))
    shown = _read(clone)

    assert b"acme-b3" in shown[0]
    assert _read_whole(clone) == shown


def test_a_line_that_names_two_records_is_shown_as_a_whole_build_shows_it(
    tmp_path: Path, bare: Path
) -> None:
    held = {"name": vault_view.events.HOLDER_FIELD, "value": "ann"}
    both = {**_carry([_ev("acme-b2", "field", held, 3)])[0], "record": "acme-a1"}
    _push(tmp_path, bare, "m1", _carry([*_record("acme-a1"), *_record("acme-b2")]))
    clone, state = _machine(tmp_path, bare, "writer")
    _read(clone)
    log = clone.folder / vault_view.vault_clone.EVENTS_NAME
    with log.open("a", encoding="utf-8") as lines:
        lines.write(json.dumps({**both, "id": "acme-a1#ev-0000000001"}) + "\n")
    _read(clone)

    _write(clone, state, _status("acme-a1", "closed", 3))
    shown = _read(clone)

    assert _read_whole(clone) == shown


def test_a_waiting_line_that_was_taken_back_leaves_the_view(tmp_path: Path, bare: Path) -> None:
    _push(tmp_path, bare, "m1", _carry([*_record("acme-a1"), *_record("acme-b2")]))
    clone, state = _machine(tmp_path, bare, "writer")
    _write(clone, state, [CLAIM])
    _share(clone, state)
    assert b"ann" in _read(clone)[0]
    _write(clone, state, _status("acme-a1", "closed", 3))
    _read(clone)
    (clone.folder / vault_queue.QUEUE_NAME).write_text("", encoding="utf-8")

    _write(clone, state, _status("acme-b2", "closed", 3))
    shown = _read(clone)

    assert shown[0].count(b'"closed"') == 2
    assert _read_whole(clone) == shown

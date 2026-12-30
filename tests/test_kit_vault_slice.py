from __future__ import annotations

import hashlib
import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from tests import test_kit_vault_write as base
from tests.test_kit_vault_canonical import RECORD, _redact
from tests.test_kit_vault_migrate import _plan, vault_migrate
from tests.test_kit_vault_share import _machine, _share, bare
from tests.test_kit_vault_template import _custom_source
from tests.test_kit_vault_view import _carry, _ev, _record

__all__ = ["bare"]
commands = base.commands
vault_write = base.vault_write
vault_slice = commands.vault_hold.vault_slice
vault_pending = vault_slice.vault_pending
vault_grow = vault_slice.vault_grow
vault_queue = vault_slice.vault_queue
vault_view = vault_slice.vault_view
vault_lists = vault_slice.vault_lists
events = vault_slice.events
Needs = vault_slice.Needs
WANT = vault_view.Want("acme")
NOW = 1_796_000_000.0
FIXED = vault_write.WriteContext(None, lambda: NOW)
_environment = base._environment


def _nothing_known() -> None:
    vault_slice._PROVED.key, vault_slice._PROVED.found = ("", "", 0), None


@pytest.fixture(autouse=True)
def _nothing_proved() -> None:
    _nothing_known()


def _edge(record: str, target: str, kind: str, seq: int) -> dict[str, object]:
    return _ev(record, "edge", {"from": record, "to": target, "type": kind}, seq)


def _queue(clone: Any, state: Path, drafts: list[dict[str, object]]) -> None:
    origin = vault_queue.Origin("s1", False, time.time)
    vault_queue.write(clone, drafts, state=state, origin=origin)


def _status(record: str, status: str, seq: int) -> list[dict[str, object]]:
    return _carry([_ev(record, "status", {"status": status}, seq)])


def _lines(folder: Path) -> list[dict[str, Any]]:
    text = (folder / events.INITIAL_LOG_NAME).read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def _state(folder: Path, record: str) -> Any:
    return events.fold(events.read_events(folder)[0]).records[record]


def _cut(tmp_path: Path, clone: Any, needs: Any) -> Path | None:
    folder = tmp_path / f"cut-{time.monotonic_ns()}"
    folder.mkdir()
    return folder if vault_slice.cut(folder, clone, WANT, needs) else None


def _short(tmp_path: Path, clone: Any, needs: Any) -> Path:
    folder = _cut(tmp_path, clone, needs)
    assert folder is not None
    return folder


def _whole(clone: Any) -> Path:
    return vault_pending.present(clone, WANT, clock=time.time)


def _aged(clone: Any) -> None:
    os.utime(clone.folder / vault_view.vault_clone.EVENTS_NAME, (NOW - 9, NOW - 9))


def _seed(tmp_path: Path, bare: Path, drafts: list[dict[str, object]]) -> tuple[Any, Path]:
    clone, state = _machine(tmp_path, bare, "m1")
    _queue(clone, state, drafts)
    _share(clone, state)
    clone, state = _machine(tmp_path, bare, "writer")
    _whole(clone)
    _aged(clone)
    return clone, state


FAMILY = [
    *_record("acme-a1"),
    *_record("acme-b2"),
    *_record("acme-c3"),
    _edge("acme-a1", "acme-b2", "blocks", 3),
    _edge("acme-b2", "acme-c3", "blocks", 3),
    _edge("acme-c3", "acme-a1", "parent-child", 3),
    *_record("acme-e5"),
    _ev("acme-e5", "comment", {"text": "withdrawn", events.WITHDRAWN_FROM: "f" * 64}, 3),
]


def test_the_short_read_shows_each_record_as_the_whole_view_after_each_step(
    tmp_path: Path, bare: Path
) -> None:
    clone, state = _seed(tmp_path, bare, _carry(FAMILY))
    claim = {"kind": "claim", "record": "acme-a1", "payload": {"name": "ann"}}
    steps: list[list[dict[str, object]]] = [
        [],
        [claim],
        _status("acme-a1", "in_progress", 4),
        _carry(_record("acme-d4")),
        _carry([_edge("acme-d4", "acme-a1", "blocks", 3)]),
        [{"kind": "unassign", "record": "acme-a1", "payload": {}}],
        _status("acme-b2", "closed", 4),
        _carry(_record("other-a1")),
        [claim, *_status("acme-c3", "blocked", 4)],
    ]
    for at, drafts in enumerate(steps):
        if drafts:
            _queue(clone, state, drafts)
        if at == 6:
            _share(clone, state)
            _aged(clone)
        asked = ["acme-a1", "acme-b2", "acme-c3", *(["acme-d4"] if at > 2 else [])]
        cuts = {name: _short(tmp_path, clone, Needs((name,), around=True)) for name in asked}
        plain = {name: _short(tmp_path, clone, Needs((name,))) for name in asked}
        whole = _whole(clone)
        waiting = json.loads((whole / vault_pending.PENDING_NAME).read_text(encoding="utf-8"))
        for name, folder in [*cuts.items(), *plain.items()]:
            shown = _lines(folder)
            held = {line["record"] for line in shown}
            assert {name, "acme-e5"} <= held
            assert _state(folder, name) == _state(whole, name)
            assert shown == [line for line in _lines(whole) if line["record"] in held]
            marked = json.loads((folder / vault_pending.PENDING_NAME).read_text(encoding="utf-8"))
            assert marked == [record for record in waiting if record in held]
            assert json.loads(
                (folder / vault_slice.templates.TEMPLATE_FILE).read_text(encoding="utf-8")
            ) == json.loads((whole / vault_slice.templates.TEMPLATE_FILE).read_text("utf-8"))


def test_the_names_of_the_short_read_are_the_records_of_the_whole_view(
    tmp_path: Path, bare: Path
) -> None:
    clone, state = _seed(tmp_path, bare, _carry([*FAMILY, *_record("other-z1")]))
    _queue(clone, state, _carry(_record("acme-d4")))

    folder = _short(tmp_path, clone, Needs((), names=True))

    assert vault_slice.names(folder) == {line["record"] for line in _lines(_whole(clone))}
    assert vault_slice.names(_short(tmp_path, clone, Needs(("acme-a1",)))) is None


def test_the_short_read_follows_a_chain_of_edges_to_its_end(tmp_path: Path, bare: Path) -> None:
    chain = [f"acme-n{at}" for at in range(1, 7)]
    links = [_edge(one, two, "blocks", 3) for one, two in pairwise(chain)]
    records = [event for name in chain for event in _record(name)]
    clone, _state = _seed(tmp_path, bare, _carry([*records, *links]))

    folder = _short(tmp_path, clone, Needs(("acme-n6", "acme-n1"), walk=("blocks", "acme-n1")))

    assert {line["record"] for line in _lines(folder)} == set(chain)


def test_a_second_read_of_the_same_command_sees_what_landed_in_between(
    tmp_path: Path, bare: Path
) -> None:
    clone, state = _seed(tmp_path, bare, _carry(FAMILY))
    needs = Needs(("acme-a1",))
    first = _short(tmp_path, clone, needs)

    _queue(clone, state, _status("acme-a1", "closed", 4))
    queued = _short(tmp_path, clone, needs)
    _share(clone, state)
    shared = _short(tmp_path, clone, needs)

    closed = {"status": "closed"}
    assert closed not in [line["payload"] for line in _lines(first)]
    assert closed in [line["payload"] for line in _lines(queued)]
    assert _lines(shared) == [line for line in _lines(_whole(clone)) if line["record"] in LINKED]


LINKED = {"acme-a1", "acme-b2", "acme-e5"}


@dataclass(frozen=True)
class Store:
    clone: Any
    state: Path
    folder: Path

    def log(self) -> Path:
        return self.clone.folder / vault_view.vault_clone.EVENTS_NAME

    def note(self) -> Path:
        return self.folder / vault_grow.STATE_NAME

    def append(self, line: dict[str, object] | str) -> None:
        text = line if isinstance(line, str) else json.dumps(line, sort_keys=True) + "\n"
        with self.log().open("a", encoding="utf-8") as stream:
            stream.write(text)

    def line(self, record: str = "acme-a1", seq: int = 9, **other: object) -> dict[str, object]:
        body = _ev(record, "status", {"status": "closed"}, seq)
        made = {"id": "e" * 64, "kind": "ledger", "record": record, "ledger": body}
        return {**made, "writer": "0" * 32, "session": "s1", "at": NOW, **other}

    def first(self) -> dict[str, Any]:
        return json.loads(self.log().read_text(encoding="utf-8").splitlines()[0])

    def wait(self, line: dict[str, object]) -> None:
        with (self.clone.folder / vault_queue.QUEUE_NAME).open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(line, sort_keys=True) + "\n")

    def rewrite(self, old: str, new: str) -> None:
        text = self.log().read_text(encoding="utf-8")
        assert old in text
        data = text.replace(old, new, 1).encode()
        self.log().write_bytes(data)
        self.state_with(known=len(data), digest=hashlib.sha256(data).hexdigest())

    def held(self) -> dict[str, Any]:
        return json.loads(self.note().read_text(encoding="utf-8"))

    def state_with(self, **changed: object) -> None:
        self.note().write_text(json.dumps({**self.held(), **changed}), encoding="utf-8")


def _other_view(store: Store) -> None:
    store.state_with(shape="another view\0" + store.held()["shape"].partition("\0")[2])


def _other_template(store: Store) -> None:
    view, _, text = store.held()["shape"].partition("\0")
    store.state_with(shape=f"{view}\0{json.dumps({**json.loads(text), 'labels': ['x']})}")


def _known_id(store: Store) -> None:
    store.append(store.line(id=store.first()["id"]))


def _changed_prefix(store: Store) -> None:
    text = store.log().read_text(encoding="utf-8")
    store.log().write_text(text.replace("acme-b2", "acme-b9"), encoding="utf-8")


ESCAPED_E = chr(92) + "u0065"
UNKNOWN: dict[str, Callable[[Store], object]] = {
    "no state file": lambda store: store.note().unlink(),
    "a damaged state file": lambda store: store.note().write_text("{", encoding="utf-8"),
    "a state of another key": lambda store: store.state_with(key="another key"),
    "a state of another view": _other_view,
    "a state with another template": _other_template,
    "a state that knows nothing": lambda store: store.state_with(known=0),
    "a state longer than the store": lambda store: store.state_with(known=10**9),
    "a store that changed below the state": _changed_prefix,
    "a cut last line": lambda store: store.append('{"id": "x'),
    "a line that is not json": lambda store: store.append("no json\n"),
    "a line of an unknown kind": lambda store: store.append(store.line(kind="later")),
    "a line with an unknown field": lambda store: store.append(store.line(later=1)),
    "a line id that is used before": _known_id,
    "a line id that is used twice": lambda store: store.append(
        2 * (json.dumps(store.line(), sort_keys=True) + "\n")
    ),
    "a last line without an end": lambda store: store.append(json.dumps(store.line())),
    "a line that names a template": lambda store: store.append(
        store.line(session="migration-template")
    ),
    "a template line": lambda store: store.append(store.line(kind="migration-template")),
    "a missing store": lambda store: store.log().unlink(),
    "a waiting line with an unknown field": lambda store: store.wait(store.line(later=1)),
    "a waiting line of an unknown kind": lambda store: store.wait(store.line(kind="later")),
    "a waiting line id that is used before": lambda store: store.wait(
        store.line(id=store.first()["id"])
    ),
    "an escaped letter": lambda store: store.rewrite("acme-b2", "acm" + ESCAPED_E + "-b2"),
}


@pytest.mark.parametrize("name", UNKNOWN)
def test_a_form_that_the_short_read_does_not_know_is_left_to_the_whole_read(
    tmp_path: Path, bare: Path, name: str
) -> None:
    clone, state = _seed(tmp_path, bare, _carry(FAMILY))
    store = Store(clone, state, vault_lists.folder(clone.folder, vault_lists.PENDING, "acme"))
    assert _cut(tmp_path, clone, Needs(("acme-a1",)))

    UNKNOWN[name](store)

    assert _cut(tmp_path, clone, Needs(("acme-a1",))) is None


SLASH = chr(92)


@pytest.mark.parametrize("text", [ESCAPED_E, f"{SLASH}{ESCAPED_E}", f"C:{SLASH}u0065", chr(127)])
def test_a_text_about_an_escaped_letter_is_left_to_the_short_read(
    tmp_path: Path, bare: Path, text: str
) -> None:
    told = _ev("acme-c3", "comment", {"text": text}, 3)
    clone, _folder = _seed(tmp_path, bare, _carry([*FAMILY, told]))

    short = _short(tmp_path, clone, Needs(("acme-a1",)))

    assert _state(short, "acme-a1") == _state(_whole(clone), "acme-a1")


@pytest.mark.parametrize("slashes", range(1, 7))
def test_a_letter_is_hidden_only_after_an_odd_number_of_backslashes(slashes: int) -> None:
    raw = f'{{"record": "acm{SLASH * slashes}u0065-b2"}}'

    hidden = json.loads(raw)["record"].endswith("e-b2")

    assert vault_slice.vault_template.hides(raw.encode()) == hidden


def _local(tmp_path: Path, **more: object) -> Path:
    folder = tmp_path / "local"
    folder.mkdir(exist_ok=True)
    text = json.dumps({"prefix": "acme", **more})
    (folder / vault_slice.templates.TEMPLATE_FILE).write_text(text, encoding="utf-8")
    return folder


def test_a_changed_local_template_is_seen_by_the_next_read_of_the_same_process(
    tmp_path: Path, bare: Path
) -> None:
    clone, _state = _seed(tmp_path, bare, _carry(FAMILY))
    want = vault_view.Want("acme", False, _local(tmp_path))
    vault_pending.present(clone, want, clock=time.time)
    folder = tmp_path / "cut"
    folder.mkdir()
    assert vault_slice.cut(folder, clone, want, Needs(("acme-a1",)))

    _local(tmp_path, stale_days=3)

    assert not vault_slice.cut(folder, clone, want, Needs(("acme-a1",)))
    vault_pending.present(clone, want, clock=time.time)
    assert vault_slice.cut(folder, clone, want, Needs(("acme-a1",)))


def test_the_template_that_the_store_carries_is_used_when_there_is_exactly_one(
    tmp_path: Path, bare: Path
) -> None:
    raw = _custom_source(tmp_path / "source", "## Constraints")
    vault_migrate.ledger_to_vault(tmp_path / "source", _plan(tmp_path, bare, redactor=_redact))
    clone, state = _machine(tmp_path, bare, "reader")
    want = vault_view.Want("demo")
    whole = vault_pending.present(clone, want, clock=time.time)
    folder = tmp_path / "cut"
    folder.mkdir()

    assert vault_slice.cut(folder, clone, want, Needs((RECORD,)))

    kept = vault_slice.templates.read(folder)
    assert kept == vault_slice.templates.read(whole)
    assert kept["sections"] == raw["sections"]
    assert _lines(folder) == [line for line in _lines(whole) if line["record"] == RECORD]
    store = Store(clone, state, vault_lists.folder(clone.folder, vault_lists.PENDING, "demo"))
    store.rewrite(vault_slice.vault_template.identity(kept), "0" * 64)
    assert not vault_slice.cut(folder, clone, want, Needs((RECORD,)))


def test_a_long_tail_and_too_many_linked_records_are_left_to_the_whole_read(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = _seed(tmp_path, bare, _carry(FAMILY))
    _queue(clone, state, _status("acme-a1", "closed", 4))
    _share(clone, state)
    needs = Needs(("acme-a1",))
    assert _cut(tmp_path, clone, needs)

    with monkeypatch.context() as patch:
        patch.setattr(vault_slice, "TAIL_MAX", 100)
        assert _cut(tmp_path, clone, needs) is None
    with monkeypatch.context() as patch:
        patch.setattr(vault_slice, "RECORDS_MAX", 1)
        assert _cut(tmp_path, clone, needs) is None
    assert _cut(tmp_path, clone, needs)


def test_blocks_of_any_size_give_the_same_short_read(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, _state = _seed(tmp_path, bare, _carry(FAMILY))
    needs = Needs(("acme-a1",), around=True, names=True)
    expected = _lines(_short(tmp_path, clone, needs))
    for size in (1, 300, 5_000):
        monkeypatch.setattr(vault_slice, "BLOCK", size)
        vault_slice._PROVED.key = ("", "", 0)
        assert _lines(_short(tmp_path, clone, needs)) == expected


def test_many_records_at_once_are_read_as_one_by_one(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = _seed(tmp_path, bare, _carry(FAMILY))
    for seq in range(4, 9):
        _queue(clone, state, _status("acme-b2", "closed" if seq % 2 else "open", seq))
    needs = Needs(("acme-a1", "acme-b2", "acme-c3"))
    expected = _lines(_short(tmp_path, clone, needs))
    monkeypatch.setattr(vault_slice, "FEW", 1)
    vault_slice._PROVED.key = ("", "", 0)

    assert _lines(_short(tmp_path, clone, needs)) == expected

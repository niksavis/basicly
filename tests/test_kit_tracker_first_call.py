from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.test_kit_vault_share import _share
from tests.test_kit_vault_view import (
    KIT,
    WANT,
    _carry,
    _ev,
    _load,
    _machine,
    _push,
    _record,
    bare,
    events,
    vault_queue,
    vault_view,
)

vault_pending = _load("basicly_tracker_kit_vault_pending", "vault_pending.py")
scheduler = _load("basicly_tracker_kit_scheduler", "scheduler.py")
vault_template = vault_view.vault_template
store = vault_view.ready_store
__all__ = ["bare"]
LOADED = """
import importlib.util, json, sys, time
from pathlib import Path
spec = importlib.util.spec_from_file_location("basicly_tracker_kit_vault_pending", sys.argv[1])
pending = importlib.util.module_from_spec(spec)
sys.modules["basicly_tracker_kit_vault_pending"] = pending
spec.loader.exec_module(pending)
view = pending.vault_view
clone = view.vault_clone.Clone(sys.argv[2], Path(sys.argv[3]), sys.argv[4] == "True")
queue = clone.folder / pending.vault_queue.QUEUE_NAME
for part in sys.stdin.read().splitlines():
    queue.write_text(part + chr(10), encoding="utf-8")
    pending.present(clone, view.Want("acme"), clock=time.time)
view.present(clone, view.Want("acme"), clock=time.time)
kit = Path(sys.argv[1]).parent
files = [getattr(module, "__file__", None) for module in list(sys.modules.values())]
print(json.dumps(sorted({Path(f).name for f in files if f and Path(f).parent == kit})))
"""


def _line(record: str, name: str, **extra: object) -> dict[str, object]:
    return {"id": f"{name:0>32}", "record": record, "kind": "ledger", **extra}


def _raw(lines: list[dict[str, object]]) -> bytes:
    return b"".join(json.dumps(line, sort_keys=True).encode() + b"\n" for line in lines)


def _said(lines: list[dict[str, object]] | None) -> object:
    assert lines is not None
    try:
        return vault_template.carried(lines, "acme")
    except vault_template.VaultTemplateError as error:
        return str(error)


def _copied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    kit = tmp_path / "kit"
    shutil.copytree(KIT, kit, ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setattr(store, "_HERE", kit)
    monkeypatch.setattr(store, "_VIEW_CODE", [])
    return kit


def test_the_view_key_covers_exactly_the_kit_files_that_a_build_loads(
    tmp_path: Path, bare: Path
) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    reader, _state = _machine(tmp_path, bare, "reader")
    vault_pending.present(reader, WANT, clock=time.time)
    stamp = {"writer": "w1", "session": "s1", "at": 1.5}
    writes = [
        {"id": f"w-{seq}", **stamp} | _carry([_ev("acme-a1", "status", {"status": status}, seq)])[0]
        for seq, status in ((3, "blocked"), (4, "closed"))
    ]
    kit = str(KIT / "vault_pending.py")

    shown = subprocess.run(
        [sys.executable, "-c", LOADED, kit, reader.url, str(reader.folder), str(reader.allow_file)],
        input="\n".join(json.dumps(line, sort_keys=True) for line in writes),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )

    assert json.loads(shown.stdout) == sorted(store.VIEW_FILES)


@pytest.mark.parametrize("name", [*store.VIEW_FILES, "scheduler.py", "cli.py"])
def test_only_a_changed_or_missing_file_that_builds_the_view_changes_its_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    kit = _copied(tmp_path, monkeypatch)

    def keys() -> tuple[str, str]:
        monkeypatch.setattr(store, "_CODE", [])
        monkeypatch.setattr(store, "_VIEW_CODE", [])
        return store.view_key(), store.code_key()

    first = keys()
    (kit / name).write_bytes((kit / name).read_bytes() + b"\n")
    changed = keys()
    (kit / name).unlink()
    missing = keys()

    assert len({first[1], changed[1], missing[1]}) == 3
    assert len({first[0], changed[0], missing[0]}) == (3 if name in store.VIEW_FILES else 1)


def test_an_update_of_another_kit_file_and_one_write_do_not_read_the_whole_log_again(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = _copied(tmp_path, monkeypatch)
    _push(tmp_path, bare, "m1", [part for n in range(40) for part in _carry(_record(f"acme-a{n}"))])
    clone, state = _machine(tmp_path, bare, "writer")
    vault_pending.present(clone, WANT, clock=time.time)
    parsed: list[str] = []
    real = events.from_raw
    monkeypatch.setattr(events, "from_raw", lambda raw: parsed.append(raw["record"]) or real(raw))

    def read_again() -> set[str]:
        parsed.clear()
        vault_pending.present(clone, WANT, clock=time.time)
        return set(parsed)

    with (kit / "scheduler.py").open("a", encoding="utf-8") as stream:
        stream.write("\n")
    store._VIEW_CODE.clear()
    after_update = read_again()
    draft = _carry([_ev("acme-a1", "status", {"status": "closed"}, 3)])
    vault_queue.write(clone, draft, state=state, origin=vault_queue.Origin("s1", False, time.time))
    after_write = read_again()
    _share(clone, state)
    after_share = read_again()

    assert after_update == set()
    assert after_write == {"acme-a1"}
    assert after_share <= {"acme-a1"}


def test_a_whole_build_makes_each_event_once(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines = [part for n in range(20) for part in _carry(_record(f"acme-a{n}"))]
    _push(tmp_path, bare, "m1", lines)
    clone, _state = _machine(tmp_path, bare, "reader")
    vault_pending.present(clone, WANT, clock=time.time)
    every = vault_view.Want("acme", all_projects=True)
    made: list[str] = []
    real = events.from_raw
    monkeypatch.setattr(events, "from_raw", lambda raw: made.append(raw["id"]) or real(raw))

    vault_pending.present(clone, every, clock=time.time)

    assert len(made) == len(lines)


TEMPLATE = {"prefix": "acme", "mode": "extend", "sections": ["## Rules"]}
NAME = vault_template.identity(TEMPLATE)
NAMED: dict[str, object] = {vault_template.IDENTITY: NAME}
HELD: dict[str, object] = {vault_template.FIELD: TEMPLATE, **NAMED}
ALTERED: dict[str, object] = {**HELD, vault_template.FIELD: {**TEMPLATE, "sections": []}}
CASES: dict[str, list[dict[str, object]]] = {
    "none": [_line("acme-a1", "1")],
    "held once and named twice": [
        _line("acme-a1", "1", **HELD),
        _line("acme-a1", "2", **NAMED),
        _line("acme-b2", "3", **NAMED),
    ],
    "named but not held": [_line("acme-a1", "1", **NAMED)],
    "conflicting": [
        _line("acme-a1", "1", **HELD),
        _line("acme-a1", "2", **{vault_template.IDENTITY: "0" * 64}),
    ],
    "altered after a good one": [_line("acme-a1", "1", **HELD), _line("acme-a1", "2", **ALTERED)],
    "of another project": [_line("other-a1", "1", **HELD)],
    "nested only": [_line("acme-a1", "1", ledger=NAMED), _line("acme-a1", "2", **NAMED)],
    "a number for a name": [_line("acme-a1", "1", **{vault_template.IDENTITY: 5})],
    "held by a record named as the prefix": [_line("acme", "1", **HELD)],
    "held by a record with a record inside": [
        {"a": {"record": "other-a1"}, **_line("acme-a1", "1", **HELD)},
        _line("acme-a1", "2", **NAMED),
    ],
}


@pytest.mark.parametrize("case", CASES)
def test_the_short_read_of_the_template_says_what_the_whole_read_says(case: str) -> None:
    assert _said(vault_template.lines_of(_raw(CASES[case]), "acme")) == _said(CASES[case])


def test_the_short_read_of_the_template_reads_one_line_for_each_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lines = [
        _line("acme-a1", "0", **HELD),
        *(_line("acme-a1", f"{n}", **NAMED) for n in range(1, 50)),
    ]
    raw = _raw(lines)
    read: list[bytes] = []
    real = json.loads
    with monkeypatch.context() as counted:
        counted.setattr(vault_template.json, "loads", lambda text: read.append(text) or real(text))
        found = vault_template.lines_of(raw, "acme")

    assert _said(found) == TEMPLATE
    assert len(read) == 2


STAMP = "2026-11-12T00:00:01Z"
OTHER: dict[str, object] = {vault_template.IDENTITY: "0" * 64}
ODD: dict[str, bytes] = {
    "one id twice": _raw([_line("acme-a1", "1", **HELD), _line("acme-a1", "1", **OTHER)]),
    "one id twice behind other ids inside": _raw([
        {"a": {"id": "x"}, **_line("acme-a1", "1", **HELD)},
        {"a": {"id": "y"}, **_line("acme-a1", "1", **OTHER)},
    ]),
    "no id": _raw([{"record": "acme-a1", **NAMED}]),
    "the number of a line without an id": _raw([
        {"record": "acme-b1"},
        {**_line("acme-a1", "", **HELD), "id": "0"},
    ]),
    "an empty id behind the number of its line": _raw([
        {**_line("acme-b1", ""), "id": "1"},
        {**_line("acme-a1", "", **HELD), "id": ""},
    ]),
    "a number as the id before": _raw([
        {**_line("acme-b1", ""), "id": int("1" * 32)},
        {**_line("acme-a1", "", **HELD), "id": "1" * 32},
    ]),
    "a truth value as the id before": _raw([
        {**_line("acme-b1", ""), "id": True},
        {**_line("acme-a1", "", **HELD), "id": "True"},
    ]),
    "two spaces before the record": _raw([_line("acme-a1", "1", **HELD)]).replace(
        b'"record": ', b'"record":  '
    ),
    "a tab before the record": _raw([_line("acme-a1", "1", **HELD)]).replace(
        b'"record": ', b'"record":\t'
    ),
    "no id but one inside": _raw([{"a": {"id": "x"}, "record": "acme-a1", **NAMED}]),
    "escaped letter": _raw([_line("acme-a1", "1", **NAMED)]).replace(
        b"migration", bytes([92]) + b"u006digration"
    ),
    "other spaces": _raw([_line("acme-a1", "1", **NAMED)]).replace(b'"record": ', b'"record":'),
    "other spaces behind a record inside": _raw([_line("acme-a1", "1", **NAMED)]).replace(
        b'"record": ', b'"a": {"record": "other-a1"}, "record":'
    ),
}


def _log(folder: Path, raw: bytes) -> SimpleNamespace:
    (folder / vault_view.vault_clone.EVENTS_NAME).write_bytes(raw)
    return SimpleNamespace(folder=folder)


@pytest.mark.parametrize("raw", [*map(_raw, CASES.values()), *ODD.values()])
def test_the_template_of_a_log_is_what_its_whole_read_says(tmp_path: Path, raw: bytes) -> None:
    clone = _log(tmp_path, raw)
    try:
        found = vault_view._carried_template(clone, "acme")
    except vault_template.VaultTemplateError as error:
        found = str(error)

    assert found == _said(vault_view.vault_clone.valid_events(clone))


def test_the_template_of_a_sound_log_needs_no_whole_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone = _log(tmp_path, _raw(CASES["held once and named twice"]))
    whole: list[object] = []
    monkeypatch.setattr(vault_view.vault_clone, "valid_events", lambda one: whole.append(one) or [])

    assert vault_view._carried_template(clone, "acme") == TEMPLATE
    assert whole == []


def test_cited_comments_are_sorted_once_and_only_those_of_their_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = scheduler.process
    talk = process.conversation
    found = [
        events.Event(f"ev-{n}", f"acme-a{n % 5}", n + 1, "comment", "t", STAMP, {"text": "ok"})
        for n in range(20)
    ]
    sorts: list[int] = []
    monkeypatch.setattr(
        talk.events, "canonical_order", lambda own: sorts.append(len(own)) or list(own)
    )

    assert talk.fault(found, "acme-a0", [1, 6, 11]) == ""
    assert sorts == [4]

    given: list[int] = []
    monkeypatch.setattr(process, "_saved", lambda *_args: {"conversation": [1]})
    monkeypatch.setattr(process, "_current", lambda *_args: True)
    monkeypatch.setattr(talk, "fault", lambda own, *_args: given.append(len(own)) or "")
    process.readiness_many(found, {"acme-a0": {"type": "feature"}})
    assert given == [4]


def test_the_order_of_work_computes_nothing_for_a_closed_or_deleted_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    made = [*_record("acme-a1"), *_record("acme-b2"), *_record("acme-c3")]
    made += [_ev("acme-b2", "status", {"status": "closed"}, 3), _ev("acme-c3", "tombstone", {}, 3)]
    found = [events.from_raw(line) for line in made]
    asked: list[list[str]] = []
    real = scheduler.process.readiness_many

    def noting(collected: Any, fields: Any, **kw: Any) -> Any:
        asked.append(sorted(fields))
        return real(collected, fields, **kw)

    monkeypatch.setattr(scheduler.process, "readiness_many", noting)

    candidates = scheduler.candidates_from_events(found, None)

    assert asked == [["acme-a1"]]
    assert candidates["acme-b2"].held


@pytest.mark.parametrize("limit", [1, 10**9])
def test_a_whole_build_of_a_big_log_says_on_stderr_what_it_does(
    tmp_path: Path,
    bare: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    limit: int,
) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    clone, _state = _machine(tmp_path, bare, "reader")
    monkeypatch.setattr(vault_pending, "SLOW_FROM", limit)

    vault_pending.present(clone, WANT, clock=time.time)
    vault_pending.present(clone, WANT, clock=time.time)

    shown = capsys.readouterr()
    assert shown.out == ""
    assert shown.err == (f"{vault_pending.SLOW_LINE}\n" if limit == 1 else "")

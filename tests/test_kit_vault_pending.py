from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_view import WANT, _carry, _ev, _load, _machine, _push, _record, bare

vault_pending = _load("basicly_tracker_kit_vault_pending", "vault_pending.py")
__all__ = ["bare"]


def _counted(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []
    real = vault_pending.projection

    def counting(*args: Any) -> Any:
        calls.append(1)
        return real(*args)

    monkeypatch.setattr(vault_pending, "projection", counting)
    return calls


def _key(folder: Path) -> str:
    return (folder / vault_pending.KEY_NAME).read_text(encoding="utf-8")


def test_a_warm_pending_view_skips_the_projection_and_any_file_change_rebuilds_it(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    reader, _state = _machine(tmp_path, bare, "reader")
    folder = vault_pending.present(reader, WANT, clock=time.time)
    first = _key(folder)
    calls = _counted(monkeypatch)

    vault_pending.present(reader, WANT, clock=time.time)
    assert calls == []

    valid = reader.folder / vault_pending.vault_view.vault_clone.EVENTS_NAME
    covers = (reader.folder / vault_pending.vault_view.vault_clone.COVERS_NAME).read_bytes()
    valid.write_text(valid.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    vault_pending.present(reader, WANT, clock=time.time)
    assert (reader.folder / vault_pending.vault_view.vault_clone.COVERS_NAME).read_bytes() == covers
    assert _key(folder) != first and calls == [1]

    queue = reader.folder / vault_pending.vault_queue.QUEUE_NAME
    second = _key(folder)
    with queue.open("a", encoding="utf-8") as stream:
        stream.write("{}\n")
    vault_pending.present(reader, WANT, clock=time.time)
    assert _key(folder) != second


def test_a_kit_change_builds_both_views_beside_the_old_ones_and_an_unchanged_kit_reuses_them(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = vault_pending.vault_view.ready_store
    kit = tmp_path / "kit"
    shutil.copytree(Path(str(vault_pending.__file__)).parent, kit)
    monkeypatch.setattr(store, "_HERE", kit)
    monkeypatch.setattr(store, "_VIEW_CODE", [])
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    reader, _state = _machine(tmp_path, bare, "reader")
    vault_view = vault_pending.vault_view
    folder = vault_pending.present(reader, WANT, clock=time.time)
    view = vault_view.present(reader, WANT, clock=time.time) / vault_view.KEY_NAME
    first = _key(folder), view.read_text(encoding="utf-8")
    calls = _counted(monkeypatch)

    vault_pending.present(reader, WANT, clock=time.time)
    vault_view.present(reader, WANT, clock=time.time)
    assert calls == [] and (_key(folder), view.read_text(encoding="utf-8")) == first

    with (kit / "vault_view.py").open("a", encoding="utf-8") as stream:
        stream.write("\n")
    store._VIEW_CODE.clear()
    changed = vault_pending.present(reader, WANT, clock=time.time)
    assert calls == [1]
    changed_view = vault_view.present(reader, WANT, clock=time.time) / vault_view.KEY_NAME
    assert _key(changed) != first[0] and changed_view.read_text(encoding="utf-8") != first[1]
    assert (_key(folder), view.read_text(encoding="utf-8")) == first


BAD_BODIES: dict[str, tuple[str, dict[str, object]]] = {
    "note": ("note", {"text": 5}),
    "field": ("field", {"name": 5, "value": "x"}),
    "withdrawn": ("withdrawn", {"event": 5}),
    "checkpoint": ("checkpoint", {"name": 5}),
}


@pytest.mark.parametrize("waiting", [False, True], ids=["shared", "waiting"])
@pytest.mark.parametrize("body", BAD_BODIES)
def test_a_line_with_a_bad_event_gives_the_named_error_until_it_is_gone(
    tmp_path: Path, bare: Path, body: str, waiting: bool
) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    reader, _state = _machine(tmp_path, bare, "reader")
    folder = vault_pending.present(reader, WANT, clock=time.time)
    shown = (folder / vault_pending.events.INITIAL_LOG_NAME).read_bytes()
    line = {"id": "bad-1", "writer": "w1", "session": "s1", "at": 1.5}
    line |= _carry([_ev("acme-a1", *BAD_BODIES[body], 3)])[0]
    clone = vault_pending.vault_view.vault_clone
    lines = reader.folder / (vault_pending.vault_queue.QUEUE_NAME if waiting else clone.EVENTS_NAME)
    before = lines.read_bytes() if lines.is_file() else b""
    lines.write_bytes(before + json.dumps(line, sort_keys=True).encode() + b"\n")

    for _again in range(2):
        with pytest.raises(vault_pending.vault_view.ViewError, match="could not read the vault"):
            vault_pending.present(reader, WANT, clock=time.time)

    lines.write_bytes(before)
    assert vault_pending.present(reader, WANT, clock=time.time) == folder
    assert (folder / vault_pending.events.INITIAL_LOG_NAME).read_bytes() == shown


EVENTS_PY = Path(str(vault_pending.__file__)).with_name("events.py")
HOLDER = """
import importlib.util, sys, time
spec = importlib.util.spec_from_file_location("held_events", sys.argv[1])
events = importlib.util.module_from_spec(spec)
sys.modules["held_events"] = events
spec.loader.exec_module(events)
with events.LedgerLock(sys.argv[2]):
    print("held", flush=True)
    time.sleep(float(sys.argv[3]))
"""


def test_a_read_waits_for_a_view_lock_that_another_process_holds(
    tmp_path: Path, bare: Path
) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    reader, _state = _machine(tmp_path, bare, "reader")
    folder = vault_pending.present(reader, WANT, clock=time.time)
    holder = subprocess.Popen(
        [sys.executable, "-c", HOLDER, str(EVENTS_PY), str(folder), "1.0"],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "held"
        started = time.monotonic()

        assert vault_pending.present(reader, WANT, clock=time.time) == folder
        assert time.monotonic() - started >= 0.5
    finally:
        holder.wait(timeout=30)


def test_both_view_locks_wait_long_enough_for_a_tracker_write(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    reader, _state = _machine(tmp_path, bare, "reader")
    waits: dict[str, float] = {}
    real = vault_pending.events.LedgerLock

    def recording(directory: Path | str, **options: Any) -> Any:
        waits[Path(directory).name] = options.get("timeout_s", -1.0)
        return real(directory, **options)

    monkeypatch.setattr(vault_pending.events, "LedgerLock", recording)

    folder = vault_pending.present(reader, WANT, clock=time.time)
    view = vault_pending.vault_view.present(reader, WANT, clock=time.time)

    assert waits[folder.name] >= 30.0
    assert waits[view.name] >= 30.0

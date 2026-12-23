from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import pytest

from basicly import tracker_query
from tests.test_kit_vault_share import _ids, _machine, _write, bare, vault_clone, vault_queue
from tests.test_kit_vault_view import WANT, _carry, _push, _read, _record, _view, vault_view

__all__ = ["bare", "vault_view"]


def _never(args: list[str], cwd: Path, **options: Any) -> str:
    if args[0] == "fetch":
        raise AssertionError("a read waited on a fetch")
    return vault_view.git_runner.run(args, cwd, **options)


def _silent(args: list[str], cwd: Path, **options: Any) -> str:
    if args[0] == "fetch":
        raise vault_view.git_runner.GitTimeoutError("no answer")
    return vault_view.git_runner.run(args, cwd, **options)


def _later(seconds: float) -> Any:
    moment = time.time() + seconds
    return lambda: moment


def test_a_stale_read_answers_from_the_view_without_a_fetch(tmp_path: Path, bare: Path) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    reader, folder = _view(tmp_path, bare)
    _push(tmp_path, bare, "m2", _carry(_record("acme-b2")))

    for _ in range(2):
        shown = vault_view.present(
            reader, WANT, clock=_later(vault_view.FRESH_S), runner=_never, wait=False
        )
        assert shown == folder
    assert {e.record for e in _read(folder)} == {"acme-a1"}


def test_a_read_with_no_view_yet_fetches_once_in_the_foreground(tmp_path: Path, bare: Path) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    reader, _state = _machine(tmp_path, bare, "reader")

    folder = vault_view.present(reader, WANT, clock=time.time, wait=False)

    assert {e.record for e in _read(folder)} == {"acme-a1"}


def test_a_write_still_fetches_before_it_reads(tmp_path: Path, bare: Path) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    reader, _folder = _view(tmp_path, bare)
    _push(tmp_path, bare, "m2", _carry(_record("acme-b2")))

    folder = vault_view.present(reader, WANT, clock=_later(vault_view.FRESH_S))

    assert {e.record for e in _read(folder)} == {"acme-a1", "acme-b2"}


def test_the_age_note_names_the_last_fetch_once_it_is_over_thirty_seconds(
    tmp_path: Path, bare: Path
) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    reader, _folder = _view(tmp_path, bare)

    now = time.time()
    age = vault_view.fetched_age(reader, lambda: now)
    assert age is not None
    fetched = now - age

    assert vault_view.age_note(reader, lambda: fetched + 29) == ""
    note = vault_view.age_note(reader, lambda: fetched + 95)

    assert "is 95 s old" in note
    assert vault_view.SYNC_COMMAND in note


def test_sync_fetches_now_and_a_read_then_shows_the_new_head(tmp_path: Path, bare: Path) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    reader, _folder = _view(tmp_path, bare)
    _push(tmp_path, bare, "m2", _carry(_record("acme-b2")))

    report = vault_view.sync(reader, clock=time.time)
    folder = vault_view.present(reader, WANT, clock=time.time, runner=_never, wait=False)

    assert report["fetched"] is True
    assert {e.record for e in _read(folder)} == {"acme-a1", "acme-b2"}


def test_sync_against_an_unreachable_vault_fails_by_name_and_keeps_the_view(
    tmp_path: Path, bare: Path
) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    reader, folder = _view(tmp_path, bare)
    tried = (reader.folder / vault_view.TRIED_NAME).read_text(encoding="utf-8")

    try:
        vault_view.sync(reader, clock=time.time, runner=_silent)
    except vault_view.ViewError as refused:
        assert "could not reach the vault" in str(refused)
    else:
        raise AssertionError("sync reported success without a fetch")
    assert (reader.folder / vault_view.TRIED_NAME).read_text(encoding="utf-8") == tried
    assert vault_view.present(reader, WANT, clock=time.time, runner=_never, wait=False) == folder


def _repository(tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / ".basicly-tracker.toml").write_text(f'vault = "{bare.as_posix()}"\nprefix = "acme"\n')
    monkeypatch.setenv("BASICLY_TRACKER_STATE", str(tmp_path / "state"))
    monkeypatch.chdir(repo)
    return repo


def test_tracker_sync_fetches_now_and_reports_the_head(
    tmp_path: Path,
    bare: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    _repository(tmp_path, bare, monkeypatch)

    assert tracker_query.cmd_sync(argparse.Namespace()) == 0

    report = json.loads(capsys.readouterr().out)
    assert report["fetched"] is True
    assert report["head"]


def test_tracker_ready_prints_the_view_age_to_stderr_and_keeps_stdout_json(
    tmp_path: Path,
    bare: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    _repository(tmp_path, bare, monkeypatch)
    args = argparse.Namespace(json=True, limit=None, all_projects=False)
    assert tracker_query.HANDLERS["ready"](args) == 0
    capsys.readouterr()
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 95)

    assert tracker_query.HANDLERS["ready"](args) == 0

    shown = capsys.readouterr()
    assert "s old" in shown.err
    assert json.loads(shown.out)["count"] >= 0


def test_tracker_sync_names_the_missing_vault_and_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)

    assert tracker_query.cmd_sync(argparse.Namespace()) == 1
    assert "names no vault" in capsys.readouterr().err


def test_tracker_sync_urgent_shares_the_queued_writes_without_a_vault_argument(
    tmp_path: Path,
    bare: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    _repository(tmp_path, bare, monkeypatch)
    state = tmp_path / "state"
    clone = vault_clone.locate(state, str(bare))
    queued = _write(clone, state, 2, "urgent")

    assert tracker_query.cmd_sync(argparse.Namespace(urgent=True, deadline=10.0)) == 0

    report = json.loads(capsys.readouterr().out)
    assert report["fetched"] is True
    assert vault_queue.pending(clone.folder / vault_queue.QUEUE_NAME) == []
    assert all(_ids(bare)[event] == 1 for event in queued)


@pytest.mark.parametrize("urgent", [True, False])
def test_tracker_sync_names_a_damaged_queue_line_and_keeps_it(
    tmp_path: Path,
    bare: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    urgent: bool,
) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    _repository(tmp_path, bare, monkeypatch)
    clone = vault_clone.locate(tmp_path / "state", str(bare))
    queue = clone.folder / vault_queue.QUEUE_NAME
    vault_clone.private(clone.folder)
    queue.write_bytes(b'{"text": "keep me\n')

    assert tracker_query.cmd_sync(argparse.Namespace(urgent=urgent, deadline=10.0)) == 0

    assert "keep me" in capsys.readouterr().err
    assert queue.read_bytes() == b'{"text": "keep me\n'


def test_tracker_sync_without_urgent_only_fetches_and_keeps_the_queue(
    tmp_path: Path,
    bare: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    _repository(tmp_path, bare, monkeypatch)
    state = tmp_path / "state"
    clone = vault_clone.locate(state, str(bare))
    _write(clone, state, 1, "later")

    assert tracker_query.cmd_sync(argparse.Namespace(urgent=False, deadline=10.0)) == 0

    capsys.readouterr()
    assert len(vault_queue.pending(clone.folder / vault_queue.QUEUE_NAME)) == 1

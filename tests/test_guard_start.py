from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest

HOOKS = Path(__file__).resolve().parents[1] / ".basicly" / "core" / "hooks"
TOP_THREE = [
    {"record": "demo-a", "title": "First ready"},
    {"record": "demo-b", "title": "Second ready"},
    {"record": "demo-c", "title": "Third ready"},
    {"record": "demo-d", "title": "Fourth ready"},
]


def _module() -> Any:
    sys.path.insert(0, str(HOOKS))
    spec = importlib.util.spec_from_file_location(
        "guard_start_under_test", HOOKS / "guard_start.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GS = _module()


class Spawned:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], **_options: object) -> None:
        self.calls.append(argv)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)
    vault = tmp_path / "vault"
    vault.mkdir()
    (root / ".basicly-tracker.toml").write_text(
        f'vault = "{vault.as_posix()}"\nprefix = "demo"\n', encoding="utf-8"
    )
    monkeypatch.setenv("BASICLY_TRACKER_STATE", str(tmp_path / "state"))
    found = GS.place(root)
    found.view.mkdir(parents=True)
    (found.view / GS.VIEW_KEY).write_text("view-1\n", encoding="utf-8")
    return root


def _store(root: Path, base: str | None = None) -> None:
    found = GS.place(root)
    held = base if base is not None else GS.kit("ready_store").base(found.view / GS.VIEW_KEY)
    entries = {GS.ASKED: {"count": 4, "records": TOP_THREE}}
    (found.view / "ready.json").write_text(json.dumps({"base": held, "entries": entries}), "utf-8")


def _start(
    root: Path, capsys: pytest.CaptureFixture[str], spawn: Spawned | None = None
) -> list[str]:
    assert GS.start({"cwd": str(root)}, spawn or Spawned(), lambda: 1000.0) == 0
    return capsys.readouterr().out.splitlines()


def test_a_warm_start_prints_the_count_the_top_three_and_the_pointer(repo: Path, capsys) -> None:
    _store(repo)
    spawn = Spawned()

    shown = _start(repo, capsys, spawn)

    assert shown == [
        "ready: 4 records; `basicly tracker ready` lists them",
        "  demo-a First ready",
        "  demo-b Second ready",
        "  demo-c Third ready",
        GS.POINTER,
    ]
    assert len(spawn.calls) == 1
    assert spawn.calls[0][2:3] == ["refresh"]


def test_a_changed_view_marker_labels_the_stored_list(repo: Path, capsys) -> None:
    _store(repo)
    (GS.place(repo).view / GS.VIEW_KEY).write_text("view-2\n", encoding="utf-8")

    shown = _start(repo, capsys)

    assert shown[0].endswith(GS.STALE)
    assert len(shown) == 5


def test_no_stored_answer_and_no_status_names_the_bootstrap(repo: Path, capsys) -> None:
    shown = _start(repo, capsys)

    assert shown == ["tracker: run `basicly tracker bootstrap`"]


def test_a_failed_refresh_replaces_the_pointer_line(repo: Path, capsys) -> None:
    _store(repo)
    status = GS.place(repo).clone / GS.STATUS_NAME
    status.write_text(json.dumps({"at": "T1", "ok": False, "reason": "vault unreachable"}), "utf-8")

    shown = _start(repo, capsys)

    assert len(shown) == 5
    assert shown[4] == (
        "tracker refresh failed at T1: vault unreachable; run `basicly tracker bootstrap`"
    )


def test_a_running_refresh_blocks_a_second_one_until_its_lock_is_stale(repo: Path) -> None:
    found = GS.place(repo)
    spawn = Spawned()

    assert GS.start_refresh(found, spawn, lambda: 1000.0) is True
    assert GS.start_refresh(found, spawn, lambda: 1000.0) is False
    lock = found.clone / GS.LOCK_NAME
    os.utime(lock, (0, 0))
    assert GS.start_refresh(found, spawn, lambda: GS.LOCK_STALE_S + 1) is True
    assert len(spawn.calls) == 2


def test_a_failed_refresh_records_its_reason_and_frees_the_lock(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = GS.place(repo)
    assert GS.start_refresh(found, Spawned(), lambda: 1000.0)

    def refused(_root: Path, _clock: object) -> None:
        raise ValueError("Tracker memory could not be refreshed.")

    monkeypatch.setattr(GS.kit("bootstrap"), "run", refused)

    assert GS.refresh(found.root, found.clone) == 0
    held = json.loads((found.clone / GS.STATUS_NAME).read_text(encoding="utf-8"))
    assert held["ok"] is False
    assert held["reason"] == "Tracker memory could not be refreshed."
    assert not (found.clone / GS.LOCK_NAME).exists()


def test_the_session_brief_follows_the_lines(
    repo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _store(repo)
    monkeypatch.setattr(GS.kit("briefs"), "show", lambda *_args: "> an earlier prompt")
    payload = {"cwd": str(repo), "source": "startup", "session_id": "s-1"}

    assert GS.start(payload, Spawned(), lambda: 1000.0) == 0
    shown = capsys.readouterr().out.splitlines()

    assert shown[4] == GS.POINTER
    assert shown[5:] == ["", "> an earlier prompt"]


def test_a_folder_without_a_tracker_names_the_bootstrap(tmp_path: Path, capsys) -> None:
    (tmp_path / ".git").mkdir()

    assert _start(tmp_path, capsys) == [GS.NO_TRACKER]


def test_the_view_key_name_is_the_kit_one() -> None:
    assert GS.VIEW_KEY == GS.kit("vault_pending").KEY_NAME

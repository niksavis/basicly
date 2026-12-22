from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_cli_wiring import LEDGER, _clone, _environment, vault_queue
from tests.test_kit_vault_share import _ids, bare
from tests.test_kit_vault_trouble import Run, _synced_record, run

__all__ = ["_environment", "bare", "run"]


def _git(folder: Path, *argv: str) -> str:
    done = subprocess.run(
        ["git", "--git-dir", str(folder), *argv],
        check=True,
        capture_output=True,
        text=True,
        env={name: value for name, value in os.environ.items() if not name.startswith("GIT_")},
    )
    return done.stdout.strip()


def _due(clone: Any) -> None:
    (clone.folder / "shared.at").write_text("0\n", encoding="utf-8")


def _queue(clone: Any) -> list[str]:
    return [str(line["id"]) for line in vault_queue.pending(clone.folder / vault_queue.QUEUE_NAME)]


@pytest.fixture
def ready(tmp_path: Path, bare: Path, run: Run) -> tuple[str, Any]:
    record = _synced_record(run, bare)
    clone = _clone(tmp_path, bare)
    _due(clone)
    return record, clone


def test_a_due_write_pushes_without_a_fetch_before_it(
    bare: Path, run: Run, ready: tuple[str, Any]
) -> None:
    record, clone = ready
    before = sum(_ids(bare).values())
    _git(clone.bare, "config", "remote.origin.uploadpack", "false")

    code, shown = run("comment", LEDGER, record, "one")

    assert (code, "sync" in shown) == (0, False)
    assert _queue(clone) == []
    assert sum(_ids(bare).values()) == before + 1


def test_a_write_that_another_clone_outran_keeps_its_event_for_the_next_write_with_no_warning(
    tmp_path: Path,
    bare: Path,
    run: Run,
    ready: tuple[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    record, clone = ready
    before = set(_ids(bare))
    with monkeypatch.context() as other:
        other.setenv("BASICLY_TRACKER_STATE", str(tmp_path / "other"))
        assert run("sync", "--vault", str(bare))[0] == 0
        assert run("comment", LEDGER, record, "faster")[0] == 0
    theirs = set(_ids(bare)) - before

    first = run("comment", LEDGER, record, "one")
    held = _queue(clone)
    second = run("comment", LEDGER, record, "two")

    assert [(code, "sync" in shown) for code, shown in (first, second)] == [(0, False)] * 2
    assert len(held) == 1
    assert _queue(clone) == []
    assert len(theirs) == 1
    assert [_ids(bare)[event] for event in (*theirs, *held)] == [1, 1]


def test_a_write_never_puts_back_commits_that_were_taken_out_of_the_vault(
    bare: Path, run: Run, ready: tuple[str, Any]
) -> None:
    record, clone = ready
    earlier = _git(bare, "rev-parse", "refs/heads/main~1")
    _git(bare, "update-ref", "refs/heads/main", earlier)

    code, shown = run("comment", LEDGER, record, "one")

    assert code == 0
    assert _git(bare, "rev-parse", "refs/heads/main") == earlier
    assert len(_queue(clone)) == 1
    assert "writes not confirmed as shared: 1" in shown["sync"]["warning"]


def test_a_write_that_the_vault_refuses_warns_with_the_count_the_age_and_the_text_of_git(
    bare: Path, run: Run, ready: tuple[str, Any]
) -> None:
    record, _clone_of_run = ready
    hook = bare / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho the vault is closed >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)

    code, shown = run("comment", LEDGER, record, "one")

    assert code == 0
    assert "the vault is closed" in shown["sync"]["warning"]
    assert "writes not confirmed as shared: 1, the oldest is" in shown["sync"]["warning"]

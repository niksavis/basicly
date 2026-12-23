from __future__ import annotations

import functools
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_cli_wiring import LEDGER, _clone, _environment, cli, vault_queue
from tests.test_kit_vault_share import _ids, bare
from tests.test_kit_vault_trouble import Run, _synced_record, run

__all__ = ["_environment", "bare", "run"]

git_runner = cli.vault_cli.vault_hooks.git_runner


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
    _outrun_by_another_clone(tmp_path, bare, run, record, monkeypatch)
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
    held = _queue(clone)
    assert len(held) == 1
    assert "writes not confirmed as shared: 1" in shown["sync"]["warning"]
    assert f"run fsck --repair --vault {clone.url}" in shown["sync"]["warning"]

    repaired = run("fsck", "--repair", "--vault", clone.url)
    synced = run("sync", "--vault", clone.url)

    assert (repaired[0], synced[0]) == (0, 0)
    assert _queue(clone) == []
    assert _ids(bare)[held[0]] == 1


def test_a_rewrite_that_a_fetch_found_first_still_warns_at_the_next_write(
    bare: Path, run: Run, ready: tuple[str, Any]
) -> None:
    record, clone = ready
    _git(bare, "update-ref", "refs/heads/main", "refs/heads/main~1")
    run("fetch", "--vault", clone.url)

    code, shown = run("comment", LEDGER, record, "one")

    assert code == 0
    assert f"run fsck --repair --vault {clone.url}" in shown["sync"]["warning"]
    assert len(_queue(clone)) == 1


def test_a_vault_that_cannot_store_the_push_warns_at_each_write(
    bare: Path, run: Run, ready: tuple[str, Any]
) -> None:
    record, clone = ready
    (bare / "refs" / "heads" / "main.lock").touch()

    shown = [run("comment", LEDGER, record, text) for text in ("one", "two")]

    assert [code for code, _report in shown] == [0, 0]
    assert ["cannot lock ref" in report["sync"]["warning"] for _code, report in shown] == [True] * 2
    assert len(_queue(clone)) == 2


class _SlowGit:
    def __init__(self, slow: str) -> None:
        self.now = 0.0
        self.slow = slow
        self.started: list[str] = []
        self.fetch_limits: list[float] = []

    def clock(self) -> float:
        return self.now

    def __call__(self, args: list[str], cwd: Path, **options: Any) -> str:
        verb = next((word for word in ("fetch", "push") if word in args), "")
        self.started += [verb] * bool(verb)
        if verb == "fetch":
            self.fetch_limits.append(options["timeout"])
        if verb == "fetch" == self.slow:
            self.now += 60.0
            raise git_runner.GitTimeoutError("fetch timed out")
        options["timeout"] = git_runner.DEFAULT_TIMEOUT
        try:
            return git_runner.run(args, cwd, **options)
        finally:
            self.now += 60.0 * (verb == self.slow)


def _slow(monkeypatch: pytest.MonkeyPatch, verb: str) -> _SlowGit:
    git = _SlowGit(verb)
    first_push = cli.vault_cli.vault_hooks.vault_first_push
    assert first_push.share.__kwdefaults__["clock"] is time.monotonic
    slowed = functools.partial(first_push.share, runner=git, clock=git.clock)
    monkeypatch.setattr(first_push, "share", slowed)
    return git


def _outrun_by_another_clone(
    tmp_path: Path, bare: Path, run: Run, record: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as other:
        other.setenv("BASICLY_TRACKER_STATE", str(tmp_path / "other"))
        assert run("sync", "--vault", str(bare))[0] == 0
        _slow(other, "none")
        assert run("comment", LEDGER, record, "faster")[0] == 0


def test_a_clone_with_no_right_to_push_warns_also_while_another_clone_writes(
    tmp_path: Path,
    bare: Path,
    run: Run,
    ready: tuple[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    record, clone = ready
    _outrun_by_another_clone(tmp_path, bare, run, record, monkeypatch)
    _git(clone.bare, "config", "remote.origin.receivepack", "echo no write access >&2; false")

    code, shown = run("comment", LEDGER, record, "one")

    assert code == 0
    assert "no write access" in shown["sync"]["warning"]
    assert len(_queue(clone)) == 1


@pytest.fixture
def outrun(
    tmp_path: Path,
    bare: Path,
    run: Run,
    ready: tuple[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[str, Any]:
    _outrun_by_another_clone(tmp_path, bare, run, ready[0], monkeypatch)
    return ready


@pytest.mark.parametrize(("slow", "started"), [("fetch", ["push", "fetch"]), ("push", ["push"])])
def test_an_outrun_write_starts_no_further_fetch_when_its_time_is_over(
    run: Run,
    outrun: tuple[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    slow: str,
    started: list[str],
) -> None:
    record, clone = outrun
    git = _slow(monkeypatch, slow)

    code, shown = run("comment", LEDGER, record, "one")

    assert code == 0
    assert git.started == started
    assert git.fetch_limits == [cli.vault_cli.vault_hooks.HOOK_DEADLINE] * started.count("fetch")
    assert "writes not confirmed as shared: 1" in shown["sync"]["warning"]
    assert len(_queue(clone)) == 1


def test_a_sync_does_not_take_the_known_head_from_the_shell_of_the_caller(
    bare: Path, run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    (clone.folder / "shared.at").write_text("9999999999\n", encoding="utf-8")
    run("comment", LEDGER, record, "one")
    held = _queue(clone)
    monkeypatch.setenv("BASICLY_VAULT_PUSH_ONTO", "0" * 40)

    code, _shown = run("sync", "--vault", clone.url)

    assert code == 0
    assert len(held) == 1
    assert _ids(bare)[held[0]] == 1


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

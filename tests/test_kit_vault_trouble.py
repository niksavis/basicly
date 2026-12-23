from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_cli_wiring import (
    LEDGER,
    _clone,
    _environment,
    _repo,
    cli,
    vault_queue,
)
from tests.test_kit_vault_share import _machine, _share, _write, bare

__all__ = ["_environment", "bare"]

Run = Callable[..., tuple[int, dict[str, Any]]]
REF = "refs/remotes/origin/main"
LOCK = f"{REF}.lock"
trouble = cli.vault_cli.vault_clone.vault_trouble
git_runner = trouble.git_runner


@pytest.fixture
def run(
    tmp_path: Path,
    bare: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> Run:
    monkeypatch.chdir(_repo(tmp_path, bare))

    def ran(*argv: str) -> tuple[int, dict[str, Any]]:
        code = cli.main(list(argv))
        return code, json.loads(capsys.readouterr().out)

    return ran


def _synced_record(run: Run, bare: Path) -> str:
    code, made = run(
        "create", LEDGER, "--title", "t", "--field", "issue_type=task",
        "--acceptance", "When a, b shall c.", "--description", "## Context\nx",
    )  # fmt: skip
    assert code == 0, made
    code, shown = run("sync", "--vault", str(bare))
    assert code == 0, shown
    return str(made["record"])


def _move_the_vault(tmp_path: Path, bare: Path) -> None:
    clone, state = _machine(tmp_path, bare, "another")
    _write(clone, state, 1, "other")
    _share(clone, state)


def _leave_a_lock(tmp_path: Path, bare: Path, minutes: int) -> Path:
    clone = _clone(tmp_path, bare)
    _move_the_vault(tmp_path, bare)
    lock = clone.bare / LOCK
    lock.touch()
    then = time.time() - 60 * minutes
    os.utime(lock, (then, then))
    return lock


def test_claim_and_sync_print_what_git_said_and_the_lock_with_its_age(
    tmp_path: Path, bare: Path, run: Run
) -> None:
    record = _synced_record(run, bare)
    _leave_a_lock(tmp_path, bare, 70)

    claims = run("claim", LEDGER, record)
    syncs = run("sync", "--vault", str(bare))

    for code, shown in (claims, syncs):
        assert code != 0
        assert f"cannot lock ref '{REF}'" in shown["refused"]
        assert f"the lock file {LOCK} in the vault clone is 70 min old" in shown["refused"]
        assert "could not be reached" not in shown["refused"]
        assert str(tmp_path) not in shown["refused"]


def test_a_write_after_a_failed_sync_says_so_and_stays_accepted(
    tmp_path: Path, bare: Path, run: Run
) -> None:
    record = _synced_record(run, bare)
    _leave_a_lock(tmp_path, bare, 70)
    run("sync", "--vault", str(bare))

    code, shown = run("comment", LEDGER, record, "kept in the queue")

    assert code == 0
    assert shown["appended"] is True
    assert "the last git fetch of the vault failed" in shown["sync"]["warning"]
    assert f"cannot lock ref '{REF}'" in shown["sync"]["warning"]
    assert shown["sync"]["queued"] >= 1
    assert shown["sync"]["oldest_age_s"] is not None


def test_status_prints_the_lock_without_a_network_call(
    tmp_path: Path, bare: Path, run: Run
) -> None:
    _synced_record(run, bare)
    _leave_a_lock(tmp_path, bare, 70)
    run("sync", "--vault", str(bare))

    code, shown = run("status", "--vault", str(bare))

    assert code == 0
    assert LOCK in shown["sync"]["warning"]


def test_a_good_sync_ends_the_warning(tmp_path: Path, bare: Path, run: Run) -> None:
    record = _synced_record(run, bare)
    lock = _leave_a_lock(tmp_path, bare, 70)
    run("sync", "--vault", str(bare))
    lock.unlink()

    code, shown = run("sync", "--vault", str(bare))
    assert code == 0
    assert "sync" not in shown

    _code, shown = run("comment", LEDGER, record, "shared again")
    assert "sync" not in shown


def test_the_tracker_leaves_the_lock_in_place(tmp_path: Path, bare: Path, run: Run) -> None:
    record = _synced_record(run, bare)
    lock = _leave_a_lock(tmp_path, bare, 7000)

    run("claim", LEDGER, record)
    run("sync", "--vault", str(bare))

    assert lock.exists()


@pytest.mark.parametrize(("age", "warned"), [(299.0, False), (301.0, True)])
def test_a_write_warns_when_the_oldest_queued_write_is_older_than_5_minutes(
    tmp_path: Path, bare: Path, run: Run, age: float, warned: bool
) -> None:
    _synced_record(run, bare)
    clone = _clone(tmp_path, bare)
    now = time.time()
    queued = [{"id": "q1", "at": now - age}, {"id": "q2", "at": now}]

    block = trouble.trouble(clone, queued, lambda: now)

    assert (block is not None) is warned
    if block:
        assert block["warning"] == (
            "writes not confirmed as shared: 2, the oldest is 5 min old; run sync"
        )


def test_a_comment_shows_the_age_of_an_old_queue(tmp_path: Path, bare: Path, run: Run) -> None:
    record = _synced_record(run, bare)
    run("comment", LEDGER, record, "waits")
    queue = _clone(tmp_path, bare).folder / vault_queue.QUEUE_NAME
    lines = [json.loads(line) for line in queue.read_text(encoding="utf-8").splitlines()]
    for line in lines:
        line["at"] -= 4000
    queue.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")

    code, shown = run("comment", LEDGER, record, "a second one")

    assert code == 0
    assert "the oldest is 66 min old" in shown["sync"]["warning"]


def test_a_timeout_keeps_the_error_that_git_gave_before(
    tmp_path: Path, bare: Path, run: Run
) -> None:
    _synced_record(run, bare)
    clone = _clone(tmp_path, bare)
    trouble.failed(clone, "fetch", git_runner.GitCommandError("fetch", 128, "fatal: no"), 10.0)
    trouble.failed(clone, "fetch", git_runner.GitTimeoutError("the fetch did not finish"), 20.0)

    block = trouble.trouble(clone, [], lambda: 30.0)

    assert block["git_said"] == "fatal: no"
    assert (block["failed_age_s"], block["failing_for_s"]) == (10.0, 20.0)


def test_a_damaged_error_file_never_breaks_a_write(tmp_path: Path, bare: Path, run: Run) -> None:
    record = _synced_record(run, bare)
    (_clone(tmp_path, bare).folder / "fetch.error").write_text("{", encoding="utf-8")

    code, shown = run("comment", LEDGER, record, "still written")

    assert code == 0
    assert "sync" not in shown


@pytest.mark.parametrize(
    "damaged",
    [
        '{"id": "cut", "payload": {"text": "keep me',
        '["keep me"]',
        '{"text": "keep me\r here',
        '{"text": "keep me\r',
    ],
)
def test_a_sync_keeps_and_names_a_damaged_queue_line(
    tmp_path: Path, bare: Path, run: Run, damaged: str
) -> None:
    record = _synced_record(run, bare)
    queue = _clone(tmp_path, bare).folder / vault_queue.QUEUE_NAME
    queue.write_text(damaged + "\n", encoding="utf-8", newline="\n")
    written = run("comment", LEDGER, record, "a good one")

    synced = run("sync", "--vault", str(bare))
    ended = run("hook", "stop", "--vault", str(bare))
    checked = run("fsck", "--repair", "--vault", str(bare))

    assert queue.read_bytes() == f"{damaged}\n".encode()
    for code, shown in (written, synced, ended, checked):
        assert code == 0
        assert shown["sync"]["damaged"] == 1
        assert "keep me" in shown["sync"]["warning"]


HALF = '{"id": "torn", "text": "順'.encode()[:-1]


def test_a_sync_keeps_and_names_a_half_line_at_the_end(
    tmp_path: Path, bare: Path, run: Run
) -> None:
    record = _synced_record(run, bare)
    run("comment", LEDGER, record, "a good one")
    queue = _clone(tmp_path, bare).folder / vault_queue.QUEUE_NAME
    queue.write_bytes(queue.read_bytes() + HALF)

    code, shown = run("sync", "--vault", str(bare))

    assert code == 0
    assert shown["sync"]["damaged"] == 1
    assert queue.read_bytes() == HALF + b"\n"


@pytest.mark.parametrize("first", [HALF, b'{"id": "foreign", "writer": "another"}'])
def test_a_sync_keeps_the_line_before_a_shared_line_without_its_line_feed(
    tmp_path: Path, bare: Path, run: Run, first: bytes
) -> None:
    record = _synced_record(run, bare)
    run("comment", LEDGER, record, "a good one")
    queue = _clone(tmp_path, bare).folder / vault_queue.QUEUE_NAME
    queue.write_bytes(first + b"\n" + queue.read_bytes().removesuffix(b"\n"))

    assert run("sync", "--vault", str(bare))[0] == 0
    assert run("comment", LEDGER, record, "later")[0] == 0

    assert queue.read_bytes().startswith(first + b"\n")
    assert len(vault_queue.rows(queue)) == 3


def test_a_refused_push_is_kept_for_the_next_write(bare: Path, run: Run) -> None:
    record = _synced_record(run, bare)
    hook = bare / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho the vault is closed >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    run("comment", LEDGER, record, "refused")
    run("sync", "--vault", str(bare))

    _code, shown = run("comment", LEDGER, record, "next")

    assert "the last git push of the vault failed" in shown["sync"]["warning"]
    assert "the vault is closed" in shown["sync"]["warning"]


def _lands_but_fails(args: list[str], cwd: Path, **options: Any) -> str:
    out = git_runner.run(args, cwd, **options)
    if "push" in args:
        raise git_runner.GitCommandError("push", 128, "fatal: the remote end hung up")
    return out


def test_a_push_that_landed_but_reported_a_failure_leaves_no_warning(
    tmp_path: Path, bare: Path, run: Run
) -> None:
    record = _synced_record(run, bare)
    clone, state = _machine(tmp_path, bare, "other-push")
    _write(clone, state, 1, "lands")

    shown = _share(clone, state, runner=_lands_but_fails)

    assert shown["pending"] == 0
    argv = ["--vault", str(bare), "--state", str(state)]
    assert "sync" not in run("status", *argv)[1]
    assert "sync" not in run("comment", record, *argv, "--text", "later")[1]


def test_an_old_push_error_says_nothing_about_a_newer_write(
    tmp_path: Path, bare: Path, run: Run
) -> None:
    record = _synced_record(run, bare)
    clone = _clone(tmp_path, bare)
    trouble.failed(
        clone, "push", git_runner.GitCommandError("push", 1, "rejected"), time.time() - 7200
    )

    _code, shown = run("comment", LEDGER, record, "newer")

    assert "sync" not in shown


@pytest.mark.parametrize("at", ["-Infinity", "NaN", "1" + "0" * 400, '"soon"', "-5"])
def test_an_impossible_time_in_the_error_file_never_breaks_a_write(
    tmp_path: Path, bare: Path, run: Run, at: str
) -> None:
    record = _synced_record(run, bare)
    (_clone(tmp_path, bare).folder / "fetch.error").write_text(
        f'{{"first": {at}, "at": {at}, "said": "x"}}', encoding="utf-8"
    )

    code, shown = run("comment", LEDGER, record, "still written")

    assert code == 0
    assert "sync" not in shown


def test_start_prints_the_warning_once(tmp_path: Path, bare: Path, run: Run) -> None:
    _synced_record(run, bare)
    _leave_a_lock(tmp_path, bare, 70)

    code, shown = run(
        "start", LEDGER, "--type", "task", "--title", "x", "--why", "y",
        "--check", "When a, b shall c.",
    )  # fmt: skip

    assert code != 0
    assert json.dumps(shown).count("the last git fetch of the vault failed") == 1


def test_a_lock_of_the_reftable_format_is_shown(tmp_path: Path, bare: Path, run: Run) -> None:
    _synced_record(run, bare)
    clone = _clone(tmp_path, bare)
    folder = clone.bare / "reftable"
    folder.mkdir(exist_ok=True)
    (folder / "tables.list.lock").touch()

    assert [lock["path"] for lock in trouble.locks(clone, time.time)] == [
        "reftable/tables.list.lock"
    ]


def test_every_command_that_writes_a_record_can_warn() -> None:
    assert set(cli._WRITES) - {"acknowledge-loss"} <= trouble.REPORTS
    assert {"create", "start", "finish", "apply-sheet", "sync", "status"} <= trouble.REPORTS


def test_a_share_with_an_empty_queue_ends_an_old_push_failure(tmp_path: Path, bare: Path) -> None:
    clone, state = _machine(tmp_path, bare, "idle")
    trouble.failed(clone, "push", git_runner.GitCommandError("push", 1, "rejected"), 1000.0)

    _share(clone, state)

    assert not (clone.folder / "push.error").exists()


def test_the_fetch_error_names_its_type_and_what_git_said(tmp_path: Path, bare: Path) -> None:
    clone, _state = _machine(tmp_path, bare, "typed")
    cli.vault_cli.vault_clone.fetch(clone, clock=time.time)

    def refuses(args: list[str], cwd: Path, **options: Any) -> str:
        if args[0] == "fetch":
            raise git_runner.GitTimeoutError("the fetch did not finish within 3 s")
        return git_runner.run(args, cwd, **options)

    shown = cli.vault_cli.vault_clone.fetch(clone, clock=time.time, runner=refuses)

    assert shown["fetch_error"] == "GitTimeoutError: the fetch did not finish within 3 s"


def test_exit_five_names_the_connection_and_the_error_of_git() -> None:
    refused = cli.vault_refusal.message(5, {"record": "demo-a1b2"})

    assert "connection" in refused
    assert "what git said" in refused

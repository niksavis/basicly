from __future__ import annotations

import functools
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from basicly import owned_store
from tests.test_kit_vault_cli_wiring import LEDGER, _environment, cli
from tests.test_kit_vault_first_push import _due, _git, _queue, ready
from tests.test_kit_vault_share import _ids, bare
from tests.test_kit_vault_trouble import Run, run

__all__ = ["_environment", "bare", "ready", "run"]

vault_hooks = cli.vault_cli.vault_hooks
vault_clone = cli.vault_cli.vault_clone
trouble = vault_clone.vault_trouble
git_runner = vault_hooks.git_runner
Push = Callable[..., str]
NOTE = {"note": trouble.UNCONFIRMED}


class _Stopped:
    def __init__(self, push: Push) -> None:
        self.now = 0.0
        self.push = push

    def clock(self) -> float:
        return self.now

    def __call__(self, args: list[str], cwd: Path, **options: Any) -> str:
        if "push" not in args:
            return git_runner.run(args, cwd, **{**options, "timeout": git_runner.DEFAULT_TIMEOUT})
        self.now += vault_hooks.HOOK_DEADLINE
        return self.push(args, cwd, **options)


def _stop() -> None:
    raise git_runner.GitTimeoutError("the push did not finish within 3 s and was stopped")


def _lands(args: list[str], cwd: Path, **options: Any) -> str:
    git_runner.run(args, cwd, **{**options, "timeout": git_runner.DEFAULT_TIMEOUT})
    _stop()
    return ""


def _is_lost(_args: list[str], _cwd: Path, **_options: Any) -> str:
    _stop()
    return ""


def _answers_late(args: list[str], cwd: Path, **options: Any) -> str:
    return git_runner.run(args, cwd, **{**options, "timeout": 0.5})


def _write(
    monkeypatch: pytest.MonkeyPatch, run: Run, record: str, push: Push, text: str = "one"
) -> tuple[int, dict[str, Any]]:
    first = vault_hooks.vault_first_push
    git = _Stopped(push)
    with monkeypatch.context() as slow:
        slowed = functools.partial(first.share, runner=git, clock=git.clock)
        slow.setattr(first, "share", slowed)
        return run("comment", LEDGER, record, text)


def _fetch(clone: Any) -> None:
    stopped = json.loads((clone.folder / "push.error").read_text(encoding="utf-8"))["at"]
    assert vault_clone.fetch(clone, clock=lambda: stopped + 1.0)["fetched"]


def _since(clone: Any) -> str:
    line = json.loads((clone.folder / "queue.jsonl").read_text(encoding="utf-8").splitlines()[0])
    return datetime.fromtimestamp(line["at"], UTC).strftime("%H:%M UTC")


@pytest.mark.parametrize("push", [_lands, _is_lost])
def test_a_stopped_push_gives_one_quiet_line_and_no_warning(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch, push: Push
) -> None:
    record, _clone = ready

    code, shown = _write(monkeypatch, run, record, push)

    assert code == 0
    assert shown["appended"] is True
    assert {key: shown["sync"][key] for key in ("note", "queued")} == {**NOTE, "queued": 1}
    assert "warning" not in shown["sync"]


@pytest.mark.parametrize("later", [("ready", LEDGER), ("status", "--vault")])
def test_a_fetch_that_finds_the_stopped_push_ends_the_line(
    run: Run,
    ready: tuple[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    later: tuple[str, ...],
) -> None:
    record, clone = ready
    _write(monkeypatch, run, record, _lands)
    argv = [*later, clone.url] if later[-1] == "--vault" else list(later)
    before = run(*argv)[1]

    _fetch(clone)
    after = run(*argv)[1]

    assert before["sync"]["note"] == trouble.UNCONFIRMED
    assert "sync" not in after


@pytest.mark.parametrize("command", ["sync", "comment"])
def test_the_next_share_takes_the_landed_line_out_of_the_queue(
    bare: Path, run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    record, clone = ready
    _write(monkeypatch, run, record, _lands)
    held = _queue(clone)

    code, shown = (
        run("sync", "--vault", clone.url)
        if command == "sync"
        else _write(monkeypatch, run, record, _real, "two")
    )

    assert (code, "sync" in shown) == (0, False)
    assert len(held) == 1
    assert held[0] not in _queue(clone)
    assert _ids(bare)[held[0]] == 1
    assert not (clone.folder / "push.error").exists()


@pytest.mark.parametrize("command", ["ready", "hook"])
def test_a_reader_says_since_when_an_entry_is_not_shared(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    record, clone = ready
    _write(monkeypatch, run, record, _is_lost)
    _fetch(clone)
    (clone.folder / "shared.at").write_text("9999999999\n", encoding="utf-8")
    argv = {"ready": ("ready", LEDGER), "hook": ("hook", "session-start", "--vault", clone.url)}

    code, shown = run(*argv[command])

    assert code == 0
    assert f"not shared since {_since(clone)}: 1 entry, run sync" in shown["sync"]["warning"]


def test_the_engine_prints_the_line_beside_the_ready_list(
    tmp_path: Path,
    run: Run,
    ready: tuple[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    record, clone = ready
    said = [owned_store.share_note(Path.cwd())]
    _write(monkeypatch, run, record, _is_lost)
    said.append(owned_store.share_note(Path.cwd()))
    _fetch(clone)
    said.append(owned_store.share_note(Path.cwd()))

    assert said[:2] == ["", trouble.UNCONFIRMED]
    assert said[2].startswith(f"not shared since {_since(clone)}: 1 entry, run sync")
    assert owned_store.share_note(tmp_path) == ""


def test_the_kept_text_names_the_push_its_seconds_and_the_deadline(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _git(clone.bare, "config", "remote.origin.receivepack", "sleep 20; false")

    code, shown = _write(monkeypatch, run, record, _answers_late)

    assert code == 0
    assert shown["sync"]["note"] == trouble.UNCONFIRMED
    kept = json.loads((clone.folder / "push.error").read_text(encoding="utf-8"))
    assert kept["said"] == (
        "git push did not finish within 0.5 s and was stopped; "
        "that limit comes from the 3 s deadline of the share"
    )


def test_an_error_of_git_warns_before_and_after_a_stopped_push(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _git(clone.bare, "config", "remote.origin.receivepack", "echo no write access >&2; false")

    pushes = (_is_lost, _real, _is_lost)

    shown = [
        _write(monkeypatch, run, record, push, f"write {at}")[1] for at, push in enumerate(pushes)
    ]

    assert ["note" in one["sync"] for one in shown] == [True, False, False]
    assert ["no write access" in one["sync"].get("warning", "") for one in shown] == [
        False,
        True,
        True,
    ]


def _real(args: list[str], cwd: Path, **options: Any) -> str:
    return git_runner.run(args, cwd, **{**options, "timeout": git_runner.DEFAULT_TIMEOUT})


def test_an_entry_of_an_earlier_day_shows_its_date(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _due(clone)
    _write(monkeypatch, run, record, _is_lost)
    _fetch(clone)
    line = {"at": 86_400.0}

    block = trouble.trouble(clone, [line, line], lambda: 4 * 86_400.0)

    assert "not shared since 1970-01-02 00:00 UTC: 2 entries, run sync" in block["warning"]

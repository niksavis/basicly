from __future__ import annotations

import functools
import json
import time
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


def _kept(clone: Any) -> dict[str, Any]:
    path = clone.folder / f"{trouble.STOPPED}.error"
    return json.loads(path.read_text(encoding="utf-8"))


def _fetch(clone: Any) -> None:
    stopped = _kept(clone)["at"]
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
    assert not list(clone.folder.glob("push*.error"))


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
    kept = _kept(clone)
    assert kept["said"] == (
        "git push did not finish within 0.5 s and was stopped; "
        "that limit comes from the 3 s deadline of the share"
    )


def test_an_error_of_git_warns_until_a_later_push_is_stopped(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _git(clone.bare, "config", "remote.origin.receivepack", "echo no write access >&2; false")

    pushes = (_is_lost, _real, _is_lost)

    shown = [
        _write(monkeypatch, run, record, push, f"write {at}")[1] for at, push in enumerate(pushes)
    ]

    assert ["note" in one["sync"] for one in shown] == [True, False, True]
    assert ["no write access" in one["sync"].get("warning", "") for one in shown] == [
        False,
        True,
        False,
    ]
    _fetch(clone)
    assert "git said before it: no write access" in run("ready", LEDGER)[1]["sync"]["warning"]


def _real(args: list[str], cwd: Path, **options: Any) -> str:
    return git_runner.run(args, cwd, **{**options, "timeout": git_runner.DEFAULT_TIMEOUT})


def test_an_entry_of_an_earlier_day_shows_its_date(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _due(clone)
    _write(monkeypatch, run, record, _is_lost)
    _fetch(clone)
    lines = [{"id": name, "at": 86_400.0} for name in _kept(clone)["ids"] * 2]

    block = trouble.trouble(clone, lines, lambda: 4 * 86_400.0)

    assert "not shared since 1970-01-02 00:00 UTC: 2 entries, run sync" in block["warning"]


def test_the_next_share_names_the_lost_entry_when_another_clone_wrote_first(
    bare: Path, run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _write(monkeypatch, run, record, _is_lost)
    since = _since(clone)
    _another_writes(bare)

    code, shown = run("comment", LEDGER, record, "two")

    assert code == 0
    assert f"not shared since {since}: 1 entry, run sync" in shown["sync"]["warning"]
    assert len(_queue(clone)) == 2


def _another_writes(bare: Path) -> None:
    who = ("-c", "user.name=Other", "-c", "user.email=other@example.test")
    tree = _git(bare, "rev-parse", "refs/heads/main^{tree}").strip()
    argv = ("commit-tree", tree, "-p", "refs/heads/main", "-m", "another clone")
    _git(bare, "update-ref", "refs/heads/main", _git(bare, *who, *argv).strip())


def test_a_fetch_that_began_before_the_push_ended_proves_nothing(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _write(monkeypatch, run, record, _is_lost)
    at = _kept(clone)["at"]
    now = [at - 1.0]

    def slow(args: list[str], cwd: Path, **options: Any) -> str:
        said = git_runner.run(args, cwd, **options)
        now[0] += 5.0 if args[0] == "fetch" else 0.0
        return said

    vault_clone.fetch(clone, runner=slow, clock=lambda: now[0])

    assert run("ready", LEDGER)[1]["sync"]["note"] == trouble.UNCONFIRMED


def test_the_time_of_a_fetch_is_kept_only_after_its_entries(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _write(monkeypatch, run, record, _lands)
    before = (clone.folder / "fetched").read_text(encoding="utf-8")

    def breaks(*_args: Any) -> dict[str, object]:
        raise git_runner.GitTimeoutError("stopped")

    with monkeypatch.context() as broken:
        broken.setattr(vault_clone, "_advance", breaks)
        with pytest.raises(git_runner.GitTimeoutError):
            vault_clone.fetch(clone, clock=lambda: 9e9)

    assert (clone.folder / "fetched").read_text(encoding="utf-8") == before


def test_the_missing_entry_stands_before_the_error_of_a_later_fetch(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _write(monkeypatch, run, record, _is_lost)
    _fetch(clone)
    trouble.failed(clone, "fetch", ValueError("no network"), 9e9)

    warning = run("ready", LEDGER)[1]["sync"]["warning"]

    assert warning.startswith(f"not shared since {_since(clone)}: 1 entry, run sync")
    assert "no network" in warning


def test_a_clock_that_moved_back_ends_the_quiet_line(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _write(monkeypatch, run, record, _is_lost)
    at = _kept(clone)["at"]

    [name] = _kept(clone)["ids"]

    block = trouble.trouble(clone, [{"id": name, "at": at}], lambda: at - 3600.0)

    assert "writes not confirmed as shared: 1" in block["warning"]


def _refused(_args: list[str], _cwd: Path, **_options: Any) -> str:
    raise git_runner.GitCommandError("push", 128, "fatal: could not resolve host vault")


def test_a_claim_that_is_refused_keeps_the_open_entry(
    bare: Path, tmp_path: Path, run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _write(monkeypatch, run, record, _is_lost)
    since = _since(clone)
    _another_writes(bare)
    pushes: list[str] = []

    def counted(args: list[str], cwd: Path, **options: Any) -> str:
        pushes.extend(word for word in args if word == "push")
        return git_runner.run(args, cwd, **options)

    share = vault_hooks.vault_share
    plan = share.Plan(
        time.time, urgent=True, deadline_s=20, fresh=True, stop_when=lambda: bool(pushes)
    )
    report = share.share(clone, tmp_path / "state", plan=plan, runner=counted)
    _fetch(clone)

    assert (report["shared"], report["pending"]) == (0, 1)
    assert f"not shared since {since}: 1 entry" in run("ready", LEDGER)[1]["sync"]["warning"]


def test_an_error_of_git_after_a_stopped_push_hides_no_missing_entry(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _write(monkeypatch, run, record, _is_lost)
    since = _since(clone)
    written = _write(monkeypatch, run, record, _refused, "two")[1]["sync"]["warning"]
    _fetch(clone)

    warning = run("ready", LEDGER)[1]["sync"]["warning"]

    assert "could not resolve host" in written
    assert f"not shared since {since}: 1 entry, run sync" in warning
    assert "could not resolve host" in warning


def test_an_entry_of_another_session_is_not_counted_as_sent(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    queue = vault_hooks.vault_queue

    def lands_beside(args: list[str], cwd: Path, **options: Any) -> str:
        origin = queue.Origin("other", False, time.time)
        state = Path(clone.folder).parents[1]
        queue.write(clone, [queue.comment(record, "other session")], state=state, origin=origin)
        return _lands(args, cwd, **options)

    _write(monkeypatch, run, record, lands_beside)
    _fetch(clone)
    shown = run("ready", LEDGER)[1]

    assert len(set(_queue(clone)) - vault_clone.valid_ids(clone)) == 1
    assert "sync" not in shown


@pytest.mark.parametrize("ids", [5, "x", {"a": 1}, [], None])
def test_a_damaged_list_of_entries_counts_by_time(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch, ids: object
) -> None:
    record, clone = ready
    _write(monkeypatch, run, record, _is_lost)
    held = {**_kept(clone), "ids": ids}
    (clone.folder / f"{trouble.STOPPED}.error").write_text(json.dumps(held), encoding="utf-8")

    assert run("ready", LEDGER)[1]["sync"]["note"] == trouble.UNCONFIRMED


def test_an_error_whose_entries_were_shared_later_is_not_named_again(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _write(monkeypatch, run, record, _refused)
    _write(monkeypatch, run, record, _lands, "two")
    _fetch(clone)
    shared = run("ready", LEDGER)[1]
    _write(monkeypatch, run, record, _is_lost, "three")
    _fetch(clone)

    warning = run("ready", LEDGER)[1]["sync"]["warning"]

    assert "sync" not in shared
    assert "1 entry, run sync" in warning
    assert "could not resolve host" not in warning


def test_a_push_that_landed_ends_the_open_entry_before_the_next_fetch(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _write(monkeypatch, run, record, _is_lost)
    _fetch(clone)
    monkeypatch.setattr(vault_clone, "settle", lambda *_args, **_options: {})

    shown = _write(monkeypatch, run, record, _real, "two")[1]

    assert len(_queue(clone)) == 2
    assert "sync" not in shown

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from tests.test_kit_vault_cli_wiring import LEDGER, _environment
from tests.test_kit_vault_first_push import ready
from tests.test_kit_vault_share import bare
from tests.test_kit_vault_trouble import Run, run
from tests.test_kit_vault_unconfirmed import (
    _is_lost,
    _kept,
    _lands,
    _refused,
    _write,
    git_runner,
    trouble,
    vault_clone,
)

if TYPE_CHECKING:
    import pytest

__all__ = ["_environment", "bare", "ready", "run"]


def _older(clone: Any, seconds: float) -> None:
    queue = clone.folder / "queue.jsonl"
    lines = [json.loads(line) for line in queue.read_text(encoding="utf-8").splitlines()]
    aged = [json.dumps({**line, "at": line["at"] - seconds}, sort_keys=True) for line in lines]
    queue.write_text("\n".join(aged) + "\n", encoding="utf-8")


def test_a_stopped_push_with_an_old_entry_gives_the_quiet_line(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _write(monkeypatch, run, record, _is_lost)
    _older(clone, 600.0)

    shown = _write(monkeypatch, run, record, _lands, "two")[1]["sync"]

    assert (shown["note"], shown["queued"]) == (trouble.UNCONFIRMED, 2)
    assert "warning" not in shown


def test_a_push_that_stays_open_for_long_names_its_time_and_the_command(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _write(monkeypatch, run, record, _lands)
    (clone.folder / "fetched").write_text("0\n", encoding="utf-8")
    [name] = _kept(clone)["ids"]
    at = _kept(clone)["at"]

    block = trouble.trouble(clone, [{"id": name, "at": at}], lambda: at + 600.0)

    assert "warning" not in block
    assert block["note"].startswith("a push to the vault is not confirmed since ")
    assert block["note"].endswith(": 1 entry, run sync to check")


def test_an_error_of_git_is_told_in_the_words_of_git_only(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, _clone = ready

    warning = _write(monkeypatch, run, record, _refused)[1]["sync"]["warning"]

    assert "git said: fatal: could not resolve host vault; writes not confirmed" in warning
    assert "limit" not in warning


def test_a_new_error_does_not_take_the_first_time_of_a_settled_one(
    ready: tuple[str, Any],
) -> None:
    _record, clone = ready
    error = ValueError("no access")
    trouble.failed(clone, "push", error, 100.0, trouble.Sent("", ("a",)))
    trouble.failed(clone, "push", error, 200.0, trouble.Sent("", ("a", "b")))
    longer = json.loads((clone.folder / "push.error").read_text(encoding="utf-8"))["first"]
    trouble.failed(clone, "push", error, 900.0, trouble.Sent("", ("c",)))

    fresh = json.loads((clone.folder / "push.error").read_text(encoding="utf-8"))["first"]

    assert (longer, fresh) == (100.0, 900.0)


def test_a_push_that_is_stopped_again_and_again_warns_after_5_minutes(
    ready: tuple[str, Any],
) -> None:
    _record, clone = ready
    late = git_runner.GitTimeoutError("stopped")
    start = 9e8
    lines: list[dict] = []
    shown = []

    for at in (start, start + 200.0, start + 400.0):
        lines.append({"id": f"e{at:.0f}", "at": at})
        sent = trouble.Sent("", tuple(line["id"] for line in lines))
        trouble.failed(clone, "push", late, at, sent)
        shown.append(trouble.trouble(clone, lines, lambda at=at: at, 0.0))

    assert ["note" in one for one in shown] == [True, True, False]
    assert "writes not confirmed as shared: 3, the oldest is 6 min old" in shown[2]["warning"]


def test_an_entry_that_a_fetch_did_not_find_warns_again_after_the_next_stop(
    ready: tuple[str, Any],
) -> None:
    _record, clone = ready
    late = git_runner.GitTimeoutError("stopped")
    lines = [{"id": "a", "at": 9e8}]
    trouble.failed(clone, "push", late, 9e8, trouble.Sent("", ("a",)))
    found = trouble.trouble(clone, lines, lambda: 9e8 + 60.0, 9e8 + 30.0)
    trouble.failed(clone, "push", late, 9e8 + 7200.0, trouble.Sent("", ("a", "b")))

    again = trouble.trouble(clone, [*lines, {"id": "b", "at": 9e8}], lambda: 9e8 + 7201.0, 0.0)

    assert "not shared since" in found["warning"]
    assert "writes not confirmed as shared: 2" in again["warning"]


def test_a_fetch_that_ends_during_the_read_gives_no_false_alarm(
    run: Run, ready: tuple[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    record, clone = ready
    _write(monkeypatch, run, record, _lands)
    stopped = _kept(clone)["at"]
    real = vault_clone.valid_ids

    def fetch_behind(one: Any) -> set[str]:
        before = real(one)
        assert vault_clone.fetch(clone, clock=lambda: stopped + 1.0)["fetched"]
        return before

    with monkeypatch.context() as racing:
        racing.setattr(vault_clone, "valid_ids", fetch_behind)
        during = run("ready", LEDGER)[1]
    after = run("ready", LEDGER)[1]

    assert during["sync"]["note"] == trouble.UNCONFIRMED
    assert "sync" not in after

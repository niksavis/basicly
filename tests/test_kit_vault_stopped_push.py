from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from tests.test_kit_vault_cli_wiring import _environment
from tests.test_kit_vault_first_push import ready
from tests.test_kit_vault_share import bare
from tests.test_kit_vault_trouble import Run, run
from tests.test_kit_vault_unconfirmed import _is_lost, _kept, _lands, _refused, _write, trouble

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
    assert block["note"].endswith(": 1 entry; run sync to check")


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

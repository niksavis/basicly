from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_checked import (
    TASKS,
    _changed,
    _claim,
    _during,
    _events,
    _in_place,
    _new_process,
    _no_answer_of_an_earlier_test,
    _read_all,
    _starts,
    _stored,
    vault_clone,
    vault_record,
)
from tests.test_kit_vault_claim import _machine, bare, git_runner, vault_claim

__all__ = ["_no_answer_of_an_earlier_test", "bare"]


def test_a_file_that_was_built_again_is_checked_from_its_start(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    _read_all(clone)

    vault_clone.rebuild(clone, git_runner.run, 30.0)

    assert json.loads(_stored(clone).read_text(encoding="utf-8"))["formed"] == 0
    starts = _starts(monkeypatch)
    _read_all(clone)
    assert starts == [0]


@pytest.mark.parametrize("place", ["before the claim reads", "before its form check"])
def test_damage_after_a_rebuild_during_a_claim_is_reported(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, place: str
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    if place == "before the claim reads":
        _read_all(clone)
    name = {"before the claim reads": "_good", "before its form check": "_check"}[place]
    if name == "_good":
        stored = vault_record._stored

        def late(given: Any) -> Any:
            found = stored(given)
            monkeypatch.setattr(vault_record, "_stored", stored)
            vault_clone.rebuild(clone, git_runner.run, 30.0)
            return found

        monkeypatch.setattr(vault_record, "_stored", late)
    else:
        _during(
            monkeypatch,
            (vault_record, name),
            lambda: vault_clone.rebuild(clone, git_runner.run, 30.0),
        )
    _read_all(clone)
    _in_place(_events(clone), _changed(_events(clone).read_bytes()))

    refused = _claim(clone, state, TASKS[0], "s2")

    assert refused["exit"] == vault_claim.FIX
    assert "fsck --repair" in refused["fix"]


@pytest.mark.parametrize("name", ["start_checks", "_publish_text"])
def test_damage_after_a_claim_during_a_rebuild_is_reported(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    owner = vault_clone.vault_shapes if name == "start_checks" else vault_clone.events
    _during(monkeypatch, (owner, name), lambda: _read_all(clone))
    vault_clone.rebuild(clone, git_runner.run, 30.0)
    _in_place(_events(clone), _changed(_events(clone).read_bytes()))

    assert _claim(clone, state, TASKS[0], "s2")["exit"] == vault_claim.FIX


def test_damage_after_a_claim_that_follows_the_result_of_a_rebuild_is_reported(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    start, reads = vault_clone.vault_shapes.start_checks, []

    def with_a_claim(folder: Path, raw: bytes, publish: Any) -> None:
        def then_a_claim(path: Path, text: str) -> None:
            publish(path, text)
            _new_process()
            _read_all(clone)
            reads.append(path)

        start(folder, raw, then_a_claim)

    monkeypatch.setattr(vault_clone.vault_shapes, "start_checks", with_a_claim)
    vault_clone.rebuild(clone, git_runner.run, 30.0)
    assert len(reads) == 1
    _in_place(_events(clone), _changed(_events(clone).read_bytes()))

    assert _claim(clone, state, TASKS[0], "s2")["exit"] == vault_claim.FIX


def test_a_read_that_starts_on_a_replaced_file_stores_the_whole_new_file(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    file = vault_record._file

    def then_a_rebuild(given: Any) -> int:
        found = file(given)
        monkeypatch.setattr(vault_record, "_file", file)
        vault_clone.rebuild(clone, git_runner.run, 30.0)
        _claim(clone, state, TASKS[1])
        for path in vault_clone.vault_shapes.checks(clone.folder):
            path.unlink()
        _new_process()
        return found

    monkeypatch.setattr(vault_record, "_file", then_a_rebuild)
    _read_all(clone)

    held = json.loads(_stored(clone).read_text(encoding="utf-8"))
    assert held["size"] == _events(clone).stat().st_size


def test_a_file_that_is_built_again_during_a_read_is_no_damage(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    _read_all(clone)
    read = vault_record._stored
    turns: list[Any] = []

    def older(held: Any) -> Any:
        turns.append(read(held))
        gone = vault_record._Part(1, 1, "0" * 64)
        return {"gone": gone} if len(turns) == 1 else turns[-1]

    monkeypatch.setattr(vault_record, "_stored", older)

    _read_all(clone)
    assert len(turns) == 2

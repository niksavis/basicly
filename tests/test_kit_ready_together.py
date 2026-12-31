from __future__ import annotations

import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_share import _machine
from tests.test_kit_vault_view import WANT, _carry, _load, _push, _record, bare, vault_view

ready_store = vault_view.ready_store
vault_pending = _load("basicly_tracker_kit_vault_pending", "vault_pending.py")
MANY = 6
__all__ = ["bare"]


def _together(call: Callable[[], Any]) -> list[Any]:
    gate = threading.Barrier(MANY)

    def one(_number: int) -> Any:
        gate.wait()
        return call()

    with ThreadPoolExecutor(max_workers=MANY) as pool:
        return list(pool.map(one, range(MANY)))


def _counted(monkeypatch: pytest.MonkeyPatch, module: Any, name: str) -> list[int]:
    made: list[int] = []
    plain = getattr(module, name)

    def slow(*given: Any, **more: Any) -> Any:
        made.append(1)
        time.sleep(0.2)
        return plain(*given, **more)

    monkeypatch.setattr(module, name, slow)
    return made


@pytest.mark.parametrize("module, name", [(vault_view, "_build"), (vault_pending, "_whole")])
def test_readers_at_once_after_a_change_build_the_list_one_time(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, module: Any, name: str
) -> None:
    _push(tmp_path, bare, "m1", _carry(_record("acme-a1")))
    clone, _state = _machine(tmp_path, bare, "reader")
    vault_view.sync(clone, clock=time.time)
    made = _counted(monkeypatch, module, name)

    folders = _together(lambda: module.present(clone, WANT, clock=time.time))

    assert len(set(folders)) == 1
    assert made == [1]


def _answers(tmp_path: Path, asked: Callable[[int], object]) -> tuple[list[Any], list[int]]:
    (tmp_path / "view.key").write_text("one", encoding="utf-8")
    made: list[int] = []
    numbers = iter(range(MANY))

    def compute() -> dict[str, Any]:
        made.append(1)
        time.sleep(0.2)
        return {"ready": []}

    def call() -> Any:
        return ready_store.stored(tmp_path, "view.key", asked(next(numbers)), compute)

    return _together(call), made


def test_readers_at_once_work_out_one_answer_one_time(tmp_path: Path) -> None:
    found, made = _answers(tmp_path, lambda _number: ["ready"])

    assert found == [{"ready": []}] * MANY
    assert made == [1]


def test_a_reader_answers_when_the_turn_of_another_does_not_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ready_store, "WAIT_S", 0.05)

    found, made = _answers(tmp_path, lambda _number: ["ready"])

    assert found == [{"ready": []}] * MANY
    assert len(made) > 1


def test_a_failed_answer_frees_the_turn(tmp_path: Path) -> None:
    (tmp_path / "view.key").write_text("one", encoding="utf-8")

    def breaks() -> dict[str, Any]:
        raise ValueError("broken")

    with pytest.raises(ValueError, match="broken"):
        ready_store.stored(tmp_path, "view.key", ["ready"], breaks)

    begun = time.monotonic()
    assert ready_store.stored(tmp_path, "view.key", ["ready"], lambda: {"ready": [1]}) == {
        "ready": [1]
    }
    assert time.monotonic() - begun < ready_store.WAIT_S / 2

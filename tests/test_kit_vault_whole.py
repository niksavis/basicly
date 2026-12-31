from __future__ import annotations

import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests import vault_write_cases as holds
from tests.test_kit_vault_share import _share, bare

__all__ = ["bare"]
_environment = holds.base._environment
vault_pending = holds.vault_slice.vault_pending
CLOCKS = {"a file that changed a moment ago": lambda: holds.NOW, "a settled file": None}


@pytest.fixture(autouse=True)
def _whole_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(holds.vault_slice, "cut", lambda *_given: False)


@pytest.fixture(params=CLOCKS)
def settled(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> bool:
    clock = CLOCKS[request.param]
    context = holds.vault_write.WriteContext(None, clock or (lambda: time.time() + 5))
    monkeypatch.setattr(holds, "FIXED", context)
    return clock is None


def _move(shop: holds.Shop, name: str, parent: str) -> list:
    return holds.commands.reparent(shop.repo.ledger, shop[name], shop[parent], context=holds.FIXED)


BESIDE: dict[str, tuple[Callable[[holds.Shop], object], Callable[[holds.Shop], object], str]] = {
    "a circle of parents": (
        lambda shop: _move(shop, "bare", "story"),
        lambda shop: _move(shop, "story", "bare"),
        "cycle",
    ),
    "one outside reference for two records": (
        lambda shop: holds._update(shop, "bare", fields={"external_ref": "gh-1"}),
        lambda shop: holds._update(shop, "story", fields={"external_ref": "gh-1"}),
        "gh-1",
    ),
    "a link taken away twice": (holds.SHORT["unlink"], holds.SHORT["unlink"], "no "),
}


def _landing_beside(
    monkeypatch: pytest.MonkeyPatch, shop: holds.Shop, other: Callable[[holds.Shop], object]
) -> list[int]:
    present, queued = vault_pending.present, []

    def and_another_write(*given: Any, **options: Any) -> Path:
        view = present(*given, **options)
        monkeypatch.setattr(vault_pending, "present", present)
        other(shop)
        queued.append(len(holds.base._queued(shop.repo)))
        return view

    monkeypatch.setattr(vault_pending, "present", and_another_write)
    return queued


@pytest.mark.usefixtures("settled")
@pytest.mark.parametrize("name", BESIDE)
def test_a_whole_read_refuses_what_a_write_beside_it_made_wrong(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    shop = holds.shop(tmp_path, bare)
    holds._dep(shop, "story", "chain-1", "parent-child")
    holds._dep(shop, "bare", "chain-2", "parent-child")
    other, call, said = BESIDE[name]
    queued = _landing_beside(monkeypatch, shop, other)

    with pytest.raises(
        (holds.commands.TrackerCommandError, holds.events.LedgerError, ValueError), match=said
    ):
        call(shop)

    assert queued == [len(holds.base._queued(shop.repo))]


@pytest.mark.usefixtures("settled")
def test_a_whole_read_numbers_its_event_after_a_write_beside_it(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop = holds.shop(tmp_path, bare)
    _landing_beside(monkeypatch, shop, holds.SHORT["update"])

    holds.SHORT["name an outside reference"](shop)

    first, second = (line["ledger"]["seq"] for line in holds.base._queued(shop.repo))
    assert second == first + 1


def _target(shop: holds.Shop) -> Any:
    return holds.vault_write.target_of(shop.repo.ledger, os.environ, time.time)


@pytest.mark.usefixtures("settled")
def test_a_whole_read_sees_a_write_beside_it_that_is_already_shared(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop, numbers = holds.shop(tmp_path, bare), []

    def shared(shop: holds.Shop) -> None:
        holds.SHORT["update"](shop)
        numbers.append(holds.base._queued(shop.repo)[-1]["ledger"]["seq"])
        _share(_target(shop).clone, _target(shop).state)

    left = _landing_beside(monkeypatch, shop, shared)
    holds.SHORT["name an outside reference"](shop)

    assert left == [0]
    assert [line["ledger"]["seq"] for line in holds.base._queued(shop.repo)] == [numbers[0] + 1]


def test_a_whole_read_reads_a_settled_file_no_second_time_under_the_lock(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, settled: bool
) -> None:
    shop, reads, read_bytes = holds.shop(tmp_path, bare), [], Path.read_bytes
    shared = holds.vault_slice.vault_view.vault_clone.EVENTS_NAME

    def counted(path: Path) -> bytes:
        reads.append(path.name)
        return read_bytes(path)

    _landing_beside(
        monkeypatch, shop, lambda _shop: monkeypatch.setattr(Path, "read_bytes", counted)
    )
    holds.SHORT["name an outside reference"](shop)

    assert vault_pending.vault_queue.QUEUE_NAME in reads
    assert (shared in reads) is not settled


@pytest.mark.parametrize("when", ["before", "after"])
@pytest.mark.usefixtures("settled")
def test_a_push_that_ends_during_the_check_of_the_files_hides_no_write(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, when: str
) -> None:
    shop, pushed = holds.shop(tmp_path, bare), []
    seen = vault_pending.vault_seen
    recall = seen.recall

    def beside(shop: holds.Shop) -> None:
        holds._update(shop, "bare", fields={"external_ref": "gh-1"})
        monkeypatch.setattr(seen, "recall", and_a_push)

    def push() -> None:
        _share(_target(shop).clone, _target(shop).state)
        pushed.append(len(holds.base._queued(shop.repo)))

    def and_a_push(path: Path, name: str) -> Any:
        if name != vault_pending.DIGEST or pushed:
            return recall(path, name)
        if when == "before":
            push()
        found = recall(path, name)
        if when == "after":
            push()
        return found

    _landing_beside(monkeypatch, shop, beside)

    with pytest.raises((holds.events.LedgerError, ValueError), match="gh-1"):
        holds._update(shop, "story", fields={"external_ref": "gh-1"})

    assert pushed == [0]

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests import test_kit_vault_hold as holds
from tests.test_kit_vault_share import bare

__all__ = ["bare"]
_environment = holds._environment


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
    "a link taken away twice": (holds.WHOLE["unlink"], holds.WHOLE["unlink"], "no "),
}


def _landing_beside(
    monkeypatch: pytest.MonkeyPatch, shop: holds.Shop, other: Callable[[holds.Shop], object]
) -> list[int]:
    present, queued = holds.vault_pending.present, []

    def and_another_write(*given: Any, **options: Any) -> Path:
        view = present(*given, **options)
        monkeypatch.setattr(holds.vault_pending, "present", present)
        other(shop)
        queued.append(len(holds.base._queued(shop.repo)))
        return view

    monkeypatch.setattr(holds.vault_pending, "present", and_another_write)
    return queued


@pytest.mark.parametrize("name", BESIDE)
def test_a_whole_read_refuses_what_a_write_beside_it_made_wrong(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    shop = holds._shop(tmp_path, bare)
    holds._dep(shop, "story", "chain-1", "parent-child")
    holds._dep(shop, "bare", "chain-2", "parent-child")
    other, call, said = BESIDE[name]
    queued = _landing_beside(monkeypatch, shop, other)

    with pytest.raises(
        (holds.commands.TrackerCommandError, holds.events.LedgerError, ValueError), match=said
    ):
        call(shop)

    assert queued == [len(holds.base._queued(shop.repo))]


def test_a_whole_read_numbers_its_event_after_a_write_beside_it(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop = holds._shop(tmp_path, bare)
    _landing_beside(monkeypatch, shop, holds.SHORT["update"])

    holds.WHOLE["name an outside reference"](shop)

    first, second = (line["ledger"]["seq"] for line in holds.base._queued(shop.repo))
    assert second == first + 1

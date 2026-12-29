from __future__ import annotations

import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests import test_kit_vault_slice as slices
from tests import test_kit_vault_write as base
from tests import vault_write_cases as cases
from tests.test_kit_vault_share import _share, bare
from tests.test_kit_vault_view import _carry, _ev, _record

__all__ = ["bare"]
commands, events = cases.commands, cases.events
vault_slice, vault_view = cases.vault_slice, cases.vault_slice.vault_view
Shop = cases.Shop
_environment = base._environment
REFUSED = (ValueError, commands.TrackerCommandError, events.LedgerError)
STARTS = ("start", "start a child")
SLOW = (
    "start",
    "start a child",
    "retype",
    "name an outside reference",
    "create with an outside reference",
    "supersede",
    "unlink",
    "move",
    "delete",
)


def _claimed_shop(tmp_path: Path, bare: Path, patch: pytest.MonkeyPatch) -> Shop:
    shop = cases.shop(tmp_path, bare)
    cases.holds_every_claim(shop, patch)
    return shop


def _field(record: str, name: str, value: str) -> dict[str, object]:
    return _ev(record, "field", {"name": name, "value": value}, 9)


def _link(record: str, target: str, *, kind: str = "edge", of: str = "parent-child") -> Any:
    return _ev(record, kind, {"from": record, "to": target, "type": of}, 9)


def _gone(record: str) -> dict[str, object]:
    return _ev(record, "tombstone", {}, 9)


def _between(
    shop: Shop, patch: pytest.MonkeyPatch, line: dict[str, object], *, share: bool
) -> None:
    ahead, repo = vault_slice.ahead, shop.repo

    def and_another_write(*given: Any) -> bool:
        read = ahead(*given)
        slices._queue(repo.clone, repo.state, _carry([line]))
        if share:
            _share(repo.clone, repo.state)
        return read

    patch.setattr(vault_slice, "ahead", and_another_write)


def _states(shop: Shop) -> Any:
    target = commands.vault_write.target_of(shop.repo.ledger, os.environ, time.time)
    view = commands.vault_write.view_of(target, shop.repo.ledger)
    return events.fold(events.read_events(view)[0]).records


RACES: dict[str, tuple[Callable[[Shop], dict[str, object]], str]] = {
    "start": (lambda shop: _gone(shop["planned"]), "holds no record"),
    "start a child": (lambda shop: _gone(shop["ready child"]), "holds no record"),
    "retype": (lambda shop: _gone(shop["story"]), "holds no record"),
    "name an outside reference": (
        lambda shop: _field(shop["chain-1"], "external_ref", "gh-1"),
        "already holds",
    ),
    "create with an outside reference": (
        lambda shop: _field(shop["chain-1"], "external_ref", "gh-1"),
        "already holds",
    ),
    "supersede": (lambda shop: _gone(shop["story"]), "supersede"),
    "unlink": (
        lambda shop: _link(shop["chain-1"], shop["chain-2"], kind="edge_retracted", of="blocks"),
        "no .*edge",
    ),
    "move": (lambda shop: _link(shop["story"], shop["leaf"]), "cycle|circle"),
    "delete": (lambda shop: _gone(shop["bare"]), "holds no record"),
}


@pytest.mark.parametrize("share", [False, True])
@pytest.mark.parametrize("name", SLOW)
def test_a_slow_write_refuses_what_another_write_made_wrong_between_its_read_and_its_lock(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, name: str, share: bool
) -> None:
    shop = _claimed_shop(tmp_path, bare, monkeypatch)
    line, said = RACES[name]
    with monkeypatch.context() as local:
        _between(shop, local, line(shop), share=share)
        with pytest.raises(REFUSED, match=f"(?i){said}"):
            cases.SHORT[name](shop)


@pytest.mark.parametrize("name", [name for name in SLOW if name != "delete"])
def test_a_slow_write_keeps_the_change_of_a_write_that_landed_before_its_lock(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    shop = _claimed_shop(tmp_path, bare, monkeypatch)
    named = {"supersede": "chain-3", "start": "planned", "start a child": "ready child"}
    record = shop[named.get(name, "story")]
    field, value = ("external_ref", "gh-5") if name in STARTS else ("title", "of another writer")
    before = len(_states(shop))
    with monkeypatch.context() as local:
        _between(shop, local, _field(record, field, value), share=False)
        written = cases.SHORT[name](shop)

    states = _states(shop)
    assert written
    assert states[record].fields[field] == value
    assert len(states) == before + (name == "create with an outside reference")
    if name in STARTS:
        assert states[record].status == "in_progress"
    if name == "name an outside reference":
        assert states[record].fields["external_ref"] == "gh-1"


@pytest.mark.parametrize("name", SLOW)
def test_a_slow_write_never_builds_the_whole_view(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    shop = _claimed_shop(tmp_path, bare, monkeypatch)

    def refused(*_given: object, **_options: object) -> None:
        raise AssertionError("this write read the whole store")

    monkeypatch.setattr(vault_slice.vault_pending, "present", refused)
    monkeypatch.setattr(commands.vault_write.vault_pending, "present", refused)
    monkeypatch.setattr(vault_view.vault_clone, "valid_events", refused)

    assert cases.SHORT[name](shop)


def _real_claim(tmp_path: Path, bare: Path) -> tuple[Shop, Any]:
    shop, context = cases.shop(tmp_path, bare), base.CONTEXT
    commands.claim(shop.repo.ledger, shop["planned"], "someone", context=context)
    base._share(shop.repo)
    shared = shop.repo.clone.folder / vault_view.vault_clone.EVENTS_NAME
    os.utime(shared, (time.time() - 9, time.time() - 9))
    return shop, context


def _start(shop: Shop, context: Any) -> list:
    return commands.update(shop.repo.ledger, shop["planned"], status="in_progress", context=context)


def test_a_start_reads_the_shared_claims_before_its_lock_and_not_under_it(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop, context = _real_claim(tmp_path, bare)
    view = vault_slice.vault_lists.folder(
        shop.repo.clone.folder, vault_slice.vault_lists.PENDING, "acme"
    )
    lock, judge = events.LedgerLock, commands.vault_write.vault_claim.vault_record.vault_judge
    lines, seen = judge.lines, []

    def locked(*given: Any, **options: Any) -> Any:
        seen.append("lock" if given[0] == view else "other lock")
        return lock(*given, **options)

    def read(*given: Any, **options: Any) -> Any:
        seen.append("claims")
        return lines(*given, **options)

    monkeypatch.setattr(events, "LedgerLock", locked)
    monkeypatch.setattr(judge, "lines", read)

    assert _start(shop, context)
    assert seen.count("claims") == 1
    assert "lock" in seen[seen.index("claims") :]


def test_a_start_refuses_when_its_claim_ended_after_it_read_the_claims(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop, context = _real_claim(tmp_path, bare)
    claims = commands.vault_write.vault_claim
    holder, seen = claims.holder, []

    def and_the_claim_ends(*given: Any, **options: Any) -> Any:
        found = holder(*given, **options)
        if not seen:
            seen.append(found)
            commands.unassign(shop.repo.ledger, shop["planned"], "someone", context=context)
            base._share(shop.repo)
        return found

    monkeypatch.setattr(claims, "holder", and_the_claim_ends)

    with pytest.raises(REFUSED, match="canonical vault claim"):
        _start(shop, context)
    assert seen[0] is not None
    assert _states(shop)[shop["planned"]].status != "in_progress"


@pytest.mark.parametrize("name", ["start a parent", "name an odd reference"])
def test_a_write_on_the_whole_read_waits_for_the_lock_as_long_as_the_others(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    shop = _claimed_shop(tmp_path, bare, monkeypatch)
    waits, lock = [], events.LedgerLock
    clone = shop.repo.clone.folder
    view = vault_slice.vault_lists.folder(clone, vault_slice.vault_lists.PENDING, "acme")

    def noting(*given: Any, **options: Any) -> Any:
        if given[0] == view:
            waits.append(options.get("timeout_s"))
        return lock(*given, **options)

    monkeypatch.setattr(events, "LedgerLock", noting)

    assert cases.WHOLE[name](shop)
    assert vault_view.VIEW_LOCK_WAIT_S in waits
    assert max(waits, key=lambda wait: wait or 0) == vault_view.VIEW_LOCK_WAIT_S


def _family(tmp_path: Path, bare: Path) -> Any:
    lines = [
        *slices.FAMILY,
        *_record("acme-f6"),
        _field("acme-f6", "external_ref", "gh-1"),
    ]
    return slices._seed(tmp_path, bare, _carry(lines))[0]


def test_a_reference_brings_the_record_that_holds_it_and_no_other(
    tmp_path: Path, bare: Path
) -> None:
    clone = _family(tmp_path, bare)
    for text, more in (("gh-1", {"acme-f6"}), ("gh-", set()), ("gh-11", set())):
        needs = slices.Needs(("acme-b2",), texts=(text,))
        folder = slices._short(tmp_path, clone, needs)
        held = events.fold(events.read_events(folder)[0]).records
        assert set(held) == {"acme-b2", "acme-c3", "acme-e5", *more}, text


def test_a_second_reference_in_one_process_is_read_again(tmp_path: Path, bare: Path) -> None:
    clone = _family(tmp_path, bare)
    slices._short(tmp_path, clone, slices.Needs(("acme-b2",)))
    folder = slices._short(tmp_path, clone, slices.Needs(("acme-b2",), texts=("gh-1",)))

    assert slices._state(folder, "acme-f6").fields["external_ref"] == "gh-1"


@pytest.mark.parametrize(("record", "short"), [("acme-c3", True), ("acme-a1", False)])
def test_a_record_with_children_is_left_to_the_whole_read(
    tmp_path: Path, bare: Path, record: str, short: bool
) -> None:
    clone = _family(tmp_path, bare)
    needs = slices.Needs((record,), around=True, walk=("parent-child", record), leaf=True)

    assert (slices._cut(tmp_path, clone, needs) is not None) is short

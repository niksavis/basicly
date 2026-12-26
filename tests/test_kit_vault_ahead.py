from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any

import pytest

from tests import test_kit_vault_slice as slices
from tests.test_kit_vault_share import bare

if TYPE_CHECKING:
    from pathlib import Path

__all__ = ["bare"]
vault_slice = slices.vault_slice
vault_view = slices.vault_view
Needs = slices.Needs
_environment = slices._environment
_nothing_proved = slices._nothing_proved


def _counted(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    reads: list[int] = []
    blocks = vault_slice._Store.blocks

    def counted(store: Any) -> Any:
        reads.append(store.known)
        return blocks(store)

    monkeypatch.setattr(vault_slice._Store, "blocks", counted)
    return reads


def test_a_file_that_did_not_change_is_read_once_and_a_changed_one_again(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = slices._seed(tmp_path, bare, slices._carry(slices.FAMILY))
    needs = Needs(("acme-a1",), around=True, names=True)
    reads = _counted(monkeypatch)
    assert vault_slice.ahead(clone, slices.WANT, needs)
    first = len(reads)

    slices._queue(clone, state, slices._status("acme-a1", "blocked", 4))
    slices._short(tmp_path, clone, needs)
    slices._short(tmp_path, clone, Needs(("acme-a1",)))
    assert len(reads) == first

    slices._share(clone, state)
    slices._short(tmp_path, clone, needs)
    assert len(reads) == first + 1
    log = clone.folder / vault_view.vault_clone.EVENTS_NAME
    log.write_bytes(log.read_bytes())
    slices._short(tmp_path, clone, needs)
    assert len(reads) == first + 2


def test_a_read_for_more_than_the_first_one_held_reads_the_file_again(
    tmp_path: Path, bare: Path
) -> None:
    clone, _state = slices._seed(
        tmp_path, bare, slices._carry([*slices.FAMILY, *slices._record("acme-z9")])
    )
    asked = [
        Needs(("acme-b2",)),
        Needs(("acme-b2",), around=True),
        Needs(("acme-z9",), around=True),
        Needs(("acme-a1", "acme-z9"), names=True),
    ]
    for needs in asked:
        later = slices._short(tmp_path, clone, needs)
        slices._nothing_known()
        fresh = slices._short(tmp_path, clone, needs)
        held = {line["record"] for line in slices._lines(fresh)}
        assert held <= {line["record"] for line in slices._lines(later)}
        assert vault_slice.names(later) == vault_slice.names(fresh)


def test_a_file_that_changed_a_moment_ago_is_read_again(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, _state = slices._seed(tmp_path, bare, slices._carry(slices.FAMILY))
    os.utime(clone.folder / vault_view.vault_clone.EVENTS_NAME)
    monkeypatch.setattr(vault_slice, "SETTLED_NS", 3_600_000_000_000)
    reads = _counted(monkeypatch)
    needs = Needs(("acme-a1",))

    assert vault_slice.ahead(clone, slices.WANT, needs)
    first = len(reads)
    slices._short(tmp_path, clone, needs)

    assert len(reads) == first + 1


@pytest.mark.parametrize("replaced", [False, True])
def test_a_file_with_other_text_of_the_same_length_and_time_is_not_trusted(
    tmp_path: Path, bare: Path, replaced: bool
) -> None:
    clone, _state = slices._seed(tmp_path, bare, slices._carry(slices.FAMILY))
    needs = Needs(("acme-a1",))
    log = clone.folder / vault_view.vault_clone.EVENTS_NAME
    before = log.stat()
    assert vault_slice.ahead(clone, slices.WANT, needs)
    assert slices._cut(tmp_path, clone, needs)

    target = log.with_name("other") if replaced else log
    target.write_bytes(log.read_bytes().replace(b"acme-b2", b"acme-b9"))
    os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns))
    if replaced:
        target.replace(log)

    assert log.stat().st_size == before.st_size
    assert slices._cut(tmp_path, clone, needs) is None

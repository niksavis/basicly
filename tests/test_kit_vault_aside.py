from __future__ import annotations

import errno
import itertools
import os
import shutil
import time
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_lists import _append, _clone, _log_of, bare, vault_pending, vault_view
from tests.test_kit_vault_view import WANT

__all__ = ["bare"]


@pytest.mark.parametrize(
    "cause",
    [
        *itertools.product((errno.ENOSPC, errno.EROFS, errno.EACCES), ("folder", "list", "marker")),
        (errno.EDQUOT, "list"),
        (errno.EPERM, "folder"),
    ],
    ids=lambda cause: f"{cause[1]}-{errno.errorcode[cause[0]]}",
)
def test_a_list_that_cannot_be_stored_still_gives_the_answer_of_the_log(
    tmp_path: Path,
    bare: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    cause: tuple[int, str],
) -> None:
    code, fails = cause
    clone = _clone(tmp_path, bare, "acme-a1", "acme-b2")
    right = _log_of(vault_pending.present(clone, WANT, clock=time.time))
    for folder in clone.folder.glob("pending-*"):
        shutil.rmtree(folder)
    capsys.readouterr()
    share = vault_view.vault_clone
    real, private = share.durable, share.private
    names = {"list": vault_pending.events.INITIAL_LOG_NAME, "marker": vault_pending.KEY_NAME}

    def durable(path: Path, text: str, **options: Any) -> None:
        if path.is_relative_to(clone.folder) and names.get(fails) in {None, path.name}:
            raise OSError(code, os.strerror(code), str(path))
        real(path, text, **options)

    def folder_of(path: Path) -> None:
        if fails == "folder" and path.is_relative_to(clone.folder):
            raise OSError(code, os.strerror(code), str(path))
        private(path)

    monkeypatch.setattr(share, "durable", durable)
    monkeypatch.setattr(share, "private", folder_of)

    aside = vault_pending.present(clone, WANT, clock=time.time)
    said = capsys.readouterr().err

    assert not aside.is_relative_to(clone.folder)
    assert _log_of(aside) == right
    assert said.count("\n") == 1
    assert os.strerror(code) in said
    assert str(tmp_path) not in said
    assert vault_pending.present(clone, WANT, clock=time.time) == aside

    monkeypatch.setattr(share, "durable", real)
    monkeypatch.setattr(share, "private", private)
    back = vault_pending.present(clone, WANT, clock=time.time)
    assert back.is_relative_to(clone.folder)
    assert _log_of(back) == right


def test_the_list_beside_the_vault_shows_a_new_line_of_the_log(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone = _clone(tmp_path, bare, "acme-a1")

    def refused(path: Path) -> None:
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC), str(path))

    vault_pending.present(clone, WANT, clock=time.time)
    monkeypatch.setattr(vault_view.vault_clone, "private", refused)
    first = _log_of(vault_pending.present(clone, WANT, clock=time.time))
    _append(clone, "acme-late")
    second = _log_of(vault_pending.present(clone, WANT, clock=time.time))

    assert b"acme-late" not in first
    assert b"acme-late" in second


def test_an_unreadable_log_stays_an_error(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone = _clone(tmp_path, bare, "acme-a1")
    vault_pending.present(clone, WANT, clock=time.time)

    def refused(_path: Path) -> bytes:
        raise PermissionError(errno.EACCES, os.strerror(errno.EACCES))

    monkeypatch.setattr(vault_pending, "_bytes", refused)
    with pytest.raises(PermissionError):
        vault_pending.present(clone, WANT, clock=time.time)


@pytest.mark.parametrize(
    ("code", "fetched"), [(errno.EIO, True), (errno.ENOSPC, False)], ids=["broken disk", "no vault"]
)
def test_a_broken_disk_and_a_vault_that_was_never_read_stay_an_error(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, code: int, fetched: bool
) -> None:
    clone = _clone(tmp_path, bare, "acme-a1")
    vault_pending.present(clone, WANT, clock=time.time)
    if not fetched:
        (clone.folder / vault_view.vault_clone.COVERS_NAME).unlink()

    def refused(path: Path) -> None:
        raise OSError(code, os.strerror(code), str(path))

    monkeypatch.setattr(vault_view.vault_clone, "private", refused)

    with pytest.raises(OSError, match=os.strerror(code)):
        vault_pending.present(clone, WANT, clock=time.time)

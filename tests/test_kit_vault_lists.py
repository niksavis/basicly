from __future__ import annotations

import errno
import itertools
import json
import os
import shutil
import time
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_view import WANT, _carry, _load, _machine, _push, _record, bare

vault_pending = _load("basicly_tracker_kit_vault_pending", "vault_pending.py")
vault_view = vault_pending.vault_view
vault_lists = vault_pending.vault_lists
ready_store = vault_view.ready_store
__all__ = ["bare"]
DAY = 24 * 3600


class Kits:
    def __init__(self, folder: Path, patch: pytest.MonkeyPatch) -> None:
        self.folder, self.patch = folder, patch

    def copy(self, name: str, changed: str = "", old: str = "", new: str = "\n") -> str:
        kit = self.folder / name
        shutil.copytree(
            Path(str(vault_pending.__file__)).parent, kit, ignore=shutil.ignore_patterns("__py*")
        )
        if changed:
            text = (kit / changed).read_text(encoding="utf-8")
            changed_text = text.replace(old, new, 1) if old else text + new
            assert changed_text != text
            (kit / changed).write_text(changed_text, encoding="utf-8")
        return name

    def use(self, name: str) -> None:
        self.patch.setattr(ready_store, "_HERE", self.folder / name)
        self.patch.setattr(ready_store, "_VIEW_CODE", [])
        self.patch.setattr(ready_store, "_CODE", [])


@pytest.fixture
def kits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Kits:
    return Kits(tmp_path / "kits", monkeypatch)


@pytest.fixture
def built(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []
    real = vault_pending.vault_grow.whole, vault_view.build

    def whole(source: Any) -> Any:
        calls.append("pending")
        return real[0](source)

    def view(*args: Any) -> Any:
        calls.append("view")
        return real[1](*args)

    monkeypatch.setattr(vault_pending.vault_grow, "whole", whole)
    monkeypatch.setattr(vault_view, "build", view)
    return calls


def _read(clone: Any) -> tuple[Path, Path]:
    return (
        vault_pending.present(clone, WANT, clock=time.time),
        vault_view.present(clone, WANT, clock=time.time),
    )


def _clone(tmp_path: Path, bare: Path, *records: str) -> Any:
    _push(tmp_path, bare, "m1", [line for name in records for line in _carry(_record(name))])
    return _machine(tmp_path, bare, "reader")[0]


def _used_ago(folder: Path) -> float:
    return time.time() - (folder / vault_lists.USED_NAME).stat().st_mtime


def _log_of(folder: Path) -> bytes:
    return (folder / vault_pending.events.INITIAL_LOG_NAME).read_bytes()


def _append(clone: Any, record: str) -> None:
    late = [
        {"id": f"w-{number}", "writer": "w1", "session": "s1", "at": 2.5} | line
        for number, line in enumerate(_carry(_record(record)))
    ]
    with (clone.folder / vault_view.vault_clone.EVENTS_NAME).open("a", encoding="utf-8") as log:
        log.writelines(json.dumps(line, sort_keys=True) + "\n" for line in late)


def _age(folder: Path, days: float) -> None:
    then = time.time() - days * DAY
    for path in folder.iterdir():
        os.utime(path, (then, then))


@pytest.mark.parametrize(
    "difference",
    [
        ("vault_view.py", "", "\n"),
        ("vault_view.py", 'VIEW_FORMAT = "2"', 'VIEW_FORMAT = "3"'),
        ("events.py", "", "\n"),
    ],
    ids=["code", "format", "another file"],
)
def test_two_kits_in_turn_build_each_list_once_and_never_share_it(
    tmp_path: Path, bare: Path, kits: Kits, built: list[str], difference: tuple[str, str, str]
) -> None:
    clone = _clone(tmp_path, bare, "acme-a1")
    names = kits.copy("one"), kits.copy("two", *difference)
    folders = []

    for name in names * 5:
        kits.use(name)
        folders.append(_read(clone))

    assert built == ["pending", "view"] * 2
    assert folders == folders[:2] * 5
    assert set(folders[0]).isdisjoint(folders[1])


def test_two_kits_in_turn_read_the_template_from_the_log_once_each(
    tmp_path: Path, bare: Path, kits: Kits, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone = _clone(tmp_path, bare, "acme-a1")
    names = kits.copy("one"), kits.copy("two", "vault_view.py")
    template = vault_view.vault_template
    read: list[str] = []
    real = template.lines_of

    def lines_of(raw: bytes, prefix: str) -> Any:
        read.append(prefix)
        return real(raw, prefix)

    monkeypatch.setattr(template, "lines_of", lines_of)

    for name in names * 5:
        kits.use(name)
        _read(clone)
    assert read == ["acme"] * 2

    for number in range(12):
        kits.use(kits.copy(f"more{number}", "vault_view.py", new=f"# {number}\n"))
        vault_pending.present(clone, WANT, clock=time.time)
    held = json.loads((clone.folder / vault_view.TEMPLATE_CACHE).read_text(encoding="utf-8"))
    assert len(held) == vault_view.TEMPLATES_KEPT


def test_a_write_is_seen_by_both_kits_and_neither_builds_its_list_whole_again(
    tmp_path: Path, bare: Path, kits: Kits, built: list[str]
) -> None:
    clone = _clone(tmp_path, bare, *(f"acme-a{number}" for number in range(9)))
    names = kits.copy("one"), kits.copy("two", "vault_view.py")
    for name in names:
        kits.use(name)
        vault_pending.present(clone, WANT, clock=time.time)
    del built[:]
    _append(clone, "acme-late")

    shown = []
    for name in names:
        kits.use(name)
        folder = vault_pending.present(clone, WANT, clock=time.time)
        shown.append((folder / vault_pending.events.INITIAL_LOG_NAME).read_text(encoding="utf-8"))

    assert built == []
    assert "acme-late" in shown[0]
    assert shown[0] == shown[1]


def test_a_list_that_no_kit_used_for_three_days_is_removed_at_the_next_build(
    tmp_path: Path, bare: Path, kits: Kits
) -> None:
    clone = _clone(tmp_path, bare, "acme-a1")
    for name in ("old", "recent", "mine"):
        kits.copy(name, "vault_view.py", new=f"# {name}\n")
    kits.use("old")
    old = _read(clone)
    unnamed = clone.folder / "pending-acme"
    shutil.copytree(old[0], unnamed)
    kits.use("recent")
    recent = _read(clone)
    for folder in (*old, unnamed):
        _age(folder, 3.1)
    for folder in recent:
        _age(folder, 2.9)
    kept = clone.folder / "share"
    kept.mkdir(exist_ok=True)
    (kept / "note").write_text("x", encoding="utf-8")
    _age(kept, 30)

    kits.use("mine")
    mine = _read(clone)

    assert not any(folder.exists() for folder in (*old, unnamed))
    assert all(folder.is_dir() for folder in (*recent, *mine))
    assert (kept / "note").is_file()


def test_a_list_that_is_read_every_day_stays(tmp_path: Path, bare: Path, kits: Kits) -> None:
    clone = _clone(tmp_path, bare, "acme-a1")
    kits.copy("one")
    kits.copy("two", "vault_view.py")
    kits.use("one")
    read = _read(clone)
    for folder in read:
        _age(folder, 9)
    _read(clone)

    kits.use("two")
    _read(clone)

    assert all(folder.is_dir() for folder in read)


def test_a_list_of_another_project_stays_while_its_kit_is_in_use(
    tmp_path: Path, bare: Path, kits: Kits
) -> None:
    clone = _clone(tmp_path, bare, "acme-a1")
    root = clone.folder
    kits.use(kits.copy("one"))
    quiet = [
        vault_lists.folder(root, kind, prefix)
        for kind in (vault_lists.PENDING, vault_lists.VIEW)
        for prefix in ("quiet", "")
    ]
    for folder in quiet:
        folder.mkdir(parents=True)
        (folder / "held").write_text("x", encoding="utf-8")
        _age(folder, 30)

    _read(clone)
    assert all(folder.is_dir() for folder in quiet)

    kits.use(kits.copy("two", "vault_view.py"))
    _read(clone)
    assert not any(folder.exists() for folder in quiet)


def test_a_list_that_another_process_holds_is_left_alone(
    tmp_path: Path, bare: Path, kits: Kits
) -> None:
    clone = _clone(tmp_path, bare, "acme-a1")
    kits.copy("one")
    kits.copy("two", "vault_view.py")
    kits.use("one")
    folder = vault_pending.present(clone, WANT, clock=time.time)
    _age(folder, 9)
    before = {path.name for path in folder.iterdir()}

    kits.use("two")
    with vault_pending.events.LedgerLock(folder):
        vault_pending.present(clone, WANT, clock=time.time)

    assert {path.name for path in folder.iterdir()} == before


def test_a_folder_that_another_kit_just_made_for_its_first_build_stays(
    tmp_path: Path, bare: Path, kits: Kits
) -> None:
    clone = _clone(tmp_path, bare, "acme-a1")
    made = [clone.folder / f"pending-acme.{number:012x}" for number in range(6)]
    for folder in made:
        folder.mkdir(parents=True)

    kits.use(kits.copy("one"))
    _read(clone)

    assert all(folder.is_dir() for folder in made)


def test_ten_kits_in_ten_minutes_leave_three_lists_beside_the_own_one_at_all_times(
    tmp_path: Path, bare: Path, kits: Kits
) -> None:
    clone = _clone(tmp_path, bare, "acme-a1")
    made: list[Path] = []
    for number in range(10):
        for folder in made:
            if folder.is_dir():
                _age(folder, (_used_ago(folder) + 60) / DAY)
        kits.use(kits.copy(f"kit{number}", "vault_view.py", new=f"# {number}\n"))
        made.append(vault_pending.present(clone, WANT, clock=time.time))

        assert [folder for folder in made if folder.is_dir()] == made[-4:]


def test_a_list_that_was_read_a_moment_ago_waits_for_the_next_sweep(
    tmp_path: Path, bare: Path, kits: Kits
) -> None:
    clone = _clone(tmp_path, bare, "acme-a1")
    made = []
    for number in range(6):
        kits.use(kits.copy(f"kit{number}", "vault_view.py", new=f"# {number}\n"))
        made.append(vault_pending.present(clone, WANT, clock=time.time))

    assert all(folder.is_dir() for folder in made)


@pytest.mark.parametrize(
    "cause",
    itertools.product((errno.ENOSPC, errno.EROFS, errno.EACCES), ("folder", "list", "marker")),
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


def test_a_list_that_other_code_wrote_into_the_own_folder_is_built_again(
    tmp_path: Path, bare: Path, built: list[str]
) -> None:
    clone = _clone(tmp_path, bare, "acme-a1")
    folder = vault_pending.present(clone, WANT, clock=time.time)
    log = folder / vault_pending.events.INITIAL_LOG_NAME
    right = log.read_bytes()
    log.write_bytes(right.replace(b"acme-a1", b"acme-b1"))
    (folder / vault_pending.KEY_NAME).write_text("another code", encoding="utf-8")
    del built[:]

    vault_pending.present(clone, WANT, clock=time.time)

    assert built == ["pending"]
    assert log.read_bytes() == right


def test_the_start_message_takes_the_own_answer_first_and_then_the_newest(
    tmp_path: Path, kits: Kits
) -> None:
    root = tmp_path / "vault"
    names = [kits.copy(f"kit{n}", "vault_view.py", new=f"# {n}\n") for n in range(3)]
    folders = []
    for age, name in zip((2, 1, 0), names, strict=True):
        kits.use(name)
        folder = vault_lists.folder(root, vault_lists.PENDING, "acme")
        assert vault_lists.answered(root, "acme") == (folders[-1] if folders else folder)
        folder.mkdir(parents=True)
        (folder / ready_store.STORE_NAME).write_text("{}", encoding="utf-8")
        _age(folder, age)
        folders.append(folder)

    kits.use(names[0])

    assert vault_lists.answered(root, "acme") == folders[0]
    assert vault_lists.answered(root, "other").name.startswith("pending-other.")

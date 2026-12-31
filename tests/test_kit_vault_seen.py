from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from tests.test_kit_vault_view import _load

vault_seen = _load("basicly_tracker_kit_vault_seen", "vault_seen.py")
CHANGED = 1_790_000_000 * vault_seen.SECOND_NS + 1_000_000
LATER = CHANGED / vault_seen.SECOND_NS + 10


def _file(path: Path, text: str = "one") -> Path:
    path.write_text(text, encoding="utf-8")
    os.utime(path, ns=(CHANGED, CHANGED))
    return path


def _again(path: Path) -> Path:
    path.write_text("two", encoding="utf-8")
    return path


def _other_file(path: Path) -> Path:
    other = _file(path.with_name("other"), "two")
    return other.replace(path)


def _gone(path: Path) -> Path:
    path.unlink()
    return path


def test_a_fact_of_a_file_that_did_not_change_is_known(tmp_path: Path) -> None:
    path = _file(tmp_path / "lines")
    vault_seen.begin(path, lambda: LATER)
    vault_seen.note(path, "nothing", None)

    assert vault_seen.recall(path, "nothing") == (None,)
    assert vault_seen.recall(path, "never noted") is None
    assert vault_seen.recall(tmp_path / "second", "nothing") is None


SAME_TIME = pytest.param(
    _file, marks=pytest.mark.skipif(sys.platform == "win32", reason="no change time on Windows")
)


@pytest.mark.parametrize("change", [_again, SAME_TIME, _other_file, _gone])
@pytest.mark.parametrize("noted_first", [True, False])
def test_a_fact_of_a_file_that_changed_is_not_known(
    tmp_path: Path, change, noted_first: bool
) -> None:
    path = _file(tmp_path / "lines")
    vault_seen.begin(path, lambda: LATER)
    if noted_first:
        vault_seen.note(path, "fact", 1)
    change(path)
    if not noted_first:
        vault_seen.note(path, "fact", 1)

    assert vault_seen.recall(path, "fact") is None


@pytest.mark.parametrize("missing", [True, False])
def test_a_file_that_may_still_change_unseen_gives_no_fact(tmp_path: Path, missing: bool) -> None:
    path = tmp_path / "lines" if missing else _file(tmp_path / "lines")
    vault_seen.begin(path, lambda: CHANGED / vault_seen.SECOND_NS)
    vault_seen.note(path, "fact", 1)

    assert vault_seen.recall(path, "fact") is None


def test_a_new_begin_forgets_the_facts_of_the_last_one(tmp_path: Path) -> None:
    path = _file(tmp_path / "lines")
    vault_seen.begin(path, lambda: LATER)
    vault_seen.note(path, "fact", 1)
    vault_seen.begin(path, lambda: LATER)

    assert vault_seen.recall(path, "fact") is None

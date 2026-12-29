from __future__ import annotations

import itertools
import time
from pathlib import Path
from typing import Any

import pytest

from tests import vault_other_process as other_process
from tests.test_kit_vault_claim import KIT, _machine, bare, cli
from tests.test_kit_vault_vouched import (
    FIX,
    LANDED,
    LOST,
    TASKS,
    _claim,
    _cut,
    _events,
    _expected,
    _vouched,
    _with_claims,
    _write_over,
    git_runner,
    vault_clone,
    vault_sum,
)

__all__ = ["bare"]
STATE_FILES = (vault_clone.COVERS_NAME, vault_sum.NAME)


@pytest.fixture
def vault(tmp_path: Path, bare: Path) -> tuple[Path, Path]:
    return tmp_path, bare


def _shown(verb: str, clone: Any, state: Path, record: str) -> tuple[int, str]:
    if verb == "claim":
        shown = _claim(clone, state, record, "s2")
        return shown["exit"], str(shown.get("fix"))
    more = ["--take"] if verb == "take over" else []
    target = ["--session", "s2", "--vault", clone.url, "--state", str(state)]
    return cli.main(["unassign", record, *more, *target]), ""


def _older_claims(tmp_path: Path, clone: Any, state: Path, records: tuple[str, ...]) -> None:
    kit = other_process.older_kit(tmp_path / "older")
    for record in records:
        assert other_process.run(kit, "claim", clone, state, record, "s1") == LANDED


@pytest.mark.parametrize("between", ["nothing", "a fetch", "news"])
@pytest.mark.parametrize(
    ("verb", "record"),
    itertools.product(["claim", "release", "take over"], [TASKS[0], TASKS[1], TASKS[2], TASKS[4]]),
)
def test_the_checksum_from_before_an_older_version_wrote_does_not_hide_lost_lines(
    vault: tuple[Path, Path],
    capsys: pytest.CaptureFixture[str],
    verb: str,
    record: str,
    between: str,
) -> None:
    tmp_path, bare = vault
    clone, state = _with_claims(tmp_path, bare, 1)
    short = _events(clone).read_bytes()
    _older_claims(tmp_path, clone, state, TASKS[1:3])
    if between == "a fetch":
        vault_clone.fetch(clone, clock=time.time)
    _write_over(clone, short)
    held = vault_sum.read(clone.folder)
    assert held is not None
    assert vault_sum.fits(held, short)
    if between == "news":
        assert _claim(*_machine(tmp_path, bare, "n"), TASKS[3])["exit"] == LANDED
    head = git_runner.run(["rev-parse", "main"], bare)

    code, fix = _shown(verb, clone, state, record)

    said = fix + "".join(capsys.readouterr())
    assert code == FIX, said
    assert "fsck --repair" in said
    assert git_runner.run(["rev-parse", "main"], bare) == head


def test_a_checksum_of_an_earlier_state_of_the_copy_does_not_hide_a_lost_line(
    tmp_path: Path, bare: Path
) -> None:
    clone, state = _with_claims(tmp_path, bare, 1)
    older = (clone.folder / vault_sum.NAME).read_bytes()
    assert _claim(clone, state, TASKS[1])["exit"] == LANDED
    (clone.folder / vault_sum.NAME).write_bytes(older)
    _write_over(clone, _cut(_events(clone).read_bytes()))

    for record in (TASKS[0], TASKS[1], TASKS[2]):
        shown = _claim(clone, state, record, "s2")
        assert shown["exit"] == FIX, shown


@pytest.mark.parametrize("first", ["a claim", "a fetch"])
@pytest.mark.parametrize("line", ["kept", "lost"])
def test_lines_of_a_fetch_that_never_ended_are_read_again_from_git(
    tmp_path: Path, bare: Path, line: str, first: str
) -> None:
    clone, state = _with_claims(tmp_path, bare, 2)
    assert _claim(*_machine(tmp_path, bare, "n"), TASKS[2])["exit"] == LANDED
    assert other_process.run(KIT, "stopped fetch", clone, state, "valid.at") not in (0, 1, 2)
    if line == "lost":
        _write_over(clone, _cut(_events(clone).read_bytes()))
    if first == "a fetch":
        vault_clone.fetch(clone, clock=time.time)

    for record in TASKS[:3]:
        shown = _claim(clone, state, record, "s2")
        assert (shown["exit"], shown["holder"]["session"]) == (LOST, "s1"), shown
    assert _events(clone).read_bytes() == _expected(clone)
    assert _vouched(clone)


@pytest.mark.parametrize("ahead", STATE_FILES)
def test_a_checksum_and_a_mark_of_two_states_are_no_damage_when_all_lines_are_there(
    tmp_path: Path, bare: Path, ahead: str
) -> None:
    clone, state = _with_claims(tmp_path, bare, 1)
    older = {name: (clone.folder / name).read_bytes() for name in STATE_FILES if name != ahead}
    assert _claim(clone, state, TASKS[1])["exit"] == LANDED
    for name, raw in older.items():
        (clone.folder / name).write_bytes(raw)

    shown = _claim(clone, state, TASKS[1], "s2")

    assert (shown["exit"], shown["holder"]["session"]) == (LOST, "s1"), shown
    assert _events(clone).read_bytes() == _expected(clone)
    assert _vouched(clone)

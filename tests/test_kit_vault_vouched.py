from __future__ import annotations

import itertools
import os
import time
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from tests import vault_other_process as other_process
from tests.test_kit_vault_claim import KIT, _ask, _machine, _queued, bare, cli, vault_claim

__all__ = ["bare"]
vault_clone = vault_claim.vault_clone
vault_record = vault_claim.vault_record
vault_sum = vault_clone.vault_sum
git_runner = vault_claim.git_runner
TASKS = ("acme-a1", "acme-a2", "acme-a3", "acme-a4", "acme-a5", "acme-a6")
LANDED, LOST, FIX = vault_claim.LANDED, vault_claim.LOST, vault_claim.FIX


def _claim(clone: Any, state: Path, record: str, session: str = "s1", **more: Any) -> dict:
    vault_record._answers.clear()
    return vault_claim.claim(_ask(clone, state, session, record), **more)


def _events(clone: Any) -> Path:
    return clone.folder / vault_clone.EVENTS_NAME


def _expected(clone: Any, head: str = "") -> bytes:
    tip = head or git_runner.run(["rev-parse", vault_clone.HEAD_REF], clone.bare).strip()
    verdicts = vault_clone.vault_shapes.check(clone.bare, tip)
    return vault_clone.lines_of(vault_clone.vault_shapes.valid_events(verdicts)).encode()


def _vouched(clone: Any) -> bool:
    held = vault_sum.read(clone.folder)
    return held is not None and vault_sum.fits(held, _events(clone).read_bytes())


def _with_claims(tmp_path: Path, bare: Path, count: int) -> tuple[Any, Path]:
    clone, state = _machine(tmp_path, bare, "m")
    for record in TASKS[:count]:
        assert _claim(clone, state, record)["exit"] == LANDED
    return clone, state


def _changed(raw: bytes) -> bytes:
    return raw.replace(b'"session": "s1"', b'"session": "s8"', 1)


def _changed_last(raw: bytes) -> bytes:
    at = raw.rindex(b'"session": "s1"')
    return raw[:at] + _changed(raw[at:])


def _broken(raw: bytes) -> bytes:
    return raw.replace(b'"record": "', b'"record"; "', 1)


def _shortened(raw: bytes) -> bytes:
    return raw[raw.index(b"\n") + 1 :]


def _cut(raw: bytes) -> bytes:
    return raw[: raw.rfind(b"\n", 0, -1) + 1]


def _cut_inside(raw: bytes) -> bytes:
    return raw[: raw.rfind(b"\n", 0, -1) + 30]


def _filled(raw: bytes) -> bytes:
    first = raw.index(b"\n") + 1
    return raw[first:] + b" " * (first - 1) + b"\n"


def _emptied(_raw: bytes) -> bytes:
    return b""


def _foreign(raw: bytes) -> bytes:
    line = raw[: raw.index(b"\n") + 1]
    return raw + line.replace(b'"session": "s1"', b'"session": "s9"')


DAMAGE = {
    "one valid value changed": _changed,
    "one value of the last line changed": _changed_last,
    "one line broken": _broken,
    "the first line gone": _shortened,
    "the last line gone": _cut,
    "the last line half gone": _cut_inside,
    "the first line gone and the size kept": _filled,
    "all lines gone": _emptied,
    "a line that Git does not hold": _foreign,
}


def _write_over(clone: Any, raw: bytes, *, replace: bool = False) -> None:
    path, at = _events(clone), _events(clone).stat()
    target = path.with_name("other") if replace else path
    target.write_bytes(raw)
    os.utime(target, ns=(at.st_atime_ns, at.st_mtime_ns))
    target.replace(path)


@pytest.mark.parametrize("how", ["in place", "as another file", "without a stored result"])
@pytest.mark.parametrize("name", DAMAGE)
def test_the_next_claim_reports_damage_and_the_repair_ends_it(
    tmp_path: Path, bare: Path, name: str, how: str
) -> None:
    clone, state = _with_claims(tmp_path, bare, 3)
    whole = _events(clone).read_bytes()
    head = git_runner.run(["rev-parse", "main"], bare)
    _write_over(clone, DAMAGE[name](whole), replace=how == "as another file")
    assert _events(clone).read_bytes() != whole
    if how == "without a stored result":
        (clone.folder / vault_sum.NAME).unlink()

    refused = [_claim(clone, state, record, "s2") for record in (TASKS[0], TASKS[3], TASKS[3])]

    for shown in refused:
        assert shown["exit"] == FIX, shown
        assert f"fsck --repair --vault {clone.url} --state {state}" in shown["fix"]
    assert git_runner.run(["rev-parse", "main"], bare) == head
    assert _queued(clone) == []
    given = ["fsck", "--repair", "--vault", clone.url, "--state", str(state)]
    assert cli.main(given) == 0
    assert _events(clone).read_bytes() == whole
    lost = _claim(clone, state, TASKS[0], "s2")
    assert (lost["exit"], lost["holder"]["session"]) == (LOST, "s1")
    assert _claim(clone, state, TASKS[3], "s2")["exit"] == LANDED


@pytest.mark.parametrize("result", ["stored", "none", "of an older head"])
@pytest.mark.parametrize("name", DAMAGE)
def test_damage_is_still_reported_after_new_events_of_another_machine(
    tmp_path: Path, bare: Path, name: str, result: str
) -> None:
    clone, state = _with_claims(tmp_path, bare, 1)
    older = (clone.folder / vault_sum.NAME).read_bytes()
    assert _claim(clone, state, TASKS[1])["exit"] == LANDED
    if result == "none":
        (clone.folder / vault_sum.NAME).unlink()
    if result == "of an older head":
        (clone.folder / vault_sum.NAME).write_bytes(older)
    _write_over(clone, DAMAGE[name](_events(clone).read_bytes()))
    assert _claim(*_machine(tmp_path, bare, "n"), TASKS[2])["exit"] == LANDED

    for record in (TASKS[2], TASKS[0], TASKS[3]):
        shown = _claim(clone, state, record, "s2")
        assert shown["exit"] == FIX, shown
        assert "fsck --repair" in shown["fix"]


def _windows_ends(raw: bytes) -> bytes:
    return raw.replace(b"\n", b"\r\n")


def _no_last_end(raw: bytes) -> bytes:
    return raw[:-1]


def _reversed(raw: bytes) -> bytes:
    return b"".join(reversed(raw.splitlines(keepends=True)))


def _twice(raw: bytes) -> bytes:
    return raw + raw[: raw.index(b"\n") + 1]


def _half_more(raw: bytes) -> bytes:
    return raw + raw[:40]


def _blank(raw: bytes) -> bytes:
    return raw + b"\n\n"


HARMLESS = {
    "another order": _reversed,
    "one line twice": _twice,
    "a line that a stopped command began": _half_more,
    "an empty line at the end": _blank,
    "the line ends of Windows": _windows_ends,
    "no line end after the last line": _no_last_end,
}


@pytest.mark.parametrize("news", [False, True])
@pytest.mark.parametrize("result", ["stored", "none"])
@pytest.mark.parametrize("name", HARMLESS)
def test_right_lines_in_another_form_are_built_again_without_a_report(
    tmp_path: Path, bare: Path, name: str, result: str, news: bool
) -> None:
    clone, state = _with_claims(tmp_path, bare, 3)
    _write_over(clone, HARMLESS[name](_events(clone).read_bytes()))
    if result == "none":
        (clone.folder / vault_sum.NAME).unlink()
    if news:
        assert _claim(*_machine(tmp_path, bare, "n"), TASKS[3])["exit"] == LANDED

    shown = _claim(clone, state, TASKS[3 if news else 0], "s2")

    assert (shown["exit"], shown["holder"]["session"]) == (LOST, "s1"), shown
    assert _events(clone).read_bytes() == _expected(clone)
    assert _vouched(clone)


@pytest.mark.parametrize("verb", ["claim", "rebuild"])
@pytest.mark.parametrize("before", ["a stored result", "no stored result"])
def test_a_copy_that_an_older_version_wrote_is_no_damage(
    tmp_path: Path, bare: Path, verb: str, before: str
) -> None:
    kit = other_process.older_kit(tmp_path / "older")
    clone, state = _with_claims(tmp_path, bare, 2)
    if before == "no stored result":
        (clone.folder / vault_sum.NAME).unlink()
    more = (TASKS[2], "s1") if verb == "claim" else ()
    assert other_process.run(kit, verb, clone, state, *more) == 0

    for record in TASKS[: 3 if verb == "claim" else 2]:
        shown = _claim(clone, state, record, "s2")
        assert (shown["exit"], shown["holder"]["session"]) == (LOST, "s1"), shown
    assert _events(clone).read_bytes() == _expected(clone)
    assert _vouched(clone)


def test_damage_that_an_older_version_wrote_behind_is_reported(tmp_path: Path, bare: Path) -> None:
    kit = other_process.older_kit(tmp_path / "older")
    clone, state = _with_claims(tmp_path, bare, 2)
    _write_over(clone, _changed(_events(clone).read_bytes()))
    assert other_process.run(kit, "claim", clone, state, TASKS[2], "s1") == 0

    shown = _claim(clone, state, TASKS[3], "s2")

    assert shown["exit"] == FIX
    assert "fsck --repair" in shown["fix"]


def test_an_older_and_the_new_version_in_one_folder_give_each_task_one_holder(
    tmp_path: Path, bare: Path
) -> None:
    kit = other_process.older_kit(tmp_path / "older")
    clone, state = _machine(tmp_path, bare, "m")
    names = itertools.cycle([kit, KIT])
    for turn, (record, one) in enumerate(zip(TASKS, names, strict=False)):
        assert other_process.run(one, "claim", clone, state, record, f"s{turn}") == LANDED
        rival = KIT if one is kit else kit
        assert other_process.run(rival, "claim", clone, state, record, "late") == LOST

    found = vault_clone.valid_events(clone)
    assert Counter(event["record"] for event in found) == Counter(TASKS)
    assert _events(clone).read_bytes() == _expected(clone)


FETCH_STOPS = [
    ("valid.jsonl",),
    ("valid.jsonl", "half"),
    ("valid.sum",),
    ("valid.ids",),
    ("quarantine.jsonl",),
    ("writers.json",),
    ("valid.at",),
    ("seen",),
]
WHOLE_STOPS = [("no valid.at",), ("no valid.sum",), *FETCH_STOPS[:-1], ("ended.json",)]


@pytest.mark.parametrize("next_step", ["a claim", "a fetch and a claim", "an older version"])
@pytest.mark.parametrize(
    ("verb", "stop"),
    [
        *(("stopped fetch", stop) for stop in FETCH_STOPS),
        *(("stopped rebuild", stop) for stop in WHOLE_STOPS),
    ],
)
def test_a_command_that_dies_at_any_point_leaves_no_wrong_result(
    tmp_path: Path, bare: Path, verb: str, stop: tuple[str, ...], next_step: str
) -> None:
    clone, state = _with_claims(tmp_path, bare, 2)
    assert _claim(*_machine(tmp_path, bare, "n"), TASKS[2])["exit"] == LANDED

    assert other_process.run(KIT, verb, clone, state, *stop) not in (0, 1, 2)

    held = vault_sum.read(clone.folder)
    if held is not None and vault_sum.fits(held, _events(clone).read_bytes()):
        assert _events(clone).read_bytes() == _expected(clone, held.head)
    if next_step == "a fetch and a claim":
        vault_clone.fetch(clone, clock=time.time)
    elif next_step == "an older version":
        kit = other_process.older_kit(tmp_path / "older")
        joined_a_half_line = verb == "stopped fetch" and "half" in stop
        found = other_process.run(kit, "claim", clone, state, TASKS[0], "s3")
        assert found == (vault_claim.INTERNAL if joined_a_half_line else LOST)
        if joined_a_half_line:
            assert _claim(clone, state, TASKS[0], "s2")["exit"] == FIX
            vault_clone.restore(clone, git_runner.run, 30.0)
    for record in TASKS[:3]:
        shown = _claim(clone, state, record, "s2")
        assert (shown["exit"], shown["holder"]["session"]) == (LOST, "s1"), shown
    assert _events(clone).read_bytes() == _expected(clone)
    assert _vouched(clone)


@pytest.mark.parametrize("news", [False, True])
@pytest.mark.parametrize("damage", ["one valid value changed", "the first line gone"])
@pytest.mark.parametrize("stop", FETCH_STOPS)
def test_damage_after_a_fetch_that_died_at_any_point_is_reported(
    tmp_path: Path, bare: Path, stop: tuple[str, ...], damage: str, news: bool
) -> None:
    clone, state = _with_claims(tmp_path, bare, 2)
    other = _machine(tmp_path, bare, "n")
    assert _claim(*other, TASKS[2])["exit"] == LANDED
    assert other_process.run(KIT, "stopped fetch", clone, state, *stop) not in (0, 1, 2)
    _write_over(clone, DAMAGE[damage](_events(clone).read_bytes()))
    if news:
        assert _claim(*other, TASKS[3])["exit"] == LANDED

    for record in (TASKS[0], TASKS[4]):
        shown = _claim(clone, state, record, "s2")
        assert shown["exit"] == FIX, shown
        assert "fsck --repair" in shown["fix"]


def test_a_copy_that_holds_a_dropped_event_is_built_again_without_a_report(
    tmp_path: Path, bare: Path
) -> None:
    clone, state = _with_claims(tmp_path, bare, 2)
    kept = git_runner.run(["rev-parse", "main"], bare).strip()
    assert _claim(*_machine(tmp_path, bare, "n"), TASKS[2])["exit"] == LANDED
    assert other_process.run(KIT, "stopped fetch", clone, state, "valid.at") not in (0, 1, 2)
    git_runner.run(["update-ref", "refs/heads/main", kept], bare)

    shown = _claim(clone, state, TASKS[0], "s2")

    assert (shown["exit"], shown["holder"]["session"]) == (LOST, "s1"), shown
    assert _events(clone).read_bytes() == _expected(clone)


def test_damage_that_shows_after_the_claim_was_stored_names_the_claim(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = _with_claims(tmp_path, bare, 1)
    share = vault_claim.vault_share.share

    def then_damaged(*given: Any, **more: Any) -> dict:
        shown = share(*given, **more)
        _write_over(clone, _changed(_events(clone).read_bytes()))
        return shown

    monkeypatch.setattr(vault_claim.vault_share, "share", then_damaged)
    shown = _claim(clone, state, TASKS[1], "s2")

    assert shown["exit"] == FIX, shown
    assert "fsck --repair" in shown["fix"]
    assert shown["claim"] in {event["id"] for event in vault_clone.valid_events(clone)}


def test_a_check_that_git_does_not_end_in_time_writes_nothing(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = _with_claims(tmp_path, bare, 1)
    (clone.folder / vault_sum.NAME).unlink()

    def slow(*_given: Any, **_more: Any) -> None:
        raise git_runner.GitTimeoutError("no answer in time")

    with monkeypatch.context() as local:
        local.setattr(vault_record.vault_judge, "_compare", slow)
        shown = _claim(clone, state, TASKS[1], "s2")

    assert shown["exit"] == vault_claim.UNSETTLED
    assert "nothing was written" in shown["unsettled"]
    assert _queued(clone) == []


def test_a_claim_waits_for_a_fetch_inside_its_limit_and_says_so(tmp_path: Path, bare: Path) -> None:
    clone, state = _with_claims(tmp_path, bare, 1)
    began = time.monotonic()
    with vault_clone.events.LedgerLock(clone.folder / "fetch"):
        shown = _claim(clone, state, TASKS[1], "s2", deadline=1.0)
    took = time.monotonic() - began

    assert shown["exit"] == vault_claim.UNSETTLED
    assert "did not end within the limit" in shown["unsettled"]
    assert shown["next"] == [f"claim {TASKS[1]} --vault {clone.url}"]
    assert 0.5 < took < 5
    assert _queued(clone) == []
    assert _claim(clone, state, TASKS[1], "s2")["exit"] == LANDED


@pytest.mark.parametrize("wait", [0.0, 0.3])
def test_a_reader_without_a_result_waits_for_the_writer_and_then_refuses(
    tmp_path: Path, bare: Path, wait: float
) -> None:
    clone, _state = _with_claims(tmp_path, bare, 1)
    (clone.folder / vault_sum.NAME).unlink()

    with (
        vault_clone.events.LedgerLock(clone.folder / "fetch"),
        pytest.raises(vault_record.BusyError, match="run this command again"),
    ):
        vault_record.state(clone, TASKS[0], wait=wait)

    assert vault_record.state(clone, TASKS[0]).holder[1] == "s1"
    assert _vouched(clone)


def test_a_stored_result_is_used_without_a_look_at_git(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, _state = _with_claims(tmp_path, bare, 2)

    def refused(*_given: Any, **_more: Any) -> None:
        pytest.fail("asked Git")

    monkeypatch.setattr(git_runner, "run", refused)
    monkeypatch.setattr(git_runner, "feed", refused)

    assert vault_record.state(clone, TASKS[1]).holder[1] == "s1"

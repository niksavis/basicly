from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_claim import _ask, _machine, _queued, bare, cli, git_runner, vault_claim

__all__ = ["bare"]
vault_clone = vault_claim.vault_clone
vault_record = vault_claim.vault_record
TASKS = ("acme-a1", "acme-a2", "acme-a3", "acme-a4")


@pytest.fixture(autouse=True)
def _no_answer_of_an_earlier_test() -> None:
    _new_process()


def _new_process() -> None:
    vault_record._checked.clear()
    vault_record._answers.clear()


def _claim(clone: Any, state: Path, record: str, session: str = "s1") -> dict[str, Any]:
    _new_process()
    return vault_claim.claim(_ask(clone, state, session, record))


def _read_all(clone: Any) -> None:
    _new_process()
    assert vault_claim.holder(clone, TASKS[0])[1] == "s1"


def _events(clone: Any) -> Path:
    return clone.folder / vault_clone.EVENTS_NAME


def _stored(clone: Any) -> Path:
    (path,) = vault_clone.vault_shapes.checks(clone.folder)
    return path


def _changed(raw: bytes) -> bytes:
    return raw.replace(b'"session": "s1"', b'"session": "s8"', 1)


def _broken(raw: bytes) -> bytes:
    return raw.replace(b'"record": "', b'"record"; "', 1)


def _shortened(raw: bytes) -> bytes:
    return raw[raw.index(b"\n") + 1 :]


def _cut(raw: bytes) -> bytes:
    return raw[: raw.rfind(b"\n", 0, -1) + 1]


def _filled(raw: bytes) -> bytes:
    first = raw.index(b"\n") + 1
    return raw[first:] + b" " * (first - 1) + b"\n"


def _emptied(_raw: bytes) -> bytes:
    return b""


DAMAGE = {
    "one valid value changed": _changed,
    "one line broken": _broken,
    "the first line gone": _shortened,
    "the last line gone": _cut,
    "the first line gone and the size kept": _filled,
    "all lines gone": _emptied,
}


def _in_place(path: Path, raw: bytes) -> None:
    path.write_bytes(raw)


def _another_file(path: Path, raw: bytes) -> None:
    other = path.with_name("other")
    other.write_bytes(raw)
    other.replace(path)


@pytest.mark.parametrize("write", [_in_place, _another_file])
@pytest.mark.parametrize("name", DAMAGE)
@pytest.mark.parametrize("claims", [1, 3])
def test_the_next_claim_reports_damage_in_a_part_that_an_earlier_claim_read(
    tmp_path: Path,
    bare: Path,
    write: Callable[[Path, bytes], None],
    name: str,
    claims: int,
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    for record in TASKS[:claims]:
        assert _claim(clone, state, record)["exit"] == vault_claim.LANDED
    assert _claim(clone, state, TASKS[0], "s3")["exit"] == vault_claim.LOST
    before, at = _events(clone).read_bytes(), _events(clone).stat()
    head = git_runner.run(["rev-parse", "main"], bare)
    write(_events(clone), DAMAGE[name](before))
    os.utime(_events(clone), ns=(at.st_atime_ns, at.st_mtime_ns))
    assert _events(clone).read_bytes() != before

    refused = [_claim(clone, state, record, "s2") for record in (TASKS[0], TASKS[3])]

    for shown in refused:
        assert shown["exit"] == vault_claim.FIX
        assert f"fsck --repair --vault {clone.url}" in shown["fix"]
    assert git_runner.run(["rev-parse", "main"], bare) == head
    assert _queued(clone) == []


def _stopped_fetch(clone: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    durable = vault_clone.durable

    def stops(path: Path, text: str, *, append: bool = False) -> None:
        if path.name == vault_clone.VALID_NAME:
            raise KeyboardInterrupt
        durable(path, text, append=append)

    with monkeypatch.context() as patch:
        patch.setattr(vault_clone, "durable", stops)
        with pytest.raises(KeyboardInterrupt):
            vault_clone.fetch(clone, clock=time.time)


@pytest.mark.parametrize("fetches", [0, 1])
def test_damage_after_a_fetch_that_stopped_between_two_files_is_reported(
    tmp_path: Path,
    bare: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fetches: int,
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    _read_all(clone)
    other, there = _machine(tmp_path, bare, "n")
    _claim(other, there, TASKS[1])
    _stopped_fetch(clone, monkeypatch)
    for _fetch in range(fetches):
        vault_clone.fetch(clone, clock=time.time)
    _new_process()
    assert vault_claim.holder(clone, TASKS[1])[1] == "s1"
    raw = _events(clone).read_bytes()
    at = raw.rindex(b'"session": "s1"')
    _events(clone).write_bytes(raw[:at] + _changed(raw[at:]))

    refused = _claim(clone, state, TASKS[1], "s2")

    assert refused["exit"] == vault_claim.FIX
    assert "fsck --repair" in refused["fix"]
    repaired = cli.main(["fsck", "--repair", "--vault", clone.url, "--state", str(state)])
    assert repaired == 0, capsys.readouterr()
    lost = _claim(clone, state, TASKS[1], "s2")
    assert (lost["exit"], lost["holder"]["session"]) == (vault_claim.LOST, "s1")


def test_damage_is_reported_after_an_upgrade_changed_the_form_check(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    _read_all(clone)
    _events(clone).write_bytes(_changed(_events(clone).read_bytes()))
    monkeypatch.setattr(vault_record, "_rules", lambda: "newer")

    assert _claim(clone, state, TASKS[0], "s2")["exit"] == vault_claim.FIX


def test_unassign_reports_the_damage_and_writes_nothing(
    tmp_path: Path, bare: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    _read_all(clone)
    _events(clone).write_bytes(_changed(_events(clone).read_bytes()))
    _new_process()
    where = ["--vault", clone.url, "--state", str(state), "--session", "s1"]

    code = cli.main(["unassign", TASKS[0], *where])

    shown = capsys.readouterr()
    assert code == vault_claim.FIX
    assert f"fsck --repair --vault {clone.url}" in shown.out + shown.err
    assert _queued(clone) == []


def test_a_start_of_the_work_reports_the_damage(tmp_path: Path, bare: Path) -> None:
    write = cli.commands.vault_write
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    _read_all(clone)
    target = write.Target(clone, state, "s1", time.time(), time.time)
    drafts = [
        write.events.Draft(TASKS[0], write.events.KIND_CREATED, {}),
        write.events.Draft(TASKS[0], write.events.KIND_STATUS, {"status": "in_progress"}),
    ]
    write._vault_refused(target, tmp_path / "ledger", drafts)
    _events(clone).write_bytes(_changed(_events(clone).read_bytes()))
    _new_process()

    with pytest.raises(ValueError, match="fsck --repair --vault"):
        write._vault_refused(target, tmp_path / "ledger", drafts)


def test_the_command_that_the_report_names_makes_claims_work_again(
    tmp_path: Path, bare: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    _read_all(clone)
    before = _events(clone).read_bytes()
    _events(clone).write_bytes(_changed(before))
    assert _claim(clone, state, TASKS[0], "s2")["exit"] == vault_claim.FIX

    code = cli.main(["fsck", "--repair", "--vault", clone.url, "--state", str(state)])

    assert code == 0, capsys.readouterr()
    assert _events(clone).read_bytes() == before
    lost = _claim(clone, state, TASKS[0], "s2")
    assert (lost["exit"], lost["holder"]["session"]) == (vault_claim.LOST, "s1")
    assert _claim(clone, state, TASKS[1], "s2")["exit"] == vault_claim.LANDED


def _starts(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    starts: list[int] = []
    check = vault_record._check

    def counted(raw: bytes, start: int) -> None:
        starts.append(start)
        check(raw, start)

    monkeypatch.setattr(vault_record, "_check", counted)
    return starts


def test_a_new_command_checks_only_the_lines_that_no_claim_checked(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    _read_all(clone)
    size = _events(clone).stat().st_size
    starts = _starts(monkeypatch)

    _claim(clone, state, TASKS[1])
    grown = _events(clone).stat().st_size
    _new_process()
    assert vault_claim.holder(clone, TASKS[1])[1] == "s1"

    assert min(starts) == size > 0
    assert starts[-1] == grown > size


NO_RESULT = {
    "no text": "",
    "half a text": '{"size": 5, "li',
    "a list": "[]",
    "a size without an end": '{"size": 1e999, "lines": 1, "digest": "", "rules": "", "formed": 0}',
    "a word as the size": '{"size": "x", "lines": 1, "digest": "", "rules": ""}',
    "an older form of the check": None,
}


@pytest.mark.parametrize("name", NO_RESULT)
def test_a_result_that_says_nothing_leads_to_a_check_of_all_lines(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    _read_all(clone)
    old = _stored(clone)
    good = old.read_text(encoding="utf-8")
    text = NO_RESULT[name]
    if text is None:
        text = json.dumps({**json.loads(good), "rules": "older"})
    old.write_text(text, encoding="utf-8")
    starts = _starts(monkeypatch)

    _read_all(clone)

    held = vault_clone.vault_shapes.checks(clone.folder)
    assert starts == [0]
    assert good in [path.read_text(encoding="utf-8") for path in held]
    _read_all(clone)
    assert starts == [0, _events(clone).stat().st_size]


def test_a_file_that_was_built_again_is_checked_from_its_start(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    _read_all(clone)

    vault_clone.rebuild(clone, git_runner.run, 30.0)

    assert vault_clone.vault_shapes.checks(clone.folder) == []
    starts = _starts(monkeypatch)
    _read_all(clone)
    assert starts == [0]


def test_a_claim_that_read_the_file_before_it_was_replaced_stores_no_result(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    _read_all(clone)
    _stored(clone).unlink()
    check = vault_record._check

    def late(raw: bytes, start: int) -> None:
        check(raw, start)
        _another_file(_events(clone), raw)

    monkeypatch.setattr(vault_record, "_check", late)

    _read_all(clone)

    assert vault_clone.vault_shapes.checks(clone.folder) == []


def _during(monkeypatch: pytest.MonkeyPatch, place: tuple[Any, str], act: Any) -> None:
    owner, name = place
    whole = getattr(owner, name)

    def slow(*given: Any) -> Any:
        monkeypatch.setattr(owner, name, whole)
        act()
        _new_process()
        return whole(*given)

    monkeypatch.setattr(owner, name, slow)


SLOW = {
    "before its form check": (vault_record, "_check"),
    "before it stores its result": (vault_record, "_keep"),
    "while it stores its result": (vault_clone.events, "_publish_text"),
}


@pytest.mark.parametrize("built_again", [False, True])
@pytest.mark.parametrize("place", SLOW)
def test_a_slow_claim_takes_nothing_from_the_result_of_a_faster_claim(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, place: str, built_again: bool
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    faster: list[str] = []

    def another_claim() -> None:
        _claim(clone, state, TASKS[1])
        if built_again:
            vault_clone.rebuild(clone, git_runner.run, 30.0)
        _new_process()
        assert vault_claim.holder(clone, TASKS[1])[1] == "s1"
        faster.extend(path.name for path in vault_clone.vault_shapes.checks(clone.folder))

    vault_clone.vault_shapes.forget_checks(clone.folder)
    _during(monkeypatch, SLOW[place], another_claim)
    _read_all(clone)

    assert faster
    assert {*faster} <= {path.name for path in vault_clone.vault_shapes.checks(clone.folder)}
    raw = _events(clone).read_bytes()
    at = raw.rindex(b'"session": "s1"')
    _events(clone).write_bytes(raw[:at] + _changed(raw[at:]))
    assert _claim(clone, state, TASKS[1], "s2")["exit"] == vault_claim.FIX


def test_the_results_of_many_claims_become_one(tmp_path: Path, bare: Path) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    _read_all(clone)
    good = _stored(clone).read_text(encoding="utf-8")
    for n in range(4):
        path = clone.folder / f"{vault_clone.vault_shapes.CHECKED_NAME}.{n:032x}"
        path.write_text(good, encoding="utf-8")

    _read_all(clone)

    assert _stored(clone).read_text(encoding="utf-8") == good


def test_a_claim_removes_the_old_part_files_of_killed_claims_only(
    tmp_path: Path, bare: Path
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    left = [
        clone.folder / f"{vault_clone.vault_shapes.CHECKED_NAME}.{n:032x}.1.a.tmp" for n in (1, 2)
    ]
    for path in left:
        path.write_text("{", encoding="utf-8")
    old = time.time() - 2 * vault_clone.vault_shapes.LEFT_S
    os.utime(left[0], (old, old))

    _claim(clone, state, TASKS[1])
    _read_all(clone)

    assert [path.exists() for path in left] == [False, True]


def test_two_versions_keep_the_result_of_each_other(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    for rules in ("b", "a", "c"):
        monkeypatch.setattr(vault_record, "_rules", lambda rules=rules: rules)
        _read_all(clone)
        starts = _starts(monkeypatch)
        _read_all(clone)
        assert starts == [_events(clone).stat().st_size]
    held = vault_clone.vault_shapes.checks(clone.folder)
    names = {json.loads(path.read_text(encoding="utf-8"))["rules"]: path for path in held}
    assert {"c"} <= names.keys()

    monkeypatch.setattr(vault_record, "_rules", lambda: "a")
    _read_all(clone)

    assert names["c"].exists()


def test_a_result_that_another_claim_replaces_during_the_search_is_still_used(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    _read_all(clone)
    old = _stored(clone)
    _events(clone).write_bytes(_changed(_events(clone).read_bytes()))
    new = old.with_name(f"{vault_clone.vault_shapes.CHECKED_NAME}.{0:032x}")
    _during(monkeypatch, (vault_record, "_result"), lambda: old.rename(new))

    assert _claim(clone, state, TASKS[0], "s2")["exit"] == vault_claim.FIX


def test_a_file_that_is_built_again_during_a_read_is_no_damage(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state = _machine(tmp_path, bare, "m")
    _claim(clone, state, TASKS[0])
    _read_all(clone)
    read = vault_record._stored
    turns: list[Any] = []

    def older(held: Any) -> Any:
        turns.append(read(held))
        gone = vault_record._Part(1, 1, "0" * 64)
        return {"gone": gone} if len(turns) == 1 else turns[-1]

    monkeypatch.setattr(vault_record, "_stored", older)

    _read_all(clone)
    assert len(turns) == 2


HELD = ["a", "ab", "abc", "n-1", "n-10"]
ASKED = ["a", "b", "ab", "bc", "abc", "n-1", "n-1\nn-10", "", " a", "n-", "a\r", "\ud800"]


@pytest.mark.parametrize("end", ["\n", "\r\n", ""])
@pytest.mark.parametrize("more", [0, vault_clone.vault_shapes.FEW_NAMES])
def test_the_search_for_an_id_gives_the_same_answer_as_the_whole_list(
    tmp_path: Path, bare: Path, end: str, more: int
) -> None:
    clone, _state = _machine(tmp_path, bare, "m")
    clone.folder.mkdir(parents=True, exist_ok=True)
    path = clone.folder / vault_clone.VALID_NAME
    path.write_bytes(((end or "\n").join(HELD) + end).encode())
    asked = [*ASKED, *(f"none-{n}" for n in range(more))]

    assert vault_clone.landed(clone, asked) == vault_clone.valid_ids(clone).intersection(asked)

    path.unlink()
    assert vault_clone.landed(clone, asked) == set()

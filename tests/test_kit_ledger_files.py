from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests.kit_deployment_helpers import KIT_RELATIVE, REPO_ROOT, _load, events, snapshot

CLI = REPO_ROOT / KIT_RELATIVE / "cli.py"
READERS = ("list", "ready", "stats", "fsck")
RECORD = "demo-one"

cli = _load(CLI, "kit_ledger_files_test_cli")


def test_authoritative_event_discovery_excludes_derived_files(tmp_path: Path) -> None:
    for name in (
        "events-0002.jsonl",
        "events-0001.jsonl",
        "pending-worker.jsonl",
        "snapshot.jsonl",
        "checkpoint-0001.jsonl",
        ".events.lock",
        "template.json",
    ):
        (tmp_path / name).write_text("fixture", encoding="utf-8")

    names = [path.name for path in events.ledger_files.ledger_paths(tmp_path)]

    assert names == ["events-0001.jsonl", "events-0002.jsonl", "pending-worker.jsonl"]
    assert events.ledger_paths(tmp_path) == events.ledger_files.ledger_paths(tmp_path)


def _command(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True,
        encoding="utf-8",
        text=True,
        check=False,
    )


def _exit_codes(ledger: Path) -> dict[str, int]:
    return {
        verb: cli.invoke(cli.arguments.parser().parse_args([verb, str(ledger)]))[0]
        for verb in READERS
    }


def _note(ledger: Path, text: str, *, writer: str = "") -> None:
    events.append(
        ledger,
        [events.Draft(RECORD, events.KIND_NOTE, {"text": text})],
        actor="test",
        writer=writer,
    )


def _texts(ledger: Path) -> list[object]:
    found, quarantined = events.read_events(ledger)
    assert quarantined == []
    return [event.payload["text"] for event in found if event.kind == events.KIND_NOTE]


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    directory = tmp_path / "ledger"
    events.append(
        directory,
        [events.Draft(RECORD, events.KIND_CREATED, {"title": "a record"})],
        actor="test",
        writer="",
    )
    _note(directory, "complete")
    return directory


def _torn(whole: bytes, tear: str) -> bytes:
    if tear == "inside-the-json":
        return whole[: len(whole) // 2]
    if tear == "inside-a-character":
        return whole[: whole.index("順".encode()) + 1]
    return whole[: len(whole) // 2] + b"\0" * 64


@pytest.mark.parametrize("name", [events.INITIAL_LOG_NAME, "pending-lane-one.jsonl"])
@pytest.mark.parametrize("tear", ["inside-the-json", "inside-a-character", "zero-filled"])
def test_a_write_after_a_torn_line_keeps_every_reader_working(
    ledger: Path, tear: str, name: str
) -> None:
    log = ledger / name
    if log == events.pending_path(ledger, "lane-one"):
        (ledger.parent / ".git").mkdir()
        (ledger.parent / ".git/HEAD").write_text("ref: refs/heads/lane-one\n", encoding="utf-8")
        _note(ledger, "in the shard", writer="lane-one")
    kept = _texts(ledger)
    before = log.read_bytes()
    events.append(ledger, [events.Draft(RECORD, events.KIND_NOTE, {"text": "torn 順"})])
    log.write_bytes(before + _torn(log.read_bytes()[len(before) :], tear))
    assert _exit_codes(ledger) == dict.fromkeys(READERS, 0)

    first = _command("comment", str(ledger), RECORD, "--text", "after the tear")
    second = _command("comment", str(ledger), RECORD, "--text", "one more")

    assert (first.returncode, second.returncode) == (0, 0), first.stdout + second.stdout
    assert log.read_bytes().startswith(before)
    assert _texts(ledger) == [*kept, "after the tear", "one more"]
    assert _exit_codes(ledger) == dict.fromkeys(READERS, 0)
    assert log.name in first.stderr
    assert second.stderr == ""


@pytest.mark.parametrize("before", [b"\n", b"\n  ", b""], ids=["alone", "spaces", "joined"])
@pytest.mark.parametrize(
    "after",
    [b"", b"\0\0", b'{"torn', b'"actor":"te', b"{}"],
    ids=["end", "zeros", "fragment", "overwritten-fragment", "no-event"],
)
def test_the_repair_keeps_each_complete_event_of_the_last_line(
    ledger: Path, before: bytes, after: bytes
) -> None:
    log = ledger / events.INITIAL_LOG_NAME
    whole = log.read_bytes()
    first, last = whole.splitlines()
    log.write_bytes(first + before + last + after)
    assert _texts(ledger) == ["complete"]

    _note(ledger, "next")

    assert log.read_bytes().startswith(whole)
    assert _texts(ledger) == ["complete", "next"]


@pytest.mark.skipif(sys.platform == "win32", reason="file modes and links are POSIX")
def test_the_repair_keeps_the_mode_and_the_link_of_the_file(ledger: Path, tmp_path: Path) -> None:
    log = ledger / events.INITIAL_LOG_NAME
    target = tmp_path / "elsewhere.jsonl"
    log.rename(target)
    log.symlink_to(target)
    target.write_bytes(target.read_bytes() + b'{"torn')
    target.chmod(0o664)

    _note(ledger, "next")

    assert log.is_symlink()
    assert target.stat().st_mode & 0o777 == 0o664
    assert _texts(ledger) == ["complete", "next"]


def test_a_complete_last_line_without_its_line_end_is_kept(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log = ledger / events.INITIAL_LOG_NAME
    whole = log.read_bytes()
    log.write_bytes(whole.removesuffix(b"\n"))

    _note(ledger, "next")

    assert log.read_bytes().startswith(whole)
    assert _texts(ledger) == ["complete", "next"]
    assert capsys.readouterr().err == ""


def test_compaction_leaves_the_torn_line_of_a_shard_behind(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _note(ledger, "in the shard", writer="lane-one")
    shard = events.pending_path(ledger, "lane-one")
    with shard.open("ab") as stream:
        stream.write(b'{"actor":"test","id":"demo-one#ev-')

    snapshot.compact(ledger)

    assert events.pending_paths(ledger) == []
    assert _texts(ledger) == ["complete", "in the shard"]
    assert _exit_codes(ledger) == dict.fromkeys(READERS, 0)
    assert shard.name in capsys.readouterr().err


def test_fsck_names_the_step_that_repairs_a_broken_inner_line(ledger: Path) -> None:
    log = ledger / events.INITIAL_LOG_NAME
    lines = log.read_text(encoding="utf-8").splitlines(keepends=True)
    log.write_text("".join([lines[0], '{"actor":"te\n', *lines[1:]]), encoding="utf-8")
    assert _exit_codes(ledger) == {"list": 1, "ready": 1, "stats": 1, "fsck": 2}

    [found] = json.loads(_command("fsck", str(ledger)).stdout)["findings"]
    assert f"delete line 2 of {log.as_posix()}" in found["detail"]
    assert f"`fsck {ledger.as_posix()}`" in found["detail"]

    log.write_text("".join(lines), encoding="utf-8")
    assert _exit_codes(ledger) == dict.fromkeys(READERS, 0)

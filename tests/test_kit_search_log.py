from __future__ import annotations

import json
import subprocess
import time
from typing import TYPE_CHECKING, Any

import pytest

from tests.test_kit_search import (
    _ask,
    _created,
    _ids,
    _reader,
    bare,
    cli,
    search,
    search_log,
    vault_clone,
    vault_queue,
)
from tests.test_kit_vault_share import _machine
from tests.test_kit_vault_view import _carry, _ev, _push

if TYPE_CHECKING:
    from pathlib import Path

__all__ = ["bare"]


@pytest.mark.parametrize("harm", ["deleted", "cut", "garbage", "one line lost", "two bytes"])
def test_a_damaged_stored_log_is_built_new_and_gives_the_same_answer(
    tmp_path: Path, bare: Path, capsys: pytest.CaptureFixture[str], harm: str
) -> None:
    clone = _reader(tmp_path, bare, [_created(f"acme-a{n}", f"needle {n}") for n in range(3)])
    before = _ask(clone, "needle")
    log = clone.folder / vault_clone.EVENTS_NAME
    held = log.read_bytes()
    assert capsys.readouterr().err.count(search.RENEWED) == 1
    assert _ask(clone, "needle") == before
    assert capsys.readouterr().err == ""
    if harm == "deleted":
        log.unlink()
    elif harm == "cut":
        log.write_bytes(held[: len(held) // 2])
    elif harm == "two bytes":
        log.write_bytes(held.replace(b"needle", b"\0\0edle", 1))
    elif harm == "one line lost":
        log.write_bytes(b"".join(held.splitlines(keepends=True)[:-1]))
    else:
        log.write_bytes(held.replace(b"needle", b"nee\xff\n{", 1))

    after = _ask(clone, "needle")

    assert after == before
    assert after["found"] == 3
    assert log.read_bytes() == held
    assert capsys.readouterr().err.count(search.RENEWED) == 1


def test_a_warm_search_of_5000_records_parses_only_the_lines_near_a_match(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = [_created(f"acme-a{n}", f"title {n}", notes="words " * 8) for n in range(5000)]
    made += [_ev("acme-a7", "comment", {"text": "one rare needle"}, 2)]
    clone = _reader(tmp_path, bare, made)
    _ask(clone, "needle")
    logs: list[Any] = []

    class Counted(search_log.Log):
        def __init__(self, stream: Any, name: str) -> None:
            super().__init__(stream, name)
            logs.append(self)

    def refuse(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("a warm search started a program")

    monkeypatch.setattr(search_log, "Log", Counted)
    monkeypatch.setattr(subprocess, "Popen", refuse)

    report = _ask(clone, "needle")

    assert _ids(report) == ["acme-a7"]
    assert report["searched"].startswith("5000 ")
    assert len(logs) == 1
    assert len(logs[0].scan.owners) >= len(made)
    assert logs[0].lines_parsed <= 4


def test_a_part_of_a_word_reads_no_more_records_than_the_whole_word(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = [_created(f"acme-a{n}", f"launcher {n}") for n in range(300)]
    made += [
        _ev(f"acme-a{n}", "comment", {"text": "other"}, seq)
        for n in range(300)
        for seq in range(2, 8)
    ]
    clone = _reader(tmp_path, bare, made)
    _ask(clone, "launcher")
    parsed: list[int] = []
    real = search_log.Log.lines_of

    def counted(self: Any, records: Any) -> Any:
        found = real(self, records)
        parsed.append(sum(map(len, found.values())))
        return found

    monkeypatch.setattr(search_log.Log, "lines_of", counted)

    whole, part = _ask(clone, "launcher"), _ask(clone, "launch")

    assert _ids(whole) == _ids(part)
    assert whole["found"] == part["found"] == 300
    assert parsed == [70, 70]


@pytest.mark.parametrize("shared", [True, False])
def test_a_claim_of_an_id_that_was_never_created_is_no_record(
    tmp_path: Path, bare: Path, shared: bool
) -> None:
    claim: dict[str, object] = {"kind": "claim", "record": "acme-nosuch1"}
    made = _carry([_created("acme-a1", "a needle")])
    _push(tmp_path, bare, "m1", [*made, claim] if shared else made)
    clone, state = _machine(tmp_path, bare, "reader")
    if not shared:
        _ask(clone, "needle")
        origin = vault_queue.Origin("s1", False, time.time)
        vault_queue.write(clone, [claim], state=state, origin=origin)

    report = _ask(clone, "acme-nosuch1")

    assert (report["found"], report["hits"]) == (0, [])
    assert report["searched"].startswith("1 open and closed")


def test_a_waiting_comment_does_not_bring_a_deleted_record_back_into_a_count(
    tmp_path: Path, bare: Path
) -> None:
    made = [_created("acme-a1", "a needle"), _created("acme-b1", "a needle")]
    made += [_ev("acme-b1", "tombstone", {"reason": "made by mistake"}, 2)]
    _push(tmp_path, bare, "m1", _carry(made))
    clone, state = _machine(tmp_path, bare, "reader")
    _ask(clone, "needle")
    late = _carry([_ev("acme-b1", "comment", {"text": "late needle"}, 3)])
    origin = vault_queue.Origin("s1", False, time.time)
    vault_queue.write(clone, late, state=state, origin=origin)

    report = _ask(clone, "needle")

    assert (_ids(report), report["found"], report["more"]) == (["acme-a1"], 1, 0)
    assert report["searched"].startswith("1 open and closed")


def test_fields_named_like_the_parts_of_a_line_do_not_hide_a_record(
    tmp_path: Path, bare: Path
) -> None:
    odd = {"kind": "tombstone", "record": "acme-other", "session": "s", "writer": "w"}
    made = _ev("acme-a1", "created", {"title": "a needle", "issue_type": "task", **odd})
    clone = _reader(tmp_path, bare, [made])

    assert _ids(_ask(clone, "needle")) == ["acme-a1"]
    assert _ids(_ask(clone, "acme-a1")) == ["acme-a1"]


def test_a_file_that_cannot_be_read_is_refused_by_name_without_its_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def unreadable(*_args: Any) -> None:
        raise PermissionError(13, "Permission denied", "/private/place/valid.jsonl")

    ledger = tmp_path / "ledger"
    assert cli.main(["create", str(ledger), "--prefix", "demo", "--title", "launcher"]) == 0
    capsys.readouterr()
    monkeypatch.setattr(search, "_plain", unreadable)

    assert search.main([str(ledger), "launcher"], {}) == 1

    refused = json.loads(capsys.readouterr().out)["refused"]
    assert "could not read valid.jsonl (Permission denied)" in refused
    assert "/private" not in refused


def test_encoded_data_in_an_artifact_is_not_searched(tmp_path: Path, bare: Path) -> None:
    body: dict[str, object] = {"artifact": "needle", "body": "needle " + "QUJDzzqq" * 60}
    made = [_created("acme-a1", "a picture"), _ev("acme-a1", "artifact", body, 2)]
    clone = _reader(tmp_path, bare, made)

    assert _ask(clone, "zzqq")["found"] == 0


def test_a_damaged_local_ledger_is_an_error_and_never_nothing_found(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger = tmp_path / "ledger"
    assert cli.main(["create", str(ledger), "--prefix", "demo", "--title", "launcher"]) == 0
    capsys.readouterr()
    (log,) = ledger.glob("*.jsonl")
    log.write_bytes(log.read_bytes() + b"{broken\n")

    assert cli.main(["search", str(ledger), "absent"]) == 1
    assert "cannot be read" in json.loads(capsys.readouterr().out)["refused"]

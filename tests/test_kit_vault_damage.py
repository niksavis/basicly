from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from tests.test_kit_vault_cli_wiring import LEDGER, _clone, _environment, cli, vault_queue
from tests.test_kit_vault_share import bare
from tests.test_kit_vault_trouble import Run, _synced_record, run

__all__ = ["_environment", "bare", "run"]

CUT = b'{"id": "cut", "payload": {"text": "keep me'
READERS = [
    ["comment", LEDGER, "RECORD", "a good one"],
    ["comment", "RECORD", "--text", "a good one", "--vault", "VAULT"],
    ["claim", "RECORD", "--vault", "VAULT"],
    ["unassign", "RECORD", "--take", "--vault", "VAULT"],
    ["list", LEDGER],
    ["ready", LEDGER],
    ["blocked", LEDGER],
    ["stats", LEDGER],
    ["show", LEDGER, "RECORD"],
    ["dor", LEDGER, "RECORD"],
    ["migrate-fields", LEDGER],
    ["sync", "--vault", "VAULT"],
    ["fetch", "--vault", "VAULT"],
    ["status", "--vault", "VAULT"],
    ["fsck", "--vault", "VAULT"],
    ["fsck", "--repair", "--vault", "VAULT"],
    ["commit-msg", "--vault", "VAULT", "MESSAGE"],
    *(["hook", event, "--vault", "VAULT"] for event in ("session-start", "prompt")),
    *(["hook", event, "--vault", "VAULT"] for event in ("stop", "session-end")),
]


@pytest.fixture(autouse=True)
def fresh_process(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(vault_queue, "_NAMED", set())


@pytest.mark.parametrize("argv", READERS, ids=" ".join)
def test_each_command_that_reads_the_queue_names_a_damaged_line_once(
    tmp_path: Path,
    bare: Path,
    run: Run,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
) -> None:
    record = _synced_record(run, bare)
    message = tmp_path / "message"
    message.write_text(f"fix: repair a thing ({record})\n", encoding="utf-8")
    run("list", LEDGER)
    queue = _clone(tmp_path, bare).folder / vault_queue.QUEUE_NAME
    named = {"RECORD": record, "VAULT": str(bare), "MESSAGE": str(message)}

    for end in (b"", b"\n"):
        vault_queue._NAMED.clear()
        queue.write_bytes(CUT + end)
        cli.main([named.get(word, word) for word in argv])

        shown = capsys.readouterr()
        json.loads(shown.out)
        assert shown.err.count("damaged lines in the vault queue") == 1
        assert "keep me" in shown.err
        assert CUT in queue.read_bytes()


@pytest.mark.parametrize(
    "damaged",
    [
        CUT + b"\n",
        b'["keep me"]\n',
        b'{"text": "keep me\r here\n',
        b'{"text": "keep me\r\n',
        '{"text": "keep me 順'.encode()[:-1] + b"\n",
        b'{"text": "keep me \xe9"}\n',
    ],
)
def test_no_write_and_no_sync_changes_a_damaged_line(
    tmp_path: Path, bare: Path, run: Run, damaged: bytes
) -> None:
    record = _synced_record(run, bare)
    queue = _clone(tmp_path, bare).folder / vault_queue.QUEUE_NAME
    queue.write_bytes(damaged)

    assert run("comment", LEDGER, record, "a good one")[0] == 0
    assert run("sync", "--vault", str(bare))[0] == 0
    assert run("hook", "stop", "--vault", str(bare))[0] == 0
    assert run("fsck", "--repair", "--vault", str(bare))[0] == 0

    assert queue.read_bytes() == damaged


def test_a_line_that_another_process_still_writes_is_not_damaged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    queue = tmp_path / vault_queue.QUEUE_NAME
    queue.write_bytes(b'{"id": "one", "te')
    pause = time.sleep

    def writes_the_rest(_seconds: float) -> None:
        with queue.open("ab") as stream:
            stream.write(b'xt": "done"}\n')
        pause(0)

    monkeypatch.setattr(vault_queue.time, "sleep", writes_the_rest)

    assert vault_queue.pending(queue) == [{"id": "one", "text": "done"}]
    assert capsys.readouterr().err == ""


def test_the_damage_report_hides_a_secret_and_control_characters(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = "/ho" + "me/private-agent/demo"
    queue = tmp_path / vault_queue.QUEUE_NAME
    queue.write_bytes(f'{{"text": "{folder} {chr(27)}[31m\n'.encode())

    vault_queue.pending(queue)

    said = capsys.readouterr().err
    assert "damaged lines in the vault queue" in said
    assert f"remove the line from {queue}" in said
    assert "private-agent" not in said
    assert chr(27) not in said


def test_the_damage_report_never_goes_to_the_output_of_the_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    queue = tmp_path / vault_queue.QUEUE_NAME
    queue.write_bytes(CUT + b"\n")
    monkeypatch.setattr(vault_queue.sys, "stderr", None)

    vault_queue.pending(queue)

    assert capsys.readouterr().out == ""


def test_a_later_damaged_line_is_named_too(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    queue = tmp_path / vault_queue.QUEUE_NAME
    for count in (1, 1, 2):
        queue.write_bytes((CUT + b"\n") * count)
        vault_queue.pending(queue)

    assert capsys.readouterr().err.count("damaged lines") == 2

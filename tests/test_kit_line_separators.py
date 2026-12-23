from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.kit_deployment_helpers import KIT_RELATIVE, REPO_ROOT, _load, events
from tests.test_kit_vault_cli_wiring import LEDGER, _environment, _repo, vault_queue, vault_share
from tests.test_kit_vault_lifecycle import CRITERION, TRIGGER, _run
from tests.test_kit_vault_share import bare

__all__ = ["_environment", "bare"]

READERS = ("list", "ready", "stats", "fsck")
RECORD = "demo-one"
SEPARATORS = tuple(chr(code) for code in (0x0B, 0x0C, 0x1C, 0x1D, 0x1E, 0x85, 0x2028, 0x2029))

cli = _load(REPO_ROOT / KIT_RELATIVE / "cli.py", "kit_line_separators_test_cli")


def _named(separator: str) -> str:
    return f"{ord(separator):04x}"


def _codes(ledger: Path) -> dict[str, int]:
    return {
        verb: cli.invoke(cli.arguments.parser().parse_args([verb, str(ledger)]))[0]
        for verb in READERS
    }


def _notes(ledger: Path) -> list[object]:
    found, quarantined = events.read_events(ledger)
    assert quarantined == []
    return [event.payload["text"] for event in found if event.kind == events.KIND_NOTE]


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    created = events.Draft(RECORD, events.KIND_CREATED, {"title": "a record"})
    events.append(tmp_path, [created], actor="test", writer="")
    return tmp_path


@pytest.mark.parametrize("separator", SEPARATORS, ids=_named)
def test_a_comment_with_a_line_separator_stays_one_event(ledger: Path, separator: str) -> None:
    text = f"one{separator}two"

    events.append(
        ledger, [events.Draft(RECORD, events.KIND_NOTE, {"text": text})], actor="test", writer=""
    )

    assert _notes(ledger) == [text]
    assert _codes(ledger) == dict.fromkeys(READERS, 0)
    stored = (ledger / events.INITIAL_LOG_NAME).read_text(encoding="utf-8")
    assert len(stored.splitlines()) == 2


@pytest.mark.parametrize("separator", SEPARATORS, ids=_named)
def test_a_line_of_an_older_writer_is_read_as_one_event(
    ledger: Path, separator: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = f"one{separator}two"
    drafts = [events.Draft(RECORD, events.KIND_NOTE, {"text": text})]
    with monkeypatch.context() as older:
        older.setattr(events.ledger_files, "one_line", lambda encoded: encoded)
        events.append(ledger, drafts, actor="test", writer="")
    stored = (ledger / events.INITIAL_LOG_NAME).read_text(encoding="utf-8")
    assert json.dumps(text, ensure_ascii=False) in stored

    assert _notes(ledger) == [text]
    assert _codes(ledger) == dict.fromkeys(READERS, 0)


@pytest.mark.parametrize("vault", [False, True], ids=["ledger", "vault"])
def test_each_text_of_a_record_keeps_its_line_separators(
    tmp_path: Path, bare: Path, vault: bool
) -> None:
    text = "one" + "x".join(SEPARATORS) + "two"
    root = _repo(tmp_path, bare)
    if not vault:
        (root / ".basicly-tracker.toml").unlink()
    prefix = () if vault else ("--prefix", "demo")
    fields = (*prefix, "--field", "issue_type=task", "--description", f"{TRIGGER} {text}")
    record = _run(
        root, "create", LEDGER, "--title", text, *fields, "--acceptance", CRITERION + text
    )["record"]

    _run(root, "comment", LEDGER, record, "--text", text)

    shown = _run(root, "show", LEDGER, record)
    assert [row["text"] for row in shown["comment_log"]] == [text]
    assert shown["fields"]["title"] == text
    assert shown["fields"]["description"] == f"{TRIGGER} {text}"
    assert shown["fields"]["acceptance_criteria"] == CRITERION + text


def test_a_raw_line_in_the_queue_is_not_skipped(tmp_path: Path) -> None:
    queue = tmp_path / vault_queue.QUEUE_NAME
    line = {"id": "one", "payload": {"text": "x".join(SEPARATORS)}}
    queue.write_text(json.dumps(line, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")

    assert vault_queue.pending(queue) == [line]


def test_an_older_reader_gets_one_line_for_each_queued_event(tmp_path: Path) -> None:
    line = {"id": "one", "payload": {"text": "x".join(SEPARATORS)}}

    vault_queue._append(tmp_path / "queue", [line])

    stored = (tmp_path / "queue").read_text(encoding="utf-8")
    assert [json.loads(one) for one in stored.splitlines()] == [line]
    assert vault_share._text([line]) == stored

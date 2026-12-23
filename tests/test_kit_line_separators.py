from __future__ import annotations

import json
import runpy
import shutil
import sys
from pathlib import Path

import pytest

from basicly import merge, tracker
from tests.kit_deployment_helpers import KIT_RELATIVE, REPO_ROOT, _load, events
from tests.test_kit_vault_cli_wiring import LEDGER, _environment, _repo, vault_queue, vault_share
from tests.test_kit_vault_lifecycle import CRITERION, TRIGGER, _run
from tests.test_kit_vault_share import bare

__all__ = ["_environment", "bare"]

READERS = ("list", "ready", "stats", "fsck")
RECORD = "demo-one"
SEPARATORS = tuple(chr(code) for code in (0x0B, 0x0C, 0x1C, 0x1D, 0x1E, 0x85, 0x2028, 0x2029))

cli = _load(REPO_ROOT / KIT_RELATIVE / "cli.py", "kit_line_separators_test_cli")
vault_init = _load(REPO_ROOT / KIT_RELATIVE / "vault_init.py", "kit_line_separators_test_init")
vault_repair = _load(
    REPO_ROOT / KIT_RELATIVE / "vault_repair.py", "kit_line_separators_test_repair"
)
vault_migrate = _load(
    REPO_ROOT / KIT_RELATIVE / "vault_migrate.py", "kit_line_separators_test_migrate"
)
commit_hook = _load(
    REPO_ROOT / ".basicly/core/hooks/tracker-commit-msg.py", "kit_line_separators_test_commit_hook"
)
path_scan = _load(
    REPO_ROOT / ".basicly/core/hooks/tracker-path-scan.py", "kit_line_separators_test_path_scan"
)
OLD_TEXT = "one" + "x".join(SEPARATORS) + "two"
OLD_LINE = json.dumps({"id": "one", "record": RECORD, "text": OLD_TEXT}, ensure_ascii=False) + "\n"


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


def _older_note(ledger: Path, monkeypatch: pytest.MonkeyPatch, text: str) -> str:
    with monkeypatch.context() as older:
        older.setattr(events.ledger_files, "one_line", lambda encoded: encoded)
        draft = events.Draft(RECORD, events.KIND_NOTE, {"text": text})
        return str(events.append(ledger, [draft], actor="test", writer="")[0].id)


@pytest.mark.parametrize("target", ["old", "new"])
def test_a_withdrawal_keeps_each_other_line(
    ledger: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    ids = {"old": _older_note(ledger, monkeypatch, OLD_TEXT)}
    added = events.append(ledger, [events.Draft(RECORD, events.KIND_NOTE, {"text": "new"})])
    ids["new"] = added[0].id

    events.withdraw(ledger, ids[target], reason="a test")

    kept = {"old": "new", "new": OLD_TEXT}[target]
    assert _notes(ledger) == [
        events.WITHDRAWN_PLACEHOLDER if text != kept else kept for text in (OLD_TEXT, "new")
    ]
    assert _codes(ledger) == dict.fromkeys(READERS, 0)


def test_the_scrub_of_a_ledger_keeps_the_text_and_writes_one_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = "/ho" + "me/private-agent/demo"
    (tmp_path / KIT_RELATIVE).parent.mkdir(parents=True)
    skipped = shutil.ignore_patterns("__pycache__")
    shutil.copytree(REPO_ROOT / KIT_RELATIVE, tmp_path / KIT_RELATIVE, ignore=skipped)
    ledger = tracker.ledger_dir(tmp_path)
    ledger.mkdir(parents=True)
    events.append(ledger, [events.Draft(RECORD, events.KIND_CREATED, {"title": "a record"})])
    _older_note(ledger, monkeypatch, f"{OLD_TEXT} {folder}")

    assert tracker.scrub_ledger(tmp_path) == 1

    (text,) = _notes(ledger)
    assert str(text).startswith(OLD_TEXT)
    assert folder not in str(text)
    stored = (ledger / events.INITIAL_LOG_NAME).read_text(encoding="utf-8")
    assert len(stored.splitlines()) == 2
    assert merge.known_bead_ids(tmp_path) == {RECORD}


def test_the_ids_of_a_ledger_hold_a_record_with_an_old_line(tmp_path: Path) -> None:
    ledger = tracker.ledger_dir(tmp_path)
    ledger.mkdir(parents=True)
    (ledger / events.INITIAL_LOG_NAME).write_text(OLD_LINE, encoding="utf-8", newline="\n")

    assert merge.known_bead_ids(tmp_path) == {RECORD}
    assert commit_hook._ids_from_text(OLD_LINE, "record") == {RECORD}


def test_the_path_scan_counts_an_old_line_as_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(path_scan, "identity_pattern", lambda: None)
    named = json.dumps({"record": RECORD, "text": "/ho" + "me/private-agent/demo"})

    assert [line for _path, line, _rule in path_scan.findings("log", OLD_LINE + named)] == [2]


def test_each_vault_reader_takes_an_old_line_as_one_event(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    wanted = [json.loads(OLD_LINE)]
    shapes = vault_share.vault_clone.vault_shapes
    segment = tmp_path / "log/writer/00001.jsonl"
    segment.parent.mkdir(parents=True)
    old = OLD_LINE.replace('"id"', '"kind": "note", "id"')
    segment.write_text(old, encoding="utf-8", newline="\n")
    reader = tmp_path / "reader.py"
    reader.write_text(vault_init.genesis_files()["reader.py"], encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [str(reader), str(tmp_path)])

    runpy.run_path(str(reader))

    assert capsys.readouterr().out == f"{RECORD} note\n"
    assert shapes._lines(OLD_LINE, "batch") == wanted
    assert vault_repair._parse(OLD_LINE) == wanted


def test_a_migration_writes_one_line_for_each_event() -> None:
    event = json.loads(OLD_LINE)

    stored = vault_migrate._text([event]).decode("utf-8")

    assert [json.loads(line) for line in stored.splitlines()] == [event]

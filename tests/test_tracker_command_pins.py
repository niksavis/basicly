from __future__ import annotations

import json
import subprocess
from typing import TYPE_CHECKING

import pytest

from basicly import cli
from tests.flipped_tracker import flipped_repo, seed_records

if TYPE_CHECKING:
    from pathlib import Path

READY = "basicly-aaa"
HELD = "basicly-bbb"
DONE = "basicly-ccc"
SEEDED = [
    {
        "id": READY,
        "status": "open",
        "title": "open work",
        "priority": 1,
        "issue_type": "task",
        "description": "## Context\nWhen the ledger grows, I want a fold, so reads stay fast.",
        "acceptance_criteria": "When a fold runs, the ledger has fewer events.",
    },
    {"id": HELD, "status": "in_progress", "title": "held work"},
    {"id": DONE, "status": "closed", "title": "done work"},
]
LIST_RECORD_KEYS = {
    "artifacts",
    "checkpoints",
    "comments",
    "contested",
    "dates",
    "dependencies",
    "fields",
    "max_seq",
    "record",
    "status",
    "tombstoned",
    "totals",
}
SHOW_KEYS = {
    "ancestors",
    "artifacts",
    "blocking",
    "checkpoints",
    "comment_log",
    "comments",
    "conflicts",
    "contested",
    "dates",
    "dependencies",
    "dependents",
    "fields",
    "holder",
    "map",
    "max_seq",
    "owed",
    "parent_waits",
    "process",
    "record",
    "remedy",
    "status",
    "tombstoned",
    "totals",
    "waits",
}
DATE_KEYS = {"assigned", "closed", "created", "updated"}
TOTAL_KEYS = {"attempts", "events", "spend_micros", "status"}
PROCESS_KEYS = {
    "confirmation",
    "confirmation_current",
    "owed",
    "review",
    "review_current",
    "revision",
}
READY_ROW_KEYS = {"holder", "rank", "record", "score", "title"}
SORT = "priority ASC, dependents DESC, id ASC"


@pytest.fixture(autouse=True)
def no_spawn(monkeypatch: pytest.MonkeyPatch) -> None:

    def refuse(cmd: list[str], **_kwargs: object) -> None:
        pytest.fail(f"a tracker command spawned a process: {cmd}")

    monkeypatch.setattr(subprocess, "run", refuse)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = flipped_repo(tmp_path)
    (root / "basicly.toml").write_text(
        '[tracker]\nmode = "owned"\nprefix = "basicly"\n', encoding="utf-8"
    )
    seed_records(root, SEEDED)
    monkeypatch.chdir(root)
    return root


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = cli.main(["tracker", *argv])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _json(capsys: pytest.CaptureFixture[str], *argv: str) -> dict:
    code, out, err = _run(capsys, *argv)
    assert code == 0, err
    return json.loads(out)


@pytest.mark.usefixtures("repo")
def test_tracker_list_prints_count_and_every_record_with_its_keys(
    capsys: pytest.CaptureFixture[str],
) -> None:
    listed = _json(capsys, "list")

    assert set(listed) == {"count", "records"}
    assert listed["count"] == 3
    records = {record["record"]: record for record in listed["records"]}
    assert list(records) == [READY, HELD, DONE]
    for record in records.values():
        assert set(record) == LIST_RECORD_KEYS
        assert set(record["dates"]) == DATE_KEYS
        assert set(record["totals"]) == TOTAL_KEYS
    assert {key: record["status"] for key, record in records.items()} == {
        READY: "open",
        HELD: "in_progress",
        DONE: "closed",
    }
    assert records[READY]["fields"]["title"] == "open work"
    assert records[READY]["fields"]["priority"] == "1"
    assert records[DONE]["dates"]["closed"] is not None


@pytest.mark.usefixtures("repo")
def test_tracker_show_prints_every_key_of_a_shaped_record(
    capsys: pytest.CaptureFixture[str],
) -> None:
    shown = _json(capsys, "show", READY)

    assert set(shown) == SHOW_KEYS
    assert set(shown["process"]) == PROCESS_KEYS
    assert shown["record"] == READY
    assert shown["status"] == "open"
    assert shown["holder"] is None
    assert shown["owed"] == []
    assert shown["blocking"] == []
    assert shown["fields"] == {
        "acceptance_criteria": "When a fold runs, the ledger has fewer events.",
        "description": "## Context\nWhen the ledger grows, I want a fold, so reads stay fast.",
        "issue_type": "task",
        "priority": "1",
        "title": "open work",
    }
    assert shown["process"]["owed"] == ["## Confirmation Plan"]


@pytest.mark.usefixtures("repo")
def test_tracker_show_names_the_sections_an_unshaped_record_owes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    shown = _json(capsys, "show", HELD)

    assert shown["owed"][:2] == ["## Context", "## Acceptance Criteria"]
    assert shown["blocking"][:2] == ["## Context", "## Acceptance Criteria"]
    assert "under ## Context" in shown["remedy"]


@pytest.mark.usefixtures("repo")
def test_tracker_ready_json_pins_schema_sort_and_row_keys(
    capsys: pytest.CaptureFixture[str],
) -> None:
    ready = _json(capsys, "ready", "--json")

    assert set(ready) == {"count", "records", "schema", "sort"}
    assert ready["schema"] == "basicly.scheduler.v1"
    assert ready["sort"] == SORT
    assert ready["count"] == 1
    assert ready["records"] == [
        {"holder": None, "rank": 1, "record": READY, "score": 2000, "title": "open work"}
    ]
    assert set(ready["records"][0]) == READY_ROW_KEYS


@pytest.mark.usefixtures("repo")
def test_tracker_ready_table_heads_with_the_count_and_the_sort(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, _err = _run(capsys, "ready")

    assert code == 0
    lines = out.splitlines()
    assert lines[0] == f"Ready (1, {SORT})"
    for column in ("rank", "score", "record", "title"):
        assert column in lines[2]
    row = next(line for line in lines if READY in line)
    assert "open work" in row and "2000" in row


@pytest.mark.usefixtures("repo")
def test_tracker_write_update_prints_the_recorded_field_and_reads_back(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, _err = _run(capsys, "write", "--", "update", READY, "-p", "2")

    assert (code, out) == (0, f"recorded: {READY} --priority=2\n")
    assert _json(capsys, "show", READY)["fields"]["priority"] == 2


@pytest.mark.usefixtures("repo")
def test_tracker_write_comment_prints_recorded_comment_and_reads_back(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, _err = _run(capsys, "write", "--", "comments", "add", READY, "a note")

    assert (code, out) == (0, f"recorded: {READY} comment\n")
    log = _json(capsys, "show", READY)["comment_log"]
    assert [entry["text"] for entry in log] == ["a note"]


@pytest.mark.usefixtures("repo")
def test_tracker_write_create_json_prints_the_minted_id(
    capsys: pytest.CaptureFixture[str],
) -> None:
    created = _json(capsys, "write", "--", "create", "a new task", "-t", "task", "--json")

    assert created["id"].startswith("basicly-")
    shown = _json(capsys, "show", created["id"])
    assert shown["fields"]["title"] == "a new task"
    assert shown["status"] == "open"


@pytest.mark.usefixtures("repo")
def test_tracker_write_to_an_unknown_record_is_refused_and_names_it(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, err = _run(capsys, "write", "--", "update", "basicly-zzz", "-p", "2")

    assert code == 1
    assert out == ""
    assert err.startswith(
        "not recorded: update basicly-zzz -p 2 names a record the ledger does not hold: "
        "basicly-zzz."
    )

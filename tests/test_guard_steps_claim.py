from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.test_guard_steps import _context, _edit, nudge

CLAIM = "python3 .basicly/core/kit/tracker/cli.py claim .basicly/ledger acme-1a2b"


def _project(tmp_path: Path, tracker: str) -> Path:
    project = tmp_path / "app"
    project.mkdir()
    if tracker == "ledger":
        (project / ".basicly/ledger").mkdir(parents=True)
    elif tracker == "vault":
        (project / ".basicly-tracker.toml").write_text("", encoding="utf-8")
    return project


def _transcript(tmp_path: Path, kind: str, text: str) -> str:
    path = tmp_path / "session.jsonl"
    part = {"type": kind, "input": {"command": text}}
    path.write_text(json.dumps({"message": {"content": [part]}}) + "\n", encoding="utf-8")
    return str(path)


@pytest.mark.parametrize(("tracker", "staged"), [("ledger", True), ("vault", False)])
def test_the_first_edit_names_the_claim_command_once(
    tmp_path: Path, tracker: str, staged: bool
) -> None:
    project = _project(tmp_path, tracker)

    text = _context(nudge.before_write(_edit("src/app.py"), project))

    assert "claim .basicly/ledger RECORD" in text
    assert ("git add .basicly/ledger" in text) is staged
    assert "do not guess" in text
    assert nudge.before_write(_edit("src/other.py"), project) is None


def test_a_project_without_a_tracker_gets_no_claim_line(tmp_path: Path) -> None:
    assert nudge.before_write(_edit("src/app.py"), _project(tmp_path, "none")) is None


@pytest.mark.parametrize(
    "command",
    [
        CLAIM,
        "basicly tracker claim acme-1a2b",
        "python3 .basicly/core/kit/tracker/cli.py start .basicly/ledger --type task",
        '"$K" claim .basicly/ledger acme-1a2b',
    ],
)
def test_a_session_that_ran_the_claim_gets_no_claim_line(tmp_path: Path, command: str) -> None:
    payload = _edit("src/app.py") | {"transcript_path": _transcript(tmp_path, "tool_use", command)}

    assert nudge.before_write(payload, _project(tmp_path, "ledger")) is None


@pytest.mark.parametrize(
    ("kind", "command"),
    [
        ("text", CLAIM),
        ("tool_use", "python3 .basicly/core/kit/tracker/cli.py show .basicly/ledger acme-1a2b"),
        ("tool_use", "basicly tracker ready; echo claim"),
    ],
)
def test_a_claim_command_that_did_not_run_keeps_the_line(
    tmp_path: Path, kind: str, command: str
) -> None:
    payload = _edit("src/app.py") | {"transcript_path": _transcript(tmp_path, kind, command)}

    assert "claim" in _context(nudge.before_write(payload, _project(tmp_path, "ledger")))


def test_a_missing_transcript_keeps_the_line(tmp_path: Path) -> None:
    payload = _edit("src/app.py") | {"transcript_path": str(tmp_path / "gone.jsonl")}

    assert "claim" in _context(nudge.before_write(payload, _project(tmp_path, "ledger")))


def test_a_first_test_edit_gets_both_lines(tmp_path: Path) -> None:
    text = _context(nudge.before_write(_edit("tests/test_x.py"), _project(tmp_path, "ledger")))

    assert "test-discipline" in text and "claim .basicly/ledger RECORD" in text

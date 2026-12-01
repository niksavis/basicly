from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / ".basicly" / "core" / "kit" / "orch"))

log = importlib.import_module("orch_lessons.log")
classes = importlib.import_module("orch_relay.classes")
messages = importlib.import_module("orch_relay.messages")
record = importlib.import_module("orch_relay.record")
cli = importlib.import_module("orch_lessons.cli")

DECIDE = frozenset({classes.ASK_FIRST, classes.COUNCIL_DECIDES})
APPROVE = frozenset({classes.PERSON_APPROVES, classes.COUNCIL_DECIDES})


def test_a_settings_file_edit_is_an_item_the_person_approves() -> None:
    assert classes.item_class("settings-file-edit") == classes.PERSON_APPROVES
    classes.require_class("settings-file-edit", APPROVE, "orch approve")

    with pytest.raises(
        log.RefusedError,
        match=r"orch decide refuses 'settings-file-edit': .*relay it with orch approve",
    ):
        classes.require_class("settings-file-edit", DECIDE, "orch decide")


def test_orch_approve_writes_the_relayed_settings_file_edit(tmp_path: Path) -> None:
    cli_path = tmp_path / record.TRACKER_CLI
    cli_path.parent.mkdir(parents=True)
    cli_path.write_text("", encoding="utf-8")
    written: list[list[str]] = []

    def run(argv: list[str]) -> str:
        written.append(argv)
        return ""

    writer = messages.Writer(record.Tracker(tmp_path, run), lambda _text: None)
    act = messages.Action("settings-file-edit", "x-0", "app", "edit .codex/hooks.json", [])

    text = writer.approve(act, "go", board_task="51")

    assert '"go"' in text and "settings-file-edit" in text
    assert written[-1][-2:] == ["x-0", text]


@pytest.mark.parametrize("group", ["decide", "approve"])
def test_both_relay_commands_accept_the_settings_file_edit_item(group: str) -> None:
    parsed = cli.parser().parse_args([
        group,
        "--item",
        "settings-file-edit",
        "--repo",
        "app",
        "--action",
        "edit .codex/hooks.json",
        *(["--words", "go"] if group == "approve" else []),
        *(
            []
            if group == "approve"
            else [
                *("--rule", "r", "--rule-date", "2026-11-18", "--reason", "r"),
                *("--condition", "c", "--proof", "p", "--if-proof-fails", "f"),
            ]
        ),
    ])

    assert parsed.item == "settings-file-edit"


OWNER_ITEMS = ["reversible-delete", "rule-change", "deploy", "settings-file-edit"]
ROUTE = r"as a board task, then relay it with orch approve --board-task ID"


@pytest.mark.parametrize("item", OWNER_ITEMS)
def test_an_owner_item_is_approved_only_with_the_board_task_that_shows_it_to_the_person(
    item: str,
) -> None:
    written: list[tuple[str, str]] = []

    class Recorder:
        def comment(self, name: str, text: str) -> None:
            written.append((name, text))

    tracker: object = Recorder()
    writer = messages.Writer(tracker, lambda _text: None)  # type: ignore[arg-type]
    act = messages.Action(item, "x-0", "app", "do it")
    for missing in ("", " ", "task 51"):
        with pytest.raises(log.RefusedError, match=r"without --board-task ID.*task_assign"):
            writer.approve(act, "go", board_task=missing)
    assert written == []

    text = writer.approve(act, "go", board_task="51")

    assert "Board task: 51" in text.splitlines()
    why = messages.Decision("r", "2026-11-19", "r", "c", "p", "f")
    with pytest.raises(log.RefusedError, match=ROUTE):
        writer.decide(act, why)

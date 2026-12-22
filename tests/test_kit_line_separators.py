from __future__ import annotations

from pathlib import Path

import pytest

from tests.kit_deployment_helpers import KIT_RELATIVE, REPO_ROOT, _load, events
from tests.test_kit_vault_cli_wiring import LEDGER, _environment, _repo
from tests.test_kit_vault_lifecycle import _create, _run
from tests.test_kit_vault_share import bare

__all__ = ["_environment", "bare"]

READERS = ("list", "ready", "stats", "fsck")
RECORD = "demo-one"
SEPARATORS = tuple(chr(code) for code in (0x0B, 0x0C, 0x1C, 0x1D, 0x1E, 0x85, 0x2028, 0x2029))

cli = _load(REPO_ROOT / KIT_RELATIVE / "cli.py", "kit_line_separators_test_cli")


def _named(separator: str) -> str:
    return f"{ord(separator):04x}"


@pytest.mark.parametrize("separator", SEPARATORS, ids=_named)
def test_a_comment_with_a_line_separator_stays_one_event(tmp_path: Path, separator: str) -> None:
    text = f"one{separator}two"
    events.append(
        tmp_path,
        [
            events.Draft(RECORD, events.KIND_CREATED, {"title": "a record"}),
            events.Draft(RECORD, events.KIND_NOTE, {"text": text}),
        ],
        actor="test",
        writer="",
    )

    found, quarantined = events.read_events(tmp_path)
    codes = {
        verb: cli.invoke(cli.arguments.parser().parse_args([verb, str(tmp_path)]))[0]
        for verb in READERS
    }

    assert quarantined == []
    assert [event.payload["text"] for event in found if event.kind == events.KIND_NOTE] == [text]
    assert codes == dict.fromkeys(READERS, 0)


def test_a_vault_comment_with_line_separators_is_kept(tmp_path: Path, bare: Path) -> None:
    text = "one" + "x".join(SEPARATORS) + "two"
    root = _repo(tmp_path, bare)
    record = _create(root, "a record")

    _run(root, "comment", LEDGER, record, "--text", text)

    shown = _run(root, "show", LEDGER, record)
    assert [row["text"] for row in shown["comment_log"]] == [text]

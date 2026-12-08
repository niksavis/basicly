from __future__ import annotations

import hashlib
import importlib
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / ".basicly" / "core" / "kit" / "orch"))

log = importlib.import_module("orch_lessons.log")
messages = importlib.import_module("orch_relay.messages")

T0 = datetime(2026, 12, 8, 16, 0, tzinfo=UTC)


class Recorder:
    def __init__(self) -> None:
        self.written: list[tuple[str, str]] = []

    def comment(self, name: str, text: str) -> None:
        self.written.append((name, text))


def approve(action: str, diff: Path, digest: str, tracker: Recorder) -> str:
    writer = messages.Writer(tracker, lambda _text: None, lambda: T0)  # type: ignore[arg-type]
    act = messages.Action("rule-change", "x-0", "app", action, [])
    return writer.approve(act, "go", True, "51", messages.ExactDiff(diff, digest))


def test_approve_takes_a_diff_with_angle_brackets_from_a_file_with_its_sha256(
    tmp_path: Path,
) -> None:
    diff = tmp_path / "rules.diff"
    diff.write_text('-    "rm -r <scratchpad>/x"\n+    "rm -r [scratchpad]/x"\n', encoding="utf-8")
    digest = hashlib.sha256(diff.read_bytes()).hexdigest()
    tracker = Recorder()

    text = approve("patch -p1 -i rules.diff", diff, digest, tracker)

    assert f"Exact diff (sha256 {digest}):" in text and "<scratchpad>" in text
    assert "Good for this exact diff until it lands" in text
    assert tracker.written == [("x-0", text)]


def test_approve_refuses_a_diff_file_whose_sha256_differs(tmp_path: Path) -> None:
    diff = tmp_path / "rules.diff"
    diff.write_text("+ x\n", encoding="utf-8")
    tracker = Recorder()
    with pytest.raises(log.RefusedError, match=r"sha256 of .* is .*, not 0{64}"):
        approve("patch -p1 -i rules.diff", diff, "0" * 64, tracker)
    assert tracker.written == []


def test_approve_still_refuses_a_placeholder_in_the_action_beside_a_diff_file(
    tmp_path: Path,
) -> None:
    diff = tmp_path / "rules.diff"
    diff.write_text("+ <scratchpad>\n", encoding="utf-8")
    digest = hashlib.sha256(diff.read_bytes()).hexdigest()
    with pytest.raises(log.RefusedError, match=r"placeholder '<FILE>'"):
        approve("patch -p1 -i <FILE>", diff, digest, Recorder())

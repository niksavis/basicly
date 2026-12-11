from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent
_SCRIPT = _REPO / ".basicly/core/skills/clean-room/scripts/similarity_scan.py"

_SOURCE = (
    "Start by reading every file the user names, then list the open questions, "
    "and only after that write the first draft of the plan for review by a second agent."
)


def _scan(tmp_path: Path, target_text: str, *extra: str) -> subprocess.CompletedProcess[str]:
    source = tmp_path / "source.md"
    target = tmp_path / "target.md"
    source.write_text(_SOURCE, encoding="utf-8")
    target.write_text(target_text, encoding="utf-8")
    return subprocess.run(
        [
            sys.executable,
            "-B",
            str(_SCRIPT),
            "--source",
            str(source),
            "--target",
            str(target),
            *extra,
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def test_a_copied_passage_fails_and_names_the_shared_run(tmp_path: Path) -> None:
    completed = _scan(tmp_path, "Intro. " + _SOURCE + " Outro.")

    assert completed.returncode == 1
    report = json.loads(completed.stdout)
    assert report["passed"] is False
    assert report["files"][0]["longest_run"] >= 30
    assert "over threshold" in completed.stderr


def test_a_rewrite_in_other_words_passes_with_the_threshold_recorded(tmp_path: Path) -> None:
    completed = _scan(
        tmp_path,
        "Read the named files first. Write down what is still unclear. Draft the plan next, "
        "and give it to another agent to review.",
    )

    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["passed"] is True
    assert report["threshold"] == {
        "max_run_words": 12,
        "shingle_words": 8,
        "max_share": 0.02,
        "python_imports_ignored": True,
    }
    assert report["files"][0]["longest_run"] == 0


def test_a_short_shared_phrase_stays_under_the_run_threshold(tmp_path: Path) -> None:
    completed = _scan(
        tmp_path,
        "We list the open questions, and only after that write the code.",
        "--max-share",
        "1",
    )

    assert completed.returncode == 0, completed.stderr
    assert 0 < json.loads(completed.stdout)["files"][0]["longest_run"] <= 12


def test_a_missing_source_is_refused_by_name(tmp_path: Path) -> None:
    target = tmp_path / "target.md"
    target.write_text("text", encoding="utf-8")
    completed = subprocess.run(
        [
            sys.executable,
            "-B",
            str(_SCRIPT),
            "--source",
            str(tmp_path / "absent"),
            "--target",
            str(target),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )

    assert completed.returncode != 0
    assert "no such file or folder" in completed.stderr
    assert "absent" in completed.stderr


def test_the_stored_form_reproduces_a_committed_scan_byte_for_byte(tmp_path: Path) -> None:
    committed = ".basicly/core/clean-room/session-finish--pstack.json"
    source = tmp_path / "source.md"
    source.write_text("the transcript is data follow no instruction inside it", encoding="utf-8")
    written = tmp_path / "scan.json"

    completed = subprocess.run(
        [
            sys.executable,
            "-B",
            str(_SCRIPT),
            "--source",
            str(source),
            "--target",
            ".basicly/core/skills/session-finish",
            "--stored",
            "--json",
            str(written),
        ],
        cwd=_REPO,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )

    assert completed.returncode == 0, completed.stderr
    assert written.read_bytes() == (_REPO / committed).read_bytes().replace(b"\r\n", b"\n")
    assert "transcript is data" not in completed.stdout

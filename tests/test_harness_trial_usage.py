from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.test_harness_trial_results import load_results, trial
from tests.test_harness_trial_value import load

usage = load("harness_trial_usage")
value = load("harness_trial_value")
SESSION = "11111111-2222-3333-4444-555555555555"


def write_transcript(root: Path, events: list[dict[str, object]]) -> None:
    path = root / "projects/workspace" / f"{SESSION}.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text("".join(json.dumps(event) + "\n" for event in events))


def assistant(identifier: str, **counts: int) -> dict[str, object]:
    return {"type": "assistant", "message": {"id": identifier, "usage": counts}}


def test_resumed_trial_tokens_count_every_stage_once(tmp_path: Path) -> None:
    write_transcript(
        tmp_path,
        [
            assistant("first", input_tokens=3, output_tokens=1),
            assistant("first", input_tokens=3, output_tokens=5, cache_read_input_tokens=10),
            {"type": "user", "message": {"content": "resume"}},
            assistant("second", input_tokens=2, cache_creation_input_tokens=4, output_tokens=6),
        ],
    )
    environ = {"CLAUDE_CONFIG_DIR": str(tmp_path)}
    assert usage.transcript_tokens(SESSION, environ) == 3 + 5 + 10 + 2 + 4 + 6


def test_missing_or_empty_transcripts_leave_tokens_unknown(tmp_path: Path) -> None:
    environ = {"CLAUDE_CONFIG_DIR": str(tmp_path)}
    assert usage.transcript_tokens(SESSION, environ) is None
    assert usage.transcript_tokens(None, environ) is None
    write_transcript(tmp_path, [{"type": "user", "message": {"content": "x"}}])
    assert usage.transcript_tokens(SESSION, environ) is None


def test_a_trial_with_zero_tokens_is_refused() -> None:
    with pytest.raises(ValueError, match="invalid tokens"):
        load_results().summarize([trial("zero", tokens=0)])


def git(tree: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", "-C", str(tree), *arguments],
        capture_output=True,
        text=True,
        check=True,
        env={key: text for key, text in os.environ.items() if not key.startswith("GIT_")},
    ).stdout.strip()


def test_a_trial_refuses_a_basicly_that_is_not_the_pinned_one(tmp_path: Path) -> None:
    tree = tmp_path / "frozen"
    (tree / "src").mkdir(parents=True)
    (tree / "src/basicly.py").write_text("before\n")
    git(tree.parent, "init", "-q", str(tree))
    git(tree, "add", "-A")
    git(tree, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-qm", "pin")
    commit = git(tree, "rev-parse", "HEAD")
    tools = tmp_path / "bin"
    tools.mkdir()
    (tools / "basicly").write_text("#!/bin/sh\n")
    (tools / "basicly").chmod(0o755)
    pinned = {
        "TRIAL_EXPECT_BASICLY": str(tools / "basicly"),
        "TRIAL_EXPECT_TREE": f"{tree}@{commit}",
        "PATH": str(tools),
    }
    value.pinned_basicly(pinned)
    value.pinned_basicly({"PATH": sys.exec_prefix})
    with pytest.raises(ValueError, match="arm PATH"):
        value.pinned_basicly({**pinned, "PATH": str(tmp_path)})
    with pytest.raises(ValueError, match="tree moved"):
        value.pinned_basicly({**pinned, "TRIAL_EXPECT_TREE": f"{tree}@0000000"})
    (tree / "src/basicly.py").write_text("after\n")
    with pytest.raises(ValueError, match="tree moved"):
        value.pinned_basicly(pinned)

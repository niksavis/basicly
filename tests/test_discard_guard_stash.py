from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

GUARD = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "hooks" / "guard.py"
SHARED = "all worktrees of a repository share one list of stashes"
DELETES = "a drop or a clear deletes entries"
DISCARDS = "this discards uncommitted work"


def _refusal(command: str) -> str:
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": "."}
    done = subprocess.run(
        [sys.executable, str(GUARD), "claude", "pre"],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 2, done.stdout + done.stderr
    return done.stderr


@pytest.mark.parametrize(
    "command",
    [
        "git stash",
        "git stash push -m keep",
        "git stash pop",
        "git -C x stash apply",
        "BASICLY_APPROVAL=basicly-abc@2020-01-01T00:00Z git stash",
        "git -c alias.x=stash x",
        "git -C my\\ dir stash -m\\ ",
        "git -C x\\ -C stash -m\\ ",
        "git stash push -m drop",
        "git stash >drop",
        "git stash & rm drop",
        "git stash drop",
        "git stash \\\n drop",
        "git stash clear",
        "(cd x && git stash drop)",
        'echo "$(git stash drop)"',
        "x=$(git stash clear)",
        "git stash \\\ndrop",
        "git stash clear&",
        "git stash drop>/dev/null",
        "git stash 2>/dev/null drop",
        "git stash 2> /dev/null clear",
        'git stash 2>"o p" drop',
        'x="$(git stash "clear")"',
    ],
)
def test_a_stash_is_refused_with_its_true_reason(command: str) -> None:
    refusal = _refusal(command)

    assert SHARED in refusal
    assert DELETES in refusal
    assert DISCARDS not in refusal


@pytest.mark.parametrize(
    "command",
    [
        "git reset --hard",
        "git -C x\\ -C clean -fd -e\\ ",
    ],
)
def test_another_command_that_discards_work_says_so(command: str) -> None:
    refusal = _refusal(command)

    assert DISCARDS in refusal
    assert SHARED not in refusal

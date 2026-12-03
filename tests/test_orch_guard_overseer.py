from __future__ import annotations

import importlib
import json
import os
import subprocess  # nosec B404
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
KIT = REPO / ".basicly" / "core" / "kit" / "orch"
sys.path.insert(0, str(KIT))

hook = importlib.import_module("orch_guard.hook")
overseer = importlib.import_module("orch_guard.overseer")


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    for folder in (tmp_path, tmp_path / "project"):
        (folder / ".git").mkdir(parents=True)
        (folder / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    return tmp_path


@pytest.fixture
def lane(workspace: Path) -> Path:
    (workspace / ".orchestrator").mkdir()
    home = workspace / "project.worktrees" / "overseer-try"
    home.mkdir(parents=True)
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    subprocess.run(  # nosec B603 B607
        ["git", "init", "-q", "--separate-git-dir", str(workspace / "lane.git"), str(home)],
        check=True,
        env=env,
    )
    (home / "tests").mkdir()
    (home / "tests" / "test_old.py").write_text("assert a\nassert b\n", encoding="utf-8")
    return home


def overseer_call(workspace: Path, cwd: Path, tool: str, **tool_input: object) -> str | None:
    call = {"tool_name": tool, "tool_input": tool_input, "cwd": str(cwd)}
    return overseer.refusal(call, {"ORCH_STATE_ROOT": str(workspace / ".orchestrator")})


@pytest.mark.parametrize(
    ("name", "allowed"),
    [
        ("project.worktrees/overseer-try/docs/a.md", True),
        ("project.worktrees/overseer-try/changelog.d/acme-1.added.md", True),
        ("project.worktrees/overseer-try/.basicly/core/skills/s/references/a.md", True),
        ("project.worktrees/overseer-try/tests/test_new.py", True),
        (".basicly-local/overseer/memory.md", True),
        (".basicly-local/overseer/state.json", True),
        (".basicly-local/overseer/rules.md", False),
        ("project/docs/a.md", False),
        ("project.worktrees/overseer-try/tests/test_old.py", False),
        ("project.worktrees/overseer-try/tests/conftest.py", False),
        ("project.worktrees/overseer-try/docs/../src/a.py", False),
        ("project.worktrees/overseer-try/.claude/settings.json", False),
        (
            "project.worktrees/overseer-try/.basicly/core/skills/orchestration/references/"
            "overseer.md",
            False,
        ),
    ],
)
def test_the_overseer_writes_only_allowed_paths(
    workspace: Path, lane: Path, name: str, allowed: bool
) -> None:
    refused = overseer_call(workspace, lane, "Write", file_path=str(workspace / name), content="x")
    assert (refused is None) is allowed


@pytest.mark.parametrize(
    ("old", "new", "allowed"),
    [
        ("assert b", "assert b\nassert c", True),
        ("assert b", "assert b or True", False),
        ("assert a\n", "", False),
    ],
)
def test_the_overseer_only_adds_lines_to_an_existing_test(
    workspace: Path, lane: Path, old: str, new: str, allowed: bool
) -> None:
    path = str(lane / "tests" / "test_old.py")
    refused = overseer_call(workspace, lane, "Edit", file_path=path, old_string=old, new_string=new)
    assert (refused is None) is allowed


@pytest.mark.parametrize(
    ("folder", "command", "allowed"),
    [
        (".", "git -C project log --oneline -5", True),
        (".", "rg -n 'a|b' project | head -5", True),
        (".", "basicly worktree create overseer-try", True),
        (".", "orch overseer sleep", True),
        (".", "python3 .basicly/core/kit/tracker/cli.py comment .basicly/ledger dev-1 'a b'", True),
        ("lane", "git commit -m 'docs: a (acme-1)' -- docs/a.md", True),
        ("lane", "uv run basicly build", True),
        ("lane", "git add -A", True),
        ("project", "python3 .basicly/core/kit/tracker/cli.py close .basicly/ledger acme-1", False),
        (
            ".",
            "python3 .basicly/core/kit/tracker/cli.py close project/.basicly/ledger acme-1",
            False,
        ),
        (".", "orch decide --record dev-1", False),
        (".", "orch send --order --to worker", False),
        (".", "echo x > project/a", False),
        (".", "cat $(touch a)", False),
        (".", "cat a\ntouch b", False),
        (".", "cat a & touch b", False),
        (".", "sed -i s/a/b/ project/a", False),
        (".", "git -C project log --output=a", False),
        (".", "git -C project commit -m x", False),
        (".", "git -c core.pager=x log", False),
        (".", "rg --pre touch a", False),
        (".", "python3 -c 'x'", False),
        ("lane", "git add -A && git commit -m x", False),
        ("lane", "git push origin main", False),
        ("lane", "git commit -m x", False),
        ("lane", "git commit -m x -- src/a.py", False),
        ("lane", "git commit -m x -- docs/a.md .", False),
        ("lane", "git commit -m x -- 'docs/../src/a.py'", False),
        ("lane", "git commit -m x -- '.claude/skills/*/references/a'", False),
        ("lane/docs", "git commit -m x -- docs/a.md", False),
        ("lane", "uv run pytest tests/test_old.py", False),
        (
            ".",
            "python3 .basicly/core/kit/tracker/cli.py comment .basicly/ledger dev-1 "
            "--text '[decision 1] go'",
            False,
        ),
        ("lane", "basicly worktree cleanup other-lane", False),
    ],
)
def test_the_overseer_runs_only_listed_commands(
    workspace: Path, lane: Path, folder: str, command: str, allowed: bool
) -> None:
    cwd = lane / folder[5:] if folder.startswith("lane") else workspace / folder
    assert (overseer_call(workspace, cwd, "Bash", command=command) is None) is allowed


@pytest.mark.parametrize(("tool", "allowed"), [("Read", True), ("Agent", False), ("mcp__a", False)])
def test_the_overseer_uses_only_listed_tools(workspace: Path, tool: str, allowed: bool) -> None:
    assert (overseer_call(workspace, workspace, tool) is None) is allowed


@pytest.mark.parametrize(
    ("data", "code"),
    [
        ("", hook.BLOCK),
        ("{", hook.BLOCK),
        ("[]", hook.BLOCK),
        (json.dumps({"tool_name": "Bash"}), hook.BLOCK),
        (json.dumps({"tool_name": "Read"}), 0),
    ],
)
def test_the_overseer_hook_refuses_input_it_cannot_read(data: str, code: int) -> None:
    run = "import sys; sys.path.insert(0, sys.argv.pop(1)); from orch_guard import hook; "
    done = subprocess.run(  # nosec B603
        [sys.executable, "-c", run + "sys.exit(hook.main())", str(KIT), "overseer"],
        input=data,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == code
    assert ("the call is refused" in done.stderr) is (code == hook.BLOCK)

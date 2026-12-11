from __future__ import annotations

import importlib
import json
import subprocess  # nosec B404
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
KIT = REPO / ".basicly" / "core" / "kit" / "orch"
sys.path.insert(0, str(KIT))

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
    marker = f"gitdir: {workspace / 'project' / '.git' / 'worktrees' / 'overseer-try'}\n"
    (home / ".git").write_text(marker, encoding="utf-8")
    (home / "tests").mkdir()
    (home / "tests" / "test_old.py").write_text(
        "test_a = 1\nassert a\nassert b\n", encoding="utf-8"
    )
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
        ("project.worktrees/overseer-try/docs/pyproject.toml", False),
        ("project.worktrees/overseer-try/docs/p.worktrees/overseer-a/.git", False),
        ("project.worktrees/overseer-try/docs/.claude/rules/a.md", False),
        ("project.worktrees/overseer-try/docs/CLAUDE.md", False),
        ("project.worktrees/overseer-try/docs/AGENTS.override.md", False),
        ("forged.worktrees/overseer-a/docs/a.md", False),
        ("~/a.md", False),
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
    forged = workspace / "forged.worktrees" / "overseer-a"
    forged.mkdir(parents=True)
    (forged / ".git").write_text((lane / ".git").read_text(encoding="utf-8"), encoding="utf-8")
    path = name if name.startswith("~") else str(workspace / name)
    refused = overseer_call(workspace, lane, "Write", file_path=path, content="x")
    assert (refused is None) is allowed


@pytest.mark.parametrize(
    ("old", "new", "allowed"),
    [
        ("assert b\n", "assert b\ndef test_c():\n    assert c\n", True),
        ("assert b\n", "assert b\ndef test_a():\n    pass\n", False),
        ("assert b\n", "assert b\ndel a\n", False),
        ("assert b\n", "assert b\ndef test_c(x=globals().clear()):\n    pass\n", False),
        ("assert b\n", "assert b\ndef test_c(*, x=globals().clear()):\n    pass\n", False),
        ("assert b\n", "assert b\n@pytest.fixture(autouse=True)\ndef test_c():\n    pass\n", False),
        (
            "assert b\n",
            "assert b\n@pytest.mark.parametrize('x', [1])\ndef test_c(x):\n    pass\n",
            True,
        ),
        (
            "assert b\n",
            "assert b\n@pytest.mark.parametrize('x', f())\ndef test_c(x):\n    pass\n",
            False,
        ),
        ("assert b\n", "assert b\npytestmark = 1\n", False),
        ("assert b", "assert b or True", False),
        ("assert a", "assert c\nassert a", False),
        ("assert a\n", "", False),
        ("assert z", "assert y", False),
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
        (".", "basicly worktree create overseer-try", False),
        (".", "basicly worktree create overseer-try --record proj-1", True),
        (".", "basicly worktree create overseer-try --record 'x;y'", False),
        (".", "basicly worktree cleanup overseer-try --record proj-1", False),
        (".", "orch overseer sleep 2>&1", True),
        (".", "orch overseer release --handover proj-1#ev-3601eb651d", True),
        (".", "orch overseer release --handover=proj-1#ev-3601eb651d", True),
        (".", "orch overseer release --help", True),
        (".", "orch overseer sleep --help", True),
        (".", "orch overseer release", True),
        (".", "orch overseer release --handover 'x;rm'", False),
        (".", "orch overseer release --handover proj-1", False),
        (".", "orch overseer release --handover proj-1#ev-1 extra", False),
        (".", "orch overseer sleep --handover proj-1#ev-3601eb651d", False),
        (".", "orch overseer sleep release", False),
        (".", "orch overseer stop", False),
        (".", "orch overseer sleep #release", False),
        ("lane", "git commit -m x #-- docs/a.md", False),
        ("lane", "git commit -m 'x'#y -- docs/a.md", False),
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
        ("lane", "git commit -m -q AGENTS.md -- docs/a.md", False),
        ("lane", "cd ./tests && git status", True),
        ("lane", "cd - && uv run basicly build", False),
        ("lane", "cd tests && git status", False),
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
        (
            ".",
            "python3 .basicly/core/kit/tracker/cli.py comment .basicly/ledger dev-1 "
            "'[approval 1] go'",
            False,
        ),
        (".", "printf -v 'a[$(touch b)0]' x", False),
        (".", "claude-console deep 'read a'", False),
        (".", "orch state set --now a", True),
        (".", "orch state set --session other --now a", False),
        (".", "orch state set --sess=other --now a", False),
        (".", "orch report --record dev-1 --state done --summary a", True),
        ("project", "orch report --record acme-1 --state done --summary a", False),
        (".", "orch pace note dev-1 start", True),
        ("project", "orch pace note acme-1 start", False),
        (".", "echo a 2>/dev/null& touch b", False),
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


@pytest.mark.parametrize(("durable", "allowed"), [(False, True), (True, False)])
def test_the_overseer_sets_no_timer_that_outlives_it(
    workspace: Path, durable: bool, allowed: bool
) -> None:
    refused = overseer_call(workspace, workspace, "CronCreate", durable=durable)
    assert (refused is None) is allowed


@pytest.mark.parametrize(("to", "allowed"), [("Orchestrator", True), ("worker", False)])
def test_the_overseer_messages_only_the_orchestrator(
    workspace: Path, to: str, allowed: bool
) -> None:
    assert (overseer_call(workspace, workspace, "SendMessage", to=to) is None) is allowed


@pytest.mark.parametrize(
    ("data", "code"),
    [
        ("", overseer.BLOCK),
        ("{", overseer.BLOCK),
        ("[]", overseer.BLOCK),
        (json.dumps({"tool_name": "Bash"}), overseer.BLOCK),
        (json.dumps({"tool_name": "Read"}), 0),
    ],
)
def test_the_overseer_hook_refuses_input_it_cannot_read(data: str, code: int) -> None:
    run = "import sys; sys.path.insert(0, sys.argv.pop(1)); from orch_guard import overseer; "
    done = subprocess.run(  # nosec B603
        [sys.executable, "-c", run + "sys.exit(overseer.main())", str(KIT)],
        input=data,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == code
    assert ("the call is refused" in done.stderr) is (code == overseer.BLOCK)

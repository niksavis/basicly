from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / ".basicly" / "core" / "kit" / "orch"))

hook = importlib.import_module("orch_guard.hook")


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    for folder in (tmp_path, tmp_path / "project"):
        (folder / ".git").mkdir(parents=True)
        (folder / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    return tmp_path


def event(workspace: Path, path: Path, **extra: object) -> dict[str, object]:
    return {
        "hook_event_name": "PreToolUse",
        "tool_name": "Edit",
        "tool_input": {"file_path": str(path)},
        "cwd": str(workspace),
        "agent_type": "orchestrator",
        **extra,
    }


def test_refuses_an_orchestrator_edit_inside_a_project_repository(workspace: Path) -> None:
    message = hook.refusal(event(workspace, workspace / "project" / "src" / "app.py"))
    assert message is not None
    assert "belongs to the project repository" in message


@pytest.mark.parametrize(
    "change",
    [
        {"agent_type": None},
        {"agent_type": "reviewer"},
        {"agent_id": "a1"},
        {"tool_name": "Read"},
    ],
    ids=["no-agent", "other-agent", "subagent", "read-tool"],
)
def test_allows_everything_but_an_orchestrator_main_session_write(
    workspace: Path, change: dict[str, object]
) -> None:
    assert hook.refusal(event(workspace, workspace / "project" / "app.py", **change)) is None


def test_allows_an_orchestrator_write_in_its_own_workspace(workspace: Path) -> None:
    assert hook.refusal(event(workspace, workspace / "ARCHITECTURE.md")) is None


def test_allows_a_write_under_an_empty_git_folder_that_is_no_repository(
    workspace: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    cache = tmp_path_factory.mktemp("cache")
    (cache / ".git").mkdir()
    assert hook.refusal(event(workspace, cache / "orchestrator" / "prompt.md")) is None


def test_refuses_a_write_inside_a_linked_worktree_of_a_project(
    workspace: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    lane = tmp_path_factory.mktemp("lane")
    (lane / ".git").write_text("gitdir: /elsewhere/.git/worktrees/lane\n", encoding="utf-8")
    message = hook.refusal(event(workspace, lane / "src" / "app.py"))
    assert message is not None
    assert str(lane) in message


def bash(workspace: Path, command: str, **extra: object) -> dict[str, object]:
    return {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "cwd": str(workspace),
        "agent_type": "orchestrator",
        **extra,
    }


@pytest.mark.parametrize(
    "command",
    [
        "git -c core.hooksPath=/dev/null log -1",
        "git config core.hooksPath /tmp/none",
        "GIT_CONFIG_PARAMETERS=\"'core.hookspath=x'\" git status",
    ],
)
def test_refuses_an_orchestrator_command_that_sets_the_hooks_path(
    workspace: Path, command: str
) -> None:
    assert hook.refusal(bash(workspace, command)) == hook.HOOKS_REFUSAL


def test_allows_an_orchestrator_git_command_that_leaves_the_hooks_alone(workspace: Path) -> None:
    assert hook.refusal(bash(workspace, "git -C project log -1 --format=%H")) is None


def test_refuses_an_edit_in_the_project_that_holds_the_orchestrator_cwd(workspace: Path) -> None:
    project = workspace / "project"
    message = hook.refusal(event(project, project / "src" / "app.py"))
    assert message is not None
    assert f"belongs to the project repository {project}" in message


@pytest.mark.parametrize(
    ("folder", "command"),
    [
        ("project", "basicly tracker comment acme-1 --text hi"),
        (".", "cd project && basicly tracker close acme-1 --reason done"),
        (".", "uv run --directory project basicly tracker claim acme-1"),
        (
            ".",
            "python3 project/.basicly/core/kit/tracker/cli.py create "
            "project/.basicly/ledger --title t",
        ),
        (
            "project",
            "python3 .basicly/core/kit/tracker/cli.py update .basicly/ledger acme-1 --status open",
        ),
        (
            ".",
            "basicly tracker comment dev-1 --text hi && cd project && "
            "basicly tracker close acme-1 --reason done",
        ),
        ("project", "(cd {workspace}) && basicly tracker close acme-1 --reason done"),
        ("project", "cd {workspace} && cd - && basicly tracker close acme-1 --reason done"),
        ("project", "cd ~ && basicly tracker close acme-1 --reason done"),
        ("project", "cd $OLDPWD && basicly tracker close acme-1 --reason done"),
        ("project", "cd {workspace}/missing; basicly tracker close acme-1 --reason done"),
        ("project", "cd {workspace}; basicly tracker close acme-1 --reason done"),
        ("project", "pushd {workspace} && basicly tracker close acme-1 --reason done"),
        ("project", "false || cd ..; basicly tracker close acme-1 --reason done"),
        ("project", "echo cd .. && basicly tracker close acme-1 --reason done"),
        ("project", "cd .. | basicly tracker close acme-1 --reason done"),
        ("project", "basicly tracker comment acme-1 --text {workspace}/.basicly/ledger"),
        (
            ".",
            "python3 project/.basicly/core/kit/tracker/cli.py comment "
            "project/.basicly/ledger/ acme-1 --text hi",
        ),
        (".", "uv run --directory=project basicly tracker claim acme-1"),
        (".", "cd ..&&cd {workspace}/project&&basicly tracker close acme-1 --reason done"),
        (".", "builtin cd project && basicly tracker close acme-1 --reason done"),
        ("project", "cd src && basicly tracker comment dev-1 --text hi"),
        ("project", "cd {workspace}/project/src/.. && basicly tracker comment dev-1 --text hi"),
        (".", "env --chdir=project basicly tracker close acme-1 --reason done"),
        (".", "env --chdir project basicly tracker close acme-1 --reason done"),
        (".", "env -Cproject basicly tracker close acme-1 --reason done"),
        (
            "project",
            "cd {workspace} && env --chdir=project basicly tracker close acme-1 --reason done",
        ),
        (".", "find project/src -execdir basicly tracker close acme-1 --reason done ;"),
        ("project", "cd {workspace} && nice basicly tracker close acme-1 --reason done"),
        (".", "make -C project tracker close acme-1"),
        (".", "sudo -D project basicly tracker close acme-1 --reason done"),
        (".", "nsenter --wd=project basicly tracker close acme-1 --reason done"),
        ("project", "cd {workspace} && X=1 basicly tracker close acme-1 --reason done"),
        (
            "project",
            "cd {workspace} && basicly tracker comment dev-1 --text "
            '"$(cd project && basicly tracker close acme-1 --reason d)"',
        ),
        (
            "project",
            "cd {workspace} && basicly tracker comment dev-1 --text "
            '"$(cd project; basicly tracker close acme-1 --reason d)"',
        ),
        (
            ".",
            'basicly tracker comment dev-1 --text "$(cd project && basicly tracker close acme-1)"',
        ),
        (
            "project",
            "cd .. && basicly tracker comment acme-1 --vault https://example.org/v --text hi",
        ),
        (
            "project",
            "cd .. && python3 .basicly/core/kit/tracker/cli.py comment .basicly/ledger acme-1 "
            "--vault=https://example.org/v --text hi",
        ),
        (".", "basicly tracker comment acme-1 --vault https://example.org/v --text hi"),
        ("project", "basicly tracker write -- mark-ready acme-1"),
        ("project", "basicly tracker write assign acme-1"),
        ("project", "python3 .basicly/core/kit/tracker/cli.py dep .basicly/ledger acme-1 acme-2"),
        (
            "project",
            "cd {workspace} && basicly tracker comment dev-1 a#;cd project;"
            "basicly tracker comment acme-1 body",
        ),
        (".", "$'cd' ./project && basicly tracker comment acme-1 --text hi"),
        (".", "$'pushd' ./project && basicly tracker comment acme-1 --text hi"),
        (
            "project",
            "echo a#; python3 .basicly/core/kit/tracker/cli.py create .basicly/ledger --title x",
        ),
        ("project", "echo a#; basicly tracker comment b-1 x"),
        ("project", "uv run --project {workspace} basicly tracker create --title x"),
        ("project", "uv run --project={workspace} basicly tracker create --title x"),
    ],
    ids=[
        "cwd",
        "cd",
        "directory",
        "ledger-path",
        "cli-in-cwd",
        "second-write",
        "subshell-cd",
        "cd-back",
        "cd-home",
        "cd-variable",
        "failed-cd",
        "cd-semicolon",
        "pushd",
        "cd-after-or",
        "cd-as-argument",
        "cd-in-pipeline",
        "ledger-in-text",
        "ledger-trailing-slash",
        "directory-equals",
        "glued-cd",
        "builtin-cd",
        "cd-bare-name",
        "dotdot-after-name",
        "env-chdir-equals",
        "env-chdir",
        "env-short-glued",
        "cd-then-env-chdir",
        "find-execdir",
        "nice",
        "make-directory",
        "sudo-directory",
        "nsenter-wd",
        "assignment-prefix",
        "substitution-and",
        "substitution-semicolon",
        "substitution-from-workspace",
        "vault",
        "vault-equals-cli",
        "vault-from-workspace",
        "tracker-write-dashes",
        "tracker-write",
        "kit-verb-dep",
        "hash-mid-word",
        "ansi-quoted-cd",
        "ansi-quoted-pushd",
        "hash-hides-cli-create",
        "hash-hides-comment",
        "uv-project-keeps-the-folder",
        "uv-project-equals-keeps-the-folder",
    ],
)
def test_refuses_a_tracker_write_that_lands_in_a_project(
    workspace: Path, folder: str, command: str
) -> None:
    (workspace / "project" / "src").mkdir()
    (workspace / ".basicly-tracker.toml").write_text('vault = "https://example.org/ws"\n')
    message = hook.refusal(bash(workspace / folder, command.format(workspace=workspace)))
    assert message is not None
    if "--vault" in command:
        assert "names --vault https://example.org/v" in message
        return
    assert f"lands in the project {workspace / 'project'}" in message
    in_project = folder == "project"
    assert (f"The session cwd is {workspace / folder}, inside" in message) is in_project
    assert (f"run `cd {workspace}` to reset it to the workspace" in message) is in_project


@pytest.mark.parametrize(
    ("folder", "command"),
    [
        ("project", "basicly tracker show acme-1"),
        ("project", "basicly tracker ready"),
        ("project", "python3 .basicly/core/kit/tracker/cli.py list .basicly/ledger"),
        (".", "basicly tracker comment dev-1 --text hi"),
        (
            "project",
            "cd {workspace} && python3 .basicly/core/kit/tracker/cli.py comment "
            ".basicly/ledger dev-1 --text hi",
        ),
        ("project", "cd .. && basicly tracker close dev-1 --reason done"),
        (
            "project",
            "python3 {workspace}/.basicly/core/kit/tracker/cli.py comment "
            "{workspace}/.basicly/ledger dev-1 --text hi",
        ),
        ("project", "uv run --directory {workspace} basicly tracker claim dev-1"),
    ],
    ids=[
        "show",
        "ready",
        "list",
        "workspace-write",
        "cd-workspace-ledger",
        "cd-up",
        "workspace-ledger-path",
        "workspace-directory",
    ],
)
def test_allows_a_tracker_read_and_a_workspace_tracker_write(
    workspace: Path, folder: str, command: str
) -> None:
    assert hook.refusal(bash(workspace / folder, command.format(workspace=workspace))) is None


def test_the_orchestrator_agent_hands_shell_commands_to_the_guard() -> None:
    agent = (REPO / ".basicly" / "core" / "agents" / "orchestrator" / "agent.yaml").read_text(
        encoding="utf-8"
    )
    assert 'matcher: "Edit|Write|MultiEdit|NotebookEdit|Bash"' in agent


def test_the_guard_counts_every_kit_only_tracker_verb_as_a_write() -> None:
    verbs = importlib.import_module("basicly.tracker_kit_verbs")
    assert verbs.KIT_ONLY_VERBS == hook.TRACKER_WRITES


def test_allows_a_tracker_write_that_names_the_workspace_vault(workspace: Path) -> None:
    (workspace / ".basicly-tracker.toml").write_text('vault = "https://example.org/ws"\n')
    command = "basicly tracker comment dev-1 --vault https://example.org/ws --text hi"
    assert hook.refusal(bash(workspace, command)) is None


@pytest.mark.parametrize(
    "command",
    [
        "(cd ws) && basicly tracker close acme-1",
        "cd ws && cd - && basicly tracker close acme-1",
        "cd ~ && basicly tracker close acme-1",
        "cd $OLDPWD && basicly tracker close acme-1",
        "cd ws; basicly tracker close acme-1",
        "pushd ws && basicly tracker close acme-1",
        "false || cd ..; basicly tracker close acme-1",
        "echo cd .. && basicly tracker close acme-1",
        "cd .. | basicly tracker close acme-1",
        "cd ..&&cd ws/project&&basicly tracker close acme-1",
        "builtin cd project && basicly tracker close acme-1",
        "find project -execdir basicly tracker close acme-1 ;",
        'basicly tracker comment dev-1 --text "$(cd project && basicly tracker close acme-1)"',
        "basicly tracker comment dev-1 --text `cd project`",
        "basicly tracker comment dev-1 a#;cd project;basicly tracker comment acme-1 body",
        "basicly tracker comment dev-1 --text hi > out",
        "$'cd' ./project && basicly tracker comment acme-1 --text hi",
        "$'pushd' ./project && basicly tracker comment acme-1 --text hi",
        "cd ws && basicly tracker comment dev-1 --text 'a\\b'",
        "cd ws && basicly tracker comment dev-1 && basicly tracker close acme-1",
    ],
)
def test_the_strict_grammar_does_not_match_an_earlier_evasion(command: str) -> None:
    assert hook.STRICT.fullmatch(command) is None


@pytest.mark.parametrize(
    "command",
    [
        "cd /ws && python3 .basicly/core/kit/tracker/cli.py comment "
        ".basicly/ledger dev-1 --text hi",
        "cd .. && basicly tracker comment dev-1 --text 'two words'",
        'basicly tracker comment dev-1 --text "a note, with: marks"',
    ],
)
def test_the_strict_grammar_matches_a_plain_workspace_write(command: str) -> None:
    assert hook.STRICT.fullmatch(command) is not None

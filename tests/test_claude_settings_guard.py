from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from basicly import claude_settings
from basicly.hooks import HookSpec, claude_hook_specs, load_hook_specs

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOKS = ".basicly/core/hooks"
GUARD_MATCHER = "Bash|PowerShell|Edit|Write|MultiEdit|NotebookEdit|Read|Grep|Agent"
DEFAULT_WRITE = "Edit|Write|NotebookEdit"
RUNTIME_PRE = (
    "uv run --no-project --no-python-downloads --python '>=3.14' python -X utf8 "
    '"${CLAUDE_PROJECT_DIR}/.basicly/core/hooks/lefthook-runtime.py" claude pretooluse'
)
OLD_CATCH_ALL = {"matcher": "*", "hooks": [{"type": "command", "command": RUNTIME_PRE}]}
SH = shutil.which("sh")
needs_sh = pytest.mark.skipif(SH is None, reason="the hook host runs the command with a shell")
needs_links = pytest.mark.skipif(os.name == "nt", reason="the PATH fixture links sh into a folder")


def _git_bash() -> str | None:
    if os.name != "nt":
        return shutil.which("bash")
    git = shutil.which("git")
    if git is None:
        return None
    exec_path = subprocess.run(  # nosec B603 - a fixed git query
        [git, "--exec-path"], capture_output=True, text=True, check=True, timeout=30
    ).stdout.strip()
    bash = Path(exec_path).parents[2] / "bin" / "bash.exe"
    return str(bash) if bash.is_file() else None


BASH = _git_bash()
needs_bash = pytest.mark.skipif(
    os.name != "nt" and BASH is None, reason="the hook names bash as its shell"
)


def _catalog() -> list[HookSpec]:
    return claude_hook_specs(load_hook_specs())


def _projected(specs: list[HookSpec], settings: dict | None = None) -> dict:
    return claude_settings.merge_agent_hooks(settings or {}, specs, HOOKS)["hooks"]


def _write(repo: Path, settings: dict) -> None:
    path = repo / claude_settings.CLAUDE_SETTINGS_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")


def _tools(matcher: str) -> set[str] | None:
    return None if matcher == "*" else set((matcher or DEFAULT_WRITE).split("|"))


def _covers(group_matcher: str, spec_matcher: str) -> bool:
    group, spec = _tools(group_matcher), _tools(spec_matcher)
    return group is None or (spec is not None and spec <= group)


def _group_running(hooks: dict, spec: HookSpec) -> dict:
    event = claude_settings.AGENT_HOOK_EVENTS[spec.stage]
    marker = (
        f'"$g" claude {claude_settings.guard_event(spec)}'
        if claude_settings.guard_dispatched(spec)
        else f'/lefthook-runtime.py" claude {spec.stage}'
    )
    (group,) = [
        group for group in hooks[event] if any(marker in hook["command"] for hook in group["hooks"])
    ]
    return group


def _uncovered(specs: list[HookSpec]) -> list[str]:
    hooks = _projected(specs)
    return [
        spec.id
        for spec in specs
        if not _covers(_group_running(hooks, spec)["matcher"], spec.matcher)
    ]


def test_guard_group_is_projected_with_its_matcher_shell_and_block_on_failure() -> None:
    pre = _projected(_catalog())["PreToolUse"]

    assert pre[0] == {
        "matcher": GUARD_MATCHER,
        "hooks": [
            {
                "type": "command",
                "shell": "bash",
                "onFailure": "block",
                "command": claude_settings.guard_command(HOOKS),
            }
        ],
    }


def test_guard_command_names_guard_pre_without_uv_or_lefthook() -> None:
    command = claude_settings.guard_command(HOOKS)

    assert 'g="${CLAUDE_PROJECT_DIR}/.basicly/core/hooks/guard.py"' in command
    assert '"$g" claude pre' in command
    assert "uv" not in command
    assert "lefthook" not in command


def test_guard_runtime_group_matches_only_the_tools_of_the_remaining_pretooluse_specs() -> None:
    pre = _projected(_catalog())["PreToolUse"]

    assert pre[1:] == [
        {
            "matcher": "Edit|Write|NotebookEdit",
            "hooks": [
                {
                    "type": "command",
                    "shell": "bash",
                    "onFailure": "block",
                    "command": claude_settings.guard_command(HOOKS, "project"),
                }
            ],
        }
    ]


def test_guard_group_is_absent_when_no_selected_spec_is_guard_dispatched() -> None:
    runtime_only = [spec for spec in _catalog() if not claude_settings.guard_dispatched(spec)]

    commands = json.dumps(
        claude_settings.merge_agent_hooks({}, runtime_only, HOOKS).get("hooks", {})
    )

    assert "guard.py" not in commands


def test_guard_merge_replaces_the_old_catch_all_group_and_keeps_a_foreign_one() -> None:
    foreign = {"matcher": "Bash", "hooks": [{"type": "command", "command": "echo hi"}]}
    stale_guard = {
        "matcher": "Bash",
        "hooks": [{"type": "command", "command": f'python3 "{HOOKS}/guard.py" claude pre'}],
    }
    settings = {"hooks": {"PreToolUse": [OLD_CATCH_ALL, stale_guard, foreign]}}

    pre = _projected(_catalog(), settings)["PreToolUse"]

    assert [group["matcher"] for group in pre] == [
        "Bash",
        GUARD_MATCHER,
        "Edit|Write|NotebookEdit",
    ]
    assert pre[0] == foreign
    assert _projected(_catalog(), {"hooks": {"PreToolUse": pre}})["PreToolUse"] == pre


def test_guard_group_is_removed_with_the_other_managed_hooks(tmp_path: Path) -> None:
    _write(tmp_path, {"other": 1})
    assert claude_settings.sync_agent_hooks(tmp_path, _catalog(), HOOKS) is True

    assert claude_settings.remove_agent_hooks(tmp_path, _catalog(), HOOKS) is True

    saved = (tmp_path / claude_settings.CLAUDE_SETTINGS_PATH).read_text(encoding="utf-8")
    assert json.loads(saved) == {"other": 1}


def test_guard_mismatches_are_empty_for_the_projection_and_name_a_missing_guard_group(
    tmp_path: Path,
) -> None:
    hooks = _projected(_catalog())
    _write(tmp_path, {"hooks": hooks})
    assert claude_settings.agent_hook_mismatches(tmp_path, _catalog(), HOOKS) == []

    _write(tmp_path, {"hooks": {**hooks, "PreToolUse": hooks["PreToolUse"][1:]}})

    assert claude_settings.agent_hook_mismatches(tmp_path, _catalog(), HOOKS) == [
        f"managed agent event 'PreToolUse' group {GUARD_MATCHER!r} missing or out of sync"
    ]


def test_guard_mismatches_name_the_old_catch_all_settings(tmp_path: Path) -> None:
    _write(tmp_path, {"hooks": {**_projected(_catalog()), "PreToolUse": [OLD_CATCH_ALL]}})

    found = claude_settings.agent_hook_mismatches(tmp_path, _catalog(), HOOKS)

    assert found == [
        f"managed agent event 'PreToolUse' group {GUARD_MATCHER!r} missing or out of sync",
        "managed agent event 'PreToolUse' group 'Edit|Write|NotebookEdit' missing or out of sync",
    ]


def test_guard_or_runtime_group_matcher_covers_every_claude_spec_it_runs() -> None:
    specs = [spec for spec in _catalog() if spec.stage in claude_settings.AGENT_HOOK_EVENTS]

    assert {spec.stage for spec in specs} >= {"pretooluse", "posttooluse", "sessionstart"}
    assert _uncovered(specs) == []


def test_guard_coverage_check_fails_for_a_spec_wider_than_the_guard_group() -> None:
    wide = HookSpec(
        "wide", "guard.py", "pretooluse", manager="claude", matcher="Bash|Glob", dispatch="guard"
    )

    assert _uncovered([*_catalog(), wide]) == ["wide"]


def _load(name: str, script: str) -> ModuleType:
    loaded = importlib.util.spec_from_file_location(name, REPO_ROOT / HOOKS / script)
    assert loaded is not None
    assert loaded.loader is not None
    module = importlib.util.module_from_spec(loaded)
    loaded.loader.exec_module(module)
    return module


def test_guard_dispatch_marks_exactly_the_checks_guard_runs() -> None:
    guard = _load("basicly_guard_marks", "guard.py")

    marked = [spec.id for spec in _catalog() if claude_settings.guard_dispatched(spec)]
    by_event = {
        event: [
            spec.id
            for spec in _catalog()
            if spec.id in marked and claude_settings.guard_event(spec) == event
        ]
        for event in ("pre", "post", "project")
    }

    assert by_event["pre"] == [check.check_id for check in guard.PRE_CHECKS]
    assert by_event["post"] == [check.check_id for check in guard.POST_CHECKS]
    assert by_event["project"] == [check.check_id for check in guard.PROJECT_CHECKS]
    assert [
        spec_id for spec_id in marked if not any(spec_id in ids for ids in by_event.values())
    ] == [
        "step-failure",
        "step-prompt",
        "step-stop",
        "session-start",
        "session-brief",
    ]


def test_guard_empty_matcher_default_is_the_runtime_default() -> None:
    runtime = _load("basicly_runtime_default", "lefthook-runtime.py")
    spec = {"manager": "claude", "stage": "pretooluse", "matcher": ""}

    for tool in ("Edit", "Write", "NotebookEdit", "MultiEdit", "Bash", "Read", "Agent"):
        expected = runtime.matches(spec, {"tool_name": tool})
        assert (tool in claude_settings.DEFAULT_WRITE_MATCHER.split("|")) == expected, tool


def _bash(command: str, cwd: Path) -> str:
    return json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)})


def _run_guard(
    cwd: Path,
    payload: str,
    path: str | None = None,
    project: Path = REPO_ROOT,
    argv: list[str] | None = None,
) -> subprocess.CompletedProcess[str]:
    assert SH is not None
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env["CLAUDE_PROJECT_DIR"] = project.as_posix()
    env["PATH"] = path or f"{Path(sys.executable).parent}{os.pathsep}{env.get('PATH', '')}"
    return subprocess.run(  # nosec B603 - the command comes from the projection under test
        argv or [SH, "-c", claude_settings.guard_command(HOOKS)],
        input=payload,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )


def _path_with_sh(folder: Path) -> str:
    assert SH is not None
    folder.mkdir()
    (folder / "sh").symlink_to(SH)
    return str(folder)


@needs_sh
@pytest.mark.parametrize(("command", "code"), [("git stash", 2), ("ls", 0)])
def test_guard_command_run_by_sh_refuses_a_discard_and_allows_ls(
    tmp_path: Path, command: str, code: int
) -> None:
    done = _run_guard(tmp_path, _bash(command, tmp_path))

    assert done.returncode == code, done.stderr
    assert ("discard-guard" in done.stderr) == (code == 2)


@needs_sh
def test_guard_command_passes_the_guard_checks_it_runs(tmp_path: Path) -> None:
    done = _run_guard(tmp_path, _bash(claude_settings.guard_command(HOOKS), tmp_path))

    assert (done.returncode, done.stderr) == (0, "")


@needs_sh
@needs_links
def test_guard_command_names_an_old_python_when_the_interpreter_fails(tmp_path: Path) -> None:
    path = _path_with_sh(tmp_path / "bin")
    fake = tmp_path / "bin" / "python3"
    fake.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    fake.chmod(0o755)

    done = _run_guard(tmp_path, _bash("ls", tmp_path), path)

    assert done.returncode == 1
    assert "guard: python3 exited 1; guard.py needs Python 3.14 or later" in done.stderr


@needs_sh
@needs_links
def test_guard_command_names_a_missing_python(tmp_path: Path) -> None:
    path = _path_with_sh(tmp_path / "bin")

    done = _run_guard(tmp_path, _bash("ls", tmp_path), path)

    assert done.returncode == 1
    assert "guard: no Python found" in done.stderr


@needs_sh
def test_guard_command_names_a_missing_guard_script(tmp_path: Path) -> None:
    done = _run_guard(tmp_path, _bash("ls", tmp_path), project=tmp_path)

    assert done.returncode == 1
    assert "guard.py is missing; run basicly install" in done.stderr


def test_session_start_runs_guard_start_without_a_block_on_failure() -> None:
    hooks = _projected(_catalog())

    (group,) = hooks["SessionStart"]
    (hook,) = group["hooks"]

    assert group["matcher"] == "*"
    assert hook["command"] == claude_settings.guard_command(HOOKS, "start")
    assert '"$g" claude start' in hook["command"]
    assert "onFailure" not in hook
    assert "lefthook-runtime.py" not in json.dumps(hooks["SessionStart"])


def _generated_guard_command() -> str:
    path = REPO_ROOT / claude_settings.CLAUDE_SETTINGS_PATH
    settings = json.loads(path.read_text(encoding="utf-8"))
    (group,) = [g for g in settings["hooks"]["PreToolUse"] if g["matcher"] == GUARD_MATCHER]
    (hook,) = group["hooks"]
    assert (hook["shell"], hook["onFailure"]) == ("bash", "block")
    return hook["command"]


def _run_generated(
    cwd: Path, payload: str, path: str | None = None
) -> subprocess.CompletedProcess[str]:
    assert BASH is not None, "Git Bash was not found next to git"
    print(f"bash: {BASH}")
    if os.name == "nt":
        py = shutil.which("py")
        assert py is not None, "the py launcher is not on PATH"
        version = subprocess.run(  # nosec B603 - a fixed launcher query
            [py, "-3.14", "--version"], capture_output=True, text=True, check=False, timeout=60
        )
        print(f"py: {py} -3.14 -> {version.stdout.strip()} {version.stderr.strip()}")
        assert version.returncode == 0, version.stderr
    return _run_guard(cwd, payload, path, argv=[BASH, "-c", _generated_guard_command()])


@needs_bash
@pytest.mark.parametrize(("command", "code"), [("git stash", 2), ("ls", 0)])
def test_generated_guard_command_run_by_bash_exits_with_the_guard_answer(
    tmp_path: Path, command: str, code: int
) -> None:
    done = _run_generated(tmp_path, _bash(command, tmp_path))

    print(f"{command} -> exit {done.returncode}")
    assert done.returncode == code, done.stderr
    assert ("discard-guard" in done.stderr) == (code == 2)


@needs_bash
def test_generated_guard_command_run_by_bash_names_a_missing_python(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()

    done = _run_generated(tmp_path, _bash("ls", tmp_path), str(empty))

    print(f"no Python on PATH -> exit {done.returncode}: {done.stderr.strip()}")
    assert done.returncode != 0
    assert "no Python found" in done.stderr


def _guard_hooks(groups: list[dict]) -> list[dict]:
    return [hook for group in groups for hook in group["hooks"] if '/guard.py"' in hook["command"]]


def test_every_pre_tool_use_guard_hook_blocks_when_it_cannot_run() -> None:
    hooks = _guard_hooks(_projected(_catalog())["PreToolUse"])

    assert {'"$g" claude pre' in hook["command"] for hook in hooks} == {True, False}
    assert [hook.get("onFailure") for hook in hooks] == ["block"] * len(hooks)


def test_the_generated_settings_block_every_pre_tool_use_guard_hook() -> None:
    path = REPO_ROOT / claude_settings.CLAUDE_SETTINGS_PATH
    settings = json.loads(path.read_text(encoding="utf-8"))
    hooks = _guard_hooks(settings["hooks"]["PreToolUse"])

    assert len(hooks) == 2
    assert [hook.get("onFailure") for hook in hooks] == ["block", "block"]

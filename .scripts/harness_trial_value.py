from __future__ import annotations

import hashlib
import os
import shutil
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from harness_trial_permissions import permission_flags

from basicly.checkout import run as checkout_run

SETTING_KEYS = frozenset({"enabledPlugins"})


def check_value_modes(modes: Mapping[str, str], value_modes: frozenset[str]) -> None:
    kinds = set(modes.values())
    if kinds & value_modes and (
        "plain" not in kinds or kinds == {"plain"} or not kinds <= value_modes
    ):
        raise ValueError(
            "value comparison requires a plain arm, an installed arm"
            " and only plain, gates-only or full-basicly arms"
        )


def skill_tool(arguments: list[str]) -> bool:
    for index, argument in enumerate(arguments):
        name, equals, text = argument.partition("=")
        if name == "--tools":
            value = text if equals else (arguments[index + 1] if index + 1 < len(arguments) else "")
            return bool({item.strip() for item in value.split(",")} & {"default", "Skill"})
    return True


def value_controls(payload: Mapping[str, Any], arguments: list[str]) -> dict[str, Any]:
    mode = payload.get("mode", "guidance")
    if mode == "guidance":
        if "settings" in payload or "wheel" in payload:
            raise ValueError("guidance arms cannot set value settings or a wheel")
        return {}
    if permission_flags(arguments):
        raise ValueError(
            "value arms cannot add permission flags or --settings; the evaluator sets them"
        )
    settings = payload.get("settings", {})
    if not isinstance(settings, dict) or set(settings) - SETTING_KEYS:
        raise ValueError(f"value arm settings may set only: {', '.join(sorted(SETTING_KEYS))}")
    controls: dict[str, Any] = {"settings": settings, "skill_tool": skill_tool(arguments)}
    if (wheel := payload.get("wheel")) is not None:
        path = Path(str(wheel)).resolve()
        if mode == "plain":
            raise ValueError("a plain arm cannot install a wheel")
        if (
            path.suffix != ".whl"
            or not path.is_file()
            or any(part.casefold().startswith(".env") for part in path.parts)
        ):
            raise ValueError("value arm wheel must name an existing wheel file")
        controls.update(wheel=str(path), wheel_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    return controls


def case_runs(case: Mapping[str, Any], mode: str) -> bool:
    allowed = case.get("modes")
    return allowed is None or mode in allowed


def _binds(commands: Iterable[list[str]]) -> bool:
    return any("{arm_wheel}" in arg for command in commands for arg in command)


def _task_binds(case: Mapping[str, Any]) -> bool:
    return (
        "{arm_wheel}" in case.get("prompt", "")
        or _binds([case.get("check", [])])
        or _binds(case.get("hidden_checks", []))
    )


def require_arm_wheels(
    cases: Iterable[Mapping[str, Any]],
    modes: Mapping[str, str],
    controls: Mapping[str, Mapping[str, Any]],
) -> None:
    for case in cases:
        running = {name: mode for name, mode in modes.items() if case_runs(case, mode)}
        if _task_binds(case) and "plain" in running.values():
            raise ValueError(
                f"case {case['id']} binds the arm wheel outside its harness setup;"
                " name its modes without plain"
            )
        if _task_binds(case) or _binds(case.get("harness_setup", [])):
            missing = sorted(
                name
                for name, mode in running.items()
                if mode != "plain" and "wheel" not in controls[name]
            )
            if missing:
                raise ValueError(f"case {case['id']} needs an arm wheel for: {', '.join(missing)}")


def user_instruction_excludes(environ: Mapping[str, str] = os.environ) -> list[str]:
    root = Path(environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    return [str(root / "CLAUDE.md"), str(root / "rules/**")]


def bind_arm_wheel(case: dict[str, Any], controls: Mapping[str, Any]) -> dict[str, Any]:
    if "wheel" not in controls:
        return case
    wheel = controls["wheel"]

    def bind(command: list[str]) -> list[str]:
        return [arg.replace("{arm_wheel}", wheel) for arg in command]

    bound = {
        **case,
        "harness_setup": [bind(command) for command in case.get("harness_setup", [])],
    }
    if "prompt" in case:
        bound["prompt"] = case["prompt"].replace("{arm_wheel}", wheel)
    if "check" in case:
        bound["check"] = bind(case["check"])
    if "hidden_checks" in case:
        bound["hidden_checks"] = [bind(command) for command in case["hidden_checks"]]
    return bound


def hidden_score(
    grade: Callable[[Path, list[str], float], dict[str, Any]],
    workspace: Path,
    commands: list[list[str]],
    timeout: float,
) -> dict[str, Any]:
    results = [grade(workspace, command, timeout) for command in commands]
    return {
        "passed": sum(result["outcome"] == "passed" for result in results),
        "total": len(results),
        "outcomes": [result["outcome"] for result in results],
        "stderr": [str(result.get("stderr", ""))[-500:] for result in results],
    }


def pinned_basicly(environ: Mapping[str, str] = os.environ) -> None:
    expect = environ.get("TRIAL_EXPECT_BASICLY")
    if not expect:
        return
    found = shutil.which("basicly", path=environ.get("PATH"))
    if found != expect:
        raise ValueError(f"basicly on the arm PATH is {found}, not {expect}")
    tree, _, commit = environ.get("TRIAL_EXPECT_TREE", "").partition("@")
    git = ["git", "-C", tree]
    head = checkout_run([*git, "rev-parse", "HEAD"], check=False)
    dirty = checkout_run(
        [*git, "status", "--porcelain", "--untracked-files=no", "--", "src"], check=False
    )
    if not commit or not head.stdout.startswith(commit) or dirty.stdout.strip():
        raise ValueError(f"the pinned basicly tree moved from {commit or 'an unnamed commit'}")

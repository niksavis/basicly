from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from basicly import __version__
from basicly.scaffolds import CONSUMER_CI_WORKFLOW, DIST_SOURCE, VSCODE_TASKS_JSON, path_remedy

if TYPE_CHECKING:
    import pytest

_SCAFFOLDS = {"tasks.json": VSCODE_TASKS_JSON, "basicly-gates.yml": CONSUMER_CI_WORKFLOW}


def test_no_scaffold_resolves_the_engine_from_a_branch() -> None:

    for name, body in _SCAFFOLDS.items():
        assert "@main" not in body, f"{name} resolves the engine from a branch"


def test_every_scaffolded_uvx_line_pins_the_scaffolding_version() -> None:
    assert DIST_SOURCE.endswith(f"/v{__version__}/basicly-{__version__}-py3-none-any.whl")
    for name, body in _SCAFFOLDS.items():
        uvx_lines = [line for line in body.splitlines() if "uvx --from" in line]
        assert uvx_lines, f"{name} has no uvx line to pin"
        for line in uvx_lines:
            assert DIST_SOURCE in line, f"{name} carries an unpinned uvx line: {line.strip()}"


def test_the_vscode_scaffold_parses_as_the_jsonc_vscode_reads() -> None:

    body = "\n".join(
        line for line in VSCODE_TASKS_JSON.splitlines() if not line.strip().startswith("//")
    )
    parsed = json.loads(body)
    assert parsed["version"] == "2.0.0"
    assert parsed["tasks"], "the scaffold would install an empty task list"


def test_every_scaffolded_task_is_a_single_command() -> None:

    body = "\n".join(
        line for line in VSCODE_TASKS_JSON.splitlines() if not line.strip().startswith("//")
    )
    for task in json.loads(body)["tasks"]:
        assert "&&" not in task["command"], f"{task['label']} chains with && "


def test_every_scaffolded_task_is_labelled_and_described() -> None:
    body = "\n".join(
        line for line in VSCODE_TASKS_JSON.splitlines() if not line.strip().startswith("//")
    )
    for task in json.loads(body)["tasks"]:
        assert task.get("label", "").startswith("basicly: ")
        assert task.get("detail")


def test_the_ci_scaffold_parses_as_yaml_and_declares_its_triggers() -> None:

    parsed = yaml.safe_load(CONSUMER_CI_WORKFLOW)
    assert parsed["name"] == "basicly-gates"
    assert "on" in parsed, "bare `on` parsed as a boolean — the workflow would not trigger"
    assert parsed["on"]["push"]["branches"] == ["main"]


def test_the_ci_scaffold_keeps_tracker_only_pushes_out_of_ci() -> None:

    parsed = yaml.safe_load(CONSUMER_CI_WORKFLOW)
    assert ".basicly/ledger/**" in parsed["on"]["push"]["paths-ignore"]


def test_consumer_ci_prepares_runtime_before_checking_hook_drift() -> None:
    steps = yaml.safe_load(CONSUMER_CI_WORKFLOW)["jobs"]["gates"]["steps"]
    commands = [step["run"] for step in steps if "run" in step]
    bootstrap = next(i for i, command in enumerate(commands) if "--runtime-only" in command)
    drift = next(i for i, command in enumerate(commands) if command.endswith(" hooks-check"))
    assert commands[bootstrap].endswith(" hooks-build --runtime-only")
    assert bootstrap < drift


def test_install_names_the_command_that_puts_basicly_on_the_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    running = str(Path(sys.executable).parent)
    monkeypatch.setenv("PATH", os.pathsep.join([running, str(tmp_path)]))
    assert path_remedy().endswith(f"uv tool install --python '>=3.14' {DIST_SOURCE}")

    command = tmp_path / ("basicly.exe" if os.name == "nt" else "basicly")
    command.write_text("", encoding="utf-8")
    command.chmod(0o755)
    assert path_remedy() == ""

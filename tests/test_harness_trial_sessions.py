from __future__ import annotations

import dataclasses
import importlib
import json
import sys
from pathlib import Path

import pytest

from basicly import runner

ROOT = Path(__file__).parent.parent
WRITER = (
    "import pathlib,sys,time; pathlib.Path('made').write_text(sys.argv[-1]); time.sleep({wait})"
)


@pytest.fixture
def sessions(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.syspath_prepend(str(ROOT / ".scripts"))
    return importlib.import_module("harness_trial_sessions")


def _spec(wait: int) -> runner.RunnerSpec:
    return runner.RunnerSpec(
        "claude", command=(sys.executable, "-c", WRITER.format(wait=wait), "{prompt}")
    )


@pytest.mark.parametrize("stop_when", ["made", None])
def test_a_session_ends_early_only_when_its_file_appears(
    sessions, tmp_path: Path, stop_when: str | None
) -> None:
    (tmp_path / "workspace").mkdir()

    result, stopped = sessions.run_session(
        _spec(30 if stop_when else 0), "the brief", tmp_path / "session-0", 20, stop_when
    )

    assert (tmp_path / "workspace" / "made").read_text(encoding="utf-8") == "the brief"
    assert stopped is bool(stop_when)
    assert result.timed_out is False
    assert result.duration_s is not None and result.duration_s < 20


def test_an_agent_runs_commands_only_inside_the_sandbox(sessions, tmp_path: Path) -> None:
    spec = dataclasses.replace(_spec(0), command=("claude", "--settings", '{"kept": 1}'))

    command = sessions.isolated(spec, tmp_path).command

    settings = json.loads(command[2])
    assert settings["kept"] == 1
    assert settings["sandbox"]["allowUnsandboxedCommands"] is False
    assert settings["sandbox"]["failIfUnavailable"] is True
    assert settings["sandbox"]["filesystem"]["allowWrite"] == [str(tmp_path)]
    assert command[3:] == ("--setting-sources", "project,local", "--strict-mcp-config")

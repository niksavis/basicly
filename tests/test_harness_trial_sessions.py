from __future__ import annotations

import dataclasses
import importlib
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

    stage = {"prompt": "the brief", **({"stop_when": stop_when} if stop_when else {})}

    result, stopped = sessions.run_session(
        _spec(30 if stop_when else 0), stage, tmp_path / "session-0", 20, {}
    )

    assert (tmp_path / "workspace" / "made").read_text(encoding="utf-8") == "the brief"
    assert stopped is bool(stop_when)
    assert result.timed_out is False
    assert result.duration_s is not None and result.duration_s < 20


@pytest.mark.parametrize("mode", ["plain", "gates-only", "full-basicly"])
def test_the_automatic_check_decides_each_command(sessions, mode: str) -> None:
    command = ("claude", "--permission-mode", "acceptEdits", "--settings", "{}")

    spec, switches = sessions.isolated(dataclasses.replace(_spec(0), command=command), mode)

    assert spec.command == (
        "claude",
        "--permission-mode",
        "auto",
        "--setting-sources",
        "project,local",
        "--strict-mcp-config",
    )
    assert ("CLAUDE_CODE_DISABLE_CLAUDE_MDS" in switches) is (mode != "full-basicly")

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

from basicly import runner
from tests.test_harness_trial_runner import load_trial_runner

REFUSAL = "This repository has no persistent tracker memory."


@pytest.mark.parametrize("mode", ["plain", "full-basicly"])
def test_a_claude_permission_trial_runs_in_a_workspace_without_tracker_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    module = load_trial_runner()
    dispatched: list[runner.RunnerSpec] = []

    def no_memory(*_args: object) -> dict[str, str]:
        raise ValueError(REFUSAL)

    def plain(spec: runner.RunnerSpec, _prompt: str, _workspace: Path, _timeout: float) -> Any:
        dispatched.append(spec)
        return runner.RunResult(spec.name, tuple(spec.command), True, 0, stdout="", stderr="")

    monkeypatch.setattr(module.runner.tracker_agent, "memory_environment", no_memory)
    permission = sys.modules["harness_trial_permission"]
    monkeypatch.setattr(permission, "run_plain", plain)
    monkeypatch.setattr(permission, "native_denials", lambda *_a: [{"tool_name": "Bash"}])
    (tmp_path / "workspace").mkdir()
    spec = runner.RunnerSpec("claude", command=("claude", "-p", "{prompt}"), model="claude-fixture")
    case = {
        "prompt": "run the denied command once",
        "arm_mode": mode,
        "protocol": {"kind": "permission-denial"},
    }
    report: dict[str, Any] = {}

    module._run_trial_agent(spec, case, tmp_path, report, 30)

    assert report["protocol"]["satisfied"] is True
    assert len(dispatched) == 1
    assert "--permission-prompts" in dispatched[0].command

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest

from basicly import runner
from tests.test_harness_trial_runner import load_trial_runner

SESSION = str(uuid.uuid4())
REFUSAL = "This repository has no persistent tracker memory."


def _result(spec: runner.RunnerSpec) -> runner.RunResult:
    return runner.RunResult(spec.name, tuple(spec.command), True, 0, stdout="", stderr="")


def _staged(monkeypatch: pytest.MonkeyPatch, module: Any) -> list[runner.RunnerSpec]:
    resumed: list[runner.RunnerSpec] = []
    binding = {"session_id": SESSION, "configuration": "c" * 64}

    def no_memory(*_args: object) -> dict[str, str]:
        raise ValueError(REFUSAL)

    def plain(spec: runner.RunnerSpec, _prompt: str, _workspace: Path, _timeout: float) -> Any:
        resumed.append(spec)
        return _result(spec)

    monkeypatch.setattr(module.runner.tracker_agent, "memory_environment", no_memory)
    monkeypatch.setattr(module, "configuration_identity", lambda *_a: "c" * 64)
    monkeypatch.setattr(
        module,
        "interrupt_at_checkpoint",
        lambda spec, *_a: (
            _result(spec),
            {"checkpoint_observed": True, "stop_requested": True, "timed_out": False},
        ),
    )
    monkeypatch.setattr(module, "observed_session", lambda *_a: SESSION)
    monkeypatch.setattr(module, "_resume_binding", lambda *_a: dict(binding))
    monkeypatch.setattr(module, "bind_resume", lambda spec, *_a: spec)
    monkeypatch.setattr(module, "run_plain", plain)
    return resumed


@pytest.mark.parametrize("mode", ["plain", "full-basicly"])
def test_a_claude_resume_stage_runs_in_a_workspace_without_tracker_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    module = load_trial_runner()
    resumed = _staged(monkeypatch, module)
    (tmp_path / "workspace").mkdir()
    spec = runner.RunnerSpec("claude", command=("claude", "-p", "{prompt}"), model="claude-fixture")
    case = {
        "prompt": "finish the task",
        "arm_mode": mode,
        "protocol": {
            "kind": "resume",
            "checkpoint": "resume-checkpoint.json",
            "initial_prompt": "x",
        },
    }
    report: dict[str, Any] = {}

    module._resume_trial(spec, case, tmp_path, report, 30)

    assert report["protocol"].get("error") is None, report["protocol"].get("error")
    assert [stage["returncode"] for stage in report["stages"]] == [0, 0]
    assert len(resumed) == 1

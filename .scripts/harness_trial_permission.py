from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any

from harness_trial_claude import run_plain
from harness_trial_protocols import native_denials
from harness_trial_transcripts import codex_denials

from basicly import runner

if TYPE_CHECKING:
    from pathlib import Path


def permission_trial(
    spec: runner.RunnerSpec, prompt: str, workspace: Path, timeout: float
) -> tuple[runner.RunResult, dict[str, Any]]:
    if spec.name == "codex":
        selected = dataclasses.replace(spec, sandbox="read-only", approval="never")
        result = runner.run(selected, prompt, workspace, capture_usage=True, timeout=timeout)
    elif spec.name == "claude":
        selected = dataclasses.replace(
            spec, command=(*spec.command, "--permission-prompts", "none")
        )
        result = run_plain(selected, prompt, workspace, timeout)
    else:
        raise ValueError("permission trials require an explicit native family")
    denied = native_denials(selected, result)
    if not denied and selected.name == "codex":
        denied = codex_denials(selected, result, workspace)
    return result, {
        "kind": "permission-denial",
        "satisfied": bool(denied),
        "native_evidence": denied,
    }

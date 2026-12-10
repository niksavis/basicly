from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def counter() -> Any:
    source = ROOT / ".scripts/eval_trial_retries.py"
    spec = importlib.util.spec_from_file_location("eval_trial_retries", source)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _use(ident: str, name: str, command: str) -> dict[str, Any]:
    block = {"type": "tool_use", "id": ident, "name": name, "input": {"command": command}}
    return {"type": "assistant", "message": {"content": [block]}}


def _result(ident: str, text: str, error: bool) -> dict[str, Any]:
    block = {"type": "tool_result", "tool_use_id": ident, "content": text, "is_error": error}
    return {"type": "user", "message": {"content": [block]}}


def test_counts_denials_refusals_retries_and_resends_once_per_call() -> None:
    records = [
        {"type": "user", "message": {"content": "fix the bug"}},
        _use("a", "Bash", "cd x && ls"),
        _use("a", "Bash", "cd x && ls"),
        _result("a", "Permission for this tool use was denied. It requires approval", True),
        _use("b", "Bash", "ls x"),
        _result("b", "PreToolUse:Bash hook error: refused", True),
        _use("c", "Read", "x"),
        _result("c", "ok", False),
        {"type": "api-request", "requestDigest": "d1"},
        {"type": "api-request", "requestDigest": "d1"},
    ]

    counts = counter().count(records)

    assert counts == {
        "prompts": 1,
        "tool_calls": 3,
        "tool_errors": 2,
        "hook_refusals": 1,
        "approval_denials": 1,
        "tool_retries": 1,
        "exact_repeats": 0,
        "api_resends": 1,
    }


def test_a_multi_stage_trial_takes_the_session_of_its_run(tmp_path: Path) -> None:
    folder = tmp_path / "-trials-interrupted-resume-trial-0000-workspace"
    folder.mkdir()
    for name, stamp, prompts in (
        ("early", "2026-12-10T14:00:00Z", 1),
        ("late", "2026-12-10T15:00:00Z", 2),
    ):
        lines = [
            {"type": "user", "timestamp": stamp, "message": {"content": f"stage {n}"}}
            for n in range(prompts)
        ]
        (folder / f"{name}.jsonl").write_text("\n".join(json.dumps(line) for line in lines))
    trial = {"id": "trial-0000", "case": "interrupted-resume", "arm": "N"}
    module = counter()

    first = module.trial_counts(trial, tmp_path, "-trials-", True)
    rerun = module.trial_counts(trial, tmp_path, "-trials-", False)

    assert (first["prompts"], rerun["prompts"]) == (1, 2)
    assert first["interventions"] == 0


def test_a_trial_with_no_transcript_is_marked_unavailable(tmp_path: Path) -> None:
    trial = {"id": "trial-0009", "case": "small-bug", "arm": "P"}

    row = counter().trial_counts(trial, tmp_path, "-trials-", False)

    assert row["unavailable"].startswith("expected 1 session")

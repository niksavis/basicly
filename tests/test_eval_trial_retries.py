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
        _result("b", "PreToolUse:Bash hook error: [g]: local-test-guard: refusing pytest", True),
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
        "approval_denials": 1,
        "guard_refusals": 1,
        "refusals_by_source": {"approval-denial": 1, "local-test-guard": 1},
        "tool_retries": 1,
        "exact_repeats": 0,
        "api_resends": 1,
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_read_input_tokens": 0,
        "cache_creation_input_tokens": 0,
    }


def test_a_refusal_without_the_hook_command_still_names_its_guard() -> None:
    records = [
        _use("a", "Bash", "ls x"),
        _result("a", "PreToolUse:Bash hook error: discard-guard: refusing 'git x'", True),
        _use("b", "Bash", "ls y"),
        _result("b", "Permission denied for Bash: rg-replace-guard: refusing 'rg'", True),
    ]

    sources = counter().count(records)["refusals_by_source"]
    assert sources == {"discard-guard": 1, "rg-replace-guard": 1}


def test_a_call_issued_beside_the_failed_one_is_not_its_retry() -> None:
    records = [
        {
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "tool_use", "id": "a", "name": "Bash", "input": {"command": "x"}},
                    {"type": "tool_use", "id": "b", "name": "Bash", "input": {"command": "y"}},
                ]
            },
        },
        _result("a", "Permission for this tool use was denied", True),
        _result("b", "ok", False),
        _use("c", "Read", "z"),
        _result("c", "ok", False),
    ]

    counts = counter().count(records)

    assert (counts["tool_errors"], counts["tool_retries"]) == (1, 0)


def test_usage_counts_each_assistant_message_once() -> None:
    usage = {"input_tokens": 1, "output_tokens": 2, "cache_read_input_tokens": 30}
    message = {"id": "m1", "content": [], "usage": usage}
    records = [{"type": "assistant", "message": message}] * 2

    counts = counter().count(records)

    assert (counts["cache_read_input_tokens"], counts["output_tokens"]) == (30, 2)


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
    assert (first["interventions"], rerun["interventions"]) == (0, 0)


def test_a_multi_stage_folder_with_one_session_is_unavailable(tmp_path: Path) -> None:
    folder = tmp_path / "-trials-interrupted-resume-trial-0001-workspace"
    folder.mkdir()
    line = {"type": "user", "timestamp": "2026-12-10T14:00:00Z", "message": {"content": "go"}}
    (folder / "only.jsonl").write_text(json.dumps(line))
    trial = {"id": "trial-0001", "case": "interrupted-resume", "arm": "P"}

    row = counter().trial_counts(trial, tmp_path, "-trials-", True)

    assert row["unavailable"] == f"expected 2 session(s) in {folder.name}, found 1"


def test_a_trial_with_no_transcript_is_marked_unavailable(tmp_path: Path) -> None:
    trial = {"id": "trial-0009", "case": "small-bug", "arm": "P"}

    row = counter().trial_counts(trial, tmp_path, "-trials-", False)

    assert row["unavailable"].startswith("expected 1 session(s)")

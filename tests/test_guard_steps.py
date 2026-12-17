from __future__ import annotations

import importlib.util
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

HOOKS = Path(__file__).resolve().parents[1] / ".basicly" / "core" / "hooks"


def _load(name: str, file: str) -> Any:
    sys.path.insert(0, str(HOOKS))
    spec = importlib.util.spec_from_file_location(name, HOOKS / file)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


nudge = _load("guard_steps", "guard_steps.py")
stops = _load("guard_stop_under_test", "guard_stop.py")


def _edit(path: str, session: str = "s1") -> dict:
    return {"session_id": session, "tool_name": "Edit", "tool_input": {"file_path": path}}


def _context(outcome: Any) -> str:
    assert outcome is not None
    assert outcome.code == 0
    reply = json.loads(outcome.out)["hookSpecificOutput"]
    assert "permissionDecision" not in reply
    return reply["additionalContext"]


def test_the_first_test_edit_names_test_discipline_once(tmp_path: Path) -> None:
    first = _context(nudge.before_write(_edit("tests/test_x.py"), tmp_path))

    assert "test-discipline" in first
    assert len(first.splitlines()) == 1
    assert nudge.before_write(_edit("tests/test_y.py"), tmp_path) is None


def test_a_loaded_skill_silences_its_nudge(tmp_path: Path) -> None:
    skill = {"session_id": "s1", "tool_name": "Skill", "tool_input": {"skill": "test-discipline"}}
    nudge.after_tool(skill, tmp_path)

    assert nudge.before_write(_edit("src/a_test.py"), tmp_path) is None


def test_a_bug_prompt_names_root_cause_before_the_first_code_edit(tmp_path: Path) -> None:
    prompt = {"session_id": "s1", "prompt": "Title\nType: bug\nContext: it fails"}

    assert "root-cause" in _context(nudge.on_prompt(prompt, tmp_path))
    assert nudge.on_prompt(prompt, tmp_path) is None
    assert nudge.before_write(_edit("src/app.py"), tmp_path) is None


def test_a_steps_to_reproduce_section_marks_a_bug_session(tmp_path: Path) -> None:
    held = nudge.state_file({"session_id": "s2"}, tmp_path)
    nudge.save(held, {"bug": True})

    assert "root-cause" in _context(nudge.before_write(_edit("src/app.py", "s2"), tmp_path))
    assert "root-cause" in _context(
        nudge.on_prompt({"session_id": "s7", "prompt": "## Steps to Reproduce\n1. run"}, tmp_path)
    )


def test_a_feature_session_gets_no_code_nudge(tmp_path: Path) -> None:
    nudge.on_prompt({"session_id": "s3", "prompt": "Add a flag. Type: feature"}, tmp_path)

    assert nudge.before_write(_edit("src/app.py", "s3"), tmp_path) is None


def test_agents_skills_and_refusals_are_recorded_per_session(tmp_path: Path) -> None:
    agent = {"session_id": "s4", "tool_name": "Agent", "tool_input": {"subagent_type": "reviewer"}}
    skill = {"session_id": "s4", "tool_name": "Skill", "tool_input": {"skill": "plugin:root-cause"}}
    nudge.after_tool(agent, tmp_path)
    nudge.after_tool(skill, tmp_path)
    nudge.note_refusal({"session_id": "s4"}, tmp_path)

    held = nudge.load(nudge.state_file({"session_id": "s4"}, tmp_path))
    assert held["agents"] == ["reviewer"]
    assert nudge.named(held, "skills") == {"root-cause"}
    assert held["refusals"] == 1
    assert nudge.load(nudge.state_file({"session_id": "s5"}, tmp_path)) == {}


@pytest.mark.parametrize("session", ["", "../escape", "a/b", None, "x" * 200])
def test_an_unsafe_session_id_writes_nothing(tmp_path: Path, session: object) -> None:
    payload = {
        "session_id": session,
        "tool_name": "Edit",
        "tool_input": {"file_path": "tests/t.py"},
    }

    assert nudge.before_write(payload, tmp_path) is None
    assert not (tmp_path / ".basicly").exists()


def test_the_guard_passes_the_nudge_without_a_decision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(nudge, "HOOKS_DIR", tmp_path / ".basicly" / "core" / "hooks")
    monkeypatch.setitem(sys.modules, "guard_steps", nudge)
    guard = _load("guard_with_step_nudge", "guard.py")
    payload = {
        "session_id": "s6",
        "cwd": str(tmp_path),
        "tool_name": "Write",
        "tool_input": {"file_path": str(tmp_path / "tests" / "test_new.py"), "content": "x"},
    }

    outcome = guard.evaluate(guard.PRE_CHECKS, payload)

    assert outcome.code == 0
    assert (tmp_path / ".basicly" / "usage" / "steps" / "s6.jsonl").is_file()
    assert "test-discipline" in json.loads(outcome.out)["hookSpecificOutput"]["additionalContext"]
    assert "step-nudge" not in [check.check_id for check in guard.CODEX_PRE_CHECKS]
    assert "step-nudge" not in [check.check_id for check in guard.COPILOT_PRE_CHECKS]


def _stop(session: str = "s1", **extra: object) -> dict:
    return {"session_id": session, **extra}


def _reason(outcome: Any) -> str:
    assert outcome is not None
    assert outcome.code == 0
    reply = json.loads(outcome.out)
    assert reply["decision"] == "block"
    assert len(reply["reason"].splitlines()) == 1
    return reply["reason"]


def test_a_session_that_edited_is_blocked_once_until_review_and_validation(tmp_path: Path) -> None:
    nudge.before_write(_edit("src/app.py"), tmp_path)

    reason = _reason(stops.on_stop(_stop(), tmp_path))

    assert "reviewer" in reason
    assert "validate-as-consumer" in reason
    assert "root-cause" not in reason
    assert stops.on_stop(_stop(), tmp_path) is None


def test_a_continued_stop_is_never_blocked(tmp_path: Path) -> None:
    nudge.before_write(_edit("src/app.py"), tmp_path)

    assert stops.on_stop(_stop(stop_hook_active=True), tmp_path) is None


def test_a_session_that_did_every_step_stops_freely(tmp_path: Path) -> None:
    nudge.on_prompt({"session_id": "s1", "prompt": "Type: bug"}, tmp_path)
    nudge.before_write(_edit("src/app.py"), tmp_path)
    for tool, field, value in (
        ("Agent", "subagent_type", "reviewer"),
        ("Skill", "skill", "validate-as-consumer"),
        ("Skill", "skill", "root-cause"),
    ):
        nudge.after_tool(
            {"session_id": "s1", "tool_name": tool, "tool_input": {field: value}}, tmp_path
        )

    assert stops.on_stop(_stop(), tmp_path) is None


def _review(session: str = "s1") -> dict:
    return {
        "session_id": session,
        "tool_name": "Agent",
        "tool_input": {"subagent_type": "reviewer"},
    }


def test_a_change_after_the_review_blocks_the_continued_stop_once(tmp_path: Path) -> None:
    nudge.before_write(_edit("src/app.py"), tmp_path)
    assert "give it the acceptance criteria" in _reason(stops.on_stop(_stop(), tmp_path))
    nudge.after_tool(_review(), tmp_path)
    nudge.before_write(_edit("src/app.py"), tmp_path)

    reason = _reason(stops.on_stop(_stop(stop_hook_active=True), tmp_path))

    assert "each acceptance criterion of the task again on the changed code" in reason
    assert "name each criterion that you could not check" in reason
    assert "reviewer agent" not in reason
    assert stops.on_stop(_stop(stop_hook_active=True), tmp_path) is None
    assert stops.on_stop(_stop(), tmp_path) is None


def test_a_review_with_no_later_change_asks_for_no_second_check(tmp_path: Path) -> None:
    nudge.before_write(_edit("src/app.py"), tmp_path)
    stops.on_stop(_stop(), tmp_path)
    nudge.after_tool(_review(), tmp_path)

    assert stops.on_stop(_stop(stop_hook_active=True), tmp_path) is None


def test_a_second_review_round_asks_again_only_after_a_new_change(tmp_path: Path) -> None:
    nudge.after_tool(_review(), tmp_path)
    nudge.before_write(_edit("src/app.py"), tmp_path)
    nudge.after_tool(_review(), tmp_path)
    assert "criterion" not in _reason(stops.on_stop(_stop(), tmp_path))

    nudge.before_write(_edit("src/app.py"), tmp_path)

    assert "acceptance criterion" in _reason(stops.on_stop(_stop(), tmp_path))


def test_another_agent_is_no_review(tmp_path: Path) -> None:
    nudge.after_tool({**_review(), "tool_input": {"subagent_type": "tester"}}, tmp_path)
    nudge.before_write(_edit("src/app.py"), tmp_path)

    assert stops.on_stop(_stop(stop_hook_active=True), tmp_path) is None


def test_a_read_only_session_stops_freely(tmp_path: Path) -> None:
    assert stops.on_stop(_stop(), tmp_path) is None


def test_a_bug_session_without_root_cause_is_told_to_load_it(tmp_path: Path) -> None:
    nudge.on_prompt({"session_id": "s1", "prompt": "## Steps to Reproduce"}, tmp_path)

    assert "root-cause" in _reason(stops.on_stop(_stop(), tmp_path))


def test_a_command_that_failed_twice_names_correct_or_session_finish(tmp_path: Path) -> None:
    failed = {
        "session_id": "s1",
        "tool_name": "Bash",
        "tool_input": {"command": "uv run  pytest x"},
    }
    stops.on_failure(failed, tmp_path)
    stops.on_failure({**failed, "tool_input": {"command": "uv run pytest x"}}, tmp_path)

    assert "correct or session-finish" in _reason(stops.on_stop(_stop(), tmp_path))
    stored = (tmp_path / ".basicly" / "usage" / "steps" / "s1.jsonl").read_text(encoding="utf-8")
    assert "pytest" not in stored


def test_one_failure_alone_asks_for_nothing(tmp_path: Path) -> None:
    failed = {"session_id": "s1", "tool_name": "Bash", "tool_input": {"command": "false"}}
    stops.on_failure(failed, tmp_path)

    assert stops.on_stop(_stop(), tmp_path) is None


@pytest.mark.parametrize("refusals", [1, 2])
def test_one_or_two_refusals_and_a_clean_end_ask_for_nothing(tmp_path: Path, refusals: int) -> None:
    for _ in range(refusals):
        nudge.note_refusal({"session_id": "s1"}, tmp_path)

    assert stops.on_stop(_stop(), tmp_path) is None


def test_one_refusal_and_a_command_that_failed_twice_still_ask(tmp_path: Path) -> None:
    nudge.note_refusal({"session_id": "s1"}, tmp_path)
    failed = {"session_id": "s1", "tool_name": "Bash", "tool_input": {"command": "uv run mypy"}}
    stops.on_failure(failed, tmp_path)
    stops.on_failure(failed, tmp_path)

    assert "correct or session-finish" in _reason(stops.on_stop(_stop(), tmp_path))


def test_three_hook_refusals_name_correct_or_session_finish(tmp_path: Path) -> None:
    for _ in range(3):
        nudge.note_refusal({"session_id": "s1"}, tmp_path)

    assert "correct or session-finish" in _reason(stops.on_stop(_stop(), tmp_path))


def test_an_edit_another_check_refused_is_not_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(nudge, "HOOKS_DIR", tmp_path / ".basicly" / "core" / "hooks")
    monkeypatch.setitem(sys.modules, "guard_steps", nudge)
    guard = _load("guard_with_a_refusal", "guard.py")
    refuse = guard.Check("refuse-all", ("Write",), lambda _: guard.Outcome(2, "", "no\n"))
    payload = {
        "session_id": "s8",
        "tool_name": "Write",
        "tool_input": {"file_path": str(tmp_path / "tests" / "test_new.py"), "content": "x"},
    }

    outcome = guard.evaluate((refuse, *guard.PRE_CHECKS), payload)

    assert outcome.code == 2
    assert not (tmp_path / ".basicly" / "usage" / "steps" / "s8.jsonl").exists()


def test_a_rewritten_state_does_not_allow_a_second_stop_block(tmp_path: Path) -> None:
    path = nudge.state_file({"session_id": "s9"}, tmp_path)
    nudge.save(path, {"edited": True})
    assert stops.on_stop(_stop("s9"), tmp_path) is not None

    nudge.save(path, {"edited": True})

    assert stops.on_stop(_stop("s9"), tmp_path) is None


def test_a_long_blank_prompt_is_read_in_linear_time(tmp_path: Path) -> None:
    started = time.monotonic()

    assert nudge.on_prompt({"session_id": "s10", "prompt": " \n" * 40000 + "x"}, tmp_path) is None
    assert time.monotonic() - started < 1.0


def test_parallel_hooks_keep_every_recorded_skill(tmp_path: Path) -> None:
    def record(worker: int) -> None:
        for step in range(50):
            payload = {
                "session_id": "s11",
                "tool_name": "Skill",
                "tool_input": {"skill": f"k{worker}-{step}"},
            }
            nudge.after_tool(payload, tmp_path)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(record, range(8)))

    held = nudge.load(nudge.state_file({"session_id": "s11"}, tmp_path))
    assert len(nudge.named(held, "skills")) == 400


def test_a_damaged_line_loses_only_itself(tmp_path: Path) -> None:
    path = nudge.state_file({"session_id": "s12"}, tmp_path)
    path.parent.mkdir(parents=True)
    path.write_bytes(b'{"skills": ["re\xff\n{"refusals": [1]}\n')
    nudge.save(path, {"edited": True})
    nudge.save(path, {"refusals": 1})

    held = nudge.load(path)

    assert held["edited"] is True
    assert held["refusals"] == 1


REPO = Path(__file__).resolve().parents[1]
TIER_KIT = REPO / ".basicly" / "core" / "kit" / "tier"


def _tier_hook() -> Any:
    sys.path.insert(0, str(TIER_KIT))
    spec = importlib.util.spec_from_file_location(
        "claude_tier_hook_under_test", TIER_KIT / "claude_tier_hook.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tree_with_the_model_map(tmp_path: Path) -> Path:
    relative = ".basicly/core/models/model-map.json"
    for name, text in (
        (relative, (REPO / relative).read_text(encoding="utf-8")),
        (".claude/agents/reviewer.md", "---\nname: reviewer\ntier: high\n---\n"),
    ):
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return tmp_path


def test_the_nudged_reviewer_call_passes_the_tier_hook(tmp_path: Path) -> None:
    root = _tree_with_the_model_map(tmp_path)
    tool_input = stops.reviewer_call(root)

    payload = {"tool_name": "Agent", "tool_input": tool_input, "cwd": str(root)}
    bare = {**payload, "tool_input": {"subagent_type": "reviewer"}}

    assert _tier_hook().rewrite(bare)["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert _tier_hook().rewrite(payload) is None


def test_the_stop_nudge_names_the_model_the_tier_hook_wants(tmp_path: Path) -> None:
    root = _tree_with_the_model_map(tmp_path)
    nudge.before_write(_edit("src/app.py"), root)

    reason = _reason(stops.on_stop(_stop(), root))

    assert 'model "opus"' in reason


def test_without_a_model_map_the_nudge_names_no_model(tmp_path: Path) -> None:
    assert stops.reviewer_call(tmp_path) == {"subagent_type": "reviewer"}


def test_an_old_tier_kit_keeps_the_stop_nudge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    old_kit = tmp_path / "claude_tier_hook.py"
    old_kit.write_text("def resolve_alias(tool_input, cwd):\n    return None\n", encoding="utf-8")
    monkeypatch.setattr(stops, "TIER_HOOK", old_kit)
    nudge.before_write(_edit("src/app.py"), tmp_path)

    reason = _reason(stops.on_stop(_stop(), tmp_path))

    assert "start the reviewer agent (Agent tool, subagent_type reviewer)" in reason


@pytest.mark.parametrize(
    ("kit", "error"),
    [
        ("<<<<<<< ours\nx = 1\n", "SyntaxError"),
        ("def resolve_alias(tool_input, cwd):\n    return {}['model']\n", "KeyError"),
    ],
)
def test_a_broken_tier_kit_keeps_the_stop_nudge_and_names_the_fault(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    kit: str,
    error: str,
) -> None:
    broken_kit = tmp_path / "claude_tier_hook.py"
    broken_kit.write_text(kit, encoding="utf-8")
    monkeypatch.setattr(stops, "TIER_HOOK", broken_kit)
    nudge.before_write(_edit("src/app.py"), tmp_path)

    reason = _reason(stops.on_stop(_stop(), tmp_path))

    assert "start the reviewer agent (Agent tool, subagent_type reviewer)" in reason
    assert "validate-as-consumer" in reason
    report = capsys.readouterr().err
    assert report.count("\n") == 1
    assert error in report
    assert "claude_tier_hook.py" in report
    assert str(tmp_path) not in report


def test_a_tree_without_the_tier_kit_reports_no_fault(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(stops, "TIER_HOOK", tmp_path / "claude_tier_hook.py")

    assert stops.reviewer_call(tmp_path) == {"subagent_type": "reviewer"}
    assert capsys.readouterr().err == ""

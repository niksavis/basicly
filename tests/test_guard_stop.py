from __future__ import annotations

from pathlib import Path

from tests.test_guard_steps import _edit, _reason, _stop, nudge, stops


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

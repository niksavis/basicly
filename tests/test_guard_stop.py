from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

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
    assert "behavior that they exclude, report that conflict" in reason
    assert "reviewer agent" not in reason
    assert stops.on_stop(_stop(stop_hook_active=True), tmp_path) is None
    assert stops.on_stop(_stop(), tmp_path) is None


def test_a_review_with_no_later_change_asks_for_no_second_check(tmp_path: Path) -> None:
    nudge.before_write(_edit("src/app.py"), tmp_path)
    stops.on_stop(_stop(), tmp_path)
    nudge.after_tool(_review(), tmp_path)

    assert stops.on_stop(_stop(stop_hook_active=True), tmp_path) is None


def test_another_agent_is_no_review(tmp_path: Path) -> None:
    nudge.after_tool({**_review(), "tool_input": {"subagent_type": "tester"}}, tmp_path)
    nudge.before_write(_edit("src/app.py"), tmp_path)

    assert stops.on_stop(_stop(stop_hook_active=True), tmp_path) is None


def test_an_edit_after_the_recheck_asks_again_and_no_edit_ends_it(tmp_path: Path) -> None:
    nudge.after_tool(_review(), tmp_path)
    for _ in range(3):
        nudge.before_write(_edit("src/app.py"), tmp_path)
        assert "acceptance criterion" in _reason(
            stops.on_stop(_stop(stop_hook_active=True), tmp_path)
        )
        assert stops.on_stop(_stop(stop_hook_active=True), tmp_path) is None


def test_a_background_review_still_checks_the_fix_of_its_report(tmp_path: Path) -> None:
    nudge.after_tool({**_review(), "tool_response": {"status": "async_launched"}}, tmp_path)
    nudge.before_write(_edit("src/other.py"), tmp_path)
    assert stops.on_stop(_stop(), tmp_path) is not None
    nudge.before_write(_edit("src/app.py"), tmp_path)

    assert "acceptance criterion" in _reason(stops.on_stop(_stop(), tmp_path))


def test_a_second_review_does_not_hide_the_fix_before_it(tmp_path: Path) -> None:
    nudge.after_tool(_review(), tmp_path)
    nudge.before_write(_edit("src/app.py"), tmp_path)
    nudge.after_tool({**_review(), "agent_id": "a1"}, tmp_path)
    nudge.after_tool(_review(), tmp_path)

    assert "acceptance criterion" in _reason(stops.on_stop(_stop(), tmp_path))
    assert stops.on_stop(_stop(), tmp_path) is None


@pytest.mark.parametrize("agent", ["code-reviewer", "kit:code-reviewer", "plugin:reviewer"])
def test_each_reviewer_agent_counts_as_a_review(tmp_path: Path, agent: str) -> None:
    started = {**_review(), "agent_id": "a1", "tool_input": {"subagent_type": agent}}
    nudge.after_tool(started, tmp_path)
    nudge.before_write(_edit("src/app.py"), tmp_path)

    assert "acceptance criterion" in _reason(stops.on_stop(_stop(), tmp_path))


@pytest.mark.parametrize(
    "edited",
    ["scratch/wait.sh", "home/.claude/projects/x/memory/MEMORY.md", "app/.basicly/ledger/e.jsonl"],
)
def test_a_file_outside_the_task_asks_for_no_review_and_no_recheck(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, edited: str
) -> None:
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "scratch"))
    project = tmp_path / "app"
    nudge.before_write(_edit(str(tmp_path / edited)), project)
    assert stops.on_stop(_stop(), project) is None

    nudge.after_tool(_review(), project)
    nudge.before_write(_edit(str(tmp_path / edited)), project)
    assert stops.on_stop(_stop(), project) is None


@pytest.mark.parametrize(
    ("root", "edited"),
    [
        ("app", "app/src/app.py"),
        ("app", "app.worktrees/lane/src/app.py"),
        ("app", "app/linked/app.py"),
        ("app", "app/.basicly/ledger/../core/hooks/guard.py"),
        ("app", "app/scratchpad/app.py"),
        ("app", "/srv/other/app.py"),
        ("app.worktrees/lane", "app.worktrees/lane/scratchpad/app.py"),
        ("app.worktrees/lane", "app/scratchpad/app.py"),
        ("app.worktrees/lane", "app.worktrees/other/scratchpad/app.py"),
        ("scratchpad/app.worktrees/lane", "scratchpad/app/src/app.py"),
    ],
)
def test_task_files_count_in_the_project_and_its_lanes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, root: str, edited: str
) -> None:
    outside = tmp_path / "elsewhere"
    monkeypatch.setattr(tempfile, "tempdir", str(outside))
    outside.mkdir()
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "linked").symlink_to(outside, target_is_directory=True)

    nudge.before_write(_edit(str(tmp_path / edited)), tmp_path / root)

    assert "reviewer" in _reason(stops.on_stop(_stop(), tmp_path / root))


def test_the_scratch_folder_counts_as_scratch_when_tmpdir_names_another_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "other-temp"))
    nudge.before_write(_edit("/srv/agent-501/p/s/scratchpad/wait.py"), tmp_path / "app")

    assert stops.on_stop(_stop(), tmp_path / "app") is None


def test_a_project_at_the_root_of_the_disk_counts_its_files() -> None:
    assert nudge.is_task_file("/app/src/app.py", Path("/"))


@pytest.mark.parametrize("edited", ["app/src/app.py", "app.worktrees/lane/src/app.py"])
def test_an_edit_in_the_repository_or_a_lane_still_asks_for_a_review(
    tmp_path: Path, edited: str
) -> None:
    project = tmp_path / "app"
    nudge.before_write(_edit(str(tmp_path / edited)), project)

    assert "reviewer" in _reason(stops.on_stop(_stop(), project))

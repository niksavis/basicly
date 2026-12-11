from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.test_orch_goal import (
    DAY,
    PROOF,
    SESSION,
    adapter,
    answer,
    cli,
    fake_tracker,
    goals,
    make_repo,
)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return make_repo(tmp_path, monkeypatch)


@pytest.fixture
def notes(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    return fake_tracker(monkeypatch)


def test_check_and_a_pending_set_name_the_board_task_the_adapter_matches(
    repo: Path,
    notes: list[dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    adapter(repo)
    calls = answer(monkeypatch, "pending")
    long_goal = "ship " + "x" * 300
    args = ["goal", "check", "--repo", "proj", "--goal", long_goal, "--proof", PROOF]

    assert cli.run(args, repo, SESSION) == 0
    shown = capsys.readouterr().out.splitlines()
    assert cli.run(["goal", "set", *args[2:]], repo, SESSION) == goals.PENDING
    pending = capsys.readouterr().err

    sign = calls[0][calls[0].index("--digest") + 1]
    title = next(line for line in shown if line.startswith("next: ")).split("title: ", 1)[1]
    why = next(line for line in shown if line.startswith("why: "))[len("why: ") :]
    assert title.startswith(f"Goal {DAY} proj [{sign[:12]}]: ship x")
    assert len(title) == 200 and len(why) <= 200
    assert why.startswith(f"Confirms the proj goal for {DAY}; proof: {PROOF}"[:200])
    assert sign[:12] in title
    assert re.search(r"(?<![A-Za-z0-9._-])proj(?![A-Za-z0-9_-])", title)
    assert f"add the board task with the title: {title}" in pending
    assert notes == []

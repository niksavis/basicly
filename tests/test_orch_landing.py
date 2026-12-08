from __future__ import annotations

import importlib
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / ".basicly" / "core" / "kit" / "orch"))

log = importlib.import_module("orch_lessons.log")
cli = importlib.import_module("orch_lessons.cli")
landing = importlib.import_module("orch_relay.landing")

NOW = datetime(2026, 11, 30, 11, 0, tzinfo=UTC)
SESSION = {"ORCH_SESSION_ID": "s1", "CLAUDE_CODE_SESSION_ID": "s1"}
BARE = "gh pr merge 140 -R niksavis/basicly --merge --match-head-commit abc"


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    (tmp_path / ".git").mkdir()
    hooks = tmp_path / ".basicly" / "core" / "hooks"
    hooks.mkdir(parents=True)
    shutil.copy(REPO / ".basicly" / "core" / "hooks" / "secret-scan.py", hooks / "secret-scan.py")
    log.init(tmp_path / ".orchestrator" / "lessons")
    store = importlib.import_module("orch_state.store")
    fields = {"name": "Orchestrator", "started_at": NOW.isoformat(), "briefed_at": NOW.isoformat()}
    store.save(tmp_path / ".orchestrator", "s1", fields, lambda: NOW)
    record = importlib.import_module("orch_relay.record")
    written: list[str] = []

    class Fake:
        def __init__(self, _repo: Path) -> None:
            pass

        def active_records(self) -> list[dict[str, object]]:
            return [{"record": "dev-1", "fields": {"title": "orchestration-record: today"}}]

        def comment(self, _name: str, text: str) -> None:
            written.append(text)

    monkeypatch.setattr(record, "Tracker", Fake)
    return written


def _decide(tmp_path: Path, action: str) -> int:
    argv = ["decide", "--item", "push", "--repo", "niksavis/basicly", "--action", action]
    argv += ["--rule", "The orchestrator decides.", "--rule-date", "2026-11-19"]
    argv += ["--reason", "r", "--condition", "c", "--proof", "p", "--if-proof-fails", "f"]
    return cli.run(argv, tmp_path, SESSION)


def test_orch_decide_writes_a_bare_gh_pr_merge_without_a_warning(
    tmp_path: Path, workspace: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert _decide(tmp_path, BARE) == 0

    assert capsys.readouterr().err == ""
    assert len(workspace) == 1 and BARE in workspace[0]


@pytest.mark.parametrize(
    "action",
    [
        "basicly worktree merge lane --bead basicly-1 --delivery pr --close",
        "git fetch origin && basicly worktree merge lane --bead basicly-1",
        "basicly \\\n  worktree merge lane",
    ],
)
def test_orch_decide_refuses_the_removed_landing_tool_and_names_the_pull_request_route(
    tmp_path: Path, workspace: list[str], action: str
) -> None:
    with pytest.raises(log.RefusedError, match=r"no longer lands a branch.*gh pr merge"):
        _decide(tmp_path, action)

    assert workspace == []


def test_orch_decide_refuses_a_prose_action_before_any_tracker_write(
    tmp_path: Path, workspace: list[str]
) -> None:
    with pytest.raises(log.RefusedError, match=r"first word 'In' is not a command on PATH"):
        _decide(tmp_path, "In ../lanes/x: git fetch origin")

    assert workspace == []


def test_another_item_is_not_checked() -> None:
    landing.check("tag", "basicly worktree merge lane")

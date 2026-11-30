from __future__ import annotations

import importlib
import json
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
TOOL = "basicly worktree merge lane --bead basicly-1 --delivery pr; it runs gh pr merge itself"
LISTED = {"tool_repos": ["niksavis/basicly"]}


def _store(tmp_path: Path, config: object) -> Path:
    root = tmp_path / ".orchestrator"
    root.mkdir(exist_ok=True)
    (root / landing.CONFIG).write_text(json.dumps(config), encoding="utf-8")
    return root


@pytest.mark.parametrize(
    ("item", "repo", "action"),
    [
        ("push", "niksavis/basicly", TOOL),
        ("tag", "niksavis/basicly", BARE),
        ("push", "niksavis/terminal", BARE),
    ],
)
def test_the_tool_route_another_item_or_an_unlisted_repo_does_not_warn(
    tmp_path: Path, item: str, repo: str, action: str
) -> None:
    assert landing.warning(_store(tmp_path, LISTED), item, repo, action) is None


def test_no_store_or_no_config_does_not_warn(tmp_path: Path) -> None:
    assert landing.warning(None, "push", "niksavis/basicly", BARE) is None
    assert landing.warning(tmp_path, "push", "niksavis/basicly", BARE) is None


@pytest.mark.parametrize("config", [[], {"tool_repos": "basicly"}, {"tool_repos": [""]}])
def test_a_malformed_config_is_refused_with_an_example(tmp_path: Path, config: object) -> None:
    with pytest.raises(log.RefusedError, match=r"landing\.json needs tool_repos .*for example"):
        landing.warning(_store(tmp_path, config), "push", "niksavis/basicly", BARE)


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
    _store(tmp_path, LISTED)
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


def test_orch_decide_warns_on_a_bare_gh_pr_merge_and_still_writes_the_decision(
    tmp_path: Path, workspace: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["decide", "--item", "push", "--repo", "niksavis/basicly", "--action", BARE]
    argv += ["--rule", "The orchestrator decides.", "--rule-date", "2026-11-19"]
    argv += ["--reason", "r", "--condition", "c", "--proof", "p", "--if-proof-fails", "f"]

    assert cli.run(argv, tmp_path, SESSION) == 0

    said = capsys.readouterr().err
    assert said.startswith("orch decide warns: the push action for niksavis/basicly")
    assert said.rstrip().endswith("basicly worktree merge LANE --bead ID --delivery pr")
    assert len(workspace) == 1 and BARE in workspace[0]

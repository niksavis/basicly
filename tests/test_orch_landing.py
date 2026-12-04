from __future__ import annotations

import importlib
import json
import os
import shutil
import subprocess  # nosec B404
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
LAND = "basicly worktree merge lane --bead basicly-1 --delivery pr"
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


def _decide(tmp_path: Path, action: str, repo: str = "niksavis/basicly") -> int:
    argv = ["decide", "--item", "push", "--repo", repo, "--action", action]
    argv += ["--rule", "The orchestrator decides.", "--rule-date", "2026-11-19"]
    argv += ["--reason", "r", "--condition", "c", "--proof", "p", "--if-proof-fails", "f"]
    return cli.run(argv, tmp_path, SESSION)


def test_orch_decide_warns_on_a_bare_gh_pr_merge_and_still_writes_the_decision(
    tmp_path: Path, workspace: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert _decide(tmp_path, BARE) == 0

    said = capsys.readouterr().err
    assert said.startswith("orch decide warns: the push action for niksavis/basicly")
    assert said.rstrip().endswith("basicly worktree merge LANE --bead ID --delivery pr")
    assert len(workspace) == 1 and BARE in workspace[0]


def _git(folder: Path, *args: str) -> None:
    subprocess.run(  # nosec B603 B607
        ["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        check=True,
        capture_output=True,
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
    )


@pytest.fixture
def lane_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "basicly"
    _git(tmp_path, "init", "-q", "-b", "main", str(repo))
    _git(repo, "commit", "-q", "--allow-empty", "-m", "base")
    _git(repo, "checkout", "-q", "-b", "harness/lane")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "work")
    _lane_record(repo, "main")
    return repo


def _lane_record(repo: Path, base: str) -> None:
    folder = repo / ".git" / "basicly-worktrees"
    folder.mkdir(exist_ok=True)
    held = {"name": "lane", "branch": "harness/lane", "base": base}
    (folder / "lane.json").write_text(json.dumps(held), encoding="utf-8")


def _merge_into_lane(repo: Path) -> None:
    _git(repo, "checkout", "-q", "-b", "side", "main")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "side")
    _git(repo, "checkout", "-q", "harness/lane")
    _git(repo, "merge", "-q", "--no-ff", "-m", "merge side", "side")


@pytest.mark.parametrize(
    "flags",
    ["--close", "--close --delivery lander", "--close --mode full", "--mode=fast --close"],
)
def test_orch_decide_refuses_a_close_without_the_landing_workflows(
    tmp_path: Path, workspace: list[str], flags: str
) -> None:
    with pytest.raises(log.RefusedError, match="without --delivery pr or --mode ci"):
        _decide(tmp_path, f"basicly worktree merge lane --bead basicly-1 {flags}")

    assert workspace == []


@pytest.mark.parametrize("repo", ["basicly", "niksavis/basicly"])
def test_orch_decide_refuses_a_lane_that_holds_merge_commits(
    tmp_path: Path, workspace: list[str], lane_repo: Path, repo: str
) -> None:
    _merge_into_lane(lane_repo)

    with pytest.raises(log.RefusedError, match=r"1 merge commit.* git rev-list --merges main\.\."):
        _decide(tmp_path, f"{LAND} --close", repo)

    assert workspace == []


def test_orch_decide_refuses_a_lane_whose_base_branch_is_gone(
    tmp_path: Path, workspace: list[str], lane_repo: Path
) -> None:
    _lane_record(lane_repo, "harness/gone")

    with pytest.raises(log.RefusedError, match="base branch harness/gone, which does not exist"):
        _decide(tmp_path, f"{LAND} --close")

    assert workspace == []


@pytest.mark.parametrize(
    "action",
    [
        "basicly worktree merge lane --bead basicly-1 --delivery pr",
        "uv run --project ../x.worktrees/lane basicly worktree merge lane --bead b-1 "
        "--delivery pr --close",
        "basicly worktree merge lane --bead b-1 --delivery=pr --close; it's the landing",
        "basicly worktree merge lane --bead b-1 --close \\\n  --mode ci",
        "basicly worktree merge landed-lane --bead b-1 --delivery pr --close",
    ],
)
def test_orch_decide_accepts_a_landing_that_the_lander_takes(
    tmp_path: Path, workspace: list[str], lane_repo: Path, action: str
) -> None:
    assert lane_repo.is_dir()
    assert _decide(tmp_path, action) == 0
    assert len(workspace) == 1


def test_merges_that_the_remote_base_holds_do_not_count(
    tmp_path: Path, workspace: list[str], lane_repo: Path
) -> None:
    _merge_into_lane(lane_repo)
    _git(lane_repo, "update-ref", "refs/remotes/origin/main", "harness/lane")
    _git(lane_repo, "commit", "-q", "--allow-empty", "-m", "more work")

    assert _decide(tmp_path, f"{LAND} --close") == 0
    assert len(workspace) == 1

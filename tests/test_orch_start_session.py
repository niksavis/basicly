from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path

import pytest

from basicly import lane_owner

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / ".basicly" / "core" / "kit" / "orch"))

log = importlib.import_module("orch_lessons.log")
cli = importlib.import_module("orch_lessons.cli")
start = importlib.import_module("orch_relay.start")
runner = importlib.import_module("runner")


def _adapter(tmp_path: Path) -> Path:
    root = tmp_path / ".orchestrator"
    (root / start.ADAPTER).parent.mkdir(parents=True)
    (root / start.ADAPTER).write_text("", encoding="utf-8")
    return root


def _args(role: str, name: str, folder: Path | None = None) -> argparse.Namespace:
    return argparse.Namespace(vendor="claude", role=role, name=name, dir=folder, prompt=None)


@pytest.mark.parametrize("vendor", ["claude", "codex"])
def test_a_worker_plan_names_the_worker_as_tracker_session(tmp_path: Path, vendor: str) -> None:
    ask = start.Request(vendor, "worker", "app-fix", tmp_path)
    found = start.plan(ask, tmp_path, _adapter(tmp_path), [])
    assert found.env == {"BASICLY_TRACKER_SESSION": "app-fix"}


@pytest.mark.parametrize("name", ["app fix", "-app", "app/fix", "a" * 129])
def test_start_refuses_a_worker_name_that_cannot_own_lanes(tmp_path: Path, name: str) -> None:
    ask = start.Request("claude", "worker", name, tmp_path)
    with pytest.raises(log.RefusedError, match="BASICLY_TRACKER_SESSION"):
        start.plan(ask, tmp_path, _adapter(tmp_path), [])


def test_start_runs_the_adapter_with_the_worker_name_in_its_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".git").mkdir()
    root = _adapter(tmp_path)
    seen: dict[str, str] = {}

    def fake(*_given: object, env: dict[str, str] | None = None) -> object:
        seen.update(env or {})
        return runner.Done(0, "", "")

    monkeypatch.setattr(cli.store, "find", lambda *_given: root)
    monkeypatch.setattr(cli.relay_guard, "live_orchestrators", lambda *_given: [])
    monkeypatch.setattr(cli, "stop_gate", lambda *_given: "")
    monkeypatch.setattr(cli.runner, "bounded", fake)
    environ = {"PATH": "/bin", "CLAUDE_CODE_SESSION_ID": "old-uuid"}
    assert cli.run_start(_args("worker", "app-fix", tmp_path), tmp_path, environ) == 0
    assert seen["BASICLY_TRACKER_SESSION"] == "app-fix"
    assert seen["PATH"] == "/bin"


def test_the_printed_start_line_sets_the_session_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / ".git").mkdir()
    assert cli.run_start(_args("orchestrator", "Orchestrator"), tmp_path, {}) == 0
    line = capsys.readouterr().out.splitlines()[-1]
    assert (
        line
        == "env BASICLY_TRACKER_SESSION=Orchestrator claude --agent orchestrator -n Orchestrator"
    )


def _session(root: Path, name: str, conversation: str) -> dict[str, str]:
    found = start.plan(start.Request("claude", "worker", name, root), root, root, [])
    return {"CLAUDE_CODE_SESSION_ID": conversation, **found.env}


def test_a_new_session_under_the_same_worker_name_owns_the_lanes_of_the_old_one(
    tmp_path: Path,
) -> None:
    root = _adapter(tmp_path / "ws")
    lane = tmp_path / "lanes" / "app-fix-lane"
    lane.parent.mkdir()
    lane_owner.record(lane, _session(root, "app-fix", "first-uuid"))
    assert lane_owner.owner(lane) == lane_owner.session_id(_session(root, "app-fix", "second-uuid"))


def test_two_workers_with_different_names_do_not_own_each_others_lanes(tmp_path: Path) -> None:
    root = _adapter(tmp_path / "ws")
    lane = tmp_path / "lanes" / "app-fix-lane"
    lane.parent.mkdir()
    lane_owner.record(lane, _session(root, "app-fix", "first-uuid"))
    assert lane_owner.owner(lane) != lane_owner.session_id(_session(root, "docs-fix", "first-uuid"))
    assert lane_owner.session_id(_session(root, "docs-fix", "other-uuid")) == "docs-fix"

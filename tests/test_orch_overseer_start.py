from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / ".basicly" / "core" / "kit" / "orch"))

log = importlib.import_module("orch_lessons.log")
start = importlib.import_module("orch_relay.start")
store = importlib.import_module("orch_state.store")


def _adapter(tmp_path: Path) -> Path:
    root = tmp_path / ".orchestrator"
    (root / start.ADAPTER).parent.mkdir(parents=True)
    (root / start.ADAPTER).write_text("", encoding="utf-8")
    return root


def _overseer_rules(tmp_path: Path, front: str) -> None:
    rules = tmp_path / ".basicly-local" / "overseer" / "rules.md"
    rules.parent.mkdir(parents=True)
    rules.write_text(f"---\n{front}---\nbody\n", encoding="utf-8")


def test_start_prints_the_overseer_line_with_the_model_of_the_workspace(tmp_path: Path) -> None:
    root = _adapter(tmp_path)
    _overseer_rules(tmp_path, "model: opus\ncadence: 2h\n")
    found = start.plan(start.Request("claude", "overseer", "x", tmp_path), tmp_path, root, [])
    assert not found.run
    assert found.argv == ["claude", "--agent", "overseer", "-n", "Overseer", "--model", "opus"]


def test_start_refuses_an_overseer_without_a_model(tmp_path: Path) -> None:
    root = _adapter(tmp_path)
    _overseer_rules(tmp_path, "cadence: 2h\n")
    with pytest.raises(log.RefusedError, match=r"has no model"):
        start.plan(start.Request("claude", "overseer", "x", tmp_path), tmp_path, root, [])


@pytest.mark.parametrize("vendor", ["codex", "copilot"])
def test_start_refuses_an_overseer_with_no_identity_source(tmp_path: Path, vendor: str) -> None:
    root = _adapter(tmp_path)
    _overseer_rules(tmp_path, "model: opus\n")
    with pytest.raises(log.RefusedError, match=r"no-identity-source"):
        start.plan(start.Request(vendor, "overseer", "x", tmp_path), tmp_path, root, [])


def test_start_refuses_an_overseer_while_one_holds_the_seat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _adapter(tmp_path)
    _overseer_rules(tmp_path, "model: opus\n")
    seat = {"session": "11111111-x", "host": "m1", "lease_until": "2999-01-01T00:00:00+00:00"}
    (root / "overseer.json").write_text(json.dumps(seat), encoding="utf-8")
    monkeypatch.setattr(store, "host", lambda: "m1")
    with pytest.raises(log.RefusedError, match=r"holds the seat"):
        start.plan(start.Request("claude", "overseer", "x", tmp_path), tmp_path, root, [])

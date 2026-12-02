from __future__ import annotations

import importlib
import json
import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "kit" / "orch"
sys.path.insert(0, str(PACKAGE))

overseer = importlib.import_module("orch_state.overseer")
hook = importlib.import_module("orch_state.overseer_hook")
store = importlib.import_module("orch_state.store")
reporter = importlib.import_module("orch_state.reporter")
log = importlib.import_module("orch_lessons.log")
cli = importlib.import_module("orch_lessons.cli")
retro = importlib.import_module("orch_lessons.retro")

HOST = "machine-1"
ORCH = "0a1b2c3d-orchestrator"
FIRST = "11111111-overseer"
SECOND = "22222222-overseer"
NOW = datetime(2026, 12, 2, 20, 0, tzinfo=UTC)
LIVE_PIDS = {100, 200, 300}


def alive(pid: int, _began: int) -> bool:
    return pid in LIVE_PIDS


def dead(_pid: int, _began: int) -> bool:
    return False


def orchestrator(root: Path, session: str, pid: int = 100, host: str = HOST) -> None:
    record = {"name": "Orchestrator", "pid": pid, "pid_start": 1, "host": host}
    store.session_path(root, session).write_text(json.dumps(record), encoding="utf-8")


def event(session: str, name: str = "PreToolUse", **extra: object) -> dict[str, object]:
    return {"hook_event_name": name, "agent_type": "overseer", "session_id": session, **extra}


def decide(
    workspace: Path, payload: dict[str, object], now: datetime = NOW, pid: int = 200
) -> str | None:
    return hook.decide(
        {"cwd": str(workspace), **payload},
        {},
        lambda: now,
        overseer.Place(alive, HOST),
        lambda: {"pid": pid, "pid_start": 1},
    )


def seat(workspace: Path) -> dict[str, object]:
    return overseer.seat(workspace / ".orchestrator")


def stops(workspace: Path) -> list[dict[str, object]]:
    path = workspace / ".orchestrator" / overseer.STOPS
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def ticking(start: datetime, step: timedelta) -> Callable[[], datetime]:
    moments = iter(start + step * n for n in range(10_000))
    return lambda: next(moments)


def make_workspace(tmp_path: Path) -> Path:
    root = tmp_path / ".orchestrator"
    (root / "lessons").mkdir(parents=True)
    (root / "lessons" / log.MARKER).write_text("", encoding="utf-8")
    (root / store.SESSIONS).mkdir()
    orchestrator(root, ORCH)
    return tmp_path

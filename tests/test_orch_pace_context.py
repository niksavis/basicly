from __future__ import annotations

import importlib
import json
import os
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "kit" / "orch"
sys.path.insert(0, str(PACKAGE))

snapshot = importlib.import_module("orch_pace.snapshot")
commands = importlib.import_module("orch_pace.commands")
costs = importlib.import_module("orch_pace.costs")
reporter = importlib.import_module("orch_state.reporter")
store = importlib.import_module("orch_state.store")

NOW = 1_800_000_000
UNKNOWN = "Orchestrator context: unknown (its transcript could not be read)"
BOUNDARY = {"type": "system", "subtype": "compact_boundary"}


def turn(cache_read: int, **extra: object) -> dict[str, object]:
    usage = {"input_tokens": 10, "cache_read_input_tokens": cache_read, "output_tokens": 900}
    return {"type": "assistant", "message": {"usage": usage}, **extra}


def pace_line(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, entries: list[object]) -> str:
    root, talk = tmp_path / "state", tmp_path / "talk.jsonl"
    root.mkdir()
    talk.write_text("".join(json.dumps(e) + "\n" for e in entries), encoding="utf-8")
    env = {snapshot.DIR_ENV: str(tmp_path / "usage"), store.ROOT_ENV: str(root)}
    limits = {"five_hour": {"used_percentage": 30.0, "resets_at": NOW + 7200}}
    snapshot.record(json.dumps({"rate_limits": limits}).encode(), env, NOW, "test")
    event = {"hook_event_name": "Stop", "session_id": "o", "cwd": str(tmp_path)}
    reporter.write_state({**event, "transcript_path": str(talk)}, env, store.utc_now)
    live = {"name": "Orchestrator", "pid": os.getpid(), "pid_start": store.started(os.getpid())}
    store.save(root, "o", live, store.utc_now, "linux")
    monkeypatch.setattr(costs, "lines", lambda *_a: [])
    shown = commands.show(env, NOW, tmp_path).splitlines()
    return next(line for line in shown if line.startswith("Orchestrator context"))


@pytest.mark.parametrize(
    ("cache_read", "advised"), [(149_990, False), (149_991, True), (343_601, True)]
)
def test_orch_pace_prints_the_orchestrator_context_and_advises_above_the_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cache_read: int, advised: bool
) -> None:
    entries = [turn(5), turn(cache_read), turn(7, isSidechain=True), {"type": "user"}]

    line = pace_line(tmp_path, monkeypatch, entries)

    assert line.startswith(f"Orchestrator context: {cache_read + 10} tokens")
    assert ("hand over to a new session" in line) is advised


@pytest.mark.parametrize("entries", [[], [{"type": "user"}], [turn(200_000), BOUNDARY]])
def test_orch_pace_says_unknown_without_advice_when_the_size_cannot_be_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, entries: list[object]
) -> None:
    assert pace_line(tmp_path, monkeypatch, entries) == UNKNOWN

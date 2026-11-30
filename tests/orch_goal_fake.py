from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pytest

KIT = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "kit" / "orch"
if str(KIT) not in sys.path:
    sys.path.insert(0, str(KIT))

log = importlib.import_module("orch_lessons.log")
record = importlib.import_module("orch_relay.record")


def goal_of_today(monkeypatch: pytest.MonkeyPatch, folder: Path, repo: str, rec: str) -> None:
    (folder / ".git").mkdir(exist_ok=True)
    (folder / repo / ".git").mkdir(parents=True, exist_ok=True)
    day = log.utc_now().date().isoformat()
    note: dict[str, object] = {"id": f"{rec}#ev-1", "text": f"[goal {day} {repo}]"}

    class Goal:
        def __init__(self, _repo: Path) -> None:
            pass

        def active_records(self) -> list[dict[str, object]]:
            return [{"record": rec, "fields": {"title": "orchestration-record: today"}}]

        def notes(self, _name: str) -> list[dict[str, object]]:
            return [note]

    monkeypatch.setattr(record, "Tracker", Goal)

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Iterable
from pathlib import Path
from types import ModuleType

import yaml

KIT = Path(__file__).resolve().parents[1] / ".basicly" / "core" / "kit" / "tracker"
STATUS_SOURCE = "docs/architecture/status.yaml"
STATES_WITHOUT_WORK = frozenset({"shipped", "deferred"})
_MODULE = "status_records_events"
CLOCK = 1_000_000_000.0


def _events() -> ModuleType:
    if _MODULE in sys.modules:
        return sys.modules[_MODULE]
    spec = importlib.util.spec_from_file_location(_MODULE, KIT / "events.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[_MODULE] = module
    spec.loader.exec_module(module)
    return module


def named_records(root: Path) -> list[str]:
    source = yaml.safe_load((root / STATUS_SOURCE).read_text(encoding="utf-8"))
    return sorted({
        str(capability["record"])
        for section in source["sections"]
        for capability in section["capabilities"]
        if capability.get("status") not in STATES_WITHOUT_WORK and capability.get("record")
    })


def _drafts(events: ModuleType, record_id: str, status: str) -> list[object]:
    return [
        events.Draft(record_id, events.KIND_CREATED, {"title": f"status fixture {record_id}"}),
        events.Draft(record_id, events.KIND_FIELD, {"name": "priority", "value": 2}),
        events.Draft(record_id, events.KIND_FIELD, {"name": "issue_type", "value": "task"}),
        events.Draft(record_id, events.KIND_STATUS, {"status": status}),
    ]


def import_records(root: Path, held: Iterable[tuple[str, str]]) -> None:
    events = _events()
    ledger = root / ".basicly" / "ledger"
    ledger.mkdir(parents=True, exist_ok=True)
    drafts = [draft for record_id, status in held for draft in _drafts(events, record_id, status)]
    events.append(ledger, drafts, clock=lambda: CLOCK)


def hold(root: Path, *, opened: Iterable[str] = (), closed: Iterable[str] = ()) -> None:
    import_records(
        root,
        [
            *((record_id, "open") for record_id in [*named_records(root), *opened]),
            *((record_id, "closed") for record_id in closed),
        ],
    )

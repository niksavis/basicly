from __future__ import annotations

import importlib.util
import json
import sys
from collections.abc import Iterable
from pathlib import Path
from types import ModuleType

import yaml

KIT = Path(__file__).resolve().parents[1] / ".basicly" / "core" / "kit" / "tracker"
STATUS_SOURCE = "docs/architecture/status.yaml"
STATES_WITHOUT_WORK = frozenset({"shipped", "deferred"})
_MODULE = "status_records_migrate"


def _migrate() -> ModuleType:
    if _MODULE in sys.modules:
        return sys.modules[_MODULE]
    spec = importlib.util.spec_from_file_location(_MODULE, KIT / "migrate.py")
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


def _record(record_id: str, status: str) -> dict[str, object]:
    return {
        "id": record_id,
        "title": f"status fixture {record_id}",
        "status": status,
        "priority": 2,
        "issue_type": "task",
        "created_at": "2026-01-01T00:00:00Z",
    }


def import_records(root: Path, held: Iterable[tuple[str, str]]) -> None:
    records = [_record(record_id, status) for record_id, status in held]
    export = "".join(json.dumps(record, sort_keys=True) + "\n" for record in records)
    migrate = _migrate()
    snapshot = migrate.parse_snapshot(export, name="status-fixture")
    migrate.import_snapshot(root / ".basicly" / "ledger", snapshot, clock=lambda: 1_000_000_000.0)


def hold(root: Path, *, opened: Iterable[str] = (), closed: Iterable[str] = ()) -> None:
    import_records(
        root,
        [
            *((record_id, "open") for record_id in [*named_records(root), *opened]),
            *((record_id, "closed") for record_id in closed),
        ],
    )

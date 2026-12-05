from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).parent.parent
KIT_DIR = REPO_ROOT / ".basicly" / "core" / "kit" / "tracker"

PARENT = "acme-aa11"
CHILD = "acme-bb22"
CLOCK = 1_000_000_000.0


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fsck = _load(KIT_DIR / "fsck.py", "tracker_fsck_for_ledger_keys")
keys = fsck.keys
events = fsck.events


def test_the_keys_keep_the_values_that_existing_ledgers_carry() -> None:
    assert {
        "EXTRACTED": keys.EXTRACTED,
        "PROVENANCE_KEY": keys.PROVENANCE_KEY,
        "SOURCE_KEY": keys.SOURCE_KEY,
        "DIGEST_KEY": keys.DIGEST_KEY,
        "EDGE_FROM": keys.EDGE_FROM,
        "EDGE_TO": keys.EDGE_TO,
        "EDGE_TYPE": keys.EDGE_TYPE,
        "ASSERTED_BY_KEY": keys.ASSERTED_BY_KEY,
        "ASSERTED_AT_KEY": keys.ASSERTED_AT_KEY,
        "DETAIL_KEY": keys.DETAIL_KEY,
    } == {
        "EXTRACTED": "EXTRACTED",
        "PROVENANCE_KEY": "provenance",
        "SOURCE_KEY": "imported_from",
        "DIGEST_KEY": "import_digest",
        "EDGE_FROM": "from",
        "EDGE_TO": "to",
        "EDGE_TYPE": "type",
        "ASSERTED_BY_KEY": "asserted_by",
        "ASSERTED_AT_KEY": "asserted_at",
        "DETAIL_KEY": "detail",
    }
    assert {"provenance", "imported_from", "import_digest"} == keys.RESERVED_KEYS


def test_a_ledger_with_provenance_and_edge_keys_passes_fsck(tmp_path: Path) -> None:
    imported = {
        keys.PROVENANCE_KEY: keys.EXTRACTED,
        keys.SOURCE_KEY: "beads",
        keys.DIGEST_KEY: "0123456789abcdef",
    }
    edge = {
        keys.EDGE_FROM: CHILD,
        keys.EDGE_TO: PARENT,
        keys.EDGE_TYPE: "parent-child",
        keys.ASSERTED_BY_KEY: "an-importer",
        keys.ASSERTED_AT_KEY: "2026-08-16T15:27:37Z",
        **imported,
    }
    events.append(
        tmp_path,
        [
            events.Draft(PARENT, events.KIND_CREATED, {"title": "an imported parent", **imported}),
            events.Draft(CHILD, events.KIND_CREATED, {"title": "an imported child", **imported}),
            events.Draft(CHILD, events.KIND_FIELD, {"name": "priority", "value": 2, **imported}),
            events.Draft(CHILD, events.KIND_EDGE, edge),
        ],
        actor="an-importer",
        clock=lambda: CLOCK,
    )

    report = fsck.check(tmp_path)

    assert report.findings == ()

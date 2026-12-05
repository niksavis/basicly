from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).parent.parent
KIT_DIR = REPO_ROOT / ".basicly" / "core" / "kit" / "tracker"


def _load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


differential = _load(KIT_DIR / "differential.py", "tracker_differential")

provenance = _load(KIT_DIR / "provenance.py", "tracker_provenance")

DIALECT_PAIRS = {
    differential.provenance.DIALECT_DECLARED: (provenance.KEY_TARGET, provenance.KEY_TYPE),
    differential.provenance.DIALECT_ENGINE: (provenance.ALT_KEY_TARGET, provenance.ALT_KEY_TYPE),
}
EDGES = (("r-2", "blocks"), ("r-3", "blocks"), ("r-4", "parent-child"), ("r-5", "discovered-from"))


def _edge_events(dialect: str) -> list[Any]:

    events = differential.events
    target_key, type_key = DIALECT_PAIRS[dialect]
    created = events.Event(
        id="r-1#ev-0",
        record="r-1",
        seq=0,
        kind=events.KIND_CREATED,
        ts="2026-01-01T00:00:00Z",
        actor="",
        payload={"title": "t"},
        totals={},
    )
    return [
        created,
        *(
            events.Event(
                id=f"r-1#ev-{index}",
                record="r-1",
                seq=index,
                kind=events.KIND_EDGE,
                ts=f"2026-01-0{index}T00:00:00Z",
                actor="",
                payload={target_key: target, type_key: edge_type},
                totals={},
            )
            for index, (target, edge_type) in enumerate(EDGES, start=1)
        ),
    ]


@pytest.mark.parametrize("dialect", sorted(DIALECT_PAIRS))
def test_the_fold_counts_every_edge_in_either_dialect(dialect: str) -> None:

    events = _edge_events(dialect)
    views = differential.views_from_events(events)
    assert len(views["r-1"].dependencies) == len(EDGES)


@pytest.mark.parametrize("dialect", sorted(DIALECT_PAIRS))
def test_the_fold_reports_which_dialect_it_read(dialect: str) -> None:
    assert differential.edge_dialects(_edge_events(dialect)) == (dialect,)


def test_a_payload_in_neither_dialect_is_dropped_rather_than_invented() -> None:
    events = differential.events
    created = events.Event(
        id="r-1#ev-0",
        record="r-1",
        seq=0,
        kind=events.KIND_CREATED,
        ts="2026-01-01T00:00:00Z",
        actor="",
        payload={"title": "t"},
        totals={},
    )
    stray = events.Event(
        id="r-1#ev-1",
        record="r-1",
        seq=1,
        kind=events.KIND_EDGE,
        ts="2026-01-02T00:00:00Z",
        actor="",
        payload={"nonsense": "x"},
        totals={},
    )
    assert differential.views_from_events([created, stray])["r-1"].dependencies == ()

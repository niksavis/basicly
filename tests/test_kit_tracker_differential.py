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

VOCAB = differential.DEFAULT_VOCABULARY

CLASSIFIED = "basicly-bb22"
BLOCKED = "basicly-ee55"

RUBRIC_PROVIDER = "basicly-rubric"


def _checkpoint(name: str) -> str:
    return differential.checkpoint_marker(name, VOCAB)


def test_a_ship_approval_on_an_unstarted_record_does_not_derive_ship() -> None:

    view = differential.RecordView(
        record=CLASSIFIED, status="open", comments=(_checkpoint("ship"),)
    )

    verdict = differential.verdicts({CLASSIFIED: view}, VOCAB)[CLASSIFIED]

    assert verdict.gates.missing == ("verify",)
    assert verdict.phase == "intake"


def test_a_required_gate_from_a_foreign_provider_is_disregarded() -> None:
    view = differential.RecordView(
        record=CLASSIFIED,
        status="open",
        gates=(differential.GateRow("verify", "some-lane-agent", True),),
    )

    verdict = differential.verdicts({CLASSIFIED: view}, VOCAB)[CLASSIFIED]

    assert verdict.gates.missing == ("verify",)
    assert verdict.gates.passed == ()
    assert [row.provider for row in verdict.gates.disregarded] == ["some-lane-agent"]


def test_gate_row_order_is_not_a_disagreement() -> None:
    rows = (
        differential.GateRow("rubric", RUBRIC_PROVIDER, True),
        differential.GateRow("lint", "some-provider", False),
    )
    forward = differential.RecordView(record=CLASSIFIED, status="open", gates=rows)
    reversed_rows = differential.RecordView(
        record=CLASSIFIED, status="open", gates=tuple(reversed(rows))
    )

    assert differential.gate_verdict(forward, VOCAB) == differential.gate_verdict(
        reversed_rows, VOCAB
    )


def test_a_blocker_the_population_does_not_hold_is_not_treated_as_satisfied() -> None:
    view = differential.RecordView(
        record=BLOCKED,
        status="open",
        dependencies=(differential.Edge("basicly-zz99", "blocks"),),
    )

    assert differential.verdicts({BLOCKED: view}, VOCAB)[BLOCKED].ready is False


def test_an_unknown_query_is_refused_rather_than_answered_none() -> None:
    verdict = differential.Verdict(phase="intake", ready=True, gates=differential.GateVerdict())

    with pytest.raises(differential.DifferentialError, match="unknown query"):
        verdict.answer("throughput")


def test_the_derivation_takes_its_vocabulary_as_an_argument() -> None:
    other = differential.Vocabulary(
        marker="[other-harness]",
        checkpoints=("triage",),
        required_gates=("build",),
        engine_gate_providers=frozenset({"other-verify"}),
        worktree_ref_prefix="tree=",
    )
    view = differential.RecordView(
        record=CLASSIFIED,
        status="open",
        comments=("[other-harness] checkpoint=triage approved",),
        gates=(differential.GateRow("build", "other-verify", True),),
    )

    verdict = differential.verdicts({CLASSIFIED: view}, other)[CLASSIFIED]

    assert verdict.gates.passed == ("build",)
    assert differential.approved_checkpoints(view, other) == ("triage",)
    assert differential.approved_checkpoints(view, VOCAB) == ()

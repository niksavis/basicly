from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from basicly import tracker_query

ROOT = Path(__file__).resolve().parents[1]


def evaluator() -> Any:
    source = ROOT / ".scripts/eval_tracker_latency.py"
    spec = importlib.util.spec_from_file_location("eval_tracker_latency", source)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_tracker_latency_measures_real_http_without_writing_the_source(tmp_path: Path) -> None:
    server = tracker_query.board_kit(ROOT)
    cli = server.tracker_cli()
    ledger = tmp_path / "source"
    assert cli.main(["create", str(ledger), "--prefix", "demo", "--title", "seed"]) == 0
    (ledger / "snapshot.jsonl").write_text("invalid derived cache")
    before = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in ledger.iterdir() if p.is_file()
    }
    result = evaluator().measure(ROOT, ledger, 3)
    after = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in ledger.iterdir() if p.is_file()
    }
    assert after == before
    assert result["records"] == 1
    assert result["freshness"]["version_changed"] is True
    assert result["freshness"]["record_visible"] is True
    assert result["warm"]["stats"]["samples"] == 3
    assert result["warm"]["record"]["samples"] == 3
    assert result["budgets"]["status"] == "proposed"
    assert set(result["cli"]["cold_s"]) == {"show", "ready"}
    assert result["cli"]["warm"]["show"]["samples"] == 3
    assert result["cli"]["warm"]["ready"]["samples"] == 3
    assert result["cli"]["budgets"]["status"] == "proposed"


def test_the_ledger_option_measures_a_named_folder_and_writes_the_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli = tracker_query.board_kit(ROOT).tracker_cli()
    ledger = tmp_path / "named"
    assert cli.main(["create", str(ledger), "--prefix", "demo", "--title", "seed"]) == 0
    out = tmp_path / "report.json"
    module = evaluator()
    argv = ["eval", "--ledger", str(ledger), "--samples", "1", "--out", str(out)]
    monkeypatch.setattr(sys, "argv", argv)

    assert module.main() == 0
    assert json.loads(out.read_text(encoding="utf-8"))["records"] == 1


@pytest.mark.parametrize("samples", [0, -1, 1001])
def test_tracker_latency_refuses_invalid_sample_counts_before_copying(
    tmp_path: Path, samples: int
) -> None:
    with pytest.raises(ValueError, match="samples"):
        evaluator().measure(ROOT, tmp_path / "absent-ledger", samples)


def test_latency_measurement_isolated_from_foreign_kits_in_its_callers_process(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    foreign = tmp_path / "foreign.py"
    foreign.write_text("value = 1\n", encoding="utf-8")
    module = ModuleType("basicly_tracker_kit_foreign")
    module.__file__ = str(foreign)
    monkeypatch.setitem(sys.modules, module.__name__, module)
    server = tracker_query.board_kit(ROOT)
    ledger = tmp_path / "source"
    assert (
        server.tracker_cli().main([
            "create",
            str(ledger),
            "--prefix",
            "demo",
            "--title",
            "seed",
        ])
        == 0
    )
    result = evaluator().measure(ROOT, ledger, 1)
    assert result["source_unchanged"] is True
    assert result["api_python_sha256"]
    assert all(name.startswith(".basicly/core/kit/") for name in result["api_python_sha256"])

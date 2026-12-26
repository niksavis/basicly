from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".scripts" / "tracker_speed.py"


def _load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("tracker_speed", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["tracker_speed"] = module
    spec.loader.exec_module(module)
    return module


tracker_speed = _load(SCRIPT)
GOOD = dict(tracker_speed.LIMITS)


def test_a_report_at_the_limits_has_no_failure() -> None:
    assert tracker_speed.failures(GOOD) == []


@pytest.mark.parametrize("name", list(tracker_speed.LIMITS))
def test_each_limit_is_named_when_it_is_missed_or_not_measured(name: str) -> None:
    above = {**GOOD, name: tracker_speed.LIMITS[name] + 1}
    absent = {key: value for key, value in GOOD.items() if key != name}

    assert [one.split()[0] for one in tracker_speed.failures(above)] == [name]
    assert tracker_speed.failures(absent) == [f"{name} was not measured"]


def test_a_gate_with_names_reads_only_these_limits() -> None:
    slow = {**GOOD, "ready_s": 9.0}

    assert tracker_speed.failures(slow, ["one_write_s"]) == []
    assert len(tracker_speed.failures(slow, ["ready_s"])) == 1


@pytest.mark.skipif(sys.platform != "linux", reason="the memory is read from /proc")
def test_a_small_run_stores_each_write_once(tmp_path: Path) -> None:
    report = tracker_speed.Bench(tmp_path, tracker_speed.Size(30, 2, 1)).run()

    assert report["first_failure"] == ""
    counts = ("refused", "events_missing", "events_twice", "reads_failed")
    assert [report[name] for name in counts] == [0, 0, 0, 0]
    assert isinstance(report["memory_mb"], float) and report["memory_mb"] > 1
    assert isinstance(report["one_write_mb"], float) and report["one_write_mb"] > 1

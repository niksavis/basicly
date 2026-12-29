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
SCRIPT_KIT = tracker_speed.bulk_load.KIT_CLI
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


def test_a_limit_outside_the_gate_is_printed_with_its_record_and_does_not_refuse() -> None:
    slow = {**GOOD, "ready_s": 9.0}

    lines, code = tracker_speed.verdict(slow, ["one_write_s"], "record-1")

    assert code == 0
    assert lines[0] == "not reached: ready_s is 9.0, the limit is 1.0; record-1 repairs it"
    assert "ready_s" not in lines[-1] and "one_write_s" in lines[-1]


@pytest.mark.parametrize("gate", [[], ["ready_s"]])
def test_a_missed_limit_of_the_gate_refuses(gate: list[str]) -> None:
    lines, code = tracker_speed.verdict({**GOOD, "ready_s": 9.0}, gate, "record-1")

    assert code == 1
    assert lines[0] == "refused: ready_s is 9.0, the limit is 1.0"


def test_without_a_gate_every_missed_limit_is_printed_and_none_refuses() -> None:
    lines, code = tracker_speed.verdict({**GOOD, "ready_s": 9.0, "refused": 3}, None, "record-1")

    assert code == 0
    assert [one.split()[2] for one in lines[:-1]] == ["ready_s", "refused"]


def _write(seconds: float, answer: str) -> object:
    return tracker_speed.Ended(0, seconds, answer)


NONE = '{"push": "none", "push_s": 0.0}'
SENT = '{"push": "sent", "push_s": 1.4}'
TRIED = '{"push": "tried", "push_s": 0.2}'


def test_a_slow_write_counts_when_it_says_that_it_did_not_push() -> None:
    writes = [_write(0.2, NONE), _write(1.7, SENT), _write(0.9, NONE), _write(1.1, TRIED)]

    assert tracker_speed.without_push(writes) == 0.9


@pytest.mark.parametrize("answer", ["{}", "refused", '{"push": "maybe", "push_s": 0}'])
def test_a_write_that_does_not_tell_its_push_leaves_the_number_unmeasured(answer: str) -> None:
    assert tracker_speed.without_push([_write(0.2, NONE), _write(9.0, answer)]) is None


def test_only_writes_that_pushed_leave_the_number_unmeasured() -> None:
    missed = {**GOOD, "one_write_no_push_s": tracker_speed.without_push([_write(0.2, SENT)])}

    lines, code = tracker_speed.verdict(missed, ["one_write_no_push_s"], "record-1")

    assert code == 1
    assert lines[0] == "refused: one_write_no_push_s was not measured"


def test_a_refused_slow_write_leaves_its_time_unmeasured() -> None:
    good, refused = _write(1.4, NONE), tracker_speed.Ended(1, 0.1, "refused")

    assert tracker_speed._longest([good, _write(1.6, NONE)]) == 1.6
    assert tracker_speed._longest([good, refused]) is None
    assert tracker_speed._longest([]) is None


def test_a_memory_that_no_sample_could_read_is_refused_as_not_measured() -> None:
    unread = {**GOOD, "memory_mb": tracker_speed._megabytes(0)}

    lines, code = tracker_speed.verdict(unread, ["memory_mb"], "record-1")

    assert (code, lines[0]) == (1, "refused: memory_mb was not measured")
    assert tracker_speed._megabytes(2048) == 2.0


@pytest.mark.skipif(sys.platform != "linux", reason="the memory is read from /proc")
def test_a_small_run_stores_each_write_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    held = bytearray(b"x") * (400 * 1024 * 1024)
    bench = tracker_speed.Bench(tmp_path, tracker_speed.Size(30, 2, 3), SCRIPT_KIT)
    report = bench.run()
    assert len(held) > 0

    assert report["first_failure"] == ""
    pushes = [str(one).split(", ")[1] for one in report["each_write_alone"]]
    assert pushes == ["push sent", "push none", "push none"]
    assert isinstance(report["one_write_no_push_s"], float)
    counts = ("refused", "events_missing", "events_twice", "reads_failed")
    assert [report[name] for name in counts] == [0, 0, 0, 0]
    for name in ("slow_write", "slow_write_before"):
        whole, lock = report[f"{name}_s"], report[f"{name}_lock_s"]
        assert isinstance(whole, float) and isinstance(lock, float)
        assert 0 < lock < 60
    whole, lock = report["start_s"], report["start_lock_s"]
    assert isinstance(whole, float) and isinstance(lock, float)
    assert 0 < lock < whole < 60
    for name in ("claims_refused", "claims_lost", "same_claim_wrong"):
        assert report[name] == 0
    for name in ("one_claim_s", "one_claim_before_s", "claims_s", "claims_answer_s"):
        seconds = report[name]
        assert isinstance(seconds, float) and 0 < seconds < 60
    assert isinstance(report["memory_mb"], float) and report["memory_mb"] > 1
    assert isinstance(report["one_write_mb"], float) and 1 < report["one_write_mb"] < 200

    waits = tracker_speed._events(bench.kit("comment", "load-00003", "--text", "waits").answer)
    assert list(bench._stored(waits).values()) == [1]
    assert bench._landed(waits) == {}
    monkeypatch.setattr(tracker_speed.claim_speed, "report", lambda runs, *_: runs.stored(waits))
    assert bench.claims() == {}

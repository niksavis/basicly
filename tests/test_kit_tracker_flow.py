from __future__ import annotations

import importlib.util
import json
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_cli_wiring import LEDGER, VAULT_PREFIX, _kit, _repo, _share, bare

__all__ = ["bare"]

KIT_DIR = Path(__file__).parent.parent / ".basicly" / "core" / "kit" / "tracker"
DAY = datetime(2026, 11, 30, tzinfo=UTC)
NOW = DAY + timedelta(hours=20)


def _load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


cli = _load(KIT_DIR / "cli.py", "tracker_cli_flow")
flow = cli.ledger_views.flow
events = cli.queries.snapshot.events
vault_writers = cli.commands.vault_write.writers


@pytest.fixture(autouse=True)
def _isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "developer-home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    monkeypatch.chdir(tmp_path)


def _record(ledger: Path, capsys: pytest.CaptureFixture[str], title: str) -> str:
    capsys.readouterr()
    cli.main(["create", str(ledger), "--prefix", "acme", "--title", title])
    return json.loads(capsys.readouterr().out)["record"]


def _at(ledger: Path, record: str, when: datetime, kind: str, payload: dict) -> None:
    draft = events.Draft(record, kind, payload)
    events.append(ledger, [draft], actor="agent:test", clock=when.timestamp)


def _status(ledger: Path, record: str, when: datetime, status: str) -> None:
    _at(ledger, record, when, "status", {"status": status})


def _landing(ledger: Path, record: str, when: datetime, status: str = "ci-verified") -> None:
    body = {"status": status, "lane": "lane", "head": "0" * 40, "run": "run"}
    _at(ledger, record, when, "artifact", {"artifact": "landing-verification", "body": body})


def _ready(ledger: Path, record: str, when: datetime) -> None:
    _at(ledger, record, when, "field", {"name": "ready_for_delivery", "value": "ready"})


def _day(report: dict, day: datetime) -> dict:
    return next(row for row in report["days"] if row["day"] == day.date().isoformat())


def test_flow_counts_only_landed_closes_and_takes_the_median_lead_from_the_first_start(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger = tmp_path / "ledger"
    landed, claimed, unstarted, unlanded, late = (
        _record(ledger, capsys, name) for name in ("landed", "claimed", "no start", "no", "late")
    )
    for record in (landed, claimed, unlanded, late):
        _status(ledger, record, DAY + timedelta(hours=8), "in_progress")
    for record in (landed, claimed, unstarted):
        _landing(ledger, record, DAY + timedelta(hours=9))
    _landing(ledger, late, DAY + timedelta(hours=11))
    _landing(ledger, unlanded, DAY + timedelta(hours=9), status="pending")
    for record in (landed, claimed, unstarted, unlanded, late):
        _status(ledger, record, DAY + timedelta(hours=10), "closed")
    starts = {claimed: DAY + timedelta(hours=4)}

    report = flow.report(ledger, now=NOW, starts=starts, days=2)

    assert [row["day"] for row in report["days"]] == ["2026-11-29", "2026-11-30"]
    assert _day(report, DAY) == {
        "day": "2026-11-30",
        "delivered": 3,
        "records": sorted([landed, claimed, unstarted]),
        "median_lead_hours": 4.0,
        "without_start": 1,
    }
    assert _day(report, DAY - timedelta(days=1))["median_lead_hours"] is None


def test_flow_names_the_oldest_open_record_marked_ready_and_skips_a_closed_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger = tmp_path / "ledger"
    shipped, older, newer = (_record(ledger, capsys, name) for name in ("s", "older", "newer"))
    for record in (shipped, older, newer):
        _status(ledger, record, DAY, "in_progress")
    _ready(ledger, shipped, DAY + timedelta(hours=1))
    _ready(ledger, older, DAY + timedelta(hours=2))
    _ready(ledger, newer, DAY + timedelta(hours=3))
    _status(ledger, shipped, DAY + timedelta(hours=4), "closed")

    report = flow.report(ledger, now=NOW, days=1)

    assert report["waiting"] == 2
    assert report["oldest_waiting"]["record"] == older
    assert report["oldest_waiting"]["title"] == "older"
    assert report["oldest_waiting"]["age_hours"] == 18.0


def test_flow_reads_vault_claim_and_take_events_as_starts() -> None:
    first, later = DAY.timestamp(), (DAY + timedelta(hours=1)).timestamp()
    found = flow.vault_starts([
        {"kind": "take", "record": "acme-a", "at": later},
        {"kind": "claim", "record": "acme-a", "at": first},
        {"kind": "unassign", "record": "acme-b", "at": first},
        {"kind": "ledger", "record": "acme-c", "at": first},
    ])

    assert found == {"acme-a": DAY}


def test_flow_command_prints_its_schema_and_refuses_a_window_below_one_day(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger = tmp_path / "ledger"
    record = _record(ledger, capsys, "today")
    now = datetime.now(UTC)
    _status(ledger, record, now - timedelta(minutes=30), "in_progress")
    _landing(ledger, record, now - timedelta(minutes=20))
    _status(ledger, record, now - timedelta(minutes=10), "closed")
    capsys.readouterr()

    assert cli.main(["flow", str(ledger), "--days", "2"]) == cli.EXIT_OK
    report = json.loads(capsys.readouterr().out)
    assert report["schema"] == "basicly.tracker.flow.v1"
    assert sum(row["delivered"] for row in report["days"]) == 1
    assert cli.main(["flow", str(ledger), "--days", "0"]) == cli.EXIT_REFUSED
    assert "run flow DIRECTORY --days 7" in json.loads(capsys.readouterr().out)["refused"]


def test_flow_takes_the_start_from_a_claim_that_went_through_the_vault(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    markers = (*vault_writers.AGENT_MARKERS, vault_writers.CLAUDE_CODE_MARKER)
    for name in ("CI", "BASICLY_TRACKER_EPHEMERAL", *markers):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("BASICLY_TRACKER_STATE", str(tmp_path / "state"))
    monkeypatch.setenv("BASICLY_TRACKER_SESSION", "s1")
    monkeypatch.setenv("BASICLY_HOLDER", "alex")
    for name in ("GIT_AUTHOR", "GIT_COMMITTER"):
        monkeypatch.setenv(f"{name}_NAME", "alex")
        monkeypatch.setenv(f"{name}_EMAIL", "alex@example.invalid")
    root = _repo(tmp_path, bare)
    record = f"{VAULT_PREFIX}-a1"
    before = time.time()
    claimed = _kit(root, "claim", LEDGER, record)
    _share(tmp_path, bare)
    monkeypatch.chdir(root)

    starts = flow.claim_starts()

    assert claimed.returncode == 0, claimed.stdout + claimed.stderr
    assert before - 1 <= starts[record].timestamp() <= time.time()

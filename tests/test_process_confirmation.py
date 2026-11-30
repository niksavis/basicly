from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from basicly import process_confirmation, verify


@pytest.fixture
def evidence(monkeypatch: pytest.MonkeyPatch):
    report = {
        "revision": "current",
        "owed": [],
        "review": {
            "checks": [{"criterion": "Consumer sees the result", "command": ["check", "result"]}]
        },
        "confirmation": {},
    }
    module = SimpleNamespace(
        confirmation_report=lambda *_a, **_k: report,
        closing_owed=lambda *_a, **_k: (
            ()
            if report["confirmation"].get("revision") == report["revision"]
            else ("Completion Confirmation",)
        ),
    )
    module.load = lambda *_a: object()
    events = SimpleNamespace(
        read_events=lambda *_a: ([], []),
        fold=lambda *_a: SimpleNamespace(records={"item": SimpleNamespace(fields={})}),
    )
    monkeypatch.setattr(
        process_confirmation.tracker, "kit", lambda _r, name: events if name == "events" else module
    )
    monkeypatch.setattr(process_confirmation.tracker, "ledger_dir", lambda root: root)
    written: list[list[str]] = []
    monkeypatch.setattr(
        process_confirmation.tracker, "write", lambda _r, args: written.append(args)
    )
    return report, written


def test_matching_actual_output_is_recorded(tmp_path: Path, evidence) -> None:
    _, written = evidence
    actual = verify.CheckResult(
        "check", "pass", 0, output="observed result\n", command=("check", "result")
    )
    assert process_confirmation.confirm(tmp_path, "item", (actual,)) is None
    payload = json.loads(written[0][-1])
    assert payload == {
        "checks": [
            {
                "criterion": "Consumer sees the result",
                "command": ["check", "result"],
                "result": "observed result\n",
                "exit_code": 0,
            }
        ]
    }


@pytest.mark.parametrize(
    "actual",
    [
        verify.CheckResult("check", "pass", 0),
        verify.CheckResult("check", "pass", 0, command=("check", "other")),
        verify.CheckResult("check", "skip", 0, command=("check", "result")),
        verify.CheckResult("check", "fail", 1, output="failed", command=("check", "result")),
    ],
)
def test_missing_actual_command_refuses_without_writes(
    tmp_path: Path, evidence, actual: verify.CheckResult
) -> None:
    _, written = evidence
    reason = process_confirmation.confirm(tmp_path, "item", (actual,))
    assert reason and "Consumer sees the result" in reason and "check" in reason
    assert written == []


def test_invalidated_review_refuses_without_writes(tmp_path: Path, evidence) -> None:
    report, written = evidence
    report["owed"] = ["Confirmation Plan"]
    reason = process_confirmation.confirm(tmp_path, "item")
    assert reason and "Confirmation Plan" in reason
    assert written == []


def test_existing_current_confirmation_needs_no_repeated_execution(
    tmp_path: Path, evidence
) -> None:
    report, written = evidence
    report["confirmation"] = {"revision": "current"}
    assert process_confirmation.confirm(tmp_path, "item") is None
    assert written == []


def test_silent_success_records_actual_exit_status(tmp_path: Path, evidence) -> None:
    _, written = evidence
    actual = verify.CheckResult("check", "pass", 0, command=("check", "result"))
    assert process_confirmation.confirm(tmp_path, "item", (actual,)) is None
    assert "exit code 0" in json.loads(written[0][-1])["checks"][0]["result"]


def test_partial_matching_evidence_records_no_confirmation(tmp_path: Path, evidence) -> None:
    report, written = evidence
    report["review"]["checks"].append({
        "criterion": "Second outcome",
        "command": ["check", "second"],
    })
    actual = verify.CheckResult(
        "check", "pass", 0, output="first result", command=("check", "result")
    )
    reason = process_confirmation.confirm(tmp_path, "item", (actual,))
    assert reason and "Second outcome" in reason and "second" in reason
    assert written == []


def test_refused_confirmation_is_reported(
    tmp_path: Path, evidence, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, written = evidence

    def refused(*_args) -> None:
        raise RuntimeError("review changed concurrently")

    monkeypatch.setattr(process_confirmation.tracker, "write", refused)
    actual = verify.CheckResult("check", "pass", 0, command=("check", "result"))
    reason = process_confirmation.confirm(tmp_path, "item", (actual,))
    assert reason and "review changed concurrently" in reason
    assert written == []


def test_stale_confirmation_does_not_authorize_completion(tmp_path: Path, evidence) -> None:
    report, written = evidence
    report["confirmation"] = {"revision": "old"}
    reason = process_confirmation.confirm(tmp_path, "item")
    assert reason and "Consumer sees the result" in reason
    assert written == []


LANDED = {
    "status": "ci-verified",
    "head": "c0ffee",
    "run": "https://ci/run/1",
    "tree": "7ree",
    "lane": "feat",
}


@pytest.fixture
def landing(monkeypatch: pytest.MonkeyPatch):
    report = {
        "revision": "current",
        "owed": [],
        "review": {
            "checks": [
                {
                    "criterion": "Two orders merge",
                    "command": ["uv", "run", "pytest", "tests/test_a.py", "-q", "-k", "orders"],
                }
            ]
        },
        "confirmation": {},
    }
    state = SimpleNamespace(
        status="open", fields={}, artifacts={"landing-verification": dict(LANDED)}
    )
    module = SimpleNamespace(
        confirmation_report=lambda *_a, **_k: report,
        closing_owed=lambda *_a, **_k: (
            ()
            if report["confirmation"].get("revision") == report["revision"]
            else ("Completion Confirmation",)
        ),
    )
    module.load = lambda *_a: object()
    events = SimpleNamespace(
        read_events=lambda *_a: ([], []),
        fold=lambda *_a: SimpleNamespace(records={"item": state}),
    )
    monkeypatch.setattr(
        process_confirmation.tracker, "kit", lambda _r, name: events if name == "events" else module
    )
    monkeypatch.setattr(process_confirmation.tracker, "ledger_dir", lambda root: root)
    written: list[list[str]] = []
    refusals: list[str] = []

    def write(_root: Path, args: list[str]) -> None:
        if args[0] == "close" and refusals:
            raise RuntimeError(refusals.pop())
        written.append(args)
        if args[0] == "confirm":
            report["confirmation"] = {"revision": report["revision"]}
        if args[0] == "close":
            state.status = "closed"

    monkeypatch.setattr(process_confirmation.tracker, "write", write)
    monkeypatch.setattr(process_confirmation.tracker, "check_close", lambda *_a: None)
    missing: set[str] = set()
    monkeypatch.setattr(
        process_confirmation.checkout,
        "git",
        lambda args, **_k: SimpleNamespace(returncode=1 if args[-1] in missing else 0),
    )
    return SimpleNamespace(
        report=report, state=state, written=written, refusals=refusals, missing=missing
    )


def test_a_landed_record_is_confirmed_from_its_landing_workflows_and_closed(
    tmp_path: Path, landing
) -> None:
    closed, said = process_confirmation.land_close(tmp_path, "item", "feat")

    assert closed, said
    assert [args[0] for args in landing.written] == ["confirm", "close"]
    check = json.loads(landing.written[0][-1])["checks"][0]
    assert check["exit_code"] == 0
    assert "c0ffee" in check["result"] and "https://ci/run/1" in check["result"]
    assert "c0ffee" in landing.written[1][-1]


def test_a_resume_after_the_confirm_closes_without_confirming_twice(
    tmp_path: Path, landing
) -> None:
    landing.refusals.append("vault busy")

    first = process_confirmation.land_close(tmp_path, "item", "feat")
    second = process_confirmation.land_close(tmp_path, "item", "feat")

    assert first == (False, "closing item was refused: vault busy")
    assert second[0] is True
    assert [args[0] for args in landing.written] == ["confirm", "close"]


def test_a_resume_after_the_close_writes_nothing(tmp_path: Path, landing) -> None:
    assert process_confirmation.land_close(tmp_path, "item", "feat")[0]
    landing.written.clear()

    closed, said = process_confirmation.land_close(tmp_path, "item", "feat")

    assert closed
    assert "already closed" in said
    assert landing.written == []


def test_a_check_the_landing_workflows_do_not_run_is_refused_by_name(
    tmp_path: Path, landing
) -> None:
    landing.report["review"]["checks"].append({
        "criterion": "Script reports",
        "command": ["uv", "run", "python", ".scripts/x.py"],
    })

    closed, said = process_confirmation.land_close(tmp_path, "item", "feat")

    assert not closed
    assert "Script reports" in said and "confirm" in said
    assert landing.written == []


def test_a_record_without_a_verified_landing_is_refused(tmp_path: Path, landing) -> None:
    landing.state.artifacts.clear()

    closed, said = process_confirmation.land_close(tmp_path, "item", "feat")

    assert not closed
    assert "no ci-verified landing" in said
    assert landing.written == []


def test_a_resume_from_another_lane_is_refused_by_name(tmp_path: Path, landing) -> None:
    closed, said = process_confirmation.land_close(tmp_path, "item", "other")

    assert not closed
    assert "landed from lane feat, not other" in said
    assert landing.written == []


def test_a_missing_landing_is_rebuilt_once_then_confirmed_and_closed(
    tmp_path: Path, landing
) -> None:
    landing.state.artifacts.clear()
    rebuilt: list[str] = []

    def recover() -> None:
        rebuilt.append("recover")
        landing.state.artifacts["landing-verification"] = dict(LANDED)

    closed, said = process_confirmation.land_close(tmp_path, "item", "feat", recover)

    assert closed, said
    assert rebuilt == ["recover"]
    assert [args[0] for args in landing.written] == ["confirm", "close"]


def test_a_landing_that_cannot_be_rebuilt_is_refused_with_its_reason(
    tmp_path: Path, landing
) -> None:
    landing.state.artifacts.clear()

    closed, said = process_confirmation.land_close(
        tmp_path, "item", "feat", lambda: "no merged pull request of lane feat"
    )

    assert (closed, said) == (False, "no merged pull request of lane feat")
    assert landing.written == []


def test_an_artifact_without_a_lane_names_the_old_engine_and_the_manual_close(
    tmp_path: Path, landing
) -> None:
    del landing.state.artifacts["landing-verification"]["lane"]

    closed, said = process_confirmation.land_close(tmp_path, "item", "feat")

    assert not closed
    assert "older than 0.57.0" in said and "confirm .basicly/ledger item" in said
    assert landing.written == []


def test_a_planned_test_file_missing_from_the_landed_commit_is_refused(
    tmp_path: Path, landing
) -> None:
    landing.missing.add("c0ffee:tests/test_a.py")

    closed, said = process_confirmation.land_close(tmp_path, "item", "feat")

    assert not closed
    assert "Two orders merge" in said
    assert landing.written == []


@pytest.mark.parametrize(
    ("command", "covered"),
    [
        (["uv", "run", "pytest", "tests/test_a.py", "-q"], True),
        (["uv", "run", "pytest", "-k", "name", "tests/test_a.py::test_one"], True),
        (["uv", "run", "pytest", "-q"], False),
        (["uv", "run", "pytest", "other/test_a.py"], False),
        (["uv", "run", "python", ".scripts/check.py"], False),
    ],
)
def test_the_landing_workflows_cover_only_pytest_runs_of_named_test_files(
    command: list[str], covered: bool
) -> None:
    assert process_confirmation.ci_covers(command) is covered

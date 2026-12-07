from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import cast

from . import tracker, verify


def confirm(repo_root: Path, record: str, results: Sequence[verify.CheckResult] = ()) -> str | None:
    evidence = tracker.confirmation_evidence(repo_root, record)
    if isinstance(evidence, str):
        return evidence
    report, closing = evidence
    if report["owed"]:
        return f"confirmation for {record} requires current review: {', '.join(report['owed'])}"
    if not closing:
        return None
    checks, missing = _matched_checks(report["review"]["checks"], results)
    if missing:
        detail = "; ".join(missing)
        return f"confirmation for {record} lacks actual successful check evidence: {detail}"
    return _record_confirmation(repo_root, record, checks)


def _landed(
    repo_root: Path, record: str, lane: str, recover: Callable[[], str | None] | None
) -> dict | tuple[bool, str]:
    held = tracker.landing_of(repo_root, record)
    if isinstance(held, str):
        return False, held
    status, landing = held
    if status == "closed":
        return True, f"{record} is already closed; nothing to do"
    if not _verified(landing, lane) and recover is not None:
        if refused := recover():
            return False, refused
        return _landed(repo_root, record, lane, None)
    if refused := _unusable(landing, record, lane):
        return False, refused
    return cast("dict", landing)


def _unusable(landing: object, record: str, lane: str) -> str | None:
    if not isinstance(landing, dict) or landing.get("status") != "ci-verified":
        return (
            f"{record} has no ci-verified landing; land it first with "
            f"basicly worktree merge NAME --bead {record} --close"
        )
    if not landing.get("lane"):
        return (
            f"the landing evidence of {record} names no lane: an engine older than 0.57.0 "
            f"wrote it; confirm and close by hand with python3 .basicly/core/kit/tracker/cli.py "
            f"confirm .basicly/ledger {record} --evidence JSON, then close .basicly/ledger "
            f"{record} --reason TEXT"
        )
    if landing.get("lane") != lane:
        return f"{record} landed from lane {landing.get('lane')}, not {lane}"
    return None


def _verified(landing: object, lane: str) -> bool:
    return (
        isinstance(landing, dict)
        and landing.get("status") == "ci-verified"
        and landing.get("lane") == lane
    )


def _matched_checks(
    planned_checks: Sequence[dict], results: Sequence[verify.CheckResult]
) -> tuple[list[dict], list[str]]:
    checks = []
    missing = []
    for planned in planned_checks:
        actual = next(
            (
                result
                for result in results
                if result.status == "pass"
                and result.returncode == 0
                and list(result.command) == planned["command"]
            ),
            None,
        )
        if actual is None:
            missing.append(f"{planned['criterion']}: {json.dumps(planned['command'])}")
            continue
        checks.append({
            "criterion": planned["criterion"],
            "command": list(actual.command),
            "result": actual.output
            or "Executed verification command returned exit code 0 with no output",
            "exit_code": actual.returncode,
        })
    return checks, missing


def _record_confirmation(repo_root: Path, record: str, checks: Sequence[dict]) -> str | None:
    try:
        tracker.write(repo_root, ["confirm", record, "--evidence", json.dumps({"checks": checks})])
    except RuntimeError as exc:
        return f"confirmation for {record} was refused: {exc}"
    return None

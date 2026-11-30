from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import cast

from . import checkout, tracker, verify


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


_PYTEST_VALUE_FLAGS = frozenset({
    "-k",
    "-m",
    "-p",
    "-n",
    "-o",
    "-W",
    "-r",
    "-c",
    "--tb",
    "--maxfail",
    "--deselect",
    "--ignore",
    "--durations",
    "--basetemp",
    "--rootdir",
    "--confcutdir",
    "--dist",
})


def ci_covers(command: Sequence[str]) -> bool:
    paths = _pytest_paths(command)
    return bool(paths) and all(path.startswith("tests/") for path in paths)


def _pytest_paths(command: Sequence[str]) -> list[str]:
    words = list(command)
    if "pytest" not in words:
        return []
    paths, skip = [], False
    for word in words[words.index("pytest") + 1 :]:
        if skip:
            skip = False
        elif word in _PYTEST_VALUE_FLAGS:
            skip = True
        elif not word.startswith("-"):
            paths.append(word.split("::", 1)[0])
    return paths


def land_close(
    repo_root: Path, record: str, lane: str, recover: Callable[[], str | None] | None = None
) -> tuple[bool, str]:
    landing = _landed(repo_root, record, lane, recover)
    if isinstance(landing, tuple):
        return landing
    if refused := _confirm_from_ci(repo_root, record, landing):
        return False, refused
    reason = f"Landed as {landing.get('head')}; landing workflows green: {landing.get('run')}"
    try:
        tracker.check_close(repo_root, record, reason)
        tracker.write(repo_root, ["close", record, "--reason", reason])
    except RuntimeError as exc:
        return False, f"closing {record} was refused: {exc}"
    return True, f"{record} confirmed from the landing workflows and closed"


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


def _landed_file(repo_root: Path, head: str, path: str) -> bool:
    shown = checkout.git(["cat-file", "-e", f"{head}:{path}"], cwd=repo_root, check=False)
    return bool(head) and shown.returncode == 0


def _confirm_from_ci(repo_root: Path, record: str, landing: dict) -> str | None:
    evidence = tracker.confirmation_evidence(repo_root, record)
    if isinstance(evidence, str):
        return evidence
    report, closing = evidence
    if report["owed"]:
        return f"confirmation for {record} requires current review: {', '.join(report['owed'])}"
    if not closing:
        return None
    planned = report["review"]["checks"]
    head = str(landing.get("head") or "")
    uncovered = [
        check
        for check in planned
        if not ci_covers(check["command"])
        or not all(_landed_file(repo_root, head, p) for p in _pytest_paths(check["command"]))
    ]
    if uncovered:
        named = "; ".join(f"{c['criterion']}: {json.dumps(c['command'])}" for c in uncovered)
        return (
            f"the landing workflows do not run every planned check of {record}: {named}; run "
            f"each, record it with python3 .basicly/core/kit/tracker/cli.py confirm "
            f".basicly/ledger {record} --evidence JSON, then run --close again"
        )
    result = (
        f"landing workflows passed on the proved tree {landing.get('tree')}, which landed as "
        f"{landing.get('head')}: {landing.get('run')}"
    )
    checks = [
        {
            "criterion": c["criterion"],
            "command": list(c["command"]),
            "result": result,
            "exit_code": 0,
        }
        for c in planned
    ]
    return _record_confirmation(repo_root, record, checks)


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

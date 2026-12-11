from __future__ import annotations

import json
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from basicly.checkout import run as checkout_run
from basicly.config import VerifyCheck, load_verify_config
from basicly.hook_runtime import load
from basicly.release_history import HistoryError, advertised, version_key

LIVE_LEDGER = "pytest-live-ledger"
WORKERS = "4"
TAG_GLOB = "v[0-9]*"
TUTORIAL_WALK = Path(".scripts/tutorial_walk.py")
RESULTS = "basicly-release-checks"
COMMAND = "uv run basicly release-checks"
AGAIN = f"run {COMMAND}, then release again"

Run = Callable[[Sequence[str], Path], int]


@dataclass(frozen=True)
class Outcome:
    lines: tuple[str, ...]
    passed: bool


def execute(argv: Sequence[str], cwd: Path) -> int:
    done = checkout_run(list(argv), cwd=cwd, check=False)
    if done.returncode != 0:
        sys.stdout.write(done.stdout + done.stderr)
    return done.returncode


def _git(root: Path, *args: str) -> str | None:
    done = checkout_run(["git", "-C", str(root), *args], check=False)
    return done.stdout if done.returncode == 0 else None


def runs_pytest(check: VerifyCheck) -> bool:
    return "pytest" in check.command[:3]


def record_checks(checks: Sequence[VerifyCheck]) -> list[VerifyCheck]:
    return [
        check
        for check in checks
        if check.local_only and check.name != LIVE_LEDGER and not runs_pytest(check)
    ]


def last_tag(root: Path) -> str | None:
    try:
        remote = advertised(root)
    except HistoryError:
        return None
    listed = (_git(root, "tag", "--merged", "HEAD", "--list", TAG_GLOB) or "").split()
    held = [
        tag
        for tag in listed
        if tag in remote
        and (_git(root, "rev-parse", f"{tag}^{{commit}}") or "").strip() == remote[tag]
    ]
    return max(held, key=version_key) if held else ""


def live_ledger_reason(root: Path, check: VerifyCheck) -> tuple[bool, str]:
    tag = last_tag(root)
    if tag is None:
        return True, "cannot read the tags of origin, so every input counts as changed"
    if not tag:
        return True, "no release tag, so every input counts as changed"
    listed = _git(root, "diff", "--name-only", tag, "HEAD")
    if listed is None:
        return True, f"git cannot diff {tag} against HEAD, so every input counts as changed"
    matcher = load("check_reuse").matcher(check.inputs) if check.inputs else None
    changed = [p for p in listed.splitlines() if p and (matcher is None or matcher.match(p))]
    if not changed:
        return False, f"no path of its inputs changed since {tag}"
    return True, f"{len(changed)} path(s) of its inputs changed since {tag}, first {changed[0]}"


def _command(check: VerifyCheck) -> list[str]:
    argv = [WORKERS if part == "{workers}" else part for part in check.command]
    return ["uv", "run", *argv] if argv[0] == "pytest" else argv


def _timed(check: VerifyCheck, root: Path, run: Run) -> tuple[bool, str]:
    started = time.perf_counter()
    code = run(_command(check), root)
    seconds = time.perf_counter() - started
    return code == 0, f"{'pass' if code == 0 else 'FAIL'} in {seconds:.1f} s"


def tutorial_walk(root: Path, run: Run) -> tuple[bool, str]:
    script = root / TUTORIAL_WALK
    if not script.is_file():
        return True, f"tutorial walk: not run, no {TUTORIAL_WALK.as_posix()} in this repository"
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="release-checks-wheel-") as folder:
        if run(["uv", "build", "--wheel", "--out-dir", folder], root) != 0:
            return False, "tutorial walk: FAIL, uv build --wheel failed"
        wheels = sorted(Path(folder).glob("*.whl"))
        if len(wheels) != 1:
            return False, f"tutorial walk: FAIL, uv build made {len(wheels)} wheels, not 1"
        code = run([sys.executable, str(script), "--wheel", str(wheels[0])], root)
    seconds = time.perf_counter() - started
    return code == 0, f"tutorial walk: {'pass' if code == 0 else 'FAIL'} in {seconds:.1f} s"


def _live_ledger(root: Path, checks: Sequence[VerifyCheck], run: Run) -> tuple[bool, str]:
    live = next((check for check in checks if check.name == LIVE_LEDGER), None)
    if live is None:
        return True, f"live-ledger tests: not declared, no {LIVE_LEDGER} check in the config"
    wanted, reason = live_ledger_reason(root, live)
    if not wanted:
        return True, f"live-ledger tests: skipped, {reason}"
    ok, said = _timed(live, root, run)
    return ok, f"live-ledger tests: run, {reason}: {said}"


def run_checks(root: Path, run: Run = execute) -> Outcome:
    checks = load_verify_config(root).checks
    lines: list[str] = []
    passed = True
    for check in record_checks(checks):
        ok, said = _timed(check, root, run)
        passed = passed and ok
        lines.append(f"record check {check.name}: {said}")
    if skipped := [
        check.name
        for check in checks
        if check.local_only and check.name != LIVE_LEDGER and runs_pytest(check)
    ]:
        lines.append(f"pytest checks: not run, CI runs them: {', '.join(skipped)}")
    for ok, said in (_live_ledger(root, checks, run), tutorial_walk(root, run)):
        passed = passed and ok
        lines.append(said)
    return Outcome(tuple(lines), passed)


def declared(root: Path) -> bool:
    return any(check.local_only for check in load_verify_config(root).checks)


def _result_path(root: Path, head: str) -> Path | None:
    found = _git(root, "rev-parse", "--absolute-git-dir")
    return Path(found.strip()) / RESULTS / f"{head}.json" if found else None


def _unrecorded(head: str | None, status: str | None) -> str:
    if not head:
        return "release-checks: not recorded, the repository has no commit"
    changed = [line[3:] for line in (status or "").splitlines() if line.strip()]
    if status is None or not changed:
        return "release-checks: not recorded, git cannot read the working tree status"
    extra = f" (and {len(changed) - 1} more)" if len(changed) > 1 else ""
    return (
        f"release-checks: not recorded, the working tree has changes: {changed[0]}{extra}; "
        f"commit them, then run {COMMAND} again"
    )


def record(root: Path, outcome: Outcome) -> str:
    head, status = _git(root, "rev-parse", "HEAD"), _git(root, "status", "--porcelain")
    path = _result_path(root, head.strip()) if head and status == "" else None
    if head is None or path is None:
        return _unrecorded(head, status)
    head = head.strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    saved = {"head": head, "passed": outcome.passed, "lines": list(outcome.lines)}
    path.write_text(json.dumps(saved), encoding="utf-8")
    return f"release-checks: recorded for {head[:12]}"


def refusal(root: Path) -> str | None:
    if not declared(root):
        return None
    head = (_git(root, "rev-parse", "HEAD") or "").strip()
    path = _result_path(root, head) if head else None
    if path is None or not path.is_file():
        return f"no release-checks run is recorded for HEAD {head[:12]}; {AGAIN}"
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except OSError, UnicodeDecodeError, json.JSONDecodeError:
        saved = None
    if not isinstance(saved, dict) or not isinstance(saved.get("passed"), bool):
        return (
            f"the release-checks result for HEAD {head[:12]} "
            f"({RESULTS}/{head}.json in the git folder) is unreadable; {AGAIN}"
        )
    if not saved["passed"]:
        return f"release-checks failed on HEAD {head[:12]}; fix the cause, then {AGAIN}"
    return None

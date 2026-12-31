from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from basicly import cli, consumer_proof, consumer_proof_hook, proof_consumers

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / ".basicly" / "core"
VAULT = "https://example.invalid/team/vault"
SCAN = f"'{sys.executable}' .basicly/core/hooks/tracker-path-scan.py"
MARKER = {
    "archive": "ledger-archive",
    "files": {},
    "notice": "The vault holds this history.",
    "prefix": "app",
    "schema": "basicly.tracker.retired-ledger.v1",
}
COPY = "git diff --cached --quiet -- kit.txt || cp kit.txt bundled.txt"
REFRESH = f"{COPY}\ngit add bundled.txt"
SAME = '[["cmp", "kit.txt", "bundled.txt"]]'


CLEAN = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True, env=CLEAN
    ).stdout


def _repository(path: Path, files: dict[str, str]) -> Path:
    path.mkdir(parents=True)
    _git(path, "init", "-q", "-b", "main")
    _git(path, "config", "user.name", "Proof Holder")
    _git(path, "config", "user.email", "holder@example.invalid")
    for name, text in files.items():
        (path / name).parent.mkdir(exist_ok=True)
        (path / name).write_text(text, encoding="utf-8")
    _git(path, "add", "-A")
    _git(path, "commit", "-q", "-m", "chore: start")
    return path


def _throwaway_proof(
    tmp_path: Path,
    hook: str | None,
    ci: str,
    tracker: dict[str, str] | None = None,
    env: dict[str, str] | None = None,
) -> dict[str, object]:
    files = {"kit.txt": "old\n", "bundled.txt": "old\n", ".gitignore": "__pycache__/\n"}
    _repository(tmp_path / "app", {**files, **(tracker or {})})
    tool = _repository(
        tmp_path / "tool",
        {"basicly.toml": f'[[release.consumers]]\nname = "app"\nci = {ci}\n'},
    )

    def run(argv: list[str], cwd: Path, env: dict[str, str]) -> int:
        if argv[:2] == ["uv", "build"]:
            out = Path(argv[argv.index("-o") + 1])
            out.mkdir(parents=True)
            (out / "tool-1.0.0-py3-none-any.whl").write_bytes(b"wheel")
            return 0
        if argv[0] == "uvx":
            (cwd / "kit.txt").write_text("new\n", encoding="utf-8")
            for part in ("hooks", "kit/tracker"):
                kept = shutil.ignore_patterns("__pycache__")
                shutil.copytree(CORE / part, cwd / ".basicly" / "core" / part, ignore=kept)
            if hook is not None:
                target = cwd / ".git" / "hooks" / "pre-commit"
                target.parent.mkdir(exist_ok=True)
                target.write_text(f"#!/bin/sh\n{hook}\n", encoding="utf-8")
                target.chmod(0o755)
            return 0
        return consumer_proof.execute(argv, cwd, env)

    def no_records(_clone: Path, _env: dict[str, str], _wheel: str) -> list[dict[str, object]]:
        raise AssertionError("a throwaway proof reads no tracker record")

    result = consumer_proof.run_proof(
        tool, env or {}, run, no_records, consumer_proof.Scope(tmp_path / "work", throwaway=True)
    )
    return consumer_proof.consumer_results(result)[0]


def _steps(item: dict[str, object]) -> list[str]:
    steps = item["steps"]
    assert isinstance(steps, list)
    return [step["step"] for step in steps]


def test_a_throwaway_proof_runs_the_hook_that_refreshes_a_bundled_copy(tmp_path: Path) -> None:
    item = _throwaway_proof(tmp_path, REFRESH, SAME)

    assert item["passed"] is True
    assert _steps(item) == ["install", "stage", "pre-commit", *["unstaged"] * 3, "ci"]


@pytest.mark.parametrize("hook", [None, "exit 0"], ids=["no-hook", "hook-without-refresh"])
def test_a_ci_failure_that_remains_after_the_hook_fails_the_proof(
    tmp_path: Path, hook: str | None
) -> None:
    item = _throwaway_proof(tmp_path, hook, SAME)

    assert item["passed"] is False
    assert consumer_proof.failure(item) == "step ci exited 1"


@pytest.mark.parametrize(
    "hook", [COPY, "echo new > added.txt", "rm bundled.txt"], ids=["changed", "new", "deleted"]
)
def test_a_hook_that_leaves_a_file_unstaged_fails_the_proof(tmp_path: Path, hook: str) -> None:
    item = _throwaway_proof(tmp_path, hook, '[["true"]]')

    assert item["passed"] is False
    assert consumer_proof.failure(item) == "step unstaged exited 1"


def test_a_failing_consumer_hook_fails_the_proof_before_its_ci(tmp_path: Path) -> None:
    item = _throwaway_proof(tmp_path, "exit 3", '[["true"]]')

    assert item["passed"] is False
    assert consumer_proof.failure(item).startswith("step pre-commit exited")
    assert _steps(item) == ["install", "stage", "pre-commit"]


def _tracker(vault: str) -> dict[str, str]:
    digest = hashlib.sha256(vault.encode()).hexdigest()
    return {
        consumer_proof.VAULT_CONFIG: f'vault = "{vault}"\nprefix = "app"\n',
        ".basicly/ledger": json.dumps({**MARKER, "vault_digest": digest}),
    }


@pytest.mark.parametrize("vault", [VAULT, "app"], ids=["url", "name-equal-to-the-prefix"])
def test_a_vault_consumer_runs_its_tracker_hook_against_a_throwaway_vault(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, vault: str
) -> None:
    tracker = _tracker(vault)
    monkeypatch.setenv("BASICLY_TRACKER_STATE", str(tmp_path / "own-state"))

    item = _throwaway_proof(tmp_path, SCAN, '[["true"]]', tracker, dict(os.environ))

    clone = tmp_path / "work" / "app"
    log = Path(str(item["log"])).read_text(encoding="utf-8")
    assert item["passed"] is True, log
    assert _steps(item)[1:6] == ["vault", "vault", "stage", "pre-commit", "restore"]
    assert {name: (clone / name).read_text(encoding="utf-8") for name in tracker} == tracker
    assert _git(clone, "diff", "--cached", "--name-only", "--", *tracker) == ""
    assert "example.invalid" not in log
    assert not (tmp_path / "own-state").exists()


def test_a_tracker_hook_that_reaches_for_the_real_vault_fails_the_proof(tmp_path: Path) -> None:
    config = consumer_proof.VAULT_CONFIG
    hook = f"git show HEAD:{config} > {config}\n{SCAN}"

    item = _throwaway_proof(tmp_path, hook, '[["true"]]', _tracker(VAULT))

    assert item["passed"] is False
    assert consumer_proof.failure(item).startswith("step pre-commit exited")
    assert "configuration differ" in Path(str(item["log"])).read_text(encoding="utf-8")


OLD = {"guides/old.md": "old\n", "guides/kept.md": "kept\n"}
REFUSAL = "bundle: the hook cannot remove files, so nothing was written"
FIRST = ["install", "stage", "pre-commit"]
CHECKED = ["unstaged"] * 3
AGAIN = [*CHECKED, "removed", "hook-repair", "hook-repair", "removed", "pre-commit"]
TOOK_OUT = '["rm", "guides/old.md"]'


def _refusing(others: str = "✔️ lint (0.10 seconds)", first: str = "", later: str = "") -> str:
    return "\n".join([
        "if test -e guides/old.md; then",
        f"  echo '{REFUSAL}; run the refresh by hand'",
        "  echo 'summary: (done in 0.50 seconds)'",
        f"  echo '{others}'",
        "  echo '🥊 bundle (0.71 seconds)'",
        f"  {first or ':'}",
        "  exit 1",
        "fi",
        later,
        "echo 'summary: (done in 0.50 seconds)'",
        "echo '✔️ bundle (0.71 seconds)'",
    ])


def _by_hand(first: str = TOOK_OUT, removed: str = '["guides/old.md"]') -> str:
    return "\n".join([
        "",
        "[release.consumers.hook_repair]",
        'command = "bundle"',
        f'refusal = "{REFUSAL}"',
        f"removed = {removed}",
        f'run = [{first}, ["git", "add", "-A", "guides"]]',
    ])


def _log(item: dict[str, object]) -> str:
    return Path(str(item["log"])).read_text(encoding="utf-8")


def test_a_declared_manual_step_repairs_a_refusal_and_stays_visible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    item = _throwaway_proof(tmp_path, _refusing(), '[["true"]]' + _by_hand(), OLD)

    assert item["passed"] is True, _log(item)
    assert _steps(item) == [*FIRST, *AGAIN, *CHECKED, "ci"]
    assert REFUSAL in _log(item)
    shown = {"commit": "abc", "passed": True, "consumers": [item]}
    monkeypatch.setattr(consumer_proof, "run_proof", lambda *_args, **_kwargs: shown)
    assert cli.main(["consumer-proof"]) == 0
    assert (
        "pass: app: its pre-commit hook refused, so a manual step was needed: rm guides/old.md; "
        "git add -A guides; it removed guides/old.md\n"
    ) in capsys.readouterr().out


def test_a_refusal_with_no_declared_manual_step_fails_the_proof(tmp_path: Path) -> None:
    item = _throwaway_proof(tmp_path, _refusing(), '[["true"]]', OLD)

    assert item["passed"] is False
    assert _steps(item) == FIRST
    assert consumer_proof.reason(item).startswith("step pre-commit exited")


SUMMARY = "summary: (done in 0.50 seconds)"
ONCE = "test -e ../once || { touch ../once; "


@pytest.mark.parametrize(
    "hook",
    [
        f"{ONCE}echo 'network is down'; exit 1; }}",
        f"{ONCE}echo '{SUMMARY}'; echo '🥊 bundle (0.71 seconds)'; exit 1; }}",
        f"{ONCE}echo '{REFUSAL}'; exit 1; }}",
        _refusing(others="🥊 lint (0.10 seconds)"),
        _refusing(others="🥊 lint: exit status 2"),
        _refusing(others="lint did not start"),
    ],
    ids=[
        "other-reason",
        "same-command-other-reason",
        "no-summary",
        "second-failure",
        "second-failure-with-its-status",
        "unknown-summary-line",
    ],
)
def test_any_other_first_failure_gets_no_second_run(tmp_path: Path, hook: str) -> None:
    item = _throwaway_proof(tmp_path, hook, '[["true"]]' + _by_hand(), OLD)

    assert item["passed"] is False
    assert _steps(item) == FIRST
    assert consumer_proof.reason(item).startswith("step pre-commit exited")


@pytest.mark.parametrize(
    "first",
    ["echo new > kit.txt; echo changed > guides/kept.md", "echo new > added.txt", "rm bundled.txt"],
    ids=["changed", "new", "deleted"],
)
def test_a_first_run_that_leaves_a_file_unstaged_gets_no_second_run(
    tmp_path: Path, first: str
) -> None:
    item = _throwaway_proof(tmp_path, _refusing(first=first), '[["true"]]' + _by_hand(), OLD)

    assert item["passed"] is False
    assert "hook-repair" not in _steps(item)
    assert consumer_proof.reason(item) == "step unstaged exited 1"


@pytest.mark.parametrize(
    "by_hand",
    [
        _by_hand('["rm", "guides/old.md", "guides/kept.md"]'),
        _by_hand(removed='["guides/old.md", "guides/kept.md"]'),
        _by_hand('["mv", "guides/kept.md", "guides/old.md"]'),
    ],
    ids=["one-more", "one-less", "another-file"],
)
def test_a_removed_file_that_the_list_does_not_name_fails_the_proof(
    tmp_path: Path, by_hand: str
) -> None:
    item = _throwaway_proof(tmp_path, _refusing(), '[["true"]]' + by_hand, OLD)

    assert item["passed"] is False
    assert _steps(item) == [*FIRST, *AGAIN[:-1]]


def test_a_second_refusal_fails_the_proof_before_its_ci(tmp_path: Path) -> None:
    item = _throwaway_proof(tmp_path, _refusing(later="exit 4"), '[["true"]]' + _by_hand(), OLD)

    assert item["passed"] is False
    assert _steps(item) == [*FIRST, *AGAIN]
    assert consumer_proof.reason(item).startswith("step pre-commit exited")


def test_a_manual_step_that_fails_stops_the_proof_before_the_second_hook(tmp_path: Path) -> None:
    item = _throwaway_proof(tmp_path, _refusing(), '[["true"]]' + _by_hand('["false"]'), OLD)

    assert item["passed"] is False
    assert _steps(item) == [*FIRST, *CHECKED, "removed", "hook-repair"]
    assert consumer_proof.reason(item) == "step hook-repair exited 1"


def test_the_manual_step_stages_nothing_outside_its_folder(tmp_path: Path) -> None:
    stray = '["mv", "guides/old.md", "stray.txt"]'

    item = _throwaway_proof(tmp_path, _refusing(), '[["true"]]' + _by_hand(stray), OLD)

    assert item["passed"] is False
    assert _steps(item)[: len(FIRST + AGAIN)] == [*FIRST, *AGAIN]
    assert consumer_proof.reason(item) == "step unstaged exited 1"


def test_a_manual_step_does_not_run_after_a_hook_that_passes(tmp_path: Path) -> None:
    item = _throwaway_proof(tmp_path, REFRESH, SAME + _by_hand(), OLD)

    assert item["passed"] is True
    assert _steps(item) == [*FIRST, *CHECKED, "ci"]
    assert consumer_proof.reason(item) == ""


def test_a_ci_failure_after_a_manual_step_fails_the_proof(tmp_path: Path) -> None:
    ci = '[["true"], ["false"], ["true"]]'

    item = _throwaway_proof(tmp_path, _refusing(), ci + _by_hand(), OLD)

    assert item["passed"] is False
    assert _steps(item)[-2:] == ["ci", "ci"]
    assert consumer_proof.reason(item) == "step ci exited 1"


def test_both_hook_runs_of_a_vault_consumer_get_the_same_environment(tmp_path: Path) -> None:
    tracker = _tracker(VAULT)
    seen = "env | grep -v -e '^_=' -e '^GIT_INDEX' | sort | git hash-object --stdin >> ../seen"
    hook = f"{seen}\n{SCAN} || exit 7\n{_refusing()}"

    item = _throwaway_proof(tmp_path, hook, '[["true"]]' + _by_hand(), {**OLD, **tracker})

    clone = tmp_path / "work" / "app"
    first, second = (tmp_path / "work" / "seen").read_text(encoding="utf-8").split()
    assert item["passed"] is True, _log(item)
    assert first == second
    steps = ["install", "vault", "vault", *FIRST[1:], *AGAIN, "restore", *CHECKED, "ci"]
    assert _steps(item) == steps
    assert {name: (clone / name).read_text(encoding="utf-8") for name in tracker} == tracker
    assert "example.invalid" not in _log(item)


CAPTURED = """checks passed: 2/2 in 0.72s
┃  cli-tools-bundle
cli-tools bundle: the new pin removes terminal_setup/templates/cli-tools/references/sd.md
cli-tools bundle: the commit hook cannot remove files, so nothing was written; run it by hand
\x1b[38;2;56;56;56m  ────────────────────────────────────\x1b[m
summary: (done in 6.53 seconds)
✔️ basicly-dispatch (5.82 seconds)
🥊 cli-tools-bundle (0.71 seconds)
"""


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("", "", True),
        ("✔️ basicly-dispatch", "🥊 basicly-dispatch", False),
        ("🥊 cli-tools-bundle", "✔️ cli-tools-bundle", False),
        ("🥊 cli-tools-bundle", "🥊 cli-tools-bundle-2", False),
        ("nothing was written", "something was written", False),
        ("summary: (done in 6.53 seconds)\n", "", False),
    ],
)
def test_the_real_refusal_of_terminal_is_recognised_and_no_other(
    old: str, new: str, expected: bool
) -> None:
    (terminal,) = proof_consumers.select(proof_consumers.consumers(ROOT), ("terminal",))
    assert terminal.hook_repair is not None

    output = CAPTURED.replace(old, new) if old else CAPTURED

    assert consumer_proof_hook.wanted(terminal.hook_repair, output) is expected

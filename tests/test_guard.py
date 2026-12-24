from __future__ import annotations

import ast
import contextlib
import importlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / ".basicly" / "core" / "hooks"
GUARD = HOOKS / "guard.py"
NOT_IN_GUARD = frozenset({"headroom-guard"})
CANNOT_BLOCK = frozenset({
    "token-redaction",
    "tier-injection",
    "tool-usage",
    "step-nudge",
    "step-record",
})
QUOTED_REFUSALS = ('py"te"st', "p\\ytest -q", "left'hook' run", 'g"it" reset --hard')


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load("basicly_guard_under_test", GUARD)
redaction = importlib.import_module("guard_redaction")
MANIFEST = yaml.safe_load((HOOKS / "hooks.yaml").read_text(encoding="utf-8"))["hooks"]
CLAUDE = {entry["id"]: entry for entry in MANIFEST if entry.get("manager") == "claude"}


def _fixtures(check_id: str) -> list[dict]:
    return json.loads((HOOKS / "fixtures" / f"{check_id}.json").read_text(encoding="utf-8"))


def _bash(command: str) -> dict:
    return {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": "."}


def _token_payload() -> dict:
    token = "gh" + "o_" + "Ab3" * 10
    response = {"stdout": f"token {token}\n", "stderr": token, "interrupted": False}
    return {**_bash("gh auth token"), "tool_response": response}


def _run(argv: list[str], payload: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-X", "utf8", *argv],
        input=payload if isinstance(payload, str) else json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        check=False,
        timeout=300,
    )


def _refuses(check_id: str, payload: dict) -> bool:
    check = next(check for check in guard.PRE_CHECKS if check.check_id == check_id)
    with contextlib.chdir(ROOT):
        return guard.evaluate((check,), payload).code == 2


PRE_CASES = [
    pytest.param(check.check_id, fixture, id=f"{check.check_id}: {fixture['name']}")
    for check in guard.PRE_CHECKS
    for fixture in _fixtures(check.check_id)
]
EVERY_PAYLOAD = [
    fixture["payload"]
    for check in guard.PRE_CHECKS + guard.POST_CHECKS
    for fixture in _fixtures(check.check_id)
]
EXTRA_PAYLOADS = [
    *(_bash(command) for command in (*QUOTED_REFUSALS, "ls -la", "make all", "echo done")),
    {"tool_name": "Edit", "tool_input": {"file_path": "notes.txt"}, "cwd": "."},
    {"tool_name": "Write", "tool_input": {"file_path": ".env.local", "content": ""}, "cwd": "."},
]


def test_guard_modules_import_only_stdlib_and_each_other() -> None:
    modules = sorted(HOOKS.glob("guard*.py"))
    own = {path.stem for path in modules}
    for path in modules:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported = {
            alias.name.split(".")[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        }
        imported |= {
            node.module.split(".")[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module and node.module != "__future__"
        }
        assert imported, path.name
        assert imported <= sys.stdlib_module_names | own, path.name
    assert {"guard", "guard_shell"} <= own


def _claude_table(stage: str) -> list[tuple[str, tuple[str, ...]]]:
    return [
        (name, tuple(entry["matcher"].split("|")) if entry.get("matcher") else ("",))
        for name, entry in CLAUDE.items()
        if entry["stage"] == stage and name not in NOT_IN_GUARD
    ]


def _with_default(table: list[tuple[str, tuple[str, ...]]]) -> list[tuple[str, tuple[str, ...]]]:
    return [(name, guard.DEFAULT_WRITE_TOOLS if tools == ("",) else tools) for name, tools in table]


def test_table_matches_the_claude_entries_of_hooks_yaml() -> None:
    pre = [(check.check_id, check.tools) for check in guard.PRE_CHECKS]
    post = [(check.check_id, check.tools) for check in guard.POST_CHECKS]

    assert pre == _with_default(_claude_table("pretooluse"))
    assert post == _with_default(_claude_table("posttooluse"))


def test_table_default_tools_are_the_runtime_default_for_an_empty_matcher() -> None:
    runtime = _load("basicly_runtime_under_test", HOOKS / "lefthook-runtime.py")
    spec = {"manager": "claude", "stage": "pretooluse", "matcher": ""}
    tools = ("Edit", "Write", "NotebookEdit", "MultiEdit", "Bash", "Read", "Grep", "Agent", "")

    for tool in tools:
        expected = runtime.matches(spec, {"tool_name": tool})
        assert (tool in guard.DEFAULT_WRITE_TOOLS) == expected, tool


MACHINE_PATH = re.compile(r"(?<![\w.])/(?:tmp|home|Users|var/folders)/")


def test_hook_fixtures_carry_no_posix_home_or_temp_path() -> None:
    found = [
        f"{path.name}:{number}"
        for path in sorted((HOOKS / "fixtures").glob("*.json"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if MACHINE_PATH.search(line)
    ]
    assert found == []


def test_table_every_check_has_block_and_allow_fixtures() -> None:
    for check in guard.PRE_CHECKS + guard.POST_CHECKS:
        expects = {fixture["expect"] for fixture in _fixtures(check.check_id)}
        assert "allow" in expects, check.check_id
        assert ("block" in expects) != (check.check_id in CANNOT_BLOCK), check.check_id
    commands = {
        fixture["payload"]["tool_input"]["command"] for fixture in _fixtures("local-test-guard")
    }
    assert {"python -m pytest", "uv run pytest", "cd x && pytest"} <= commands


@pytest.mark.parametrize(("check_id", "fixture"), PRE_CASES)
def test_each_fixture_gets_its_expected_answer_from_its_check(check_id: str, fixture: dict) -> None:
    assert _refuses(check_id, fixture["payload"]) == (fixture["expect"] == "block")


def test_parity_of_a_payload_two_checks_refuse() -> None:
    payload = _bash("rg -rn foo src | head -3 && echo ok")

    done = _run([str(GUARD), "claude", "pre"], payload)

    assert [check.check_id for check in guard.PRE_CHECKS if _refuses(check.check_id, payload)] == [
        "pipe-status-guard",
        "rg-replace-guard",
    ]
    assert done.returncode == 2
    assert done.stderr.index("pipe-status-guard:") < done.stderr.index("rg-replace-guard:")


@pytest.mark.parametrize(
    "command",
    [
        pytest.param(
            "uv run pytest tests/test_cli.py -q",
            marks=pytest.mark.live_ledger,
            id="an unchanged file asks the ledger for planned files",
        ),
        pytest.param(
            "uv run pytest tests/test_guard.py -q",
            marks=pytest.mark.live_ledger,
            id="this test file asks the ledger once it is unchanged",
        ),
        pytest.param(
            "cd tests && uv run pytest test_guard.py -q",
            marks=pytest.mark.live_ledger,
            id="a relative name from a subfolder asks the ledger once it is unchanged",
        ),
    ],
)
def test_parity_of_local_test_over_one_named_file(command: str) -> None:
    rules = importlib.import_module("guard_tests")
    cwd = rules.lt_directory(command, ROOT)
    changed = rules.remembered(lambda: rules.lt_changed_files(cwd))
    found = rules.lt_refusal(
        command,
        changed,
        lambda: rules.lt_planned_files(cwd),
        lambda path: rules.module_test(cwd, path, changed() or frozenset()),
        lambda path: (cwd / path).is_file(),
    )

    done = _run([str(GUARD), "claude", "pre"], _bash(command))

    assert done.stdout == ""
    assert done.returncode == (2 if found else 0), done.stderr
    if found:
        assert f"local-test-guard: refusing {found}" in done.stderr


@pytest.mark.parametrize(
    ("stamp_format", "minutes", "with_basicly"),
    [
        ("%Y-%m-%dT%H:%MZ", 0, True),
        ("%Y-%m-%dT%H:%M:%SZ", 0, True),
        ("%Y-%m-%dT%H:%M:%SZ", 0, False),
        ("%Y-%m-%dT%H:%MZ", 10, True),
    ],
)
def test_parity_of_discard_approval_stamps(
    stamp_format: str, minutes: int, with_basicly: bool, tmp_path: Path
) -> None:
    if with_basicly:
        (tmp_path / ".basicly").mkdir()
    stamp = (datetime.now(UTC) + timedelta(minutes=minutes)).strftime(stamp_format)
    payload = {**_bash(f"BASICLY_APPROVAL=basicly-abc@{stamp} git stash"), "cwd": str(tmp_path)}

    done = _run([str(GUARD), "claude", "pre"], payload)

    code = done.returncode
    approvals = tmp_path / ".basicly" / "usage" / "approvals.jsonl"
    logged = approvals.read_text(encoding="utf-8").splitlines() if approvals.exists() else []
    assert len(logged) == (1 if code == 0 else 0)
    assert code == (0 if with_basicly and minutes == 0 else 2)


@pytest.mark.parametrize("payload", ["not json", "[1, 2]", "null"])
def test_parity_of_a_payload_that_is_not_an_object(payload: str) -> None:
    for argv in (["claude", "pre"], ["claude", "post"]):
        done = _run([str(GUARD), *argv], payload)
        assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


POST_PAYLOADS = [
    *(
        pytest.param(fixture["payload"], id=fixture["name"])
        for fixture in _fixtures("token-redaction")
    ),
    pytest.param(_token_payload(), id="a generated token"),
]


@pytest.mark.parametrize("payload", POST_PAYLOADS)
def test_parity_of_guard_post_with_token_redaction(payload: dict) -> None:
    old = _run([str(HOOKS / "token-redaction.py")], payload)

    done = _run([str(GUARD), "claude", "post"], payload)

    assert (done.returncode, done.stdout, done.stderr) == (old.returncode, old.stdout, old.stderr)


def test_parity_of_guard_post_redacts_a_generated_token() -> None:
    done = _run([str(GUARD), "claude", "post"], _token_payload())

    redacted = json.loads(done.stdout)["hookSpecificOutput"]["updatedToolOutput"]
    assert redacted["stderr"] == redaction.TR_MARK
    assert redacted["stdout"] == f"token {redaction.TR_MARK}\n"


def test_parity_of_the_token_pattern_with_secret_scan() -> None:
    scan = _load("basicly_secret_scan_under_test", HOOKS / "secret-scan.py")

    assert dict(scan._RULES)["github-token"].pattern == redaction.TR_PATTERN.pattern


LAZY = [check for check in guard.PRE_CHECKS if check.could_fire is not None]


@pytest.mark.parametrize("check", LAZY, ids=[check.check_id for check in LAZY])
def test_lazy_text_test_skips_only_what_its_check_allows(check: Any) -> None:
    payloads = [
        payload
        for payload in EVERY_PAYLOAD + EXTRA_PAYLOADS
        if str(payload.get("tool_name")) in check.tools
    ]
    skipped = [payload for payload in payloads if not check.could_fire(payload)]

    assert skipped
    for payload in skipped:
        assert check.run(payload) is None, payload


@pytest.mark.parametrize("command", QUOTED_REFUSALS)
def test_lazy_text_test_sees_through_quotes_the_shell_removes(command: str) -> None:
    payload = _bash(command)
    refusing = [check for check in LAZY if _refuses(check.check_id, payload)]

    assert refusing
    assert all(check.could_fire(payload) for check in refusing)


def _bench(*options: str) -> subprocess.CompletedProcess[str]:
    return _run([str(GUARD), "--bench", "--runs", "2", *options], "")


def test_bench_fails_when_the_non_firing_limit_is_zero() -> None:
    done = _bench("--limit-ms", "0", "--firing-limit-ms", "100000")

    assert done.returncode == 1
    assert "non-firing p95" in done.stdout


def test_bench_fails_when_the_firing_limit_is_zero() -> None:
    done = _bench("--limit-ms", "100000", "--firing-limit-ms", "0")

    assert done.returncode == 1
    assert " firing p95" in done.stdout


def test_bench_prints_the_gate_note_and_a_line_per_check() -> None:
    lines = _bench().stdout.splitlines()

    assert lines[0].startswith("bench: gated per fixture:")
    for check in guard.PRE_CHECKS + guard.POST_CHECKS:
        assert any(line.startswith(f"{check.check_id}: non-firing p50") for line in lines), check


CRASH_CASES = [
    pytest.param(table, check.check_id, id=check.check_id)
    for table in ("PRE_CHECKS", "POST_CHECKS")
    for check in getattr(guard, table)
]


def _spy(check: Any) -> Any:
    name = check.check_id
    return check._replace(
        run=lambda _payload: guard.Outcome(2, "", f"{name} ran\n"), could_fire=None
    )


def _explode(_payload: dict) -> None:
    raise RuntimeError("boom")


@pytest.mark.parametrize(("table", "check_id"), CRASH_CASES)
def test_crash_of_a_check_is_reported_logged_and_later_checks_still_run(
    table: str,
    check_id: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    checks = getattr(guard, table)
    index = [check.check_id for check in checks].index(check_id)
    tool = checks[index].tools[0]
    later = [check for check in checks[index + 1 :] if tool in check.tools]
    crashed = checks[index]._replace(run=_explode, could_fire=None)
    patched = (*checks[:index], crashed, *(_spy(check) for check in checks[index + 1 :]))
    log = tmp_path / "guard-failures.log"
    payload = {"tool_name": tool, "tool_input": {"command": "true", "file_path": "README.md"}}
    monkeypatch.setattr(guard, table, patched)
    monkeypatch.setattr(guard, "failure_log", lambda _payload: log)
    monkeypatch.setattr(guard, "read_payload", lambda: payload)

    code = guard.main(["claude", "pre" if table == "PRE_CHECKS" else "post"])

    expected = f"guard: {check_id} failed: RuntimeError\n"
    refuses = table == "PRE_CHECKS" and tool == "Bash"
    advice = sys.modules["guard_budget"].ADVICE if refuses and not later else ""
    ran = "".join(f"{c.check_id} ran\n" for c in later)
    assert capsys.readouterr().err == expected + ran + advice
    assert code == (2 if later or refuses else 0)
    stamp, name, kind = log.read_text(encoding="utf-8").splitlines()[0].split(" ")
    assert (name, kind) == (check_id, "RuntimeError")
    assert datetime.fromisoformat(stamp).tzinfo is not None


def test_crash_keeps_a_real_refusal_of_a_later_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    index = [check.check_id for check in guard.PRE_CHECKS].index("pipe-status-guard")
    checks = list(guard.PRE_CHECKS)
    checks[index] = checks[index]._replace(run=_explode)
    monkeypatch.setattr(guard, "failure_log", lambda _payload: tmp_path / "log")

    code, _out, err = guard.evaluate(tuple(checks), _bash("rg -rn foo src | head -3 && echo ok"))

    assert code == 2
    assert err.startswith(
        "guard: pipe-status-guard failed: RuntimeError\nrg-replace-guard: refusing"
    )


def test_crash_of_an_unnamed_type_refuses_the_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def divide(_payload: dict) -> None:
        raise ZeroDivisionError

    loop = next(check for check in guard.PRE_CHECKS if check.check_id == "unsplit-loop-guard")
    checks = (loop._replace(run=divide),)

    monkeypatch.setattr(guard, "failure_log", lambda _payload: tmp_path / "log")

    done = guard.evaluate(checks, _bash("true"))

    assert done.code == 2
    assert done.err.startswith("guard: unsplit-loop-guard failed: Zero")


def test_crash_log_write_failure_never_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocker = tmp_path / "a-file"
    blocker.write_text("", encoding="utf-8")
    monkeypatch.setattr(guard, "failure_log", lambda _payload: blocker / "usage" / "log")

    guard.record_failure({}, "pipe-status-guard", RuntimeError("boom"))

    assert blocker.read_text(encoding="utf-8") == ""


def test_crash_log_sits_in_the_usage_folder_of_the_repository(tmp_path: Path) -> None:
    expected = ROOT / ".basicly" / "usage" / "guard-failures.log"

    assert guard.failure_log({"cwd": str(ROOT / "src")}) == expected
    assert guard.failure_log({"cwd": str(tmp_path)}) == expected
    assert re.search(r"usage", str(guard.FAILURE_LOG))

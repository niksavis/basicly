from __future__ import annotations

import importlib.util
import json
import os
import subprocess  # nosec B404
import sys
from pathlib import Path
from typing import Any

import pytest

HOOKS = Path(__file__).resolve().parents[2] / ".basicly" / "core" / "hooks"

REFUSED = [
    "uv run pytest",
    "uv run pytest -q",
    "pytest tests -q",
    "uv run pytest tests/test_git_hooks -q -n 4",
    "uv run pytest tests/test_a.py tests/test_b.py -q",
    "cd lane && uv run pytest -x",
    "npm test",
    "npm run test",
    "pnpm test",
    "uv run basicly verify --mode full",
    "basicly verify --mode=full --ci",
    "uv run basicly consumer-proof --record x-1",
    "python -m pytest -q",
    "uv run pytest tests 2>&1",
    "uv run pytest -q > out.txt",
    "uv run pytest tests/test_a.py tests/test_b.py -q 2>/dev/null",
    "taskset -c 16-31 uv run pytest -q",
    "taskset --cpu-list=0-15 uv run pytest tests -q",
    "taskset 0xff pytest",
    "nice taskset -c 0-3 pytest",
    "timeout 600 taskset -c 0-15 uv run pytest -q",
    "uv run taskset -c 0-3 pytest tests",
    "env A=1 taskset -c 0-3 nice pytest -q",
    "taskset -c -a 0-3 uv run pytest -q",
    "taskset -a -c 0-3 taskset 0xff pytest tests",
]

ALLOWED = [
    "uv run pytest tests/test_a.py -q",
    "uv run pytest tests/test_a.py::test_one -q",
    "uv run pytest -k name tests/test_a.py",
    "uv run pytest tests/test_delivery_pr.py -q -p no:randomly 2>&1",
    "uv run pytest tests/test_a.py -q > out.txt 2>&1",
    "uv run pytest tests/test_a.py -q 2> err.txt",
    "uv run pytest tests/test_a.py -q &>out.txt",
    "uv run pytest tests/test_a.py -q >>out.txt",
    "npm test -- src/a.test.ts",
    "uv run basicly verify --mode staged --affected",
    "rg -n pytest docs",
    "echo 'npm test' > note.txt",
    "git commit -m 'run pytest later'",
    "taskset -c 16-31 uv run pytest tests/test_a.py -q",
    "nice taskset -c 0-3 uv run pytest tests/test_a.py -q",
    "taskset -c -a 0-3 uv run pytest tests/test_a.py -q",
]


def _rule() -> Any:
    sys.path.insert(0, str(HOOKS))
    spec = importlib.util.spec_from_file_location("local_runs_rule", HOOKS / "local_runs.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("command", REFUSED)
def test_a_local_test_set_is_refused_by_name(command: str) -> None:
    assert _rule().refusal(command) is not None


@pytest.mark.parametrize("command", ALLOWED)
def test_one_test_file_and_the_staged_checks_pass(command: str) -> None:
    assert _rule().refusal(command) is None


def test_several_test_files_pass_only_when_git_shows_each_as_changed() -> None:
    command = "uv run pytest tests/test_a.py tests/test_b.py -q"
    rule = _rule()

    assert rule.refusal(command, frozenset({"tests/test_a.py", "tests/test_b.py"})) is None
    assert "1 of them unchanged" in str(rule.refusal(command, frozenset({"tests/test_a.py"})))


def _hook(payload: dict[str, Any]) -> subprocess.CompletedProcess[str]:
    agent = "copilot" if "toolName" in payload else "claude"
    agent = "codex" if "hook_event_name" in payload else agent
    return subprocess.run(  # nosec B603
        [sys.executable, str(HOOKS / "guard.py"), agent, "pre"],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_the_hook_blocks_a_bash_call_and_prints_the_allowed_command(tmp_path: Path) -> None:
    payload = {
        "tool_name": "Bash",
        "tool_input": {"command": "uv run pytest"},
        "cwd": str(tmp_path),
    }

    done = _hook(payload)

    assert done.returncode == 2
    assert "pytest with no test file runs the whole suite" in done.stderr
    assert "uv run basicly verify --mode staged --affected" in done.stderr


def test_one_unchanged_test_file_is_refused_unless_changed_or_planned() -> None:
    command = "uv run pytest tests/test_a.py -q"
    rule = _rule()

    assert "the unchanged test file tests/test_a.py" in str(rule.refusal(command, frozenset()))
    assert rule.refusal(command, frozenset({"tests/test_a.py"})) is None
    assert rule.refusal(command, frozenset(), lambda: frozenset({"tests/test_a.py"})) is None


def _git(root: Path, *args: str) -> None:
    subprocess.run(  # nosec B603 B607
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=root,
        check=True,
        capture_output=True,
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
    )


def test_changed_files_hold_the_branch_diff_and_the_staged_files(tmp_path: Path) -> None:
    for name in ("test_old.py", "test_branch.py", "test_staged.py"):
        (tmp_path / "tests").mkdir(exist_ok=True)
        (tmp_path / "tests" / name).write_text("x = 1\n", encoding="utf-8")
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "base")
    _git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
    (tmp_path / "tests" / "test_branch.py").write_text("x = 2\n", encoding="utf-8")
    _git(tmp_path, "commit", "-q", "-am", "branch")
    (tmp_path / "tests" / "test_staged.py").write_text("x = 3\n", encoding="utf-8")
    _git(tmp_path, "add", "tests/test_staged.py")

    changed = _rule().changed_files(tmp_path)

    assert changed == frozenset({"tests/test_branch.py", "tests/test_staged.py"})


def test_a_planned_review_command_names_its_test_file() -> None:
    review = json.dumps({
        "checks": [{"command": ["uv", "run", "pytest", "tests/test_a.py::test_one", "-q"]}]
    })

    assert _rule()._planned_commands(review) == ["tests/test_a.py"]


def test_a_codex_shell_call_is_refused_with_the_claude_text(tmp_path: Path) -> None:
    done = _hook({
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": "uv run pytest"},
        "cwd": str(tmp_path),
    })

    assert done.returncode == 2
    assert "pytest with no test file runs the whole suite" in done.stderr


@pytest.mark.parametrize(
    "arguments", [{"command": "uv run pytest -q"}, json.dumps({"command": "uv run pytest -q"})]
)
def test_a_copilot_shell_call_is_denied_with_the_same_reason(
    tmp_path: Path, arguments: object
) -> None:
    done = _hook({"toolName": "bash", "toolArgs": arguments, "cwd": str(tmp_path)})
    decision = json.loads(done.stdout)

    assert done.returncode == 0
    assert decision["permissionDecision"] == "deny"
    assert "pytest with no test file runs the whole suite" in decision["permissionDecisionReason"]


def test_a_copilot_call_of_another_tool_passes(tmp_path: Path) -> None:
    done = _hook({
        "toolName": "edit",
        "toolArgs": {"command": "uv run pytest"},
        "cwd": str(tmp_path),
    })

    assert done.returncode == 0
    assert done.stdout == ""


def test_a_leading_cd_makes_the_guard_read_that_checkout(tmp_path: Path) -> None:
    lane = tmp_path / "lane"
    (lane / "tests").mkdir(parents=True)
    _git(lane, "init", "-q", "-b", "main")
    (lane / "tests" / "test_new.py").write_text("x = 1\n", encoding="utf-8")
    command = f"cd {lane} && uv run pytest tests/test_new.py -q"

    done = _hook({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(tmp_path)})

    assert done.returncode == 0, done.stderr


def _kit(file_name: str) -> Any:
    kit = HOOKS.parent / "kit" / "tracker"
    sys.path.insert(0, str(kit))
    name = f"guard_kit_{file_name.removesuffix('.py')}"
    spec = importlib.util.spec_from_file_location(name, kit / file_name)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_real_tracker_list_takes_every_held_status_and_keeps_the_review_field() -> None:
    held = _rule().HELD_STATUSES
    statuses = [part for status in held for part in ("--status", status)]

    parsed = _kit("arguments.py").parser().parse_args(["list", "ledger", *statuses])
    review = next(field for field in _kit("fields.py").TABLE if field.name == "process_review")

    assert parsed.status == list(held)
    assert parsed.summary is False
    assert review.prose is False


def test_a_held_open_record_plans_its_checks_after_its_lane_merged(tmp_path: Path) -> None:
    held = {
        "checks": [{"command": ["uv", "run", "pytest", "tests/test_goal.py", "-q", "-k", "name"]}]
    }
    other = {"checks": [{"command": ["uv", "run", "pytest", "tests/test_other.py"]}]}
    records = [
        {
            "record": "x-1",
            "status": "open",
            "fields": {"assignee": "ann", "process_review": json.dumps(held)},
        },
        {
            "record": "x-2",
            "status": "open",
            "fields": {"assignee": "bob", "process_review": json.dumps(other)},
        },
    ]
    cli = tmp_path / ".basicly" / "core" / "kit" / "tracker" / "cli.py"
    cli.parent.mkdir(parents=True)
    cli.write_text(
        "import json, sys\n"
        f"records = {records!r}\n"
        "wanted = [sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == '--status']\n"
        "shown = [r for r in records if r['status'] in wanted]\n"
        "print(json.dumps({'records': shown}))\n",
        encoding="utf-8",
    )
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "basicly.holder", "ann")
    rule = _rule()

    planned = rule.planned_files(tmp_path)

    assert planned == frozenset({"tests/test_goal.py"})
    command = "uv run pytest tests/test_goal.py -q -k name"
    assert rule.refusal(command, frozenset(), lambda: planned) is None


def test_the_test_file_of_a_changed_module_passes_by_name_or_import(tmp_path: Path) -> None:
    rule = _rule()
    related_rule = importlib.import_module("guard_related")
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_kit_scheduler.py").write_text("x = 1\n", encoding="utf-8")
    (tests / "test_board.py").write_text("from basicly import cli, scheduler\n", encoding="utf-8")
    (tests / "test_other.py").write_text("from basicly import cli\n", encoding="utf-8")
    changed = frozenset({"src/basicly/scheduler.py"})

    def related(path: str) -> bool:
        return bool(related_rule.module_test(tmp_path, path, changed))

    assert related("tests/test_kit_scheduler.py")
    assert related("tests/test_board.py")
    assert not related("tests/test_other.py")
    command = "uv run pytest tests/test_kit_scheduler.py tests/test_board.py -q"
    assert rule.refusal(command, changed, related=related) is None
    refused = str(rule.refusal("uv run pytest tests/test_other.py -q", changed, related=related))
    assert "the unchanged test file tests/test_other.py" in refused


def test_several_files_pass_when_each_is_changed_planned_or_of_a_changed_module() -> None:
    rule = _rule()
    command = "uv run pytest tests/test_a.py tests/test_b.py tests/test_c.py -q"
    changed = frozenset({"tests/test_a.py", "src/c.py"})

    def planned() -> frozenset[str]:
        return frozenset({"tests/test_b.py"})

    def related(path: str) -> bool:
        return path == "tests/test_c.py"

    assert rule.refusal(command, changed, planned, related) is None
    assert "1 of them unchanged" in str(rule.refusal(command, changed, planned))
    assert rule.refusal("uv run pytest -q", changed, planned, related) is not None


def test_a_quoted_name_a_short_stem_or_a_generic_stem_relates_no_test(tmp_path: Path) -> None:
    _rule()
    related_rule = importlib.import_module("guard_related")
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_loader.py").write_text('load("scheduler.py")\n', encoding="utf-8")
    (tests / "test_cli.py").write_text("from basicly import cli\n", encoding="utf-8")
    (tests / "test_ids.py").write_text("import ids\n", encoding="utf-8")
    changed = frozenset({"src/scheduler.py", "src/basicly/cli.py", "src/ids.py"})

    for name in ("test_loader.py", "test_cli.py", "test_ids.py"):
        assert not related_rule.module_test(tmp_path, f"tests/{name}", changed), name


def test_more_than_five_tests_of_changed_modules_in_one_run_are_refused() -> None:
    rule = _rule()
    files = [f"tests/test_{index}.py" for index in range(6)]

    def related(path: str) -> bool:
        return path in files

    refused = str(rule.refusal("uv run pytest " + " ".join(files), frozenset(), None, related))
    assert "at most 5" in refused
    assert rule.refusal("uv run pytest " + " ".join(files[:5]), frozenset(), None, related) is None


def test_a_missing_test_file_is_refused_before_the_planned_files_are_read() -> None:
    rule = _rule()
    asked: list[bool] = []

    def planned() -> frozenset[str]:
        asked.append(True)
        return frozenset({"tests/test_gone.py"})

    def present(path: str) -> bool:
        return path != "tests/test_gone.py"

    refused = rule.refusal(
        "uv run pytest tests/test_gone.py -q", frozenset(), planned, None, present
    )

    assert "missing test file tests/test_gone.py" in str(refused)
    assert asked == []

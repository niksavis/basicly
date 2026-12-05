from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from tests.git_checks_harness import (
    FROZEN_CONFIG,
    HOOKS,
    ROOT,
    clean_env,
    commit_all,
    git_checks,
    hook_module,
    repository,
    stage_file,
)
from tests.git_checks_harness import spec as make_spec

specs_module = hook_module("git_checks_specs")
command_env = specs_module.command_env

GIT_STAGES = ("pre-commit", "commit-msg", "pre-push", "post-commit", "post-merge")
TRICKY = (
    "it's",
    'a "quoted" \\ value',
    "x" * 200 + " tail",
    "tab\there",
    "accent " + chr(0xE9) + chr(0x2028) + " line separator",
    "two  spaces  kept",
    "  edges  ",
    "colon: and # hash",
    "first\nsecond",
    "two\n\nbreaks",
    chr(7) + "bell",
    "",
    "true",
    "'",
    "a  " * 50,
)


def test_every_git_checks_module_imports_only_the_standard_library_or_a_sibling() -> None:
    modules = sorted((ROOT / HOOKS).glob("git_checks*.py"))
    siblings = {path.stem for path in (ROOT / HOOKS).glob("*.py")}
    foreign = {}
    for path in modules:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        }
        names |= {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module
        }
        tops = {name.partition(".")[0] for name in names}
        outside = tops - set(sys.stdlib_module_names) - siblings - {"__future__"}
        if outside:
            foreign[path.name] = sorted(outside)

    assert len(modules) >= 5
    assert foreign == {}


def test_the_self_test_exits_zero_on_this_checkout(tmp_path: Path) -> None:
    done = subprocess.run(
        [sys.executable, str(ROOT / HOOKS / "git_checks.py"), "pre-commit", "--self-test"],
        cwd=tmp_path,
        env=clean_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )

    assert done.returncode == 0, done.stderr
    assert "the pipeline probe passed" in done.stdout
    assert "refused a planted secret" in done.stdout


@pytest.mark.parametrize("stage", GIT_STAGES)
def test_the_stdlib_reader_matches_yaml_for_each_generated_git_stage(stage: str) -> None:
    text = FROZEN_CONFIG.read_text(encoding="utf-8")

    expected = yaml.safe_load(text)[stage]["commands"]["basicly-dispatch"]["env"]

    assert command_env(text, stage) == expected


@pytest.mark.parametrize("width", [20, 80])
@pytest.mark.parametrize("value", TRICKY)
def test_the_stdlib_reader_reads_back_every_value_safe_dump_writes(value: str, width: int) -> None:
    doc = {"pre-commit": {"commands": {"basicly-dispatch": {"env": {"K": value}}}}}

    dumped = yaml.safe_dump(doc, sort_keys=False, width=width)

    assert command_env(dumped, "pre-commit") == {"K": value}


def test_the_stdlib_reader_refuses_a_block_scalar_by_name() -> None:
    text = (
        "pre-commit:\n  commands:\n    basicly-dispatch:\n      env:\n        K: |\n          x\n"
    )

    with pytest.raises(specs_module.SpecError, match="cannot read"):
        command_env(text, "pre-commit")


def test_a_stage_with_no_configured_checks_exits_two_as_the_dispatcher_did_not_run(
    tmp_path: Path,
) -> None:
    repo = repository(tmp_path)

    done = git_checks(repo, "post-commit")

    assert done.returncode == 2
    assert "managed Git dispatcher did not run; run `basicly hooks-build`" in done.stderr


def test_checks_come_from_the_generated_config_when_no_spec_list_is_set(tmp_path: Path) -> None:
    repo = repository(tmp_path, config=True)
    stage_file(repo, "a.py", "x = 1\n")

    done = git_checks(repo, "pre-commit")

    assert done.returncode == 0, done.stderr
    assert "git identity OK" in done.stdout + done.stderr


def test_a_check_that_exits_with_text_prints_it_and_returns_one(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    stage_file(repo, "checks/says.py", "raise SystemExit('says no')\n")

    done = git_checks(repo, "pre-commit", [make_spec("says")])

    assert (done.returncode, done.stderr) == (1, "says no\n")


def test_a_check_that_crashes_prints_a_traceback_and_returns_one(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    stage_file(repo, "checks/crash.py", "raise ValueError('broken check')\n")
    stage_file(repo, "checks/after.py", "raise SystemExit(5)\n")

    done = git_checks(repo, "pre-commit", [make_spec("crash"), make_spec("after")])

    assert done.returncode == 1
    assert "Traceback" in done.stderr
    assert "ValueError: broken check" in done.stderr


def test_one_check_leaves_no_path_module_folder_or_variable_for_the_next(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    leak = (
        "import os, sys, types\n"
        "sys.path.append('leaked-path')\n"
        "sys.modules['leaked_module'] = types.ModuleType('leaked_module')\n"
        "os.environ['LEAKED'] = '1'\n"
        "os.chdir('checks')\n"
        "sys.stdout.reconfigure(errors='strict')\n"
    )
    probe = (
        "import os, sys\n"
        "from pathlib import Path\n"
        "clean = 'leaked-path' not in sys.path and 'leaked_module' not in sys.modules\n"
        "clean = clean and 'LEAKED' not in os.environ and Path('checks').is_dir()\n"
        "sys.exit(0 if clean else 9)\n"
    )
    stage_file(repo, "checks/leak.py", leak)
    stage_file(repo, "checks/probe.py", probe)

    done = git_checks(repo, "pre-commit", [make_spec("leak"), make_spec("probe")])

    assert done.returncode == 0, done.stderr


def test_a_check_cannot_import_a_module_that_only_the_working_tree_holds(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    stage_file(repo, "checks/imports.py", "import only_in_worktree\n")
    commit_all(repo, "chore: add a check")
    (repo / HOOKS / "only_in_worktree.py").write_text("", encoding="utf-8")
    stage_file(repo, "a.py", "x = 1\n")

    done = git_checks(repo, "pre-commit", [make_spec("imports")])

    assert done.returncode == 1
    assert "ModuleNotFoundError: No module named 'only_in_worktree'" in done.stderr


def test_the_self_test_fails_when_secret_scan_lets_a_planted_secret_through(
    tmp_path: Path,
) -> None:
    repo = repository(tmp_path)
    (repo / "checks").mkdir()
    (repo / "checks/secret-scan.py").write_text("raise SystemExit(0)\n", encoding="utf-8")

    done = git_checks(repo, ("pre-commit", "--self-test"), [make_spec("secret-scan")])

    assert done.returncode == 1
    assert "secret-scan let a planted secret through" in done.stderr


def test_the_self_test_fails_when_the_stage_has_no_secret_scan(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    (repo / "checks").mkdir()
    (repo / "checks/other.py").write_text("raise SystemExit(0)\n", encoding="utf-8")

    done = git_checks(repo, ("pre-commit", "--self-test"), [make_spec("other")])

    assert done.returncode == 1
    assert "hold no secret-scan check" in done.stderr

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tests.test_git_hooks.test_check_runner import (
    _git,
    _load_check_runner,
    _staged_text,
    _write_config,
)

_FORMATTER = """\
import sys

check = "--check" in sys.argv
unformatted = []
for path in [arg for arg in sys.argv[1:] if arg != "--check"]:
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    fixed = text.replace("  =  ", " = ")
    if fixed == text:
        continue
    unformatted.append(path)
    if not check:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(fixed)
sys.exit(1 if check and unformatted else 0)
"""


@pytest.fixture
def repo_with_formatter(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    formatter = repo / "fmt.py"
    formatter.write_text(_FORMATTER, encoding="utf-8")
    _write_config(
        repo,
        "[[verify.checks]]\n"
        'name = "fmt"\n'
        f'command = ["{Path(sys.executable).as_posix()}", "fmt.py", "--check"]\n'
        f'fix_command = ["{Path(sys.executable).as_posix()}", "fmt.py"]\n'
        'modes = ["fast"]\n'
        'staged_suffix = ".py"\n',
    )
    (repo / "mod.py").write_text("x  =  1\n", encoding="utf-8")
    _git(repo, "add", "mod.py")
    return repo


def test_apply_fixes_formats_and_restages_so_the_check_passes(
    repo_with_formatter: Path, capsys: pytest.CaptureFixture[str]
) -> None:

    module = _load_check_runner()

    module.apply_fixes(repo_with_formatter, "fast")

    assert (repo_with_formatter / "mod.py").read_text(encoding="utf-8") == "x = 1\n"
    assert _staged_text(repo_with_formatter, "mod.py") == "x = 1\n"
    assert "mod.py" in capsys.readouterr().out
    assert module.run_checks(repo_with_formatter, "fast") == 0


def test_apply_fixes_leaves_a_non_mechanical_failure_to_the_check(
    repo_with_formatter: Path,
) -> None:
    module = _load_check_runner()
    _write_config(
        repo_with_formatter,
        '[[verify.checks]]\nname = "lint"\ncommand = ["false"]\nmodes = ["fast"]\n',
    )

    module.apply_fixes(repo_with_formatter, "fast")

    assert (repo_with_formatter / "mod.py").read_text(encoding="utf-8") == "x  =  1\n"
    assert module.run_checks(repo_with_formatter, "fast") == 1


def test_apply_fixes_never_restages_a_partially_staged_file(repo_with_formatter: Path) -> None:

    module = _load_check_runner()
    (repo_with_formatter / "mod.py").write_text("x  =  1\nwork_in_progress\n", encoding="utf-8")

    module.apply_fixes(repo_with_formatter, "fast")

    assert _staged_text(repo_with_formatter, "mod.py") == "x  =  1\n"
    assert "work_in_progress" in (repo_with_formatter / "mod.py").read_text(encoding="utf-8")


def test_apply_fixes_skips_a_suffix_with_nothing_staged(repo_with_formatter: Path) -> None:
    module = _load_check_runner()
    _git(repo_with_formatter, "reset")
    (repo_with_formatter / "notes.md").write_text("hi\n", encoding="utf-8")
    _git(repo_with_formatter, "add", "notes.md")

    module.apply_fixes(repo_with_formatter, "fast")

    assert (repo_with_formatter / "mod.py").read_text(encoding="utf-8") == "x  =  1\n"


def test_apply_fixes_outside_a_repo_is_a_reported_noop(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    module = _load_check_runner()
    _write_config(
        tmp_path,
        '[[verify.checks]]\nname = "fmt"\ncommand = ["true"]\n'
        'fix_command = ["false"]\nmodes = ["fast"]\n',
    )

    module.apply_fixes(tmp_path, "fast")

    assert "cannot read the git index" in capsys.readouterr().err


def test_a_clean_tracked_generated_file_is_restaged_after_a_mechanical_fix(
    repo_with_formatter: Path,
) -> None:
    repo = repo_with_formatter
    generated = repo / "generated.txt"
    generated.write_text("stale")
    _git(repo, "add", "generated.txt")
    _git(
        repo,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "-m",
        "seed",
    )
    (repo / "mod.py").write_text("x  =  2\n")
    _git(repo, "add", "mod.py")
    script = repo / "generate.py"
    script.write_text('from pathlib import Path\nPath("generated.txt").write_text("fresh")\n')
    _write_config(
        repo,
        '[[verify.checks]]\nname="generate"\nmodes=["fast"]\n'
        f'command=["{Path(sys.executable).as_posix()}","generate.py"]\n'
        f'fix_command=["{Path(sys.executable).as_posix()}","generate.py"]\n',
    )
    _load_check_runner().apply_fixes(repo, "fast")
    assert generated.read_text() == "fresh"
    assert _staged_text(repo, "generated.txt") == "fresh"


_RECORDER = (
    "import sys, pathlib\npathlib.Path('fixer-args.txt').write_text(' '.join(sys.argv[1:]))\n"
)


def test_a_fixer_runs_only_for_the_staged_files_its_check_covers(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    _git(repo, "init", "-b", "main")
    (repo / "rec.py").write_text(_RECORDER, encoding="utf-8")
    python = Path(sys.executable).as_posix()
    _write_config(
        repo,
        "[[verify.checks]]\n"
        'name = "fmt"\n'
        f'command = ["{python}", "-c", "pass"]\n'
        f'fix_command = ["{python}", "rec.py", "--write"]\n'
        'modes = ["fast"]\n'
        'inputs = ["src/**"]\n'
        "fix_paths = true\n",
    )
    (repo / "README.md").write_text("docs\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    module = _load_check_runner()

    module.apply_fixes(repo, "fast")
    assert not (repo / "fixer-args.txt").exists()

    (repo / "src" / "a.py").write_text("a = 1\n", encoding="utf-8")
    _git(repo, "add", "src/a.py")
    module.apply_fixes(repo, "fast")
    assert (repo / "fixer-args.txt").read_text(encoding="utf-8") == "--write src/a.py"
    assert "auto-fix fmt: 1 staged file(s)" in capsys.readouterr().out


def test_a_fixer_with_inputs_gets_no_paths_unless_its_check_opts_in(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    _git(repo, "init", "-b", "main")
    (repo / "rec.py").write_text(_RECORDER, encoding="utf-8")
    python = Path(sys.executable).as_posix()
    _write_config(
        repo,
        "[[verify.checks]]\n"
        'name = "fmt"\n'
        f'command = ["{python}", "-c", "pass"]\n'
        f'fix_command = ["{python}", "rec.py", "--changed"]\n'
        'modes = ["fast"]\n'
        'inputs = ["src/**"]\n',
    )
    (repo / "src" / "a.py").write_text("a = 1\n", encoding="utf-8")
    _git(repo, "add", "src/a.py")

    assert _load_check_runner().apply_fixes(repo, "fast") == 0

    assert (repo / "fixer-args.txt").read_text(encoding="utf-8") == "--changed"


def test_a_fixer_that_exits_non_zero_fails_the_commit_and_names_the_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    python = Path(sys.executable).as_posix()
    _write_config(
        repo,
        "[[verify.checks]]\n"
        'name = "prettier-changed"\n'
        f'command = ["{python}", "-c", "pass"]\n'
        f'fix_command = ["{python}", "-c", "raise SystemExit(2)"]\n'
        'modes = ["fast"]\n',
    )
    (repo / "a.txt").write_text("a\n", encoding="utf-8")
    _git(repo, "add", "a.txt")
    hook = Path(__file__).resolve().parents[2] / ".basicly" / "core" / "hooks" / "pre-commit.py"

    assert _load_check_runner().apply_fixes(repo, "fast") == 1
    said = capsys.readouterr().err
    assert "auto-fix prettier-changed exited 2" in said and "the commit stops" in said
    done = subprocess.run(  # nosec B603
        [sys.executable, str(hook)], cwd=repo, capture_output=True, text=True, check=False
    )
    assert done.returncode == 1 and "prettier-changed exited 2" in done.stderr


def test_fix_paths_must_be_true_or_false(tmp_path: Path) -> None:
    _write_config(
        tmp_path,
        '[[verify.checks]]\nname = "fmt"\ncommand = ["true"]\n'
        'fix_command = ["fmt"]\nfix_paths = "yes"\nmodes = ["fast"]\n',
    )
    with pytest.raises(SystemExit, match="'fix_paths' must be true or false"):
        _load_check_runner().load_fixes(tmp_path, "fast")

from __future__ import annotations

import importlib
import json
import shutil
from pathlib import Path

import pytest

from tests.git_checks_harness import (
    ROOT,
    commit_all,
    git,
    git_checks,
    repository,
    spec,
    stage_file,
)

ZERO = "0" * 40
PUSH_SKIPPED = "basicly hook: pre-push skipped: the push only deletes refs or adds no commit"
FIXER = (
    "import subprocess\n"
    "from pathlib import Path\n"
    "Path('a.py').write_text('x = 2\\n', encoding='utf-8')\n"
    "subprocess.run(['git', 'add', 'a.py'], check=True)\n"
)
ARGV_RECORDER = (
    "import json, os, sys\n"
    "from pathlib import Path\n"
    "Path(os.environ['SEEN']).write_text(json.dumps(sys.argv[1:]), encoding='utf-8')\n"
)


def _pushed(tmp_path: Path) -> tuple[Path, str, str]:
    repo = repository(tmp_path)
    stage_file(repo, "checks/refuse.py", "raise SystemExit(5)\n")
    stage_file(repo, "checks/accept.py", "raise SystemExit(0)\n")
    old = commit_all(repo, "chore: add checks")
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "push", "-q", "origin", "main")
    (repo / "x.txt").write_text("x\n", encoding="utf-8")
    return repo, old, commit_all(repo, "feat: add x")


def _orchestrated(repo: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    monkeypatch.syspath_prepend(str(ROOT / ".basicly/core/kit/orch"))
    marker = importlib.import_module("orch_lessons.log").MARKER
    (repo / ".orchestrator/lessons").mkdir(parents=True)
    (repo / ".orchestrator/lessons" / marker).write_text("", encoding="utf-8")
    return {"ORCH_SESSION_ID": "s1"}


def _session(repo: Path) -> dict:
    return json.loads((repo / ".orchestrator/sessions/s1.json").read_text(encoding="utf-8"))


def test_behaviour_a_passing_pre_commit_publishes_what_a_check_restaged(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    stage_file(repo, "checks/fixer.py", FIXER)
    commit_all(repo, "chore: add a fixer")
    stage_file(repo, "a.py", "x = 1\n")

    done = git_checks(repo, "pre-commit", [spec("fixer")])

    assert done.returncode == 0, done.stderr
    assert git(repo, "show", ":a.py") == "x = 2"
    assert (repo / "a.py").read_text(encoding="utf-8") == "x = 2\n"


def test_behaviour_a_refused_pre_commit_publishes_nothing(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    stage_file(repo, "checks/fixer.py", FIXER)
    stage_file(repo, "checks/refuse.py", "raise SystemExit(5)\n")
    commit_all(repo, "chore: add checks")
    stage_file(repo, "a.py", "x = 1\n")

    done = git_checks(repo, "pre-commit", [spec("fixer"), spec("refuse")])

    assert done.returncode == 5
    assert git(repo, "show", ":a.py") == "x = 1"


def test_behaviour_a_check_that_changes_core_worktree_fails_the_hook(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    stage_file(
        repo,
        "checks/core.py",
        "import subprocess\nsubprocess.run(['git', 'config', 'core.worktree', 'elsewhere'])\n",
    )
    commit_all(repo, "chore: add a check")

    done = git_checks(repo, "post-commit", [spec("core", "post-commit")])

    assert done.returncode == 1
    assert "post-commit hook run changed core.worktree" in done.stderr


def test_behaviour_a_push_that_adds_no_commit_skips_every_check(tmp_path: Path) -> None:
    repo, old, _new = _pushed(tmp_path)
    git(repo, "push", "-q", "origin", "main")

    done = git_checks(
        repo, "pre-push", [spec("refuse", "pre-push")], refs=f"(delete) {ZERO} refs/heads/x {old}\n"
    )

    assert (done.returncode, done.stderr.strip()) == (0, PUSH_SKIPPED)


def test_behaviour_a_push_with_a_new_commit_runs_its_checks(tmp_path: Path) -> None:
    repo, old, new = _pushed(tmp_path)

    done = git_checks(
        repo, "pre-push", [spec("refuse", "pre-push")], refs=f"main {new} main {old}\n"
    )

    assert done.returncode == 5


@pytest.mark.skipif(shutil.which("sh") is None, reason="the foreign hook is a shell script")
@pytest.mark.parametrize(("exit_code", "expected"), [(0, 5), (7, 7)])
def test_behaviour_the_foreign_hook_runs_first_and_its_refusal_wins(
    tmp_path: Path, exit_code: int, expected: int
) -> None:
    repo = repository(tmp_path)
    stage_file(repo, "checks/refuse.py", "raise SystemExit(5)\n")
    commit_all(repo, "chore: add a check")
    foreign = tmp_path / "foreign-hook"
    foreign.write_text(
        f'#!/bin/sh\necho "foreign $1" > "{(tmp_path / "ran").as_posix()}"\nexit {exit_code}\n',
        encoding="utf-8",
    )
    foreign.chmod(0o755)

    done = git_checks(
        repo,
        ("commit-msg", "MSG"),
        [spec("refuse", "commit-msg")],
        env={"BASICLY_FOREIGN_HOOK": str(foreign)},
    )

    assert done.returncode == expected
    assert (tmp_path / "ran").read_text(encoding="utf-8").strip() == "foreign MSG"


def test_behaviour_the_secret_exclude_hides_paths_from_every_check(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    stage_file(repo, "checks/record.py", ARGV_RECORDER)
    stage_file(repo, "checks/refuse.py", "raise SystemExit(5)\n")
    commit_all(repo, "chore: add checks")
    stage_file(repo, "vendor/lib.txt", "vendored\n")
    stage_file(repo, "own.txt", "own\n")
    seen = tmp_path / "seen.json"
    specs = [
        spec("record", pass_filenames=True, files=r"\.txt$", always_run=False),
        spec("refuse", files="^vendor/", always_run=False),
    ]

    plain = git_checks(repo, "pre-commit", specs, env={"SEEN": str(seen)})
    everything = json.loads(seen.read_text(encoding="utf-8"))
    excluded = git_checks(
        repo, "pre-commit", specs, env={"SEEN": str(seen), "BASICLY_SECRET_EXCLUDE": "^vendor/"}
    )

    assert (plain.returncode, everything) == (5, ["own.txt", "vendor/lib.txt"])
    assert excluded.returncode == 0, excluded.stderr
    assert json.loads(seen.read_text(encoding="utf-8")) == ["own.txt"]


def test_behaviour_a_refused_check_is_written_as_the_session_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = repository(tmp_path)
    stage_file(repo, "checks/refuse.py", "raise SystemExit(5)\n")
    commit_all(repo, "chore: add a check")
    env = _orchestrated(repo, monkeypatch)

    done = git_checks(repo, "post-commit", [spec("refuse", "post-commit")], env=env)

    assert done.returncode == 5
    assert _session(repo)["refusal"] == "post-commit hook refuse refused"


def test_behaviour_a_check_that_does_not_compile_is_refused_like_any_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = repository(tmp_path)
    stage_file(repo, "checks/broken.py", "def (\n")
    commit_all(repo, "chore: add a check")
    env = _orchestrated(repo, monkeypatch)

    done = git_checks(repo, "post-commit", [spec("broken", "post-commit")], env=env)

    assert done.returncode == 1
    assert "SyntaxError" in done.stderr
    assert _session(repo)["refusal"] == "post-commit hook broken refused"


def test_behaviour_a_passing_push_writes_the_pushing_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, old, new = _pushed(tmp_path)
    env = _orchestrated(repo, monkeypatch)

    done = git_checks(
        repo, "pre-push", [spec("accept", "pre-push")], refs=f"main {new} main {old}\n", env=env
    )

    assert done.returncode == 0, done.stderr
    assert _session(repo)["last"] == "pushing: the pre-push checks passed"


def _venv(folder: Path) -> Path:
    for scripts in ("bin", "Scripts"):
        (folder / scripts).mkdir(parents=True)
    (folder / "pyvenv.cfg").write_text("home = elsewhere\n", encoding="utf-8")
    return folder


@pytest.mark.parametrize("active", [False, True])
def test_behaviour_a_check_sees_the_venv_that_uv_run_would_pick(
    tmp_path: Path, active: bool
) -> None:
    repo = repository(tmp_path)
    reporter = (
        "import json, os\n"
        "from pathlib import Path\n"
        "seen = [os.environ.get('VIRTUAL_ENV', ''), os.environ['PATH'].split(os.pathsep)[0]]\n"
        "Path(os.environ['SEEN']).write_text(json.dumps(seen), encoding='utf-8')\n"
    )
    stage_file(repo, "checks/venv.py", reporter)
    commit_all(repo, "chore: add a check")
    project = _venv(repo / ".venv")
    other = _venv(tmp_path / "other")
    expected = other if active else project
    seen = tmp_path / "seen.json"
    env = {"SEEN": str(seen), **({"VIRTUAL_ENV": str(other)} if active else {})}

    done = git_checks(repo, "post-commit", [spec("venv", "post-commit")], env=env)

    venv, first = json.loads(seen.read_text(encoding="utf-8"))
    assert done.returncode == 0, done.stderr
    assert Path(venv) == expected
    assert Path(first).parent == expected


def test_behaviour_a_pre_commit_check_never_sees_the_hook_git_variables(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    recorder = (
        "import json, os\n"
        "from pathlib import Path\n"
        "names = ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE')\n"
        "seen = {name: os.environ.get(name, '') for name in names}\n"
        "Path(os.environ['SEEN']).write_text(json.dumps(seen), encoding='utf-8')\n"
    )
    stage_file(repo, "checks/record.py", recorder)
    stage_file(repo, "checks/fixer.py", FIXER)
    commit_all(repo, "chore: add checks")
    stage_file(repo, "a.py", "x = 1\n")
    seen = tmp_path / "seen.json"
    index = repo / ".git" / "index"
    hook_env = {
        "SEEN": str(seen),
        "GIT_DIR": str(repo / ".git"),
        "GIT_WORK_TREE": str(repo),
        "GIT_INDEX_FILE": str(index),
    }

    done = git_checks(repo, "pre-commit", [spec("record"), spec("fixer")], env=hook_env)

    recorded = json.loads(seen.read_text(encoding="utf-8"))
    assert done.returncode == 0, done.stderr
    assert (recorded["GIT_DIR"], recorded["GIT_WORK_TREE"]) == ("", "")
    assert recorded["GIT_INDEX_FILE"] not in ("", str(index))
    assert git(repo, "show", ":a.py") == "x = 2"

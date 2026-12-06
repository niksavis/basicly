from __future__ import annotations

import importlib.util
import subprocess  # nosec B404
import sys
from pathlib import Path
from types import ModuleType

import pytest

from basicly import release

SCRIPT = Path(__file__).resolve().parent.parent / ".scripts" / "release_reuse.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("release_reuse", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["release_reuse"] = module
    spec.loader.exec_module(module)
    return module


reuse = _load()


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(  # nosec B603 B607
        ["git", *args], cwd=repo, capture_output=True, text=True, check=True
    ).stdout.strip()


def _commit(repo: Path, path: str, text: str, subject: str) -> str:
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", subject)
    return _git(repo, "rev-parse", "HEAD")


def _repo(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.name", "T")
    _git(repo, "config", "user.email", "t@example.invalid")
    green = _commit(repo, "src/app.py", "VALUE = 1\n", "feat: value")
    return repo, green


def _release(repo: Path, path: str = release.VERSION_FILE.as_posix()) -> None:
    _commit(repo, path, '__version__ = "1.0.1"\n', release.COMMIT_SUBJECT)
    _git(repo, "tag", "v1.0.1")


def _never(_sha: str) -> bool:
    return False


def _jobs(*conclusions: str) -> list[dict[str, str]]:
    return [{"conclusion": conclusion} for conclusion in conclusions]


def _run(conclusion: str = "success", attempt: int = 1, jobs: int = 13) -> dict[str, object]:
    return {
        "event": "push",
        "conclusion": conclusion,
        "attempt": attempt,
        "jobs": _jobs(*["success"] * jobs),
    }


def test_a_merge_commit_tag_with_green_quality_gates_on_that_commit_reuses_it(
    tmp_path: Path,
) -> None:
    repo, _ = _repo(tmp_path)
    _git(repo, "checkout", "-q", "-b", "side")
    _commit(repo, "src/side.py", "SIDE = 1\n", "feat: side")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--no-ff", "-m", "chore: merge", "side")
    merge = _git(repo, "rev-parse", "HEAD")
    _git(repo, "tag", "v1.0.1")

    ok, reason = reuse.reusable(repo, "v1.0.1", green=_never, exact=lambda sha: sha == merge)

    assert ok, reason
    assert merge[:12] in reason


def test_a_green_parent_does_not_prove_a_merge_commit_tag(tmp_path: Path) -> None:
    repo, green = _repo(tmp_path)
    _git(repo, "checkout", "-q", "-b", "side")
    _commit(repo, "src/side.py", "SIDE = 1\n", "feat: side")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--no-ff", "-m", "chore: merge", "side")
    _git(repo, "tag", "v1.0.1")

    ok, _ = reuse.reusable(
        repo, "v1.0.1", green=lambda sha: sha == green, exact=lambda sha: sha == green
    )

    assert not ok


@pytest.mark.parametrize(
    "runs",
    [
        [],
        [_run("failure")],
        [_run("cancelled")],
        [_run(attempt=2)],
        [_run(jobs=12)],
        [{**_run(), "jobs": _jobs(*["success"] * 12, "skipped")}],
        [{**_run(), "event": "workflow_dispatch"}],
    ],
    ids=["no-run", "failed", "cancelled", "rerun", "fewer-jobs", "skipped-job", "dispatch"],
)
def test_a_tagged_commit_without_a_full_first_green_push_run_needs_the_full_checks(
    runs: list[dict[str, object]],
) -> None:
    assert not reuse.proves(runs, 13)


def test_a_full_first_green_push_run_proves_the_commit() -> None:
    assert reuse.proves([_run("failure"), _run()], 13)


def test_the_expected_job_set_counts_each_matrix_entry(tmp_path: Path) -> None:
    repo, _ = _repo(tmp_path)
    workflow = (
        "jobs:\n  one:\n    runs-on: x\n  shards:\n    strategy:\n      matrix:\n"
        "        shard: [1, 2, 3]\n"
    )
    sha = _commit(repo, f".github/workflows/{reuse.WORKFLOW}", workflow, "ci: gates")

    assert reuse.expected_jobs(repo, sha) == 4


def test_a_commit_without_the_workflow_expects_no_job_set(tmp_path: Path) -> None:
    repo, sha = _repo(tmp_path)

    assert reuse.expected_jobs(repo, sha) == -1


def _gates_repo(tmp_path: Path) -> tuple[Path, str]:
    repo, _ = _repo(tmp_path)
    workflow = (
        "jobs:\n  messages:\n    runs-on: x\n  shards:\n    strategy:\n      matrix:\n"
        "        shard: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]\n"
    )
    return repo, _commit(repo, f".github/workflows/{reuse.WORKFLOW}", workflow, "ci: gates")


def _fake_gh(run: dict[str, object] | None, jobs: int = 13) -> object:
    def gh(*args: str) -> object:
        if run is None:
            return None
        if args[:2] == ("run", "list"):
            return [{**run, "databaseId": 7}]
        return {"jobs": _jobs(*["success"] * jobs)}

    return gh


@pytest.mark.parametrize(
    ("run", "jobs"),
    [
        (None, 13),
        ({"event": "push", "conclusion": "success", "attempt": 2}, 13),
        ({"event": "push", "conclusion": "success", "attempt": 1}, 12),
    ],
    ids=["gh-fails", "second-attempt", "twelve-jobs"],
)
def test_passed_on_commit_refuses_a_run_that_does_not_prove_the_commit(
    tmp_path: Path, run: dict[str, object] | None, jobs: int
) -> None:
    repo, sha = _gates_repo(tmp_path)

    assert not reuse.passed_on_commit(repo, sha, gh=_fake_gh(run, jobs))


def test_passed_on_commit_accepts_a_first_green_push_run_with_every_job(tmp_path: Path) -> None:
    repo, sha = _gates_repo(tmp_path)
    run = {"event": "push", "conclusion": "success", "attempt": 1}

    assert reuse.passed_on_commit(repo, sha, gh=_fake_gh(run))


def test_runs_on_commit_reads_the_jobs_of_each_listed_run() -> None:
    run = {"event": "push", "conclusion": "success", "attempt": 1}

    runs = reuse.runs_on_commit("abc", gh=_fake_gh(run, 3))

    assert [len(found["jobs"]) for found in runs] == [3]


def test_runs_on_commit_is_empty_when_gh_fails() -> None:
    assert reuse.runs_on_commit("abc", gh=_fake_gh(None)) == []


def test_a_release_on_top_of_green_ci_and_ledger_commits_reuses_it(tmp_path: Path) -> None:
    repo, green = _repo(tmp_path)
    _commit(repo, ".basicly/ledger/pending-main.jsonl", "{}\n", "chore(tracker): note")
    _commit(repo, "CHANGELOG.md", "# Changelog\n", "docs(changelog): summary")
    _release(repo)

    ok, reason = reuse.reusable(repo, "v1.0.1", green=lambda sha: sha == green, exact=_never)

    assert ok, reason


def test_a_code_commit_after_the_green_run_needs_the_full_checks(tmp_path: Path) -> None:
    repo, green = _repo(tmp_path)
    _commit(repo, "src/app.py", "VALUE = 2\n", "fix: value")
    _release(repo)

    ok, reason = reuse.reusable(repo, "v1.0.1", green=lambda sha: sha == green, exact=_never)

    assert not ok
    assert "changes more than the ledger" in reason


def test_a_commit_of_release_files_only_after_the_green_run_reuses_it(tmp_path: Path) -> None:
    repo, green = _repo(tmp_path)
    _commit(repo, release.VERSION_FILE.as_posix(), '__version__ = "1.0.0"\n', "chore: undo cut")
    _release(repo)

    ok, reason = reuse.reusable(repo, "v1.0.1", green=lambda sha: sha == green, exact=_never)

    assert ok, reason


def test_a_commit_of_release_files_and_code_needs_the_full_checks(tmp_path: Path) -> None:
    repo, green = _repo(tmp_path)
    (repo / "src/app.py").write_text("VALUE = 3\n", encoding="utf-8")
    _commit(repo, release.VERSION_FILE.as_posix(), '__version__ = "1.0.0"\n', "chore: undo cut")
    _release(repo)

    ok, reason = reuse.reusable(repo, "v1.0.1", green=lambda sha: sha == green, exact=_never)

    assert not ok
    assert "changes more than the ledger and the release files" in reason


def test_a_merge_after_the_green_run_needs_the_full_checks(tmp_path: Path) -> None:
    repo, green = _repo(tmp_path)
    _git(repo, "checkout", "-q", "-b", "side")
    _commit(repo, "src/side.py", "SIDE = 1\n", "feat: side")
    _git(repo, "checkout", "-q", "main")
    _commit(repo, ".basicly/ledger/pending-main.jsonl", "{}\n", "chore(tracker): note")
    _git(repo, "merge", "-q", "--no-ff", "-m", "chore: merge", "side")
    _release(repo)

    ok, _ = reuse.reusable(repo, "v1.0.1", green=lambda sha: sha == green, exact=_never)

    assert not ok


def test_a_tag_on_any_other_commit_needs_the_full_checks(tmp_path: Path) -> None:
    repo, green = _repo(tmp_path)
    _git(repo, "tag", "v1.0.1")

    ok, reason = reuse.reusable(repo, "v1.0.1", green=lambda sha: sha == green, exact=_never)

    assert not ok
    assert "does not point at a release commit" in reason


def test_a_release_commit_that_changes_code_needs_the_full_checks(tmp_path: Path) -> None:
    repo, green = _repo(tmp_path)
    _release(repo, "src/basicly/cli.py")

    ok, reason = reuse.reusable(repo, "v1.0.1", green=lambda sha: sha == green, exact=_never)

    assert not ok
    assert "src/basicly/cli.py" in reason


@pytest.mark.parametrize(
    ("path", "expected"),
    [(".basicly/tracker-bootstrap.py", True), (".basicly/tracker-bootstrap-extra.py", False)],
)
def test_release_reuse_accepts_only_the_named_tracker_bootstrap_pin(
    tmp_path: Path, path: str, expected: bool
) -> None:
    repo, _ = _repo(tmp_path)
    green = _commit(repo, path, 'SOURCE = "basicly-1.0.0.whl"\n', "chore: bootstrap")
    _commit(repo, path, 'SOURCE = "basicly-1.0.1.whl"\n', release.COMMIT_SUBJECT)
    _git(repo, "tag", "v1.0.1")

    ok, reason = reuse.reusable(repo, "v1.0.1", green=lambda sha: sha == green, exact=_never)

    assert ok is expected, reason
    if not expected:
        assert path in reason

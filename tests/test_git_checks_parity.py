from __future__ import annotations

import hashlib
import json
from pathlib import Path

from tests.git_checks_harness import (
    commit_all,
    dispatch,
    git,
    git_checks,
    repository,
    stage_file,
    stage_specs,
)

AWS_KEY = "AKIA" + "QWERTYUIOPASDFGH"
PROSE = "# this explains what the code does\nx = 1\n"


def _both(repo: Path, stage: str, *, args: tuple[str, ...] = (), refs: str = "") -> tuple:
    specs = stage_specs(stage)
    old = dispatch(repo, specs, args=args, refs=refs)
    new = git_checks(repo, (stage, *args), specs, refs=refs)
    assert (new.returncode, new.stdout, new.stderr) == (old.returncode, old.stdout, old.stderr)
    return old.returncode, old.stdout + old.stderr


def _message(tmp_path: Path, text: str) -> str:
    path = tmp_path / "COMMIT_EDITMSG"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_parity_a_clean_pre_commit_passes_both_paths(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    stage_file(repo, "a.py", "x = 1\n")

    code, text = _both(repo, "pre-commit")

    assert code == 0
    assert "git identity OK" in text


def test_parity_a_planted_secret_is_refused_the_same(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    stage_file(repo, "creds.txt", f"aws = {AWS_KEY}\n")

    code, text = _both(repo, "pre-commit")

    assert code == 1
    assert "aws-access-key-id" in text


def test_parity_a_prose_comment_is_refused_the_same(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    stage_file(repo, "b.py", PROSE)

    code, text = _both(repo, "pre-commit")

    assert code == 1
    assert "no-comments:" in text


def test_parity_a_commit_with_several_faults_names_all_of_them_the_same(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    stage_file(repo, "creds.txt", f"aws = {AWS_KEY}\n")
    stage_file(repo, "b.py", PROSE)

    code, text = _both(repo, "pre-commit")

    assert code == 1
    assert "aws-access-key-id" in text
    assert "no-comments:" in text
    assert "commit refused by" in text


def test_parity_a_wrong_git_identity_is_refused_the_same(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    git(repo, "config", "user.email", "dev@laptop.local")
    stage_file(repo, "a.py", "x = 1\n")

    code, text = _both(repo, "pre-commit")

    assert code == 1
    assert "dev@laptop.local" in text


def test_parity_an_edited_generated_file_is_refused_the_same(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    body = "generated\n"
    digest = "sha256:" + hashlib.sha256(body.encode()).hexdigest()
    stage_file(repo, "generated.txt", body)
    manifest = {"outputs": {"generated.txt": {"hash": digest}}}
    stage_file(repo, ".basicly/generated-manifest.json", json.dumps(manifest))
    commit_all(repo, "chore: generate")
    stage_file(repo, "generated.txt", "edited\n")

    code, text = _both(repo, "pre-commit")

    assert code == 1
    assert "BLOCKED: staged edit to basicly-generated file" in text


def test_parity_a_markdown_file_without_markdownlint_is_refused_the_same(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    stage_file(repo, "notes.md", "# Notes\n")

    code, text = _both(repo, "pre-commit")

    assert code == 1
    assert "markdownlint" in text


def test_parity_a_clean_commit_message_passes_both_paths(tmp_path: Path) -> None:
    repo = repository(tmp_path)

    code, text = _both(repo, "commit-msg", args=(_message(tmp_path, "feat: add a thing\n"),))

    assert code == 0
    assert "Commit message format is valid." in text


def test_parity_a_bad_commit_message_is_refused_the_same(tmp_path: Path) -> None:
    repo = repository(tmp_path)

    code, text = _both(repo, "commit-msg", args=(_message(tmp_path, "Bad Message.\n"),))

    assert code == 1
    assert "does not follow conventional commit format" in text


def test_parity_a_clean_pre_push_passes_both_paths(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "push", "-q", "origin", "main")
    old = git(repo, "rev-parse", "HEAD")
    (repo / "x.txt").write_text("x\n", encoding="utf-8")
    new = commit_all(repo, "feat: add x")

    code, text = _both(repo, "pre-push", refs=f"refs/heads/main {new} refs/heads/main {old}\n")

    assert code == 0
    assert "pre-push: fast checks for 1 files" in text


def test_parity_a_clean_post_commit_passes_both_paths(tmp_path: Path) -> None:
    repo = repository(tmp_path)

    assert _both(repo, "post-commit") == (0, "")


def test_parity_a_clean_post_merge_passes_both_paths(tmp_path: Path) -> None:
    repo = repository(tmp_path)

    assert _both(repo, "post-merge") == (0, "")

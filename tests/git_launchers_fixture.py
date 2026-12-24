from __future__ import annotations

import subprocess
from pathlib import Path

from basicly import hooks, lefthook_binary, lefthook_config
from tests.git_checks_harness import clean_env
from tests.native_hooks import repository

STAGES = ["pre-commit", "commit-msg"]
PERSON = b'#!/bin/sh\nprintf "%s" "$1" > person-output\n'
CALLS = b"#!/bin/sh\nprintf called >> person-output\nexit 0\nlefthook run commit-msg\n"
CORE_HOOKS = Path(".basicly/core/hooks")


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        env=clean_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def lefthook_run(repo: Path) -> None:
    held = git(repo, "rev-parse", "--path-format=absolute", "--git-path", "hooks")
    assert Path(held.stdout.strip()).resolve() == (repo / ".git/hooks").resolve()
    (repo / ".git/info/lefthook.checksum").unlink(missing_ok=True)
    subprocess.run(
        [str(lefthook_binary.binary_path(repo)), "run", "pre-commit"],
        cwd=repo,
        env=clean_env(),
        capture_output=True,
        check=False,
    )


def executable(path: Path, body: bytes) -> None:
    path.write_bytes(body)
    path.chmod(0o755)


def held(repo: Path) -> dict[str, bytes]:
    folder = repo / ".git/hooks"
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def make_repo(path: Path) -> Path:
    root = repository(path)
    (root / CORE_HOOKS / "allow.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    (root / CORE_HOOKS / "message.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        'assert Path(sys.argv[1]).read_text(encoding="utf-8").startswith("chore: ")\n',
        encoding="utf-8",
    )
    specs = [
        hooks.HookSpec("allow", "allow.py", "pre-commit", always_run=True),
        hooks.HookSpec("message", "message.py", "commit-msg", pass_filenames=True),
    ]
    lefthook_config.sync_config(root, specs, CORE_HOOKS.as_posix())
    assert git(root, "add", ".").returncode == 0
    return root

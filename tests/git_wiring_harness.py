from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from basicly import lefthook_binary, lefthook_config
from basicly.hooks import HookSpec, hook_stages
from tests.git_checks_harness import clean_env

if sys.platform != "win32":
    import pty

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ".basicly/core/hooks"
TIMEOUT = 120
STUB = (
    "import os\n"
    "from pathlib import Path\n"
    "with Path(os.environ['WIRING_MARKER']).open('a', encoding='utf-8') as out:\n"
    "    out.write('{tag} ' + os.environ.get('BASICLY_PUSH_REFS', '').strip() + '\\n')\n"
)
GIT_CHECKS = tuple(path.name for path in (ROOT / HOOKS).glob("git_checks*.py"))
SPEC = {
    "stage": "pre-commit",
    "pass_filenames": False,
    "always_run": True,
    "files": "",
    "manager": "git",
}


def bundled_lefthook() -> Path:
    found = lefthook_binary.binary_path(ROOT)
    if not found.is_file():
        pytest.skip(
            "the bundled Lefthook is missing; run uv run basicly hooks-build --runtime-only"
        )
    return found


def run_git(
    repo: Path, *args: str, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        env=env or clean_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=TIMEOUT,
        check=False,
    )


def stub(stage: str, tag: str) -> HookSpec:
    return HookSpec(tag, f"{tag}.py", stage, always_run=True)


def wired(
    tmp_path: Path, specs: list[HookSpec], consumer: str = "", scripts: dict[str, str] | None = None
) -> Path:
    binary = bundled_lefthook()
    repo = tmp_path / "repo"
    for part in ("hooks", "kit"):
        shutil.copytree(
            ROOT / ".basicly/core" / part,
            repo / ".basicly/core" / part,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    for name, body in (scripts or {}).items():
        (repo / HOOKS / name).write_text(body, encoding="utf-8")
    for spec in specs:
        script = repo / HOOKS / spec.script
        if not script.exists():
            script.write_text(STUB.replace("{tag}", spec.id), encoding="utf-8")
    (repo / ".basicly/bin").mkdir(parents=True)
    shutil.copy2(binary, repo / ".basicly/bin" / binary.name)
    (repo / ".gitignore").write_text(".basicly/bin/\n__pycache__/\n", encoding="utf-8")
    run_git(tmp_path, "init", "-q", "-b", "main", str(repo))
    run_git(repo, "config", "user.name", "Test User")
    run_git(repo, "config", "user.email", "test.user@example.com")
    lefthook_config.sync_config(repo, specs, HOOKS)
    if consumer:
        with (repo / "lefthook.yml").open("a", encoding="utf-8") as config:
            config.write(consumer)
    run_git(repo, "add", "-A")
    assert run_git(repo, "commit", "-q", "-m", "chore: seed").returncode == 0
    hooks_dir = repo / ".git/hooks"
    for stage in hook_stages(specs):
        launcher = hooks_dir / stage
        launcher.write_bytes(lefthook_config.render_git_launcher(stage, Path(HOOKS), b""))
        launcher.chmod(0o755)
    return repo


def hook_env(tmp_path: Path, **extra: str) -> dict[str, str]:
    return clean_env(WIRING_MARKER=str(tmp_path / "marker"), **extra)


def marks(tmp_path: Path) -> list[str]:
    marker = tmp_path / "marker"
    return marker.read_text(encoding="utf-8").splitlines() if marker.exists() else []


def head_of(repo: Path) -> str:
    return run_git(repo, "rev-parse", "HEAD").stdout.strip()


def pushed_from_terminal(repo: Path, env: dict[str, str]) -> tuple[int, str]:
    if sys.platform == "win32":
        pytest.skip("a pseudo-terminal needs the POSIX pty module")
    leader, follower = pty.openpty()
    said: list[bytes] = []

    def drain() -> None:
        while True:
            try:
                chunk = os.read(leader, 4096)
            except OSError:
                return
            if not chunk:
                return
            said.append(chunk)

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    try:
        done = subprocess.run(
            ["git", "push", "-q", "origin", "main"],
            cwd=repo,
            env=env,
            stdin=follower,
            stdout=follower,
            stderr=follower,
            timeout=TIMEOUT,
            check=False,
        )
    finally:
        os.close(follower)
        reader.join(timeout=5)
        os.close(leader)
    return done.returncode, b"".join(said).decode("utf-8", "replace")

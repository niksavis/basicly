from __future__ import annotations

import importlib.util
import os
import subprocess  # nosec B404
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterator

KIT = Path(__file__).resolve().parents[1] / ".basicly" / "core" / "kit" / "tracker"
SECOND = 1796490000.0


def _briefs() -> Any:
    spec = importlib.util.spec_from_file_location("brief_tie_kit_briefs", KIT / "briefs.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _env(tmp_path: Path) -> dict[str, str]:
    kept = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return {**kept, "XDG_STATE_HOME": str(tmp_path / "state")}


def _run(cwd: Path, env: dict[str, str], *argv: str) -> None:
    subprocess.run(argv, cwd=cwd, env=env, check=True, capture_output=True)  # nosec B603


def _worktrees(tmp_path: Path, env: dict[str, str]) -> tuple[Path, Path]:
    main, other = tmp_path / "main", tmp_path / "other"
    main.mkdir()
    git = ["git", "-c", "user.name=Tie Test", "-c", "user.email=tie@example.invalid"]
    _run(main, env, *git, "init", "-q", "-b", "main")
    _run(main, env, *git, "commit", "-q", "--allow-empty", "-m", "start")
    _run(main, env, *git, "worktree", "add", "-q", str(other), "-b", "other")
    for root in (main, other):
        config = ["config", ".basicly/ledger", "set", "session_brief", "true"]
        _run(root, env, sys.executable, str(KIT / "cli.py"), *config)
    return main, other


@pytest.mark.parametrize("reverse", [False, True], ids=["name-order", "reverse-order"])
def test_two_briefs_saved_in_one_second_still_show_in_order_whatever_the_directory_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reverse: bool
) -> None:
    env = _env(tmp_path)
    main, other = _worktrees(tmp_path, env)
    briefs = _briefs()
    listed = Path.glob

    def ordered(self: Path, pattern: str) -> Iterator[Path]:
        return iter(sorted(listed(self, pattern), reverse=reverse))

    monkeypatch.setattr(Path, "glob", ordered)
    host = briefs.Host(env, lambda: SECOND, lambda _record: "open", "forget")

    briefs.save(main, "first", "build the login page", env, lambda: SECOND)
    briefs.show(other, "second", host)
    briefs.save(other, "second", "continue with the form", env, lambda: SECOND)
    shown = briefs.show(main, "third", host)

    assert "> continue with the form" in shown
    assert shown.index("> build the login page") < shown.index("> continue with the form")

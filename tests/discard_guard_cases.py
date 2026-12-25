from __future__ import annotations

import importlib.util
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pytest

HOOKS = Path(__file__).resolve().parents[1] / ".basicly" / "core" / "hooks"
RESET, STASH, FORCE = "git reset --hard", "git stash", "git push --force"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("basicly_guard_nested_test", HOOKS / "guard.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load()


def clean_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    (tmp_path / ".basicly").mkdir()
    return tmp_path


def ask(command: str, folder: Path) -> tuple[int, str]:
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(folder)}
    found = guard.evaluate(guard.PRE_CHECKS, payload)
    return found.code, found.err


def approved(command: str, age: int = 1) -> str:
    stamp = datetime.now(UTC) - timedelta(minutes=age)
    return f"BASICLY_APPROVAL=basicly-abc@{stamp:%Y-%m-%dT%H:%MZ} {command}"

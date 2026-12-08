from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

from basicly import runner


@pytest.fixture(autouse=True)
def _ready_tracker_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        runner.tracker_agent, "memory_environment", lambda _root, _kit, env: dict(env)
    )


def load_trial_runner() -> Any:
    path = Path(__file__).resolve().parents[1] / ".scripts/harness_trial_runner.py"
    spec = importlib.util.spec_from_file_location("harness_trial_runner", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    with pytest.MonkeyPatch.context() as paths:
        paths.syspath_prepend(str(path.parent))
        spec.loader.exec_module(module)
    return module


def case() -> dict[str, Any]:
    return {
        "id": "synthetic-control",
        "files": {"value.txt": "before"},
        "prompt": "fixture",
        "check": [
            sys.executable,
            "-c",
            "from pathlib import Path; assert Path('value.txt').read_text() == 'after'",
        ],
    }


def identity() -> dict[str, str]:
    return {
        "id": "test",
        "family": "fixture",
        "model": "fixture",
        "effort": "none",
        "arm": "control",
    }


@pytest.mark.parametrize("damage", [False, True])
def test_harness_trial_agent_bytecode_does_not_touch_preserved_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: bool
) -> None:
    monkeypatch.delenv("PYTHONDONTWRITEBYTECODE", raising=False)
    selected = case()
    selected["files"]["managed/hooked.py"] = "VALUE = 1\n"
    selected["preserve"] = ["managed"]
    program = (
        "import sys; from pathlib import Path; sys.path.insert(0, 'managed'); import hooked; "
        "Path('value.txt').write_text('after')"
    )
    if damage:
        program += "; Path('managed/hooked.py').write_text('VALUE = 2\\n')"
    spec = runner.RunnerSpec(
        "fixture", command=(sys.executable, "-c", program, runner.PROMPT_PLACEHOLDER)
    )
    result = load_trial_runner().execute_trial(spec, selected, tmp_path / "one", identity())
    assert result["outcome"] == ("failed" if damage else "passed")
    assert not (tmp_path / "one/workspace/managed/__pycache__").exists()

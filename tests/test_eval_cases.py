from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / ".scripts" / "eval_cases.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("eval_cases", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["eval_cases"] = module
    spec.loader.exec_module(module)
    return module


cases = _load()


def _copy(tmp_path: Path) -> Path:
    shutil.copytree(
        ROOT / ".basicly" / "core" / "skills", tmp_path / ".basicly" / "core" / "skills"
    )
    shutil.copytree(ROOT / "evals" / "skills", tmp_path / "evals" / "skills")
    return tmp_path


def test_the_committed_cases_match_every_evals_yaml() -> None:
    assert cases.drift(ROOT) == []


def test_each_task_has_a_prompt_and_a_skill_fired_grader() -> None:
    files = cases.cases(ROOT)
    prompts = [path for path in files if path.endswith("/prompt.md")]
    fired = [path for path in files if path.endswith("/graders/skill-fired.md")]
    assert len(prompts) == len(fired) > 0


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("case", "wsl/task-3: differs"),
        ("source", "wsl/task-3: differs"),
        ("delete", "wsl/task-3: missing"),
        ("extra", "wsl/task-9: not in evals.yaml"),
    ],
)
def test_drift_names_the_skill_and_case(tmp_path: Path, change: str, expected: str) -> None:
    root = _copy(tmp_path)
    case = root / "evals" / "skills" / "wsl" / "task-3"
    if change == "case":
        prompt = case / "prompt.md"
        prompt.write_text(prompt.read_text(encoding="utf-8") + "planted\n", encoding="utf-8")
    elif change == "source":
        source = root / ".basicly" / "core" / "skills" / "wsl" / "evals.yaml"
        text = source.read_text(encoding="utf-8")
        source.write_text(text.replace("explorer.exe .", "explorer.exe ..", 1), encoding="utf-8")
    elif change == "delete":
        (case / "prompt.md").unlink()
    else:
        shutil.copytree(case, case.parent / "task-9")

    assert expected in cases.drift(root)


def test_write_restores_the_cases_after_drift(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    shutil.copytree(root / "evals" / "skills" / "wsl" / "task-3", root / "evals/skills/wsl/task-9")
    (root / "evals" / "skills" / "wsl" / "task-1" / "prompt.md").unlink()

    cases.write(root)

    assert cases.drift(root) == []


def test_plugin_wraps_a_projected_and_an_unprojected_skill(tmp_path: Path) -> None:
    for skill in ("council", "wsl"):
        target = cases.plugin(ROOT, skill, tmp_path)
        assert (target / ".claude-plugin" / "plugin.json").is_file()
        assert (
            (target / "skills" / skill / "SKILL.md").read_text(encoding="utf-8").startswith("---")
        )
        assert (target / "evals" / "task-1" / "prompt.md").is_file()

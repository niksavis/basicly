from __future__ import annotations

import importlib.util
import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / ".scripts"


def load(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    with pytest.MonkeyPatch.context() as paths:
        paths.syspath_prepend(str(SCRIPTS))
        spec.loader.exec_module(module)
    return module


repository = load("harness_trial_repository")
harness_trial_runner = load("harness_trial_runner")

FIXTURE = ROOT / "tests" / "fixtures" / "harness-repository-cases.json"


def _git(cwd: Path, *args: str) -> str:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    done = subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


@pytest.fixture
def case(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    origin = tmp_path / "mirrors" / "demo"
    origin.mkdir(parents=True)
    _git(origin, "init", "-q")
    _git(origin, "config", "user.name", "Test")
    _git(origin, "config", "user.email", "test@example.test")
    (origin / "calc.py").write_text("def double(x):\n    return x + x + 1\n")
    (origin / "test_calc.py").write_text("def test_old():\n    assert True\n")
    (origin / "AGENTS.md").write_text("rules\n")
    (origin / ".basicly").mkdir()
    (origin / ".basicly" / "kit.py").write_text("kit = 1\n")
    _git(origin, "add", "-A")
    _git(origin, "commit", "-qm", "base")
    base = _git(origin, "rev-parse", "HEAD")
    (origin / "calc.py").write_text("def double(x):\n    return x + x\n")
    (origin / "test_calc.py").write_text(
        "from calc import double\n\ndef test_double():\n    assert double(2) == 4\n"
    )
    (origin / "AGENTS.md").write_text("rules, changed\n")
    _git(origin, "commit", "-qam", "fix")
    fix = _git(origin, "rev-parse", "HEAD")
    monkeypatch.setenv(repository.MIRRORS, str(tmp_path / "mirrors"))
    return {
        "id": "demo-fix",
        "repository": {"url": "https://example.test/demo.git", "base": base, "fix": fix},
        "hidden_files": ["test_calc.py"],
        "hidden_checks": [["{python}", "-m", "pytest", "-q", "test_calc.py"]],
    }


def test_the_plain_form_holds_no_basicly_file_and_no_later_commit(
    case: dict[str, Any], tmp_path: Path
) -> None:
    workspace = tmp_path / "plain"

    repository.materialize(case, workspace, "plain")

    assert not (workspace / "AGENTS.md").exists()
    assert not (workspace / ".basicly").exists()
    assert "x + x + 1" in (workspace / "calc.py").read_text()
    assert _git(workspace, "rev-list", "--count", "HEAD") == "1"
    fix = case["repository"]["fix"]
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    found = subprocess.run(["git", "cat-file", "-e", fix], cwd=workspace, env=env, check=False)
    assert found.returncode != 0


def test_the_installed_form_keeps_the_basicly_files(case: dict[str, Any], tmp_path: Path) -> None:
    workspace = tmp_path / "installed"

    repository.materialize(case, workspace, "installed")

    assert (workspace / "AGENTS.md").read_text() == "rules\n"
    assert (workspace / ".basicly" / "kit.py").is_file()


def test_hidden_files_come_from_the_fix_and_the_fix_applies_without_them(
    case: dict[str, Any], tmp_path: Path
) -> None:
    workspace = tmp_path / "plain"
    repository.materialize(case, workspace, "plain")

    repository.install_hidden(case, workspace)
    assert "double(2) == 4" in (workspace / "test_calc.py").read_text()
    repository.apply_fix(case, workspace, "plain")

    assert (workspace / "calc.py").read_text().endswith("return x + x\n")
    assert not (workspace / "AGENTS.md").exists()


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"repository": {"url": "http://example.test/demo.git", "base": "a", "fix": "b"}}, "https"),
        ({"hidden_files": ["/abs/test.py"]}, "relative"),
        ({"hidden_files": []}, "relative"),
        (
            {"repository": {"url": "https://example.test/demo.git", "base": "a"}},
            "url, base and fix",
        ),
    ],
)
def test_a_malformed_case_is_refused(
    case: dict[str, Any], change: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        repository.spec({**case, **change})


def test_an_unknown_form_is_refused(case: dict[str, Any], tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unknown repository form"):
        repository.materialize(case, tmp_path / "w", "bare")


def test_the_runner_starts_the_plain_arm_in_the_plain_form(
    case: dict[str, Any], tmp_path: Path
) -> None:
    plain = tmp_path / "plain"
    installed = tmp_path / "installed"

    harness_trial_runner.start_workspace(plain, {**case, "arm_mode": "plain"})
    harness_trial_runner.start_workspace(installed, {**case, "arm_mode": "full-basicly"})

    assert not (plain / "AGENTS.md").exists()
    assert (installed / "AGENTS.md").exists()


def test_every_fixture_case_names_a_public_repository_and_hidden_inspection() -> None:
    cases = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]

    assert 6 <= len(cases) <= 10
    for item in cases:
        source = repository.spec(item)
        assert source["url"].startswith("https://github.com/")
        assert item["check"] in item["hidden_checks"]
        assert item["files"] == {} and item["task_setup"] == []
        assert "## Acceptance criteria" in item["prompt"]
    text = FIXTURE.read_text(encoding="utf-8")
    assert "/home/" not in text and "/tmp/" not in text

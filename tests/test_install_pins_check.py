from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest
import yaml

from basicly import release
from tests.release_repo_fixture import CURRENT, seeded

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "install-pins.yml"


def script() -> ModuleType:
    found = importlib.util.spec_from_file_location(
        "check_install_pins", ROOT / ".scripts" / "check_install_pins.py"
    )
    assert found is not None and found.loader is not None
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("state", "outcome"),
    [
        ("published", (0, f"install pins name published releases: v{CURRENT}")),
        ("unpublished", (1, f"install pins name unpublished releases: v{CURRENT}")),
        ("error", (1, f"gh release view failed for v{CURRENT}")),
    ],
)
def test_the_check_passes_only_when_every_pinned_tag_is_published(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    state: str,
    outcome: tuple[int, str],
) -> None:
    code, said = outcome
    repo = seeded(tmp_path)
    module = script()
    monkeypatch.setattr(module.release_pins, "release_state", lambda _root, _tag: state)

    assert module.main(["--root", str(repo)]) == code
    assert said in capsys.readouterr().out


def test_a_tree_without_pins_fails_the_check(tmp_path: Path) -> None:
    module = script()

    assert module.main(["--root", str(tmp_path)]) == 1


def test_the_workflow_runs_the_check_when_any_pin_file_changes() -> None:
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    triggers = workflow["on"]
    pin_files = {
        *(path.as_posix() for path in release.PIN_FILES),
        *release.PIN_GLOBS,
    }

    for event in ("pull_request", "push"):
        assert pin_files <= set(triggers[event]["paths"]), event
    assert triggers["push"]["branches"] == ["main"]
    commands = " ".join(
        step.get("run", "") for job in workflow["jobs"].values() for step in job["steps"]
    )
    assert ".scripts/check_install_pins.py" in commands

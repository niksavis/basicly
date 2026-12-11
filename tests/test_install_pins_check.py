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
RELEASE_WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"
NEWER = "0.6.0"


def script() -> ModuleType:
    found = importlib.util.spec_from_file_location(
        "check_install_pins", ROOT / ".scripts" / "check_install_pins.py"
    )
    assert found is not None and found.loader is not None
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


def released(tmp_path: Path, version: str) -> Path:
    repo = seeded(tmp_path)
    (repo / "CHANGELOG.md").write_text(
        f"# Changelog\n\n## [Unreleased]\n\n## v{version} - 2026-01-02\n", encoding="utf-8"
    )
    return repo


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
    repo = released(tmp_path, CURRENT)
    module = script()
    monkeypatch.setattr(module.release_pins, "release_state", lambda _root, _tag: state)

    assert module.main(["--root", str(repo)]) == code
    assert said in capsys.readouterr().out


@pytest.mark.parametrize(
    ("newest_state", "outcome"),
    [
        ("published", (1, f"v{NEWER} is published, but install pins name an older release")),
        ("unpublished", (0, f"install pins name published releases: v{CURRENT}")),
        ("error", (1, f"gh release view failed for v{NEWER}")),
    ],
)
def test_older_pins_pass_only_until_the_newest_release_is_published(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    newest_state: str,
    outcome: tuple[int, str],
) -> None:
    code, said = outcome
    repo = released(tmp_path, NEWER)
    states = {f"v{CURRENT}": "published", f"v{NEWER}": newest_state}
    module = script()
    monkeypatch.setattr(module.release_pins, "release_state", lambda _root, tag: states[tag])

    assert module.main(["--root", str(repo)]) == code
    assert said in capsys.readouterr().out


def test_a_stale_pin_is_named_with_the_command_that_moves_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = released(tmp_path, NEWER)
    module = script()
    monkeypatch.setattr(module.release_pins, "release_state", lambda _root, _tag: "published")

    assert module.main(["--root", str(repo)]) == 1
    said = capsys.readouterr().out
    assert f"README.md (v{CURRENT})" in said
    assert f"basicly release-pins {NEWER} --issue RECORD-ID" in said


def test_a_stale_version_fails_the_check_even_when_no_file_can_be_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = released(tmp_path, NEWER)
    module = script()
    monkeypatch.setattr(module.release_pins, "release_state", lambda _root, _tag: "published")
    monkeypatch.setattr(module.release, "pin_sites", lambda _root, _version: ())

    assert module.main(["--root", str(repo)]) == 1
    assert f"older release: v{CURRENT};" in capsys.readouterr().out


@pytest.mark.parametrize("heading", ["", "## 0.6.0 (2026-01-02)\n\n## v0.5.1 - 2026-01-01\n"])
def test_a_changelog_whose_newest_heading_is_not_a_release_fails_the_check(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    heading: str,
) -> None:
    repo = seeded(tmp_path)
    (repo / "CHANGELOG.md").write_text(
        f"# Changelog\n\n## [Unreleased]\n\n{heading}", encoding="utf-8"
    )
    module = script()
    monkeypatch.setattr(module.release_pins, "release_state", lambda _root, _tag: "published")

    assert module.main(["--root", str(repo)]) == 1
    assert "no release heading" in capsys.readouterr().out


def test_the_workflow_also_runs_after_a_release_and_every_day() -> None:
    triggers = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["on"]
    publisher = yaml.safe_load(RELEASE_WORKFLOW.read_text(encoding="utf-8"))["name"]

    assert triggers["workflow_run"] == {"workflows": [publisher], "types": ["completed"]}
    assert len(triggers["schedule"]) == 1
    minute, hour, *days = triggers["schedule"][0]["cron"].split()
    assert minute.isdigit() and hour.isdigit() and days == ["*", "*", "*"]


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

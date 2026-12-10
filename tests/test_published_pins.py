from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path
from types import ModuleType

import pytest
import yaml

from basicly.release import INSTALL_PIN_RE

ROOT = Path(__file__).resolve().parents[1]
SITE = (
    "<pre>uvx --from https://github.com/niksavis/basicly/releases/download/v0.70.1/"
    "basicly-0.70.1-py3-none-any.whl basicly</pre>\n"
    "<pre>uv tool install 'git+https://github.com/niksavis/basicly@v0.70.0#subdirectory=x'</pre>\n"
)


def script() -> ModuleType:
    found = importlib.util.spec_from_file_location(
        "check_published_pins", ROOT / ".scripts/check_published_pins.py"
    )
    assert found is not None and found.loader is not None
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


def test_the_gate_reads_the_same_pins_as_the_release_rewrite() -> None:
    assert script().INSTALL_PIN.pattern == INSTALL_PIN_RE.pattern


def test_every_pinned_tag_is_found(tmp_path: Path) -> None:
    page = tmp_path / "index.html"
    page.write_text(SITE, encoding="utf-8")

    assert script().pinned_tags([page]) == ["v0.70.0", "v0.70.1"]


@pytest.mark.parametrize(
    ("released", "expected"), [({"v0.70.0", "v0.70.1"}, "true"), ({"v0.70.0"}, "false")]
)
def test_the_site_deploys_only_when_every_pin_is_published(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    released: set[str],
    expected: str,
) -> None:
    module = script()
    page = tmp_path / "index.html"
    page.write_text(SITE, encoding="utf-8")
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setattr(
        module,
        "release_state",
        lambda tag, _repo: "published" if tag in released else "unpublished",
    )

    assert module.main(["--repo", "owner/name", str(page)]) == 0

    assert output.read_text(encoding="utf-8") == f"published={expected}\n"
    if expected == "false":
        assert "unpublished releases: v0.70.1" in capsys.readouterr().out


def test_a_site_without_pins_fails_the_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = script()
    page = tmp_path / "index.html"
    page.write_text("<p>no pin</p>\n", encoding="utf-8")
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))

    assert module.main(["--repo", "owner/name", str(page)]) == 1
    assert not output.exists()


def test_a_gh_failure_fails_the_gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    module = script()
    page = tmp_path / "index.html"
    page.write_text(SITE, encoding="utf-8")
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setattr(module, "release_state", lambda _tag, _repo: "error")

    assert module.main(["--repo", "owner/name", str(page)]) == 1
    assert not output.exists()


@pytest.mark.parametrize(
    ("returncode", "stdout", "stderr", "expected"),
    [
        (0, '{"isDraft": false}', "", "published"),
        (0, '{"isDraft": true}', "", "unpublished"),
        (1, "", "release not found\n", "unpublished"),
        (1, "", "HTTP 401: Bad credentials\n", "error"),
    ],
)
def test_the_release_state_reads_gh(
    monkeypatch: pytest.MonkeyPatch, returncode: int, stdout: str, stderr: str, expected: str
) -> None:
    module = script()
    done = subprocess.CompletedProcess([], returncode, stdout=stdout, stderr=stderr)
    monkeypatch.setattr(module.subprocess, "run", lambda *_args, **_kwargs: done)

    assert module.release_state("v0.70.1", "owner/name") == expected


def test_pages_deploys_only_after_the_pin_gate_passes() -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/pages.yml").read_text(encoding="utf-8"))
    jobs = workflow["jobs"]
    gate = " ".join(step.get("run", "") for step in jobs["pins"]["steps"])

    assert ".scripts/check_published_pins.py" in gate
    assert "site/index.html" in gate
    assert jobs["deploy"]["needs"] == "pins"
    assert "needs.pins.outputs.published == 'true'" in jobs["deploy"]["if"]
    assert "workflow_run" in workflow["on"]

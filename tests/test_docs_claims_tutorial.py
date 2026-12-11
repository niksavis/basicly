from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from tests.test_docs_claims import REPO, claims

if TYPE_CHECKING:
    import pytest

TUTORIAL_MD = "docs/tutorial/first-loop.md"


def _run(root: Path, mode: str) -> int:
    return claims.main([mode, "--root", str(root)])


def _pinned(root: Path) -> str:
    versions = claims._released_versions(root)
    readme = claims._readme_pin_version(root)
    return readme if readme in versions[:2] else versions[0]


def test_the_released_version_comes_from_the_newest_changelog_heading() -> None:

    version = claims._released_versions(REPO)[0]
    assert version.count(".") == 2
    assert f"## v{version} - " in (REPO / "CHANGELOG.md").read_text(encoding="utf-8")


def test_a_tutorial_install_pin_behind_the_release_fails_naming_the_line(
    work_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:

    path = work_repo / TUTORIAL_MD
    pinned = _pinned(work_repo)
    text = path.read_text(encoding="utf-8")
    assert f"/v{pinned}/" in text
    path.write_text(text.replace(f"/v{pinned}/", "/v0.0.1/"), encoding="utf-8")
    first = next(
        number
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
        if "/v0.0.1/" in line
    )

    assert _run(work_repo, "--check") == 1
    err = capsys.readouterr().err
    assert "[tutorial-versions]" in err
    assert f"{TUTORIAL_MD}:{first}: install pin v0.0.1 is not the released v{pinned}" in err


def _repin(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text
        .replace(f"@v{old}", f"@v{new}")
        .replace(f"/v{old}/", f"/v{new}/")
        .replace(f"basicly-{old}-", f"basicly-{new}-"),
        encoding="utf-8",
    )


def test_tutorial_pins_on_the_previous_release_pass_while_the_readme_pins_lag_too(
    work_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    previous = claims._released_versions(work_repo)[1]
    pinned = _pinned(work_repo)
    _repin(work_repo / "README.md", pinned, previous)
    _repin(work_repo / TUTORIAL_MD, pinned, previous)

    _run(work_repo, "--check")

    assert "install pin v" not in capsys.readouterr().err


def test_a_tutorial_pin_that_lags_alone_fails(
    work_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    current, previous = claims._released_versions(work_repo)[:2]
    pinned = _pinned(work_repo)
    _repin(work_repo / "README.md", pinned, current)
    _repin(work_repo / TUTORIAL_MD, pinned, previous)

    assert _run(work_repo, "--check") == 1
    assert f"install pin v{previous} is not the released v{current}" in capsys.readouterr().err


def test_a_stale_wheel_filename_refuses_even_when_its_release_tag_is_current(
    work_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = work_repo / TUTORIAL_MD
    pinned = _pinned(work_repo)
    text = path.read_text()
    assert f"basicly-{pinned}-py3-none-any.whl" in text
    path.write_text(text.replace(f"basicly-{pinned}-", "basicly-0.0.1-"))
    assert _run(work_repo, "--check") == 1
    assert "install pin v0.0.1" in capsys.readouterr().err


def test_a_tutorial_claim_naming_an_older_version_fails_naming_the_line(
    work_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:

    path = work_repo / TUTORIAL_MD
    current = claims._released_versions(work_repo)[0]
    text = path.read_text(encoding="utf-8")
    older = text.replace(f"basicly {current}", "basicly 0.0.1", 1)
    assert older != text, "the control: the claim names the released version to begin with"
    path.write_text(older, encoding="utf-8")

    assert _run(work_repo, "--check") == 1
    err = capsys.readouterr().err
    assert f"transcript quotes basicly 0.0.1, not the released {current}" in err


def test_the_quoted_output_names_no_version_for_a_tool_to_rewrite(work_repo: Path) -> None:

    text = (work_repo / TUTORIAL_MD).read_text(encoding="utf-8")

    assert "engine: basicly ..." in text, (
        "the page elides the version in what it presents as printed, so a release pins "
        "the command a reader types and never rewrites a line quoted as output"
    )
    assert "catalog: installed by basicly ... at ..." in text


def test_a_changelog_with_no_release_heading_is_a_loud_failure(
    work_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = work_repo / "CHANGELOG.md"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("\n## v", "\n## release v"), encoding="utf-8")

    assert _run(work_repo, "--check") == 1
    assert "no `## vX.Y.Z - YYYY-MM-DD` release heading found" in capsys.readouterr().err

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from basicly import commit, release, release_pins, tracker_agent
from tests.release_repo_fixture import CURRENT, _git, seeded

NEXT = "0.6.0"


def _published(_root: Path, _tag: str) -> str:
    return "published"


@pytest.fixture
def cut(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    repo = seeded(tmp_path)
    monkeypatch.setattr(release, "_regenerate", lambda _root: None)
    plan = release.plan_release(repo, NEXT, date="2026-07-26")
    result = release.run_release(repo, plan, issue_id="fx-1")
    assert not result.refused, result.refusals
    return repo


def test_the_cut_leaves_every_install_pin_on_the_published_tag(cut: Path) -> None:
    assert release.read_version(cut) == NEXT
    for rel in release.pin_paths(cut):
        text = (cut / rel).read_text(encoding="utf-8")
        assert f"v{NEXT}" not in text, rel
        assert f"v{CURRENT}" in text, rel


def test_moving_pins_after_the_publish_rewrites_every_pin_site_and_commits(cut: Path) -> None:
    result = release_pins.move_pins(cut, NEXT, issue_id="fx-1", state=_published)

    assert not result.refusals, result.refusals
    for rel in release.pin_paths(cut):
        text = (cut / rel).read_text(encoding="utf-8")
        assert f"v{NEXT}" in text and f"v{CURRENT}" not in text, rel
    subject = _git(cut, "log", "--format=%s", "-1").strip()
    assert subject == "chore(release): move install pins to the published release (fx-1)"
    commit.check_description(subject.split(": ", 1)[1].removesuffix(" (fx-1)"))
    assert f"v{CURRENT} -> v{NEXT}" in _git(cut, "log", "--format=%b", "-1")
    assert _git(cut, "status", "--porcelain").strip() == ""
    assert any("git push origin" in step for step in result.steps)


@pytest.mark.parametrize(
    ("state", "said"),
    [
        ("unpublished", f"v{NEXT} is not a published release"),
        ("error", f"gh release view v{NEXT} failed"),
    ],
)
def test_moving_pins_before_the_publish_is_refused(cut: Path, state: str, said: str) -> None:
    head = _git(cut, "rev-parse", "HEAD")

    result = release_pins.move_pins(cut, NEXT, issue_id="fx-1", state=lambda _r, _t: state)

    assert any(said in reason for reason in result.refusals), result.refusals
    assert _git(cut, "rev-parse", "HEAD") == head
    assert f"v{CURRENT}" in (cut / "README.md").read_text(encoding="utf-8")


def test_moving_pins_to_a_version_the_engine_is_not_at_is_refused(cut: Path) -> None:
    result = release_pins.move_pins(cut, "0.7.0", issue_id="fx-1", state=_published)

    assert any(f"the engine is at {NEXT}" in reason for reason in result.refusals)


def test_moving_pins_that_already_name_the_version_is_refused(cut: Path) -> None:
    release_pins.move_pins(cut, NEXT, issue_id="fx-1", state=_published)

    again = release_pins.move_pins(cut, NEXT, issue_id="fx-1", state=_published)

    assert any(f"already name v{NEXT}" in reason for reason in again.refusals)


def test_no_history_heading_names_the_version_that_the_next_pin_move_rewrites() -> None:
    root = Path(__file__).resolve().parents[1]
    headings = {
        version
        for rel in release.pin_paths(root)
        for version in re.findall(
            r"^#+ From v(\d+\.\d+\.\d+)", (root / rel).read_text(encoding="utf-8"), re.MULTILINE
        )
    }

    assert headings
    assert not headings & release_pins.pinned_versions(root)


def test_moving_pins_on_a_dirty_tree_is_refused(cut: Path) -> None:
    (cut / "stray.txt").write_text("dirt\n", encoding="utf-8")

    result = release_pins.move_pins(cut, NEXT, issue_id="fx-1", state=_published)

    assert any("not clean" in reason for reason in result.refusals)


def test_a_stale_pin_left_behind_restores_the_tree(
    cut: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(release, "_pin_re", lambda _v: re.compile(r"(?!x)x"))

    with pytest.raises(SystemExit, match="tree was restored"):
        release_pins.move_pins(cut, NEXT, issue_id="fx-1", state=_published)

    assert _git(cut, "status", "--porcelain").strip() == ""


def test_moving_pins_repins_the_committed_tracker_bootstrap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = seeded(tmp_path)
    launcher = tracker_agent.write_launch(repo, version=CURRENT, tool="basicly")
    before = launcher.read_text(encoding="utf-8")
    _git(repo, "add", ".basicly/tracker-bootstrap.py")
    _git(repo, "commit", "-qm", "chore: configure repository bootstrap")
    monkeypatch.setattr(release, "_regenerate", lambda _root: None)
    plan = release.plan_release(repo, NEXT, date="2026-07-26")
    assert not release.run_release(repo, plan, issue_id="fx-1").refused
    assert launcher.read_text(encoding="utf-8") == before

    assert not release_pins.move_pins(repo, NEXT, issue_id="fx-1", state=_published).refusals

    after = launcher.read_text(encoding="utf-8")
    assert after == before.replace(CURRENT, NEXT)
    assert f"/releases/download/v{NEXT}/basicly-{NEXT}-py3-none-any.whl" in after


def test_moving_pins_updates_the_wheel_tag_and_filename(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = seeded(tmp_path)
    readme = repo / "README.md"
    readme.write_text(
        f"https://github.com/niksavis/basicly/releases/download/v{CURRENT}/"
        f"basicly-{CURRENT}-py3-none-any.whl\n",
        encoding="utf-8",
    )
    _git(repo, "commit", "-qam", "test: wheel install pin")
    monkeypatch.setattr(release, "_regenerate", lambda _root: None)
    plan = release.plan_release(repo, NEXT, date="2026-07-26")
    assert not release.run_release(repo, plan, issue_id="fx-1").refused

    assert not release_pins.move_pins(repo, NEXT, issue_id="fx-1", state=_published).refusals

    assert readme.read_text(encoding="utf-8").endswith(
        f"/v{NEXT}/basicly-{NEXT}-py3-none-any.whl\n"
    )


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ((0, '{"isDraft": false}', ""), "published"),
        ((0, '{"isDraft": true}', ""), "unpublished"),
        ((1, "", "release not found\n"), "unpublished"),
        ((1, "", "HTTP 401: Bad credentials\n"), "error"),
        ((0, "not json", ""), "error"),
    ],
)
def test_the_release_state_reads_gh(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    answer: tuple[int, str, str],
    expected: str,
) -> None:
    returncode, stdout, stderr = answer
    done = subprocess.CompletedProcess([], returncode, stdout=stdout, stderr=stderr)
    monkeypatch.setattr(release_pins.gh_cli, "completed", lambda *_args, **_kwargs: done)

    assert release_pins.release_state(tmp_path, "v0.6.0") == expected


def test_a_missing_gh_is_an_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(release_pins.gh_cli, "completed", lambda *_args, **_kwargs: None)

    assert release_pins.release_state(tmp_path, "v0.6.0") == "error"

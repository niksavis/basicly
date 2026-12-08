from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / ".basicly" / "core" / "kit" / "orch"))

log = importlib.import_module("orch_lessons.log")
runnable = importlib.import_module("orch_relay.runnable")
runner = importlib.import_module("runner")

ON_PATH = {"git", "gh", "uv", "basicly", "test"}


def which(word: str) -> str | None:
    return f"/bin/{word}" if word in ON_PATH else None


class Probe:
    def __init__(self, refused: tuple[tuple[str, ...], ...] = ()) -> None:
        self.refused = refused
        self.calls: list[tuple[list[str], Path]] = []

    def __call__(self, argv: list[str], folder: Path) -> int:
        self.calls.append((argv, folder))
        return 2 if tuple(argv[:-1]) in self.refused else 0


def test_the_global_basicly_without_the_subcommand_is_refused_and_names_the_checkout(
    tmp_path: Path,
) -> None:
    probe = Probe(refused=(("basicly", "tracker", "merge"),))
    action = "basicly tracker merge basicly-0rco7fd --pr 365"
    with pytest.raises(log.RefusedError) as refused:
        runnable.check(action, tmp_path, which, probe)
    said = str(refused.value)
    assert "basicly tracker merge --help exits 2" in said and str(tmp_path) in said
    assert "uv run basicly tracker merge" in said
    assert probe.calls == [(["basicly", "tracker", "merge", "--help"], tmp_path)]


def test_the_uv_run_form_is_probed_in_the_checkout_and_accepted(tmp_path: Path) -> None:
    probe = Probe(refused=(("basicly", "tracker", "merge"),))
    runnable.check("uv run basicly tracker merge basicly-0rco7fd --pr 365", tmp_path, which, probe)
    assert probe.calls == [(["uv", "run", "basicly", "tracker", "merge", "--help"], tmp_path)]


@pytest.mark.parametrize(
    ("action", "word"),
    [
        ("In ../lanes/x: git fetch origin", "In"),
        ("git fetch origin; confirm origin/main is 5ace4d8", "confirm"),
        ("git fetch origin\nthen push it", "then"),
    ],
)
def test_a_prose_line_is_refused_by_name(tmp_path: Path, action: str, word: str) -> None:
    with pytest.raises(log.RefusedError, match=rf"first word '{word}' is not a command on PATH"):
        runnable.check(action, tmp_path, which, Probe())


def test_a_command_off_the_probe_list_is_checked_only_on_path(tmp_path: Path) -> None:
    probe = Probe()
    runnable.check("test 1 = 1\ngit push origin abc:main", tmp_path, which, probe)
    assert probe.calls == []


def test_the_probe_runs_the_command_without_a_shell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[list[str], float, str | None]] = []

    def fake_attempt(argv: list[str], timeout: float, cwd: str | None = None) -> object:
        seen.append((argv, timeout, cwd))
        return runner.Done(0, "", "")

    monkeypatch.setattr(runnable.runner, "attempt", fake_attempt)
    assert runnable.probe(["gh", "pr", "merge", "--help"], tmp_path) == 0
    assert seen == [(["gh", "pr", "merge", "--help"], runnable.PROBE_SECONDS, str(tmp_path))]


@pytest.mark.parametrize(
    ("repo", "made", "expected"),
    [("niksavis/basicly", "basicly", "basicly"), ("app", None, "."), ("ws", None, ".")],
)
def test_the_checkout_is_the_housed_project_folder_or_the_workspace(
    tmp_path: Path, repo: str, made: str | None, expected: str
) -> None:
    root = tmp_path / "ws"
    root.mkdir()
    if made:
        (root / made / ".git").mkdir(parents=True)
    assert runnable.checkout(repo, root) == (root / expected).resolve()


MERGE = "a" * 40
KEPT = "b" * 40
OTHER = "c" * 40


def parents(_folder: Path, commit: str) -> list[str]:
    return [KEPT, OTHER] if commit == MERGE else []


@pytest.mark.parametrize("parent", [1, 2])
def test_a_merge_revert_without_the_kept_parent_id_is_refused_with_both_ids(
    tmp_path: Path, parent: int
) -> None:
    action = f"git revert -m {parent} {MERGE}"
    with pytest.raises(log.RefusedError) as refused:
        runnable.check_revert(action, tmp_path, parents)
    said = str(refused.value)
    assert f"parent 1 is {KEPT}" in said and f"parent 2 is {OTHER}" in said
    assert f"git rev-parse {MERGE}^{parent}" in said


def test_a_merge_revert_that_names_the_kept_parent_is_accepted(tmp_path: Path) -> None:
    action = f'test "$(git rev-parse {MERGE}^1)" = {KEPT}\ngit revert -m 1 {MERGE}'
    runnable.check_revert(action, tmp_path, parents)


def test_a_merge_revert_that_names_the_other_parent_is_refused(tmp_path: Path) -> None:
    action = f'test "$(git rev-parse {MERGE}^1)" = {OTHER}\ngit revert -m 1 {MERGE}'
    with pytest.raises(log.RefusedError, match=r"parent 1 is"):
        runnable.check_revert(action, tmp_path, parents)

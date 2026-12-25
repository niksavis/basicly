from __future__ import annotations

import contextlib
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from basicly import lane_meta, lane_owner, lane_sweep, worktree
from tests.own_cleanup_fixture import ENV, cleanup, install_ledger
from tests.test_lane_branch import _commit, _git, _on_origin
from tests.test_worktree import _stub_provisioning, git_repo

__all__ = ["_stub_provisioning", "git_repo"]

LANE = "harness/lane"
NOW = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
CODE = "def b():\n    if b:\n        pass\n\n\n{}def c():\n{}    pass\n"


@dataclass
class Scene:
    main: Path
    folder: Path
    branch: str
    remote: bool
    act: Callable[[], object]

    def head(self) -> str:
        where = ["ls-remote", "origin"] if self.remote else ["for-each-ref"]
        found = _git(self.main, *where, f"refs/heads/{self.branch}").split()
        return found[0] if found else ""

    def push(self) -> None:
        _git(self.main, "push", "-q", "origin", "main")
        if self.remote:
            _git(self.folder, "push", "-q", "origin", f"HEAD:refs/heads/{self.branch}")


def _clean_up() -> None:
    with contextlib.suppress(SystemExit):
        worktree.cleanup("lane")


def _own(main: Path, _tmp: Path) -> Scene:
    return Scene(main, worktree.create("lane").path, LANE, False, _clean_up)


def _held(main: Path, _tmp: Path) -> Scene:
    folder = worktree.create("lane").path
    _git(folder, "switch", "-q", "-c", "harness/second")
    return Scene(main, folder, "harness/second", False, _clean_up)


def _pushed(main: Path, tmp: Path, branch: str = LANE) -> Scene:
    lane = worktree.create("lane").path
    _commit(lane, "lane.txt")
    _git(main, "merge", "-q", "--no-ff", "-m", "land the lane", LANE)
    folder = tmp / "elsewhere"
    _git(main, "worktree", "add", "-q", "-b", "elsewhere", str(folder), "main")
    return Scene(main, folder, branch, True, _clean_up)


def _extra(main: Path, tmp: Path) -> Scene:
    return _pushed(main, tmp, "harness/lane-2")


def _by_session(main: Path, tmp: Path) -> Scene:
    folder = worktree.create("lane").path
    lane_owner.record(worktree.session_file("lane", main), ENV)
    return Scene(main, folder, LANE, False, lambda: cleanup(main, tmp / "home"))


def _by_sweep(main: Path, _tmp: Path) -> Scene:
    folder = worktree.create("lane").path
    lane_meta.write(main, LANE, lane_meta.make("app-1", "me", "deliver", "", now=NOW))
    options = lane_sweep.Options(
        records=lambda _main: {"app-1": "closed"},
        comment=lambda *_: None,
        merged_heads=None,
        now=NOW,
        held=(main,),
    )
    me = {"BASICLY_TRACKER_SESSION": "me"}
    return Scene(main, folder, LANE, False, lambda: lane_sweep.sweep(main, me, options))


WAYS = {
    "own": _own,
    "held": _held,
    "origin": _pushed,
    "extra": _extra,
    "session": _by_session,
    "sweep": _by_sweep,
}
LOCAL = ["own", "held", "session", "sweep"]


@pytest.fixture
def scene(
    request: pytest.FixtureRequest,
    git_repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Scene:
    monkeypatch.chdir(git_repo)
    install_ledger(monkeypatch)
    _commit(git_repo, "code.py", CODE.format("    ", "    "))
    _commit(git_repo, "f.py", "one\n")
    _on_origin(git_repo, tmp_path)
    _git(git_repo, "remote", "set-head", "origin", "main")
    return WAYS[request.param](git_repo, tmp_path)


def _content_in_a_merge(scene: Scene) -> None:
    first = _commit(scene.folder, "s.txt")
    _commit(scene.main, "sibling.txt")
    _git(scene.folder, "merge", "-q", "--no-ff", "--no-commit", "main")
    (scene.folder / "evil.txt").write_text("only in the merge\n", encoding="utf-8")
    _git(scene.folder, "add", "evil.txt")
    _git(scene.folder, "commit", "-q", "-m", "merge main")
    _git(scene.main, "cherry-pick", first)


def _only_the_indent_differs(scene: Scene) -> None:
    _commit(scene.folder, "code.py", CODE.format("", ""))
    _commit(scene.main, "code.py", CODE.format("  ", "  "))


def _only_the_line_ends_differ(scene: Scene) -> None:
    for where, end in ((scene.folder, b"\r\n"), (scene.main, b"\n")):
        (where / "ends.txt").write_bytes(b"one" + end)
        _git(where, "-c", "core.autocrlf=false", "add", "ends.txt")
        _git(where, "commit", "-q", "-m", "add ends")


def _a_hidden_submodule_bump(scene: Scene) -> None:
    lines = ['[submodule "mod"]', "path = mod", "url = ./mod", "ignore = all", ""]
    _commit(scene.main, ".gitmodules", "\n".join(lines))
    pointer = f"160000,{_git(scene.main, 'rev-parse', 'HEAD')},mod"
    _git(scene.folder, "update-index", "--add", "--cacheinfo", pointer)
    (scene.folder / "mod").mkdir()
    _commit(scene.folder, "q.txt")
    _commit(scene.main, "q.txt")


def _an_idea_between_two_merges(scene: Scene) -> None:
    _commit(scene.folder, "l.txt")
    moved = _commit(scene.main, "f.py", "two\n")
    _commit(scene.folder, "l2.txt")
    lane = _git(scene.folder, "rev-parse", "HEAD")
    _git(scene.main, "merge", "-q", "--no-ff", "-m", "land the first part", lane)
    _git(scene.folder, "merge", "-q", "--no-ff", "-m", "merge main", moved)
    _commit(scene.folder, "f.py", "my unlanded idea\n")
    _commit(scene.folder, "f.py", "two\n")


def _an_empty_commit(scene: Scene) -> None:
    for where, text in ((scene.folder, "a note"), (scene.main, "start the checks")):
        _git(where, "commit", "-q", "--allow-empty", "-m", text)


def _an_empty_commit_beside_landed_work(scene: Scene) -> None:
    first = _commit(scene.folder, "work.txt")
    _an_empty_commit(scene)
    _git(scene.main, "cherry-pick", first)


def _an_idea_then_the_text_of_main(scene: Scene) -> None:
    _commit(scene.folder, "f.py", "my unlanded idea\n")
    _commit(scene.main, "f.py", "two\n")
    _commit(scene.folder, "f.py", "two\n")


def _the_same_edit_at_another_place(scene: Scene) -> None:
    step = "    step: run\n"
    jobs = [f"job_{name}:\n" + step * 8 for name in "ab"]
    edited = [f"job_{name}:\n" + step * 4 + "    limit: 5\n" + step * 4 for name in "ab"]
    _commit(scene.main, "jobs.yml", "".join(jobs))
    _git(scene.folder, "merge", "-q", "--ff-only", "main")
    _commit(scene.folder, "jobs.yml", edited[0] + jobs[1])
    _commit(scene.main, "jobs.yml", jobs[0] + edited[1])


def _landed_by_a_squash(scene: Scene) -> None:
    _commit(scene.folder, "one.txt")
    head = _commit(scene.folder, "two.txt")
    _commit(scene.main, "sibling.txt")
    _git(scene.main, "merge", "-q", "--squash", head)
    _git(scene.main, "commit", "-q", "-m", "land as one")


def _landed_by_a_rebase(scene: Scene) -> None:
    _commit(scene.folder, "one.txt")
    head = _commit(scene.folder, "two.txt")
    _commit(scene.main, "sibling.txt")
    _git(scene.main, "cherry-pick", f"main..{head}")


UNLANDED = [
    _an_idea_then_the_text_of_main,
    _the_same_edit_at_another_place,
    _landed_by_a_squash,
    _landed_by_a_rebase,
    _content_in_a_merge,
    _only_the_indent_differs,
    _only_the_line_ends_differ,
    _a_hidden_submodule_bump,
    _an_idea_between_two_merges,
    _an_empty_commit,
    _an_empty_commit_beside_landed_work,
]


def _stays(scene: Scene) -> None:
    head = scene.head()
    assert head == _git(scene.folder, "rev-parse", "HEAD")

    scene.act()

    if scene.head() != head:
        bundles = [*(worktree.worktrees_root(scene.main) / ".bundles").glob("*.bundle")]
        assert any(head in _git(scene.main, "bundle", "list-heads", str(b)) for b in bundles)


@pytest.mark.parametrize("scene", WAYS, indirect=True)
@pytest.mark.parametrize("work", UNLANDED)
def test_no_way_deletes_work_that_the_base_lacks(
    scene: Scene, work: Callable[[Scene], None]
) -> None:
    work(scene)
    scene.push()

    _stays(scene)


@pytest.mark.parametrize("scene", WAYS, indirect=True)
def test_no_way_deletes_work_that_only_an_unpushed_base_holds(scene: Scene) -> None:
    head = _commit(scene.folder, "work.txt")
    if scene.remote:
        _git(scene.folder, "push", "-q", "origin", f"HEAD:refs/heads/{scene.branch}")
    _git(scene.main, "merge", "-q", "--no-ff", "-m", "land", head)

    _stays(scene)


@pytest.mark.parametrize("scene", ["own", "held"], indirect=True)
def test_a_base_with_no_tracking_ref_proves_nothing(scene: Scene) -> None:
    head = _commit(scene.folder, "work.txt")
    _git(scene.main, "merge", "-q", "--no-ff", "-m", "land", head)
    _git(scene.main, "remote", "set-head", "origin", "--delete")
    _git(scene.main, "update-ref", "-d", "refs/remotes/origin/main")

    _stays(scene)


@pytest.mark.parametrize("scene", WAYS, indirect=True)
@pytest.mark.parametrize("form", ["{}", "heads/{}", "remotes/origin/{}", "refs/remotes/origin/{}"])
def test_no_way_deletes_the_base_of_another_lane(scene: Scene, form: str) -> None:
    head = _commit(scene.folder, "work.txt")
    _git(scene.main, "merge", "-q", "--no-ff", "-m", "land", head)
    child = worktree.worktrees_root(scene.main) / "child"
    worktree.save_session(
        worktree.Session("child", "harness/child", form.format(scene.branch), head, str(child), ""),
        scene.main,
    )
    scene.push()

    scene.act()

    assert scene.head() == head


@pytest.mark.parametrize("scene", ["origin", "extra"], indirect=True)
def test_no_way_deletes_the_base_of_the_lane_itself(scene: Scene) -> None:
    _based_on(scene, scene.branch)
    head = _commit(scene.folder, "work.txt")
    scene.push()
    _git(scene.main, "fetch", "-q", "origin")

    scene.act()

    assert scene.head() == head


def _based_on(scene: Scene, base: str) -> None:
    record = worktree.load_session("lane", scene.main)
    assert record is not None
    worktree.save_session(replace(record, base=base), scene.main)


@pytest.mark.parametrize("scene", ["own", "held", "origin", "extra"], indirect=True)
def test_a_base_that_is_another_name_of_the_branch_proves_nothing(scene: Scene) -> None:
    _based_on(scene, "next")
    head = _commit(scene.folder, "work.txt")
    scene.push()
    holder = Path(_git(scene.main, "remote", "get-url", "origin")) if scene.remote else scene.main
    _git(holder, "symbolic-ref", "refs/heads/next", f"refs/heads/{scene.branch}")
    _git(scene.main, "fetch", "-q", "origin")

    scene.act()

    assert scene.head() == head


@pytest.mark.parametrize("scene", ["sweep"], indirect=True)
def test_a_default_branch_that_is_another_name_of_the_branch_proves_nothing(scene: Scene) -> None:
    head = _commit(scene.folder, "work.txt")
    _git(scene.main, "symbolic-ref", "refs/remotes/origin/main", f"refs/heads/{LANE}")

    scene.act()

    assert scene.head() == head


@pytest.mark.parametrize("scene", WAYS, indirect=True)
def test_a_shallow_history_keeps_the_branch(scene: Scene) -> None:
    head = _commit(scene.folder, "work.txt")
    _commit(scene.main, "sibling.txt")
    _git(scene.main, "cherry-pick", head)
    scene.push()
    (scene.main / ".git" / "shallow").write_text(
        f"{_git(scene.main, 'rev-list', '--max-parents=0', 'main')}\n", encoding="utf-8"
    )

    _stays(scene)


@pytest.mark.parametrize("scene", WAYS, indirect=True)
def test_every_way_deletes_a_branch_whose_last_commit_the_base_holds(scene: Scene) -> None:
    head = _commit(scene.folder, "one.txt")
    _commit(scene.main, "sibling.txt")
    _git(scene.main, "merge", "-q", "--no-ff", "-m", "land", head)
    _git(scene.main, "revert", "--no-edit", "-m", "1", "HEAD")
    scene.push()

    scene.act()

    assert scene.head() == ""


@pytest.mark.parametrize("scene", ["sweep"], indirect=True)
def test_the_sweep_removes_a_merged_lane_whose_folder_was_deleted_by_hand(scene: Scene) -> None:
    head = _commit(scene.folder, "work.txt")
    _git(scene.main, "merge", "-q", "--no-ff", "-m", "land", head)
    scene.push()
    scene.folder.rename(scene.folder.with_name("moved-away"))

    scene.act()

    assert scene.head() == ""


def test_a_branch_that_can_be_the_default_of_origin_stays(
    git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(git_repo)
    _on_origin(git_repo, tmp_path)
    folder = tmp_path / "loose"
    _git(git_repo, "worktree", "add", "-q", "-b", "develop", str(folder), "main")
    head = _git(folder, "rev-parse", "HEAD")

    worktree.cleanup("loose")

    assert _git(git_repo, "rev-parse", "refs/heads/develop") == head


def test_a_merge_into_another_branch_does_not_prove_the_lane(
    git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _on_origin(git_repo, tmp_path)
    asked: list[str] = []

    def answer(argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        asked.extend(argv)
        return subprocess.CompletedProcess(argv, 0, "[]", "")

    monkeypatch.setattr(lane_sweep, "run", answer)

    assert lane_sweep.gh_merged_heads(git_repo, LANE) == []
    assert asked[asked.index("--base") + 1] == "main"

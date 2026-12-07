from __future__ import annotations

import json
import subprocess  # nosec B404
import sys
from pathlib import Path

import pytest

from basicly import (
    merge,
    verify,
)
from basicly.worktree import Session
from tests import fake_tracker, flipped_tracker


class _Proc:
    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class _FakeGit:
    def __init__(self, responses: dict[str, _Proc]) -> None:
        self.responses = responses
        self.calls: list[list[str]] = []

    def __call__(self, args, **_kwargs):
        self.calls.append(args)
        for key in (" ".join(args), args[0]):
            if key in self.responses:
                return self.responses[key]
        raise AssertionError(f"unstubbed git subcommand {args[0]!r}: git {' '.join(args)}")

    def ran(self, subcommand: str) -> bool:
        return any(call[0] == subcommand for call in self.calls)


def _patch_git[T](monkeypatch: pytest.MonkeyPatch, fake: T) -> T:

    monkeypatch.setattr(merge, "git", fake)
    return fake


def test_an_unstubbed_git_subcommand_fails_the_test_naming_itself() -> None:

    with pytest.raises(AssertionError, match=r"unstubbed git subcommand 'bisect': git bisect"):
        _FakeGit({})(["bisect", "start"])


def _session() -> Session:
    return Session(
        name="feat",
        branch="harness/feat",
        base="main",
        base_head="abc123",
        worktree_path="/tmp/repo.worktrees/feat",
        created_at="2026-07-14T00:00:00Z",
    )


_OWN_COMMITS = "rev-list --count abc123..harness/feat"

_AHEAD_OF_BASE = "rev-list --count main..harness/feat"
_HAS_WORK = {_AHEAD_OF_BASE: _Proc(0, "1")}

_REPLAY_CLEAN = {
    "rev-list --merges main..harness/feat": _Proc(0, ""),
    "rev-parse harness/feat": _Proc(0, ""),
    "ls-tree": _Proc(0, ""),
    "merge-tree": _Proc(0, "merged-tree\n"),
    "diff": _Proc(0, ""),
}


@pytest.fixture
def base_ready(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(merge, "load_session", lambda _n, _r: _session())
    monkeypatch.setattr(merge, "current_branch", lambda _r: "main")


def test_probe_merge_safe_and_conflicts(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _patch_git(monkeypatch, _FakeGit({"merge-tree": _Proc(0)}))
    assert merge.probe_merge(tmp_path, "main", "harness/feat").safe is True

    _patch_git(monkeypatch, _FakeGit({"merge-tree": _Proc(1, "treeoid\nsrc/a.py\nsrc/b.py")}))
    probe = merge.probe_merge(tmp_path, "main", "harness/feat")
    assert probe.safe is False
    assert probe.conflicts == ("src/a.py", "src/b.py")


def test_commit_tracker_state_commits_beads_only_dirt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _FakeGit({
        "status": _Proc(
            0, " M .basicly/ledger/events-0001.jsonl\n?? .basicly/ledger/events-0002.jsonl\n"
        ),
        "add": _Proc(0),
        "commit": _Proc(0),
    })
    _patch_git(monkeypatch, fake)
    flipped_tracker.refuse_spawn(monkeypatch)

    assert merge.commit_tracker_state(tmp_path, "basicly-x") is True
    assert ["add", ".basicly/ledger"] in fake.calls
    commit = next(call for call in fake.calls if call[0] == "commit")
    assert "(basicly-x)" in commit[-1] and commit[-1].startswith("chore(tracker):")


def test_commit_tracker_state_refuses_mixed_dirt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _FakeGit({"status": _Proc(0, " M src/app.py\n M .basicly/ledger/events-0001.jsonl\n")})
    _patch_git(monkeypatch, fake)

    assert merge.commit_tracker_state(tmp_path, "basicly-x") is False
    assert not fake.ran("commit")

    fake_clean = _FakeGit({"status": _Proc(0, "")})
    _patch_git(monkeypatch, fake_clean)
    assert merge.commit_tracker_state(tmp_path, "basicly-x") is False


def test_no_engine_module_builds_a_tracker_sync() -> None:

    def argv_sites(surface: str) -> list[str]:
        return sorted(
            path.name
            for path in sorted(Path(merge.__file__).parent.glob("*.py"))
            if f'["{surface}"' in path.read_text(encoding="utf-8")
        )

    assert argv_sites("close") != []
    assert argv_sites("sync") == []


def test_a_count_git_cannot_answer_is_reported_as_uncounted_not_as_zero(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:

    _patch_git(monkeypatch, _FakeGit({"rev-list": _Proc(0, "4")}))
    assert merge.carried_commits(tmp_path, "main", "harness/feat") == 4

    for proc in (_Proc(128, ""), _Proc(0, "not-a-number"), _Proc(1, "4")):
        _patch_git(monkeypatch, _FakeGit({"rev-list": proc}))
        assert merge.carried_commits(tmp_path, "main", "harness/feat") is None


def test_is_ancestor_reads_any_git_failure_as_not_proved(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:

    for code in (1, 128, 2):
        _patch_git(monkeypatch, _FakeGit({"merge-base": _Proc(code)}))
        assert merge.is_ancestor(tmp_path, "harness/feat", "main") is False
    _patch_git(monkeypatch, _FakeGit({"merge-base": _Proc(0)}))
    assert merge.is_ancestor(tmp_path, "harness/feat", "main") is True


def test_branch_head_is_none_for_a_ref_that_does_not_resolve(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_git(monkeypatch, _FakeGit({"rev-parse": _Proc(128, "")}))
    assert merge.branch_head(tmp_path, "harness/gone") is None
    _patch_git(monkeypatch, _FakeGit({"rev-parse": _Proc(0, "abc123\n")}))
    assert merge.branch_head(tmp_path, "harness/feat") == "abc123"


def test_missed_couplings_attributes_only_the_lanes_that_touched_the_paths() -> None:
    landed = [("early", ("docs/x.md",)), ("culprit", ("src/shared.py", "src/other.py"))]
    assert merge.missed_couplings(("src/shared.py",), landed) == ("culprit",)
    assert merge.missed_couplings((), landed) == ()
    assert merge.missed_couplings(("src/none.py",), landed) == ()


def test_missed_couplings_ignores_a_tracker_collision() -> None:
    landed = [
        ("a", (".basicly/ledger/events-0001.jsonl",)),
        ("b", (".basicly/ledger/events-0001.jsonl", "src/x.py")),
    ]
    assert merge.missed_couplings((".basicly/ledger/events-0001.jsonl",), landed) == ()
    assert merge.missed_couplings((".basicly/ledger/events-0001.jsonl", "src/x.py"), landed) == (
        "b",
    )


def test_coupled_lanes_reads_the_declared_scope_not_the_landed_diff() -> None:
    scopes = {"wide": ("src/**",), "narrow": ("src/shared.py",), "elsewhere": ("docs/**",)}
    assert merge.coupled_lanes(("src/shared.py",), scopes, bounced="me") == ("narrow", "wide")
    assert merge.coupled_lanes(("src/other.py",), scopes, bounced="me") == ("wide",)
    assert merge.coupled_lanes(("README.md",), scopes, bounced="me") == ()
    assert merge.coupled_lanes((), scopes, bounced="me") == ()


def test_coupled_lanes_is_free_of_dict_order_and_never_self_blames() -> None:
    scopes = {"z": ("src/shared.py",), "a": ("src/shared.py",), "self": ("src/shared.py",)}
    forward = merge.coupled_lanes(("src/shared.py",), scopes, bounced="self")
    backward = merge.coupled_lanes(
        ("src/shared.py",), dict(reversed(list(scopes.items()))), bounced="self"
    )
    assert forward == ("a", "z") and backward == forward


def test_coupled_lanes_ignores_a_tracker_collision() -> None:
    scopes = {"a": (".beads/**",), "b": ("src/x.py",)}
    assert merge.coupled_lanes((".basicly/ledger/events-0001.jsonl",), scopes, bounced="me") == ()
    assert merge.coupled_lanes(
        (".basicly/ledger/events-0001.jsonl", "src/x.py"), scopes, bounced="me"
    ) == ("b",)


def test_out_of_scope_paths_reports_only_what_no_declared_glob_covers() -> None:
    scope = ("src/basicly/merge.py", "tests/test_merge.py")
    changed = ("src/basicly/merge.py", "tests/test_merge.py", "src/basicly/loop.py", "README.md")
    assert merge.out_of_scope_paths(changed, scope) == ("README.md", "src/basicly/loop.py")
    assert merge.out_of_scope_paths(("src/basicly/merge.py",), scope) == ()
    assert merge.out_of_scope_paths((), scope) == ()


def test_out_of_scope_paths_is_sorted_and_deduplicated() -> None:
    changed = ("z.py", "a.py", "z.py", "  m.py  ", "")
    assert merge.out_of_scope_paths(changed, ("src/**",)) == ("a.py", "m.py", "z.py")


def test_out_of_scope_paths_says_nothing_when_nothing_was_declared() -> None:
    assert merge.out_of_scope_paths(("anything.py", "else.py"), ()) == ()


def test_out_of_scope_paths_never_faults_a_lane_for_the_tracker() -> None:
    changed = (".basicly/ledger/events-0001.jsonl", ".basicly/ledger/events-0002.jsonl", "src/x.py")
    assert merge.out_of_scope_paths(changed, ("docs/**",)) == ("src/x.py",)


def test_branch_changed_paths_diffs_against_the_merge_base(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _FakeGit({"diff": _Proc(0, "b.py\na.py\n\n")})
    _patch_git(monkeypatch, fake)
    assert merge.branch_changed_paths(tmp_path, "main", "harness/feat") == ("a.py", "b.py")
    assert fake.calls == [["diff", "--name-only", "main...harness/feat"]]


def test_branch_changed_paths_is_empty_when_git_cannot_answer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_git(monkeypatch, _FakeGit({"diff": _Proc(128, "fatal: bad revision\n")}))
    assert merge.branch_changed_paths(tmp_path, "main", "harness/gone") == ()


def test_attribute_couplings_considers_every_landing_of_the_pass(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    scopes = {"early": ("docs/**",), "late": ("src/shared.py",)}
    monkeypatch.setattr(
        merge.decompose, "bead_class_and_scope", lambda _r, bead: ("task", scopes[bead])
    )
    collisions = [("bounced", ("src/shared.py",))]

    forward = merge.attribute_couplings(tmp_path, collisions, ["early", "late"])
    backward = merge.attribute_couplings(tmp_path, collisions, ["late", "early"])

    assert forward == {"bounced": ("late",)} and backward == forward
    assert merge.attribute_couplings(tmp_path, collisions, []) == {}


def test_record_coupling_writes_the_pair_in_a_canonical_direction(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[list[str]] = []
    fake_tracker.install(monkeypatch, lambda _r, args: calls.append(args) or _Proc(0))

    merge.record_coupling(tmp_path, "epic.2", "epic.1")
    merge.record_coupling(tmp_path, "epic.1", "epic.2")

    assert calls == [["dep", "add", "epic.1", "epic.2", "-t", "related"]] * 2


def test_landing_order_lands_a_dependency_before_its_dependent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    deps = {"b2": frozenset({"b1"}), "b1": frozenset(), "b3": frozenset({"b2"})}
    monkeypatch.setattr(merge, "blocking_dependencies", lambda _r, bead: deps[bead])

    ordered = merge.landing_order(tmp_path, [("c", "b3"), ("b", "b2"), ("a", "b1")])

    assert [bead for _, bead in ordered] == ["b1", "b2", "b3"]


def test_landing_order_is_stable_for_independent_lanes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(merge, "blocking_dependencies", lambda _r, _bead: frozenset())
    items = [("c", "b3"), ("a", "b1"), ("b", "b2")]
    assert merge.landing_order(tmp_path, items) == items


def test_landing_order_keeps_an_unresolvable_cycle_queued(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    deps = {"b1": frozenset({"b2"}), "b2": frozenset({"b1"})}
    monkeypatch.setattr(merge, "blocking_dependencies", lambda _r, bead: deps[bead])
    items = [("a", "b1"), ("b", "b2")]
    assert merge.landing_order(tmp_path, items) == items


def test_landing_order_ignores_dependencies_outside_the_queue(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(merge, "blocking_dependencies", lambda _r, _bead: frozenset({"elsewhere"}))
    items = [("a", "b1"), ("b", "b2")]
    assert merge.landing_order(tmp_path, items) == items


def test_blocking_dependencies_reads_the_br_show_payload_shape(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:

    payload = (
        '[{"id":"b2","dependencies":['
        '{"id":"b1","title":"lane","status":"open","dependency_type":"blocks"},'
        '{"id":"epic","title":"e","status":"open","dependency_type":"parent-child"}]}]'
    )
    fake_tracker.install(monkeypatch, lambda _r, _args: _Proc(0, payload))
    assert merge.blocking_dependencies(tmp_path, "b2") == frozenset({"b1"})


def test_blocking_dependencies_also_reads_the_echo_payload_shape(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    payload = (
        '{"id":"b2","dependencies":['
        '{"issue_id":"b2","depends_on_id":"b1","type":"blocks"},'
        '{"issue_id":"b2","depends_on_id":"epic","type":"parent-child"}]}'
    )
    fake_tracker.install(monkeypatch, lambda _r, _args: _Proc(0, payload))
    assert merge.blocking_dependencies(tmp_path, "b2") == frozenset({"b1"})


def test_blocking_dependencies_degrades_when_br_is_unavailable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake_tracker.install(monkeypatch, lambda _r, _args: None)
    assert merge.blocking_dependencies(tmp_path, "b2") == frozenset()
    fake_tracker.install(monkeypatch, lambda _r, _args: _Proc(0, "not json"))
    assert merge.blocking_dependencies(tmp_path, "b2") == frozenset()


_FAILED = verify.VerifyReport("full", (verify.CheckResult("pytest", "fail", 1),))
_GREEN = verify.VerifyReport("full", (verify.CheckResult("pytest", "pass", 0),))


_TRACKER_WIDE = (
    "E       AssertionError: assert ['basicly-tcm...east 128,000'] == []\n"
    "E         Left contains one more item: 'basicly-tcmy.5 completed at an estimate "
    "of 128,000, above working_set_max 72,000; raise it to at least 128,000'\n"
)


def test_foreign_dirt_names_only_the_paths_outside_beads(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _FakeGit({
        "status": _Proc(0, " M src/app.py\n M .basicly/ledger/events-0001.jsonl\n?? .gitignore\n")
    })
    _patch_git(monkeypatch, fake)

    assert merge.foreign_dirt(tmp_path) == ("src/app.py", ".gitignore")


def test_foreign_dirt_is_empty_for_a_tracker_only_tree(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_git(
        monkeypatch, _FakeGit({"status": _Proc(0, " M .basicly/ledger/events-0001.jsonl\n")})
    )
    assert merge.foreign_dirt(tmp_path) == ()


def test_the_warning_names_the_blocking_paths_and_the_recovery(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_git(monkeypatch, _FakeGit({"status": _Proc(0, " M .gitignore\n")}))

    warning = merge.skipped_tracker_commit_warning(tmp_path)

    assert "tracker state NOT committed" in warning
    assert ".gitignore" in warning
    assert "stash or commit" in warning and "re-run the advance" in warning


def test_the_warning_is_empty_when_nothing_foreign_is_dirty(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_git(monkeypatch, _FakeGit({"status": _Proc(0, "")}))
    assert merge.skipped_tracker_commit_warning(tmp_path) == ""


_REBUILD_SCRIPT = """\
import json
import pathlib

sources = sorted(p.name for p in pathlib.Path("sources").glob("*.txt"))
pathlib.Path("manifest.json").write_text(json.dumps(sources, indent=2) + "\\n", encoding="utf-8")
"""

_REBUILD_PLAN = """\
import pathlib

names = sorted(p.stem for p in pathlib.Path("sources").glob("*.txt"))
plan = pathlib.Path("plan.md")
head, _, rest = plan.read_text(encoding="utf-8").partition("<!-- begin -->\\n")
_, _, tail = rest.partition("<!-- end -->\\n")
body = "sources: " + ", ".join(names) + "\\n"
plan.write_text(head + "<!-- begin -->\\n" + body + "<!-- end -->\\n" + tail, encoding="utf-8")
"""

_PLAN_SEED = """\
# Plan

hand-authored line

filler the lanes never touch, so git sees two hunks
and not one spanning the marker
and a third line of it

<!-- begin -->
<!-- end -->

trailing prose
"""


def _git_here(cwd: Path, *args: str) -> str:
    proc = subprocess.run(  # nosec B603 B607
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    )
    return proc.stdout.strip()


def _add_source(tree: Path, name: str) -> None:
    (tree / "sources" / f"{name}.txt").write_text(f"{name}\n", encoding="utf-8")
    for script in ("rebuild.py", "rebuild_plan.py"):
        subprocess.run(  # nosec B603
            [sys.executable, script], cwd=tree, check=True, capture_output=True
        )
    _git_here(tree, "add", "-A")
    _git_here(tree, "commit", "-m", f"add {name}")


def _seed_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "sources").mkdir(parents=True)
    _git_here(tmp_path, "init", "-q", "-b", "main", str(repo))
    _git_here(repo, "config", "user.email", "tester@example.invalid")
    _git_here(repo, "config", "user.name", "tester")
    (repo / "rebuild.py").write_text(_REBUILD_SCRIPT, encoding="utf-8")
    (repo / "rebuild_plan.py").write_text(_REBUILD_PLAN, encoding="utf-8")
    (repo / "plan.md").write_text(_PLAN_SEED, encoding="utf-8")
    (repo / "basicly.toml").write_text(
        "[worktree.regenerate_commands]\n"
        f'"manifest.json" = [{json.dumps(sys.executable)}, "rebuild.py"]\n'
        f'"plan.md" = [{json.dumps(sys.executable)}, "rebuild_plan.py"]\n',
        encoding="utf-8",
    )
    _add_source(repo, "a")
    return repo


def _lane_worktree(tmp_path: Path, repo: Path) -> Session:
    lane = tmp_path / "feat"
    base_head = _git_here(repo, "rev-parse", "main")
    _git_here(repo, "worktree", "add", "-q", "-b", "harness/feat", str(lane), "main")
    return Session(
        name="feat",
        branch="harness/feat",
        base="main",
        base_head=base_head,
        worktree_path=str(lane),
        created_at="2026-08-06T00:00:00Z",
    )


@pytest.fixture
def diverged_lane(tmp_path: Path) -> tuple[Path, Session]:
    repo = _seed_repo(tmp_path)
    session = _lane_worktree(tmp_path, repo)
    _add_source(Path(session.path), "c")
    _add_source(repo, "b")
    return repo, session


@pytest.fixture
def adding_lane(tmp_path: Path) -> tuple[Path, Session]:

    repo = _seed_repo(tmp_path)
    session = _lane_worktree(tmp_path, repo)
    lane = Path(session.path)
    (lane / "sources" / "d.txt").write_text("d\n", encoding="utf-8")
    _git_here(lane, "add", "-A")
    _git_here(lane, "commit", "-m", "add d")
    return repo, session

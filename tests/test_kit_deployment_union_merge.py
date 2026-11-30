from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.kit_deployment_helpers import (
    CLOCK,
    LEDGER_RELATIVE,
    LOG_RULE,
    PENDING_RULE,
    drop_lines,
    events,
    gate,
    git,
    git_env,
    make_host,
    run_gate,
)

TEXT_ONLY_RULE = "events-*.jsonl -text"


@pytest.fixture
def env(tmp_path: Path) -> dict[str, str]:
    return git_env(tmp_path)


@pytest.fixture
def host(tmp_path: Path, env: dict[str, str]) -> Path:
    return make_host(tmp_path / "host", env)


def _append(ledger: Path, record: str) -> None:
    events.append(
        ledger,
        [events.Draft(record, events.KIND_CREATED, {"title": f"record {record}"})],
        actor="test",
        clock=lambda: CLOCK,
    )


def _two_appends(host: Path, env: dict[str, str]) -> Path:

    ledger = host / LEDGER_RELATIVE
    _append(ledger, "basicly-base")
    git(host, env, "add", "-A")
    git(host, env, "commit", "-qm", "base")
    for agent in ("a", "b"):
        git(host, env, "checkout", "-qb", f"agent-{agent}", "main")
        _append(ledger, f"basicly-{agent}")
        git(host, env, "add", "-A")
        git(host, env, "commit", "-qm", f"agent {agent} appends")
    return ledger


def _merge(host: Path, env: dict[str, str], onto: str, other: str) -> subprocess.CompletedProcess:
    git(host, env, "checkout", "-q", onto)
    return subprocess.run(
        ["git", "-C", str(host), "merge", "-q", "--no-edit", other],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


def _folded(ledger: Path) -> dict:
    found, quarantined = events.read_events(ledger)
    assert quarantined == []
    return events.fold(found).records


def _log_lines(ledger: Path) -> list[str]:
    lines: list[str] = []
    for path in events.ledger_paths(ledger):
        lines += path.read_text(encoding="utf-8").splitlines()
    return lines


def _touched(host: Path, env: dict[str, str], branch: str) -> set[str]:
    shown = git(host, env, "show", "--name-only", "--format=", branch)
    return {line.strip() for line in shown.stdout.splitlines() if line.strip()}


def test_two_branches_that_each_append_merge_clean_and_both_events_survive(
    host: Path, env: dict[str, str]
) -> None:
    ledger = _two_appends(host, env)

    merged = _merge(host, env, "agent-a", "agent-b")

    assert merged.returncode == 0, merged.stdout + merged.stderr
    assert set(_folded(ledger)) == {"basicly-base", "basicly-a", "basicly-b"}
    assert len(_log_lines(ledger)) == 3


def test_each_branch_appends_to_its_own_shard_so_the_commits_touch_no_shared_path(
    host: Path, env: dict[str, str]
) -> None:
    _two_appends(host, env)

    a_paths = _touched(host, env, "agent-a")
    b_paths = _touched(host, env, "agent-b")

    assert a_paths and b_paths, "the control: each branch commits at least one path"
    assert a_paths & b_paths == set(), (
        f"agent-a wrote {sorted(a_paths)} and agent-b wrote {sorted(b_paths)}; a shared "
        f"path is what a forge flags as conflicting whatever .gitattributes says"
    )


def test_the_fold_is_the_same_whichever_branch_merged_first(
    host: Path, env: dict[str, str]
) -> None:

    ledger = _two_appends(host, env)
    git(host, env, "branch", "mirror-a", "agent-a")
    git(host, env, "branch", "mirror-b", "agent-b")

    assert _merge(host, env, "agent-a", "agent-b").returncode == 0
    a_first = _log_lines(ledger)
    a_fold = _folded(ledger)
    assert _merge(host, env, "mirror-b", "mirror-a").returncode == 0
    b_first = _log_lines(ledger)
    b_fold = _folded(ledger)

    assert sorted(a_first) == sorted(b_first)
    assert a_fold == b_fold


def test_the_landing_rebase_keeps_both_events_too(host: Path, env: dict[str, str]) -> None:
    ledger = _two_appends(host, env)

    git(host, env, "checkout", "-q", "agent-b")
    rebased = subprocess.run(
        ["git", "-C", str(host), "rebase", "-q", "agent-a"],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )

    assert rebased.returncode == 0, rebased.stdout + rebased.stderr
    assert set(_folded(ledger)) == {"basicly-base", "basicly-a", "basicly-b"}


def _two_appends_on_one_branch(host: Path, env: dict[str, str]) -> Path:

    ledger = host / LEDGER_RELATIVE
    _append(ledger, "basicly-base")
    git(host, env, "add", "-A")
    git(host, env, "commit", "-qm", "base")
    shard = events.append_target(ledger)
    for agent in ("a", "b"):
        git(host, env, "checkout", "-qb", f"agent-{agent}", "main")
        git(host, env, "checkout", "-q", "main")
        git(host, env, "checkout", "-q", f"agent-{agent}")
        with shard.open("a", encoding="utf-8") as handle:
            handle.write(_line(f"basicly-{agent}"))
        git(host, env, "add", "-A")
        git(host, env, "commit", "-qm", f"agent {agent} appends")
    return ledger


def _line(record: str) -> str:
    event = events.Event(
        id=f"{record}#ev-{record[-1]}",
        record=record,
        seq=1,
        kind=events.KIND_CREATED,
        actor="test",
        ts="2026-09-17T00:00:00Z",
        payload={"title": f"record {record}"},
    )
    return events.to_json(event) + "\n"


def test_two_writers_on_one_shard_still_need_the_union_attribute(
    host: Path, env: dict[str, str]
) -> None:
    attributes = host / ".gitattributes"
    drop_lines(attributes, LOG_RULE, PENDING_RULE)
    with attributes.open("a", encoding="utf-8") as handle:
        handle.write(f"{TEXT_ONLY_RULE}\n")
        handle.write("pending-*.jsonl -text\n")
    _two_appends_on_one_branch(host, env)

    merged = _merge(host, env, "agent-a", "agent-b")

    assert merged.returncode != 0
    assert "CONFLICT (content)" in merged.stdout + merged.stderr


def test_the_same_one_shard_history_merges_clean_with_the_union_attribute(
    host: Path, env: dict[str, str]
) -> None:
    _two_appends_on_one_branch(host, env)

    merged = _merge(host, env, "agent-a", "agent-b")

    assert merged.returncode == 0, merged.stdout + merged.stderr
    assert set(_folded(host / LEDGER_RELATIVE)) == {
        "basicly-base",
        "basicly-a",
        "basicly-b",
    }


def test_sharded_branches_merge_clean_even_for_a_merger_that_ignores_the_attribute(
    host: Path, env: dict[str, str]
) -> None:
    drop_lines(host / ".gitattributes", LOG_RULE, PENDING_RULE)
    ledger = _two_appends(host, env)

    merged = _merge(host, env, "agent-a", "agent-b")

    assert merged.returncode == 0, (
        f"a forge computes mergeability without reading .gitattributes, so the union "
        f"driver is unavailable to it; disjoint paths are what has to carry the merge: "
        f"{merged.stdout}{merged.stderr}"
    )
    assert set(_folded(ledger)) == {"basicly-base", "basicly-a", "basicly-b"}


def test_one_shared_log_is_what_that_same_merger_flags(host: Path, env: dict[str, str]) -> None:
    drop_lines(host / ".gitattributes", LOG_RULE, PENDING_RULE)
    _two_appends_on_one_branch(host, env)

    merged = _merge(host, env, "agent-a", "agent-b")

    assert merged.returncode != 0, (
        "the control: without the union attribute a shared log must conflict, or the "
        "test above is passing for a reason other than the sharding"
    )
    assert "CONFLICT (content)" in merged.stdout + merged.stderr


def test_the_union_does_not_reach_the_derived_files(host: Path) -> None:
    ledger = LEDGER_RELATIVE.as_posix()

    assert gate.attribute(host, f"{ledger}/events-0001.jsonl", "merge") == "union"
    assert gate.attribute(host, f"{ledger}/events-2026q1.jsonl", "merge") == "union"
    assert gate.attribute(host, f"{ledger}/pending-agent-a.jsonl", "merge") == "union"
    assert gate.attribute(host, f"{ledger}/snapshot.jsonl", "merge") == "unspecified"
    assert gate.attribute(host, f"{ledger}/checkpoint-0001.jsonl", "merge") == "unspecified"


def test_the_gate_names_the_union_attribute_the_host_lacks(host: Path, env: dict[str, str]) -> None:
    attributes = host / ".gitattributes"
    drop_lines(attributes, LOG_RULE)
    with attributes.open("a", encoding="utf-8") as handle:
        handle.write(f"{TEXT_ONLY_RULE}\n")

    completed = run_gate(host, env)

    assert completed.returncode == 1
    assert "git reports merge: unspecified" in completed.stderr
    assert "git reports text:" not in completed.stderr
    assert LOG_RULE in completed.stderr


def test_the_gate_refuses_a_union_declared_on_a_derived_file(
    host: Path, env: dict[str, str]
) -> None:
    with (host / ".gitattributes").open("a", encoding="utf-8") as handle:
        handle.write("snapshot.jsonl merge=union\n")

    completed = run_gate(host, env)

    assert completed.returncode == 1
    assert "merge: union on a derived file" in completed.stderr
    assert (LEDGER_RELATIVE / "snapshot.jsonl").as_posix() in completed.stderr


def _shared_record_branches(host: Path, env: dict[str, str]) -> tuple[Path, dict[str, str]]:

    ledger = host / LEDGER_RELATIVE
    _append(ledger, "basicly-base")
    git(host, env, "add", "-A")
    git(host, env, "commit", "-qm", "base")
    holders = {"a": "ann", "b": "bob"}
    for agent, holder in holders.items():
        git(host, env, "checkout", "-qb", f"agent-{agent}", "main")
        events.append(
            ledger,
            [
                events.Draft(
                    "basicly-base",
                    events.KIND_FIELD,
                    {"name": events.HOLDER_FIELD, "value": holder},
                ),
                events.Draft("basicly-base", events.KIND_COMMENT, {"text": f"from {agent}"}),
            ],
            actor=f"agent-{agent}",
            clock=lambda: CLOCK,
        )
        git(host, env, "add", "-A")
        git(host, env, "commit", "-qm", f"agent {agent} updates the shared record")
    git(host, env, "checkout", "-q", "main")
    heads = {
        agent: git(host, env, "rev-parse", f"agent-{agent}").stdout.strip() for agent in holders
    }
    return ledger, heads


def _identities(host: Path, env: dict[str, str], ref: str) -> set[str]:

    found: set[str] = set()
    listed = git(host, env, "ls-tree", "-r", "--name-only", ref, LEDGER_RELATIVE.as_posix())
    for path in listed.stdout.split():
        if Path(path).name.startswith("events-"):
            shown = git(host, env, "show", f"{ref}:{path}").stdout
            found |= {line for line in shown.splitlines() if line.strip()}
    return found


def _integrate(host: Path, env: dict[str, str], how: str, branch: str) -> list[int]:

    def run(*args: str) -> int:
        done = subprocess.run(
            ["git", "-C", str(host), *args], capture_output=True, text=True, check=False, env=env
        )
        return done.returncode

    if how == "merge":
        return [run("merge", "-q", "--no-ff", "--no-edit", branch)]
    if how == "squash":
        return [run("merge", "-q", "--squash", branch), run("commit", "-qm", f"squash {branch}")]
    return [
        run("checkout", "-q", "-B", f"rebased-{branch}", branch),
        run("rebase", "-q", "main"),
        run("checkout", "-q", "main"),
        run("merge", "-q", "--ff-only", f"rebased-{branch}"),
    ]


@pytest.mark.parametrize("how", ["merge", "squash", "rebase"])
@pytest.mark.parametrize("first,second", [("a", "b"), ("b", "a")])
def test_the_second_pull_request_lands_unchanged_after_the_first_whatever_the_strategy(
    host: Path, env: dict[str, str], how: str, first: str, second: str
) -> None:
    ledger, heads = _shared_record_branches(host, env)
    lines = {agent: _identities(host, env, f"agent-{agent}") for agent in heads}

    assert set(_integrate(host, env, how, f"agent-{first}")) == {0}
    assert git(host, env, "rev-parse", f"agent-{second}").stdout.strip() == heads[second]
    assert set(_integrate(host, env, how, f"agent-{second}")) == {0}

    assert lines["a"] | lines["b"] <= _identities(host, env, "HEAD")
    state = _folded(ledger)["basicly-base"]
    assert {"from a", "from b"} <= {str(comment) for comment in state.comments}
    assert state.contested == ["ann", "bob"]
    assert git(host, env, "status", "--porcelain").stdout.strip() == ""

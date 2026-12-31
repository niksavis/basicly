from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from basicly import proof_consumers
from basicly.consumer_proof_hook import Repair

ROOT = Path(__file__).resolve().parents[1]
SPLIT = (
    '[[release.consumers]]\nname = "app"\nci = [["lint"], ["test"], ["docs"]]\n'
    "[[release.consumers.split]]\n"
    'command = ["test"]\nshard = ["test", "--shard", "{shard}"]\nrest = [["test-scripts"]]\n'
)


def listed(tmp_path: Path, text: str) -> list[proof_consumers.Consumer]:
    (tmp_path / "basicly.toml").write_text(text, encoding="utf-8")
    return proof_consumers.consumers(tmp_path)


@pytest.mark.parametrize("total", [2, 3, 6])
def test_all_parts_run_each_shard_and_each_other_command_once(tmp_path: Path, total: int) -> None:
    (app,) = listed(tmp_path, SPLIT)

    parts = [proof_consumers.part(app, f"{k}/{total}").ci for k in range(1, total + 1)]

    assert Counter(argv for part in parts for argv in part) == Counter(
        [("lint",), ("docs",), ("test-scripts",)]
        + [("test", "--shard", f"{k}/{total}") for k in range(1, total + 1)]
    )
    assert all(("test", "--shard", f"{k}/{total}") in parts[k - 1] for k in range(1, total + 1))


def test_one_part_or_no_part_runs_the_commands_as_declared(tmp_path: Path) -> None:
    consumers = listed(tmp_path, SPLIT)

    assert proof_consumers.select(consumers, (), "1/1") == consumers
    assert proof_consumers.select(consumers, ()) == consumers
    assert consumers[0].ci == (("lint",), ("test",), ("docs",))


@pytest.mark.parametrize("shard", ["0/2", "3/2", "2", "x/2"])
def test_a_wrong_part_is_refused_by_its_form(tmp_path: Path, shard: str) -> None:
    with pytest.raises(proof_consumers.ProofError, match=r"is not K/N, with 1 <= K <= N"):
        proof_consumers.select(listed(tmp_path, SPLIT), (), shard)


def test_a_consumer_with_no_split_runs_only_whole(tmp_path: Path) -> None:
    consumers = listed(tmp_path, '[[release.consumers]]\nname = "app"\nci = [["sync"], ["test"]]\n')

    assert proof_consumers.select(consumers, (), "1/1") == consumers
    with pytest.raises(proof_consumers.ProofError, match="app declares no split"):
        proof_consumers.select(consumers, (), "1/2")


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ('command = ["test"]', 'command = ["tests"]', "split command tests is not once in ci"),
        ('"{shard}"', '"1/2"', 'needs the argument "{shard}"'),
        ('rest = [["test-scripts"]]', 'rest = ["test-scripts"]', "rest as a list of argv lists"),
        ('rest = [["test-scripts"]]', 'files = "*.test.ts"', "files as a list of globs"),
        ('command = ["test"]\n', "", "needs command and shard"),
    ],
)
def test_a_wrong_split_is_refused_by_name(tmp_path: Path, old: str, new: str, message: str) -> None:
    with pytest.raises(proof_consumers.ProofError, match=message):
        listed(tmp_path, SPLIT.replace(old, new))


def test_the_split_of_handily_keeps_every_declared_command() -> None:
    (handily,) = proof_consumers.select(proof_consumers.consumers(ROOT), ("handily",))

    ran = Counter(argv for k in range(1, 9) for argv in proof_consumers.part(handily, f"{k}/8").ci)

    by_command = {split.command: split for split in handily.splits}
    for argv in handily.ci:
        if argv in by_command:
            assert all(
                ran[proof_consumers.shard_argv(by_command[argv], f"{k}/8")] == 1
                for k in range(1, 9)
            )
        else:
            assert ran[argv] == 1
    assert ran[("node", "scripts/mods.mjs", "test-scripts")] == 2


REPAIR = (
    '[[release.consumers]]\nname = "app"\nci = [["test"]]\n[release.consumers.hook_repair]\n'
    'command = "bundle"\nrefusal = "no"\nremoved = ["a.md"]\nrun = [["refresh"]]\n'
)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('command = "bundle"', 'command = ""'),
        ('refusal = "no"\n', ""),
        ('refusal = "no"', 'refusal = " "'),
        ('["a.md"]', "[]"),
        ('["a.md"]', '"a.md"'),
        ('[["refresh"]]', '["refresh"]'),
        ('[["refresh"]]', "[]"),
        ('command = "bundle"', 'command = "bundle"\nretry = 2'),
    ],
)
def test_a_wrong_manual_step_is_refused_by_name(tmp_path: Path, old: str, new: str) -> None:
    assert listed(tmp_path, REPAIR)[0].hook_repair is not None

    with pytest.raises(proof_consumers.ProofError, match="app: hook_repair needs command"):
        listed(tmp_path, REPAIR.replace(old, new))


def test_only_terminal_declares_a_manual_step_and_it_is_exact() -> None:
    declared = {c.name: c.hook_repair for c in proof_consumers.consumers(ROOT) if c.hook_repair}
    folder = "terminal_setup/templates/cli-tools"

    assert declared == {
        "terminal": Repair(
            command="cli-tools-bundle",
            refusal="the commit hook cannot remove files, so nothing was written",
            removed=tuple(f"{folder}/references/{name}.md" for name in ("sd", "typos", "xh")),
            run=(
                ("uv", "run", "python", ".scripts/bundle_cli_tools_skill.py"),
                ("git", "add", "-A", folder),
            ),
        )
    }

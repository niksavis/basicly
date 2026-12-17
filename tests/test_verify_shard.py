from __future__ import annotations

import re
from pathlib import Path

import pytest

from basicly import pytest_inputs, verify_shard
from basicly.config import VerifyCheck


def _check(name: str, *command: str, reuse: str | None = None) -> VerifyCheck:
    return VerifyCheck(name=name, command=command, modes=frozenset({"full"}), reuse=reuse)


SUITE = _check("pytest", "pytest", "-q", "-n", "{workers}", reuse="pytest")

CHECKS = (
    _check("ruff", "ruff", "check"),
    _check("pyright-linux", "pyright", "--pythonplatform", "Linux"),
    SUITE,
    _check("pyright-darwin", "pyright", "--pythonplatform", "Darwin"),
    _check("bandit", "bandit", "-r", "src"),
    _check("pytest-fresh-runtime", "pytest", "-q", "-m", "fresh_runtime"),
    _check("mermaid", "uv", "run", "python", ".scripts/check_mermaid.py"),
)


@pytest.mark.parametrize("total", [1, 2, 3, 5, 8])
def test_every_check_other_than_the_suite_runs_whole_in_exactly_one_shard(total: int) -> None:
    shards = [verify_shard.select(CHECKS, (index, total)) for index in range(1, total + 1)]
    others = [check for shard in shards for check in shard if check.name != "pytest"]
    assert sorted(check.name for check in others) == sorted(
        check.name for check in CHECKS if check.name != "pytest"
    )
    assert all(verify_shard.OPTION not in check.command for check in others)


def test_every_shard_runs_its_own_part_of_the_suite() -> None:
    shards = [verify_shard.select(CHECKS, (index, 3)) for index in (1, 2, 3)]
    suites = [check.command for shard in shards for check in shard if check.name == "pytest"]
    assert suites == [
        (
            *SUITE.command,
            "--shard",
            f"{index}/3",
            "--junitxml",
            f"build/shard-junit/{index}-of-3.xml",
            "-o",
            "junit_family=xunit1",
        )
        for index in (1, 2, 3)
    ]


def test_a_shard_of_the_suite_is_never_reused_as_the_full_suite_proof() -> None:
    (sharded,) = (c for c in verify_shard.select(CHECKS, (1, 8)) if c.name == "pytest")
    assert not pytest_inputs.supported_command(sharded.command, "full")


def test_a_named_check_gets_the_shard_and_leaves_the_placement_of_the_others() -> None:
    rest, given = verify_shard.pass_on(CHECKS, (2, 3), frozenset({"bandit", "pytest"}), "full")

    assert [check.command for check in given] == [("bandit", "-r", "src", "--shard", "2/3")]
    assert rest == tuple(check for check in CHECKS if check.name != "bandit")


def test_no_named_check_leaves_every_check_as_it_was() -> None:
    assert verify_shard.pass_on(CHECKS, (2, 3), frozenset(), "full") == (CHECKS, ())


@pytest.mark.parametrize(("name", "mode"), [("lint", "full"), ("ruff", "fast")])
def test_a_named_check_outside_the_mode_is_refused_by_name(name: str, mode: str) -> None:
    with pytest.raises(ValueError, match=f"--shard-check names no {mode} check {name}; "):
        verify_shard.pass_on(CHECKS, (1, 3), frozenset({name}), mode)


WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"


@pytest.mark.parametrize("name", ["quality-gates.yml", "release.yml"])
def test_a_sharded_workflow_runs_every_shard_its_command_names(name: str) -> None:
    text = (WORKFLOWS / name).read_text(encoding="utf-8")
    (listed,) = re.findall(r"shard: \[([\d, ]+)\]", text)
    totals = set(re.findall(r"--shard \$\{\{ matrix\.shard \}\}/(\d+)", text))
    assert len(totals) == 1
    (total,) = totals
    assert [int(part) for part in listed.split(",")] == list(range(1, int(total) + 1))


HEAVY = (
    *(_check(f"pyright-{n}", "pyright", str(n)) for n in range(6)),
    _check("pytest-fresh-runtime", "pytest", "-q", "-m", "fresh_runtime"),
)
COSTS = {f"check:{check.name}": 30.0 for check in HEAVY} | {"tests/test_a.py::test_slow": 400.0}


@pytest.mark.parametrize("total", [8, 10, 12])
def test_no_shard_gets_two_heavy_checks_while_another_has_none(total: int) -> None:
    heavy = {check.name for check in HEAVY}
    checks = (*HEAVY, SUITE, *(c for c in CHECKS if c.name not in heavy and c is not SUITE))
    counts = [
        sum(
            c.name in {h.name for h in HEAVY}
            for c in verify_shard.select(checks, (k, total), COSTS, 4)
        )
        for k in range(1, total + 1)
    ]
    assert sum(counts) == len(HEAVY)
    assert max(counts) <= 1


def test_a_heavy_check_avoids_the_shard_with_the_heaviest_tests() -> None:
    placed, loads = verify_shard.plan(verify_shard.suite_weights(COSTS), 8)
    heaviest = loads.index(max(loads))
    chosen = verify_shard.place_checks(HEAVY, 8, COSTS, 4)
    assert heaviest not in set(chosen.values())
    assert placed["tests/test_a.py::test_slow"] == heaviest


def test_the_committed_weights_name_only_known_checks() -> None:
    weights = verify_shard.load_weights(
        Path(__file__).resolve().parent.parent / verify_shard.WEIGHTS
    )
    named = {
        key.removeprefix(verify_shard.CHECK_PREFIX)
        for key in weights
        if key.startswith(verify_shard.CHECK_PREFIX)
    }
    assert "pyright-linux" in named
    assert "pytest" not in named


@pytest.mark.parametrize("value", ["0/4", "5/4", "4", "x/2"])
def test_a_malformed_shard_names_the_correct_command(value: str) -> None:
    with pytest.raises(ValueError, match="basicly verify --mode full --ci --shard 2/8"):
        verify_shard.parse(value)


def test_tests_listed_apart_each_run_in_their_own_shard() -> None:
    weights = {"tests/test_big.py::test_big": 300.0} | {
        f"tests/test_load.py::test_load_{n}": 40.0 for n in range(3)
    }
    apart = frozenset(f"tests/test_load.py::test_load_{n}" for n in range(3))
    together, _ = verify_shard.plan(weights, 2)
    placed, loads = verify_shard.plan(weights, 3, apart)

    assert len({together[name] for name in apart}) < len(apart)
    assert len({placed[name] for name in apart}) == len(apart)
    assert set(placed) == set(weights)
    assert sum(loads) == sum(weights.values())


def test_more_tests_apart_than_shards_is_refused_by_name() -> None:
    apart = frozenset(f"tests/test_load.py::test_load_{n}" for n in range(3))

    with pytest.raises(ValueError, match=r"3 tests in tests/shard_apart\.json .* only 2 shards"):
        verify_shard.plan({}, 2, apart)


def test_the_check_placement_reads_the_same_apart_list_as_the_suite() -> None:
    weights = {"tests/test_big.py::test_big": 300.0} | {
        f"tests/test_load.py::test_load_{n}": 40.0 for n in range(3)
    }
    apart = frozenset(f"tests/test_load.py::test_load_{n}" for n in range(3))
    checks = (SUITE, *HEAVY[:3])
    _, loads = verify_shard.plan(weights, 3, apart)
    lightest = loads.index(min(loads))

    chosen = verify_shard.place_checks(checks, 3, weights, 4, apart)

    assert chosen[HEAVY[0].name] == lightest


def test_the_committed_apart_list_names_weighted_tests_that_fit_the_shards() -> None:
    root = Path(__file__).resolve().parent.parent
    apart = verify_shard.load_apart(root / verify_shard.APART)
    weights = verify_shard.load_weights(root / verify_shard.WEIGHTS)
    text = (WORKFLOWS / "quality-gates.yml").read_text(encoding="utf-8")
    (total,) = set(re.findall(r"--shard \$\{\{ matrix\.shard \}\}/(\d+)", text))

    assert (
        "tests/test_claim_load.py::test_a_small_real_load_makes_claims_in_every_session_and_one_holder_per_record"
        in apart
    )
    assert apart <= set(weights)
    placed, _ = verify_shard.plan(verify_shard.suite_weights(weights), int(total), apart)
    assert len({placed[name] for name in apart}) == len(apart)

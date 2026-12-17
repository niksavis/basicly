from __future__ import annotations

import json
import os
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from basicly.config import VerifyCheck

SUITE = "pytest"
OPTION = "--shard"
CHECK_OPTION = "--shard-check"
FORM = "K/N, with 1 <= K <= N"
WEIGHTS = Path("tests") / "shard_weights.json"
APART = Path("tests") / "shard_apart.json"
CHECK_PREFIX = "check:"
JUNIT_DIR = Path("build") / "shard-junit"
UNKNOWN_CHECK_S = 1.0


def parse(value: str) -> tuple[int, int]:
    index, _, total = value.partition("/")
    if not (index.isdigit() and total.isdigit()) or not 1 <= int(index) <= int(total):
        raise ValueError(
            f"{OPTION} {value!r} is not {FORM}; run basicly verify --mode full --ci {OPTION} 2/8"
        )
    return int(index), int(total)


def load_weights(path: Path) -> dict[str, float]:
    if not path.is_file():
        return {}
    return {str(key): float(value) for key, value in json.loads(path.read_text("utf-8")).items()}


def load_apart(path: Path) -> frozenset[str]:
    if not path.is_file():
        return frozenset()
    return frozenset(str(nodeid) for nodeid in json.loads(path.read_text("utf-8")))


def suite_weights(weights: dict[str, float]) -> dict[str, float]:
    return {key: value for key, value in weights.items() if not key.startswith(CHECK_PREFIX)}


def plan(
    weights: dict[str, float], total: int, apart: frozenset[str] = frozenset()
) -> tuple[dict[str, int], list[float]]:
    if len(apart) > total:
        raise ValueError(
            f"{len(apart)} tests in {APART.as_posix()} must each run in their own shard, "
            f"but only {total} shards exist; remove tests from {APART.as_posix()} or add shards"
        )
    loads = [0.0] * total
    placed: dict[str, int] = {}
    for nodeid in sorted(apart, key=lambda name: (-weights.get(name, 0.0), name)):
        free = [shard for shard in range(total) if shard not in placed.values()]
        target = min(free, key=lambda shard: (loads[shard], shard))
        loads[target] += weights.get(nodeid, 0.0)
        placed[nodeid] = target
    rest = ((k, v) for k, v in weights.items() if k not in apart)
    for nodeid, weight in sorted(rest, key=lambda item: (-item[1], item[0])):
        target = min(range(total), key=lambda shard: (loads[shard], shard))
        loads[target] += weight
        placed[nodeid] = target
    return placed, loads


def split(check: VerifyCheck) -> bool:
    return check.reuse == SUITE and check.command[:1] == (SUITE,)


def place_checks(
    checks: tuple[VerifyCheck, ...],
    total: int,
    weights: dict[str, float],
    cores: int,
    apart: frozenset[str] = frozenset(),
) -> dict[str, int]:
    _, loads = plan(suite_weights(weights), total, apart)
    wall = [load / max(1, cores) for load in loads]
    placed: dict[str, int] = {}
    others = [check for check in checks if not split(check)]
    costs = {c.name: weights.get(CHECK_PREFIX + c.name, UNKNOWN_CHECK_S) for c in others}
    for position, check in sorted(
        enumerate(others), key=lambda item: (-costs[item[1].name], item[0])
    ):
        target = min(range(total), key=lambda shard: (wall[shard], (shard - position) % total))
        wall[target] += costs[check.name]
        placed[check.name] = target
    return placed


def _suite_options(index: int, total: int) -> tuple[str, ...]:
    report = (JUNIT_DIR / f"{index}-of-{total}.xml").as_posix()
    return (
        OPTION,
        f"{index}/{total}",
        "--junitxml",
        report,
        "-o",
        "junit_family=xunit1",
    )


def select(
    checks: tuple[VerifyCheck, ...],
    shard: tuple[int, int],
    weights: dict[str, float] | None = None,
    cores: int | None = None,
    apart: frozenset[str] = frozenset(),
) -> tuple[VerifyCheck, ...]:
    index, total = shard
    placed = place_checks(checks, total, weights or {}, cores or os.process_cpu_count() or 1, apart)
    return tuple(
        replace(check, command=(*check.command, *_suite_options(index, total)))
        if split(check)
        else check
        for check in checks
        if split(check) or placed[check.name] == index - 1
    )


def pass_on(
    checks: tuple[VerifyCheck, ...], shard: tuple[int, int], names: frozenset[str], mode: str
) -> tuple[tuple[VerifyCheck, ...], tuple[VerifyCheck, ...]]:
    known = sorted(check.name for check in checks if mode in check.modes)
    if unknown := sorted(names.difference(known)):
        raise ValueError(
            f"{CHECK_OPTION} names no {mode} check {', '.join(unknown)}; "
            f"the {mode} checks are {', '.join(known)}"
        )
    given = [check for check in checks if check.name in names and not split(check)]
    part = (OPTION, f"{shard[0]}/{shard[1]}")
    return (
        tuple(check for check in checks if check not in given),
        tuple(replace(check, command=(*check.command, *part)) for check in given),
    )

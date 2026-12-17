from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from types import ModuleType

import pytest
import yaml

from basicly import proof_consumers

ROOT = Path(__file__).resolve().parents[1]
APP = proof_consumers.Consumer(
    "app",
    (("lint",), ("uvx", "--from", "{wheel}", "test")),
    splits=(
        proof_consumers.Split(
            ("uvx", "--from", "{wheel}", "test"),
            ("uvx", "--from", "{wheel}", "test", "--shard", "{shard}"),
            (("test-scripts",),),
            ("mods/**/*.test.ts",),
        ),
    ),
)
WHEEL = "/tmp/x/dist/tool-1.0.0-py3-none-any.whl"
FIRST = f"$ test-scripts\nok\n$ uvx --from {WHEEL} test --shard 1/2\na.test.ts:\n(pass) a\n"
SECOND = f"$ lint\nok\n$ uvx --from {WHEEL} test --shard 2/2\nb.test.ts:\nnested/b.test.ts:\n"


def script() -> ModuleType:
    found = importlib.util.spec_from_file_location(
        "check_consumer_proof_parts", ROOT / ".scripts/check_consumer_proof_parts.py"
    )
    assert found is not None and found.loader is not None
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    for name in ("one/a", "one/b", "two/nested/b"):
        path = tmp_path / "mods" / f"{name}.test.ts"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    return tmp_path


def test_parts_that_ran_everything_once_have_no_problem(clone: Path) -> None:
    assert script().problems(APP, 2, [FIRST, SECOND], clone) == []


def test_a_proof_that_was_not_split_is_compared_the_same_way(clone: Path) -> None:
    whole = f"$ lint\n$ uvx --from {WHEEL} test\na.test.ts:\nb.test.ts:\nb.test.ts:\n"

    assert script().problems(APP, 1, [whole], clone) == []


@pytest.mark.parametrize(
    ("logs", "problem"),
    [
        ([FIRST], "app: 1 log(s), expected 2"),
        ([FIRST], "app: command lint ran 0 time(s), expected 1"),
        ([FIRST, FIRST], "app: command test-scripts ran 2 time(s), expected 1"),
        (
            [FIRST, SECOND.replace("nested/b.test.ts:\n", "")],
            "app: uvx --from {wheel} test: test file b.test.ts ran 1 time(s), expected 2",
        ),
        (
            [FIRST, SECOND + "a.test.ts:\n"],
            "app: uvx --from {wheel} test: test file a.test.ts ran 2 time(s), expected 1",
        ),
    ],
)
def test_a_lost_or_repeated_part_command_or_test_file_is_named(
    clone: Path, logs: list[str], problem: str
) -> None:
    assert problem in script().problems(APP, 2, logs, clone)


VERIFIED = proof_consumers.Consumer(
    "app",
    (("verify",),),
    splits=(
        proof_consumers.Split(
            ("verify",), ("verify", "--shard", "{shard}", "--shard-check", "unit")
        ),
    ),
)


@pytest.mark.parametrize(
    ("first", "problem"),
    [
        ("  unit: PASS\n  lint: PASS\n", []),
        ("  unit: PASS\n", ["app: verify: check lint ran 0 time(s), expected 1"]),
        ("  lint: PASS\n", ["app: verify: check unit ran 1 time(s), expected 2"]),
    ],
)
def test_a_check_that_no_shard_of_verify_ran_is_named(
    tmp_path: Path, first: str, problem: list[str]
) -> None:
    (tmp_path / "basicly.toml").write_text(
        "".join(
            f'[[verify.checks]]\nname = "{name}"\ncommand = ["true"]\nmodes = ["{mode}"]\n'
            for name, mode in (("unit", "full"), ("lint", "full"), ("quick", "fast"))
        ),
        encoding="utf-8",
    )
    logs = [
        f"$ verify --shard 1/2 --shard-check unit\n{first}",
        "$ verify --shard 2/2 --shard-check unit\n  unit: PASS\n",
    ]

    assert script().problems(VERIFIED, 2, logs, tmp_path) == problem


def test_a_split_whose_globs_match_no_file_fails(tmp_path: Path) -> None:
    assert any("no file in the clone" in p for p in script().problems(APP, 2, [], tmp_path))


def test_the_command_fails_when_no_log_arrived(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["--logs", str(tmp_path), "--clones", str(tmp_path), "handily=6", "terminal=1"]

    assert script().main(argv) == 1
    assert "handily: 0 log(s), expected 6" in capsys.readouterr().err


def test_the_workflow_runs_every_part_that_its_last_job_expects() -> None:
    text = (ROOT / ".github/workflows/consumer-proof.yml").read_text(encoding="utf-8")
    jobs = yaml.safe_load(text)["jobs"]
    matrix = jobs["prove"]["strategy"]["matrix"]
    parts = {"handily": matrix["part"]} | {i["consumer"]: [i["part"]] for i in matrix["include"]}
    expected = dict(re.findall(r"\b(handily|terminal)=(\d+)", text.split("--clones")[1]))

    assert matrix["consumer"] == ["handily"]
    assert parts == {
        name: [f"{k}/{total}" for k in range(1, int(total) + 1)] for name, total in expected.items()
    }
    assert jobs["prove"]["strategy"]["fail-fast"] is False
    assert jobs["proved"]["needs"] == ["pick", "prove"]
    assert jobs["proved"]["if"].startswith("always()")

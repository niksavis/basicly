from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

_SKILL = Path(__file__).resolve().parent.parent / ".basicly/core/skills/north-star"
_ALIGN = _SKILL / "scripts/align.py"
_PACKAGE = _SKILL / "scripts/package_check.py"
_GOAL = _SKILL / "assets/sample-goal.md"
_GOAL_ID = "north-9z"
_CHECKOUT = {"record": "shop-k3m9.2", "title": "One-page checkout"}
_CARD_TOKEN = {"record": "pay-7qx2.1", "title": "Cache the card token"}


def _run(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(script), *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def _file(tmp_path: Path, name: str, records: Sequence[object]) -> Path:
    path = tmp_path / name
    path.write_text(json.dumps({"count": len(records), "records": list(records)}), encoding="utf-8")
    return path


def _align(
    tmp_path: Path,
    shop: Sequence[object],
    pay: Sequence[object],
    *extra: str,
) -> subprocess.CompletedProcess[str]:
    return _run(
        _ALIGN,
        "--goal",
        str(_GOAL),
        "--goal-id",
        _GOAL_ID,
        "--ready",
        f"shop={_file(tmp_path, 'shop.json', shop)}",
        "--ready",
        f"pay={_file(tmp_path, 'pay.json', pay)}",
        "--json",
        *extra,
    )


def test_aligned_ready_sets_exit_0(tmp_path: Path) -> None:
    completed = _align(
        tmp_path,
        [_CHECKOUT],
        [_CARD_TOKEN, {"record": "north-9z.1", "title": "Which card brands first?"}],
    )

    assert completed.returncode == 0, completed.stdout + completed.stderr
    result = json.loads(completed.stdout)
    assert {row["record"]: row["class"] for row in result["records"]} == {
        "shop-k3m9.2": "under-anchor",
        "pay-7qx2.1": "under-anchor",
        "north-9z.1": "goal-record",
    }


def test_an_orphan_record_exits_1_and_is_named(tmp_path: Path) -> None:
    completed = _align(
        tmp_path, [_CHECKOUT, {"record": "shop-x8", "title": "New logo"}], [_CARD_TOKEN]
    )

    assert completed.returncode == 1
    result = json.loads(completed.stdout)
    assert result["orphans"] == ["shop-x8"]
    assert result["empty_anchors"] == []


def test_an_anchor_with_only_itself_ready_exits_1_as_empty(tmp_path: Path) -> None:
    completed = _align(tmp_path, [_CHECKOUT], [{"record": "pay-7qx2", "title": "Fast payment"}])

    assert completed.returncode == 1
    result = json.loads(completed.stdout)
    assert result["orphans"] == []
    assert result["empty_anchors"] == ["pay-7qx2"]


_LINKS = [
    {"record": "pay-c4", "dependencies": [{"dependency_type": "parent-child", "id": "pay-m1"}]},
    {"record": "pay-m1", "dependencies": [{"dependency_type": "parent-child", "id": "pay-7qx2"}]},
    {
        "record": "shop-k3m9.7",
        "dependencies": [{"dependency_type": "parent-child", "id": "pay-m1"}],
    },
]


@pytest.mark.parametrize(
    ("ready", "with_records", "orphans"),
    [
        ("pay-c4", False, ["pay-c4"]),
        ("pay-c4", True, []),
        ("pay-c4.1", True, []),
        ("shop-k3m9.7", True, ["shop-k3m9.7"]),
    ],
)
def test_the_record_list_places_children_by_their_parent_link(
    tmp_path: Path, ready: str, with_records: bool, orphans: list[str]
) -> None:
    repo = ready.split("-", maxsplit=1)[0]
    links = ["--records", f"{repo}={_file(tmp_path, 'list.json', _LINKS)}"] if with_records else []
    shop = [_CHECKOUT] + ([{"record": ready}] if repo == "shop" else [])
    pay = [_CARD_TOKEN] + ([{"record": ready}] if repo == "pay" else [])

    completed = _align(tmp_path, shop, pay, *links)

    assert json.loads(completed.stdout)["orphans"] == orphans, completed.stdout + completed.stderr


def test_the_json_of_tracker_show_is_a_goal_record(tmp_path: Path) -> None:
    shown = {"record": _GOAL_ID, "fields": {"description": _GOAL.read_text(encoding="utf-8")}}
    goal = tmp_path / "goal.json"
    goal.write_text(json.dumps([shown]), encoding="utf-8")
    shop = _file(tmp_path, "shop.json", [_CHECKOUT])
    pay = _file(tmp_path, "pay.json", [_CARD_TOKEN])

    completed = _run(
        _ALIGN, "--goal", str(goal), "--ready", f"shop={shop}", "--ready", f"pay={pay}"
    )

    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert completed.stdout.startswith(f"goal record {_GOAL_ID}: aligned")


def test_the_show_json_summary_is_refused_with_the_command_that_works(tmp_path: Path) -> None:
    summary = [{"holder": None, "id": _GOAL_ID, "links": [], "status": "open"}]
    goal = tmp_path / "goal.json"
    goal.write_text(json.dumps(summary), encoding="utf-8")

    completed = _run(_ALIGN, "--goal", str(goal), "--shape-only")

    assert completed.returncode == 2
    assert f"basicly tracker show {_GOAL_ID}" in completed.stderr
    assert "--json" in completed.stderr


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("## Out of scope", "missing section: ## Out of scope"),
        ("(anchor: pay-7qx2)", "with one anchor"),
        ("(2026-12-01 09:30 UTC)", "carries its UTC time"),
        (" UTC)", "carries its UTC time"),
        ("1. Median", "names no metric"),
    ],
)
def test_a_malformed_goal_record_exits_2_and_names_the_problem(
    tmp_path: Path, change: str, expected: str
) -> None:
    goal = tmp_path / "goal.md"
    text = _GOAL.read_text(encoding="utf-8").replace(change, "")
    goal.write_text(text.replace("2. Share", "Share"), encoding="utf-8")

    completed = _run(_ALIGN, "--goal", str(goal), "--shape-only")

    assert completed.returncode == 2
    assert expected in completed.stderr


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["--ready", "shop=SHOP"], "no ready set for pay"),
        (["--ready", "shop=SHOP", "--ready", "pay=SHOP", "--ready", "bogus=SHOP"], "has no goal"),
        (["--ready", "shop=STRINGS", "--ready", "pay=SHOP"], "not a list of records"),
        (
            ["--ready", "shop=SHOP", "--ready", "shop=SHOP", "--ready", "pay=SHOP"],
            "names shop twice",
        ),
    ],
)
def test_a_bad_align_input_exits_2_and_names_it(
    tmp_path: Path, args: list[str], expected: str
) -> None:
    shop = str(_file(tmp_path, "shop.json", [_CHECKOUT]))
    strings = str(_file(tmp_path, "strings.json", ["shop-k3m9.2"]))
    filled = [a.replace("SHOP", shop).replace("STRINGS", strings) for a in args]

    completed = _run(_ALIGN, "--goal", str(_GOAL), "--goal-id", _GOAL_ID, *filled)

    assert completed.returncode == 2
    assert expected in completed.stderr


def test_a_markdown_goal_without_its_id_is_refused_for_align(tmp_path: Path) -> None:
    shop = _file(tmp_path, "shop.json", [_CHECKOUT])

    completed = _run(
        _ALIGN, "--goal", str(_GOAL), "--ready", f"shop={shop}", "--ready", f"pay={shop}"
    )

    assert completed.returncode == 2
    assert "pass --goal-id" in completed.stderr


_RETURNS = "- shop: A return takes one step (anchor: shop-r5t1)\n"


def _two_area_goal(tmp_path: Path, extra: str = _RETURNS) -> Path:
    text = _GOAL.read_text(encoding="utf-8")
    goal = tmp_path / "goal.md"
    goal.write_text(text.replace("- pay:", extra + "- pay:", 1), encoding="utf-8")
    return goal


def test_one_repository_with_two_goal_areas_reads_its_ready_set_once(tmp_path: Path) -> None:
    label = {"record": "shop-r5t1.1", "title": "Print a return label"}
    logo = {"record": "shop-x8", "title": "New logo"}
    shop = _file(tmp_path, "shop.json", [_CHECKOUT, label, logo])
    pay = _file(tmp_path, "pay.json", [_CARD_TOKEN])
    goal = _two_area_goal(tmp_path)

    completed = _run(
        _ALIGN,
        "--goal",
        str(goal),
        "--goal-id",
        _GOAL_ID,
        "--ready",
        f"shop={shop}",
        "--ready",
        f"pay={pay}",
        "--json",
    )

    assert completed.returncode == 1, completed.stdout + completed.stderr
    result = json.loads(completed.stdout)
    assert result["orphans"] == ["shop-x8"]
    assert len(result["records"]) == 4
    assert {a["anchor"]: a["ready_work"] for a in result["anchors"]} == {
        "shop-k3m9": 1,
        "shop-r5t1": 1,
        "pay-7qx2": 1,
    }


def test_a_record_under_nested_anchors_counts_for_the_nearest(tmp_path: Path) -> None:
    label = {"record": "shop-r5t1.1", "title": "Print a return label"}
    shop = _file(tmp_path, "shop.json", [_CHECKOUT, label])
    pay = _file(tmp_path, "pay.json", [_CARD_TOKEN])
    nested = {
        "record": "shop-r5t1",
        "dependencies": [{"dependency_type": "parent-child", "id": "shop-k3m9"}],
    }
    records = _file(tmp_path, "records.json", [nested])

    completed = _run(
        _ALIGN,
        "--goal",
        str(_two_area_goal(tmp_path)),
        "--goal-id",
        _GOAL_ID,
        "--ready",
        f"shop={shop}",
        "--ready",
        f"pay={pay}",
        "--records",
        f"shop={records}",
        "--json",
    )

    assert completed.returncode == 0, completed.stdout + completed.stderr
    rows = {row["record"]: row.get("anchor") for row in json.loads(completed.stdout)["records"]}
    assert rows["shop-r5t1.1"] == "shop-r5t1"
    assert rows["shop-k3m9.2"] == "shop-k3m9"


def test_one_anchor_on_two_goal_lines_is_refused(tmp_path: Path) -> None:
    goal = _two_area_goal(tmp_path, "- shop: Same epic again (anchor: shop-k3m9)\n")

    completed = _run(_ALIGN, "--goal", str(goal), "--shape-only")

    assert completed.returncode == 2
    assert "anchor shop-k3m9 appears in more than one repository goal" in completed.stderr


_OPTION = "- Action: run the align script again.\n- Fails when: the ready set is stale.\n"
_PACKAGE_TEXT = (
    "# Decision package: north-9z\n\n## Recommendation\n\nDerive the missing epic.\n\n"
    + _OPTION
    + "\n## Alternatives\n\n{alternatives}\n## Dissent\n\nnone in the council vote.\n\n"
    "## Cost\n\n- Tokens: unknown\n- Time: 14 minutes\n- Dispatches: council, tier medium\n"
)


@pytest.mark.parametrize(
    ("count", "expected"),
    [
        (3, None),
        (4, "4 alternatives; the package holds at most 3"),
        (0, "holds no alternative"),
    ],
)
def test_a_package_holds_one_to_three_alternatives(
    tmp_path: Path, count: int, expected: str | None
) -> None:
    package = tmp_path / "package.md"
    alternatives = "".join(f"### {n}. Option {n}\n\n{_OPTION}\n" for n in range(1, count + 1))
    package.write_text(_PACKAGE_TEXT.format(alternatives=alternatives), encoding="utf-8")

    completed = _run(_PACKAGE, str(package))

    assert completed.returncode == (1 if expected else 0), completed.stdout
    if expected:
        assert expected in completed.stdout


@pytest.mark.parametrize(
    ("dispatches", "code"),
    [("- Dispatches:\n  - council, tier medium\n", 0), ("- Dispatches:\n", 1)],
)
def test_dispatches_may_be_a_nested_list_but_not_empty(
    tmp_path: Path, dispatches: str, code: int
) -> None:
    package = tmp_path / "package.md"
    text = _PACKAGE_TEXT.format(alternatives=f"### 1. Wait\n\n{_OPTION}")
    package.write_text(
        text.replace("- Dispatches: council, tier medium\n", dispatches), encoding="utf-8"
    )

    completed = _run(_PACKAGE, str(package))

    assert completed.returncode == code, completed.stdout


def test_an_alternative_without_its_failure_mode_is_refused(tmp_path: Path) -> None:
    package = tmp_path / "package.md"
    package.write_text(
        _PACKAGE_TEXT.format(alternatives="### 1. Wait\n\n- Action: do nothing this week.\n"),
        encoding="utf-8",
    )

    completed = _run(_PACKAGE, str(package))

    assert completed.returncode == 1
    assert "alternative 1 does not say how it can fail" in completed.stdout

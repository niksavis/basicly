from __future__ import annotations

from pathlib import Path

from basicly import instruction_limits
from basicly.schema import Fragment, PlannedOutput, catalog_item_selected

VERSION = "0.0.0"


def _fragment(
    fragment_id: str, size: int, source: str = "core", requires: tuple[str, ...] = ()
) -> Fragment:
    return Fragment(
        id=fragment_id,
        description=fragment_id,
        category="project",
        applies_to=["all"],
        body="x" * size,
        source=source,
        requires=list(requires),
    )


def _planned(*fragments: Fragment) -> PlannedOutput:
    return PlannedOutput(
        target_name="claude",
        output_name="claude_wrapper",
        output_path=Path("CLAUDE.md"),
        template="claude/claude_md.j2",
        fragments=list(fragments),
    )


def _render(item: PlannedOutput) -> str:
    return "".join(fragment.body for fragment in item.fragments)


def _breaches(*fragments: Fragment) -> list[str]:
    return instruction_limits.breaches(
        [_planned(*fragments)], _render, VERSION, lambda item: str(item.output_path)
    )


def test_a_core_and_block_inside_every_limit_pass() -> None:
    assert _breaches(_fragment("core", 4096), _fragment("block", 2048, "user")) == []


def test_a_shared_core_over_4096_bytes_is_refused_by_name_and_size() -> None:
    found = _breaches(_fragment("core", 4097))
    assert found == ["CLAUDE.md: the shared core is 4097 bytes, over the 4096-byte limit (core)"]


def test_a_project_block_over_2048_bytes_is_refused_by_name_and_size() -> None:
    found = _breaches(_fragment("core", 100), _fragment("block", 2049, "user"))
    assert found == ["CLAUDE.md: the project block is 2049 bytes, over the 2048-byte limit (block)"]


def test_a_rendered_file_over_6144_bytes_is_refused_by_name_and_size() -> None:
    found = _breaches(_fragment("a", 3000), _fragment("b", 1096), _fragment("c", 2049, "user"))
    assert "CLAUDE.md: the rendered file is 6145 bytes, over the 6144-byte limit" in found


def test_enabled_feature_fragments_count_in_their_own_budget_and_not_in_the_core() -> None:
    found = _breaches(
        _fragment("core", 4096),
        _fragment("block", 2048, "user"),
        _fragment("session", 6782, requires=("orchestration",)),
        _fragment("kanban", 3458, requires=("orchestration",)),
    )
    assert found == []


def test_a_feature_budget_over_10240_bytes_is_refused_by_name_and_size() -> None:
    found = _breaches(
        _fragment("core", 100),
        _fragment("session", 6782, requires=("orchestration",)),
        _fragment("kanban", 3459, requires=("orchestration",)),
    )
    assert found == [
        "CLAUDE.md: the feature budget is 10241 bytes, over the 10240-byte limit (session, kanban)"
    ]


def test_a_feature_fragment_does_not_widen_the_file_limit_for_other_text() -> None:
    found = _breaches(
        _fragment("a", 3000),
        _fragment("b", 1096),
        _fragment("c", 2049, "user"),
        _fragment("session", 500, requires=("orchestration",)),
    )
    assert "CLAUDE.md: the rendered file is 6645 bytes, over the 6644-byte limit" in found


def test_a_consumer_without_the_feature_sees_the_limits_unchanged() -> None:
    catalog = [
        _fragment("core", 4097),
        _fragment("session", 9000, requires=("orchestration",)),
    ]
    planned = [f for f in catalog if catalog_item_selected([], f.requires, None, frozenset())]
    assert _breaches(*planned) == [
        "CLAUDE.md: the shared core is 4097 bytes, over the 4096-byte limit (core)"
    ]


def test_the_file_limit_grows_by_exactly_the_bytes_the_feature_adds() -> None:
    def headed(item: PlannedOutput) -> str:
        return "## Rules\n" + "".join(fragment.body for fragment in item.fragments)

    found = instruction_limits.breaches(
        [_planned(_fragment("core", 6200), _fragment("session", 100, requires=("orchestration",)))],
        headed,
        VERSION,
        lambda item: str(item.output_path),
    )
    assert "CLAUDE.md: the rendered file is 6309 bytes, over the 6244-byte limit" in found


def test_a_default_feature_counts_in_the_shared_core() -> None:
    found = _breaches(_fragment("core", 4000), _fragment("rule", 97, requires=("ai-credit",)))

    assert found == [
        "CLAUDE.md: the shared core is 4097 bytes, over the 4096-byte limit (core, rule)"
    ]

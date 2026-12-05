from __future__ import annotations

from pathlib import Path

from basicly import instruction_limits
from basicly.schema import Fragment, PlannedOutput

VERSION = "0.0.0"


def _fragment(fragment_id: str, size: int, source: str = "core") -> Fragment:
    return Fragment(
        id=fragment_id,
        description=fragment_id,
        category="project",
        applies_to=["all"],
        body="x" * size,
        source=source,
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

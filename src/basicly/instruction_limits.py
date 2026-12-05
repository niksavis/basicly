from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import TYPE_CHECKING

from .renderers.common import generated_header

if TYPE_CHECKING:
    from .schema import Fragment, PlannedOutput

SHARED_CORE_LIMIT = 4096
PROJECT_BLOCK_LIMIT = 2048
RENDERED_FILE_LIMIT = 6144


def _bytes(text: str) -> int:
    return len(text.encode("utf-8"))


def _body_bytes(text: str, version: str) -> int:
    header = generated_header(version)
    return _bytes(text.removeprefix(header))


def breaches(
    planned: Sequence[PlannedOutput],
    render: Callable[[PlannedOutput], str],
    version: str,
    where: Callable[[PlannedOutput], str],
) -> list[str]:
    found: list[str] = []
    for item in planned:
        if not item.fragments or any(fragment.is_scoped for fragment in item.fragments):
            continue
        name = where(item)
        size = _bytes(render(item))
        if size > RENDERED_FILE_LIMIT:
            found.append(
                f"{name}: the rendered file is {size} bytes, over the "
                f"{RENDERED_FILE_LIMIT}-byte limit"
            )
        parts: tuple[tuple[str, list[Fragment], int], ...] = (
            (
                "the shared core",
                [f for f in item.fragments if f.source == "core"],
                SHARED_CORE_LIMIT,
            ),
            (
                "the project block",
                [f for f in item.fragments if f.source != "core"],
                PROJECT_BLOCK_LIMIT,
            ),
        )
        for part, fragments, limit in parts:
            if not fragments:
                continue
            measured = _body_bytes(render(replace(item, fragments=fragments)), version)
            if measured > limit:
                found.append(
                    f"{name}: {part} is {measured} bytes, over the {limit}-byte limit "
                    f"({', '.join(f.id for f in fragments)})"
                )
    return found

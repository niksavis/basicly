from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import TYPE_CHECKING

from .renderers.common import generated_header
from .schema import DEFAULT_FEATURES

if TYPE_CHECKING:
    from .schema import Fragment, PlannedOutput

SHARED_CORE_LIMIT = 4096
PROJECT_BLOCK_LIMIT = 2048
RENDERED_FILE_LIMIT = 6144
FEATURE_BUDGET_LIMIT = 10240


def _bytes(text: str) -> int:
    return len(text.encode("utf-8"))


def _body_bytes(text: str, version: str) -> int:
    header = generated_header(version)
    return _bytes(text.removeprefix(header))


def _optional(fragment: Fragment) -> bool:
    return not set(fragment.requires) <= DEFAULT_FEATURES


def without_features(item: PlannedOutput, render: Callable[[PlannedOutput], str]) -> str | None:
    if not any(_optional(f) for f in item.fragments):
        return None
    return render(replace(item, fragments=[f for f in item.fragments if not _optional(f)]))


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
        general = [f for f in item.fragments if not _optional(f)]
        feature = [f for f in item.fragments if _optional(f)]
        parts: tuple[tuple[str, list[Fragment], int], ...] = (
            (
                "the shared core",
                [f for f in general if f.source == "core"],
                SHARED_CORE_LIMIT,
            ),
            (
                "the project block",
                [f for f in general if f.source != "core"],
                PROJECT_BLOCK_LIMIT,
            ),
            ("the feature budget", feature, FEATURE_BUDGET_LIMIT),
        )
        size = _bytes(render(item))
        bare = without_features(item, render)
        file_limit = RENDERED_FILE_LIMIT + (size - _bytes(bare) if bare is not None else 0)
        if size > file_limit:
            found.append(
                f"{name}: the rendered file is {size} bytes, over the {file_limit}-byte limit"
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

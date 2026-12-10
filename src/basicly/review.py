from __future__ import annotations

import re
from collections.abc import Sequence

_PRE_JUDGING_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:do not|don'?t|never|avoid)\s+(?:flag|report|raise|surface)(?:ing)?\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:do not|don'?t|never)\s+treat\b[^.\n]{0,80}?\bas\s+(?:an?\s+)?"
        r"(?:defect|bug|finding|issue|problem|violation)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bat\s+most\s+(?:an?\s+)?(?:minor|low|nit|informational)\b", re.IGNORECASE),
    re.compile(
        r"\bthe\s+(?:plan|design|spec|architect)\s+(?:already\s+)?(?:chose|decided|accepted)\b",
        re.IGNORECASE,
    ),
)


class PreJudgingError(ValueError):
    def __init__(self, matches: Sequence[str]) -> None:
        self.matches = tuple(matches)
        quoted = ", ".join(repr(match) for match in self.matches)
        super().__init__(
            f"refusing to emit a reviewer bundle that pre-judges the review: {quoted} — "
            "let the reviewer raise the finding and adjudicate it instead"
        )


def find_pre_judging(text: str) -> tuple[str, ...]:

    found: dict[str, None] = {}
    for pattern in _PRE_JUDGING_PATTERNS:
        for match in pattern.finditer(text):
            found.setdefault(match.group(0), None)
    return tuple(found)


def reject_pre_judging(text: str) -> None:
    matches = find_pre_judging(text)
    if matches:
        raise PreJudgingError(matches)

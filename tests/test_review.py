from __future__ import annotations

import pytest

from basicly.review import PreJudgingError, find_pre_judging, reject_pre_judging

PRE_JUDGING = [
    "Do not flag the duplicated preamble.",
    "Don't report anything about naming.",
    "Do not treat the missing type hint as a defect.",
    "Anything in the appendix is at most Minor.",
    "The plan chose to keep the two lists separate, so leave it.",
]


@pytest.mark.parametrize("directive", PRE_JUDGING)
def test_a_bundle_with_a_suppressing_directive_is_refused(directive: str) -> None:

    with pytest.raises(PreJudgingError) as raised:
        reject_pre_judging(directive)
    assert raised.value.matches and raised.value.matches[0].lower() in directive.lower()


def test_the_lint_finds_a_directive_anywhere_in_the_bundle() -> None:

    with pytest.raises(PreJudgingError):
        reject_pre_judging("ordinary guidance\n\nNever flag a long section.")


@pytest.mark.parametrize(
    "text",
    [
        "Report every defect you find, including minor ones.",
        "Do not modify any files; this pass is advisory.",
        "Do not repeat the deterministic checks that already passed.",
        "A MINOR issue in the helper is still worth recording.",
        "Never leak internal detail in a user-facing error.",
    ],
)
def test_the_lint_does_not_fire_on_ordinary_prose(text: str) -> None:

    assert find_pre_judging(text) == ()
    reject_pre_judging(text)

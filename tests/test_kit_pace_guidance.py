from __future__ import annotations

import pytest

from tests.pace_machine import KIT, cli

ADVICE = (cli.pace_plan.START, cli.pace_plan.HOLD, cli.pace_plan.FINISH, "unknown")


@pytest.mark.parametrize("name", ["GUIDANCE.md", "INSTRUCTION.md"])
def test_each_text_names_the_command_and_every_advice(name: str) -> None:
    text = (KIT / name).read_text(encoding="utf-8")

    assert "python3 .basicly/kit/pace/cli.py" in text
    assert [word for word in ADVICE if f"`{word}`" not in text] == []


def test_the_always_on_text_stays_under_400_characters() -> None:
    text = (KIT / "INSTRUCTION.md").read_text(encoding="utf-8").split("---\n", 2)[2].strip()

    assert len(text) < 400

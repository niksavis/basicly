from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
RULESET = REPO / ".basicly" / "core" / "kit" / "orch" / "orch_lessons" / "ruleset.json"
DATA = json.loads(RULESET.read_text(encoding="utf-8"))
RULES = DATA["rules"]


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def test_each_rule_has_one_id_a_source_and_a_known_place() -> None:
    ids = [rule["id"] for rule in RULES]
    assert len(ids) == len(set(ids))
    for rule in RULES:
        assert rule["place"] in DATA["places"], rule["id"]
        assert rule.get("source"), rule["id"]
        if rule["place"] == "local":
            assert rule.get("reason"), rule["id"]
        else:
            assert rule.get("file") and rule.get("anchor"), rule["id"]


@pytest.mark.parametrize(
    "rule", [rule for rule in RULES if rule["place"] != "local"], ids=lambda rule: rule["id"]
)
def test_each_kit_rule_is_present_in_its_kit_place(rule: dict[str, str]) -> None:
    text = flat((REPO / rule["file"]).read_text(encoding="utf-8"))
    assert flat(rule["anchor"]) in text, f"{rule['id']} lost its place in {rule['file']}"


def test_the_core_split_replaces_the_quiet_window() -> None:
    ids = {rule["id"] for rule in RULES}

    assert "core-split" in ids
    assert "quiet-window" not in ids


@pytest.mark.parametrize(
    "rule_id",
    [
        "kanban-done-delivered",
        "kanban-finish-first",
        "kanban-limits",
        "kanban-oldest-first",
        "kanban-stop-the-line",
        "clean-up-after-delivery",
        "state-line",
        "settings-in-own-window",
        "reread-on-rule-change",
    ],
)
def test_each_workspace_rule_of_2026_11_19_has_a_kit_rule(rule_id: str) -> None:
    assert rule_id in {rule["id"] for rule in RULES}


@pytest.mark.parametrize(
    "rule_id",
    [
        "overseer-one-seat",
        "overseer-lease",
        "overseer-host-machine-id",
        "overseer-check-stops-orphan",
        "overseer-end-session",
        "overseer-reserved-names",
        "overseer-main-session-only",
        "overseer-start-and-end-steps",
        "overseer-start-line",
        "overseer-no-identity-source",
        "overseer-value-check",
        "overseer-pace-share",
    ],
)
def test_each_overseer_rule_of_spec_v3_has_a_kit_rule(rule_id: str) -> None:
    assert rule_id in {rule["id"] for rule in RULES}

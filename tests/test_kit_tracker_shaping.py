from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.kit_deployment_helpers import KIT_RELATIVE, REPO_ROOT, _load
from tests.tracker_process_fixture import DEBTS, recorded_review

cli = _load(REPO_ROOT / KIT_RELATIVE / "cli.py", "kit_shaping_test_cli")
shaping = _load(REPO_ROOT / KIT_RELATIVE / "shaping.py", "kit_shaping_test_shaping")

TRIGGER = "When a record is picked up, I want its criteria present, so I can verify against them."
PERSONA = "As a maintainer, I want the criteria present, so that I can verify against them."

PROSE = f"""{TRIGGER}

## Acceptance Criteria

- the gate exits zero

## Requirements

- standard library only
"""


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    directory = tmp_path / "ledger"
    directory.mkdir()
    return directory


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict]:
    code = cli.main(list(argv))
    return code, json.loads(capsys.readouterr().out)


def _create(capsys: pytest.CaptureFixture[str], ledger: Path, *extra: str) -> tuple[str, dict]:
    code, report = _run(
        capsys, "create", str(ledger), "--prefix", "demo", "--title", "a record", *extra
    )
    assert code == cli.EXIT_OK
    return report["record"], report


def test_a_bare_record_owes_context_and_acceptance(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, report = _create(capsys, ledger)

    assert report["owed"] == [
        shaping.CONTEXT_HEADING,
        shaping.ACCEPTANCE_HEADING,
        *DEBTS,
    ]
    assert report["remedy"]


def test_the_flags_shape_a_record_with_no_prose_at_all(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, report = _create(
        capsys,
        ledger,
        "--description",
        TRIGGER,
        "--acceptance",
        "the gate exits zero",
        "--requirements",
        "standard library only",
    )

    assert report["owed"] == list(DEBTS)
    assert "review --evidence" in report["remedy"]


def test_a_description_holding_a_typed_heading_is_refused_naming_the_flag(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["create", str(ledger), "--prefix", "acme", "--title", "t", "--description", PROSE]
    code, report = _run(capsys, *argv)

    assert code == cli.EXIT_REFUSED
    assert "--acceptance" in report["refused"]


def test_a_heading_still_reads_on_a_closed_record(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    record = "acme-lgcy"
    legacy = {"title": "an imported record", "description": PROSE}
    cli.events.append(
        ledger,
        [
            cli.events.Draft(record, cli.events.KIND_CREATED, legacy),
            cli.events.Draft(record, cli.events.KIND_STATUS, {"status": "open"}),
        ],
    )
    assert _run(capsys, "dor", str(ledger), record)[0] == cli.EXIT_REFUSED

    cli.events.append(
        ledger, [cli.events.Draft(record, cli.events.KIND_STATUS, {"status": "closed"})]
    )

    code, report = _run(capsys, "dor", str(ledger), record)
    assert code == cli.EXIT_OK
    assert report["owed"] == [], (
        "a closed record is evidence and will never be verified again, so the heading "
        "stays readable rather than being rewritten"
    )


def test_either_story_voice_satisfies_the_trigger() -> None:
    assert shaping.trigger_voice(TRIGGER) == shaping.JOB_VOICE
    assert shaping.trigger_voice(PERSONA) == shaping.USER_VOICE


def test_a_placeholder_is_absent_rather_than_present() -> None:
    assert shaping.trigger_voice(shaping.JOB_STORY_EXAMPLE) is None, (
        "the example is all placeholders, so pasting it must not satisfy the trigger"
    )
    assert shaping.owed({"acceptance_criteria": "TODO", "requirements": "<fill me in>"}) == (
        shaping.CONTEXT_HEADING,
        shaping.ACCEPTANCE_HEADING,
        shaping.REQUIREMENTS_HEADING,
    )


def test_a_placeholder_quoted_as_code_states_the_section() -> None:
    record = {
        "description": TRIGGER,
        "acceptance_criteria": "- `tracker show <id>` prints the record\n- the gate exits zero",
        "requirements": "Run `update --if-seq <seq>` before the write.",
    }
    assert shaping.owed(record) == ()


def test_an_unquoted_placeholder_beside_a_quoted_one_still_owes_the_section() -> None:
    record = {
        "description": TRIGGER,
        "acceptance_criteria": "- `show <id>` prints <what is checked>",
        "requirements": "standard library only",
    }
    assert shaping.owed(record) == (shaping.ACCEPTANCE_HEADING,)


def test_the_gate_refuses_an_unshaped_record_and_names_what_is_missing(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    record, _ = _create(capsys, ledger)

    code, report = _run(capsys, "dor", str(ledger), record)

    assert code == cli.EXIT_REFUSED
    assert report["ready"] is False
    assert shaping.ACCEPTANCE_HEADING in report["owed"]


def test_the_gate_passes_a_shaped_record(ledger: Path, capsys: pytest.CaptureFixture[str]) -> None:
    record, _ = _create(
        capsys,
        ledger,
        "--description",
        TRIGGER,
        "--acceptance",
        "the gate exits zero",
        "--requirements",
        "standard library only",
    )

    recorded_review(cli, ledger, record)
    code, report = _run(capsys, "dor", str(ledger), record)

    assert code == cli.EXIT_OK
    assert report["ready"] is True
    assert report["owed"] == []


def test_an_update_can_shape_a_record_the_gate_refused(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    record, _ = _create(capsys, ledger)
    assert _run(capsys, "dor", str(ledger), record)[0] == cli.EXIT_REFUSED

    _, updated = _run(
        capsys,
        "update",
        str(ledger),
        record,
        "--description",
        TRIGGER,
        "--acceptance",
        "the gate exits zero",
        "--requirements",
        "standard library only",
    )

    assert updated["owed"] == list(DEBTS)
    recorded_review(cli, ledger, record)
    assert _run(capsys, "dor", str(ledger), record)[0] == cli.EXIT_OK


def test_a_child_is_shaped_by_the_same_flags(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    parent, _ = _create(capsys, ledger, "--description", TRIGGER)

    _, report = _run(
        capsys,
        "child",
        str(ledger),
        parent,
        "--title",
        "a child",
        "--description",
        TRIGGER,
        "--acceptance",
        "the child is shaped too",
        "--requirements",
        "no engine import",
    )

    assert report["owed"] == list(DEBTS)


LEGACY = {
    "description": TRIGGER,
    "acceptance_criteria": "the gate exits zero",
}


def test_a_record_without_distinct_constraints_can_be_ready_after_review(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    record, _ = _create(
        capsys, ledger, "--description", TRIGGER, "--acceptance", "the gate exits zero"
    )
    recorded_review(cli, ledger, record)
    code, report = _run(capsys, "dor", str(ledger), record)
    assert code == cli.EXIT_OK and report["ready"]
    assert report["blocking"] == []


def test_legacy_records_do_not_need_filler_constraints() -> None:
    assert shaping.owed(LEGACY) == ()
    assert shaping.refused(LEGACY) == ()
    assert shaping.shaped(LEGACY)


def test_the_marker_is_absent_rather_than_dated_on_a_legacy_record() -> None:
    assert not shaping.minted_under_the_rule(LEGACY)
    assert shaping.minted_under_the_rule({shaping.SHAPED_UNDER_FIELD: shaping.SHAPING_RULE})


def test_a_minted_record_still_owes_the_trigger_and_the_criteria(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    record, report = _create(capsys, ledger)

    assert report["blocking"] == [
        shaping.CONTEXT_HEADING,
        shaping.ACCEPTANCE_HEADING,
        *DEBTS,
    ]
    assert _run(capsys, "dor", str(ledger), record)[0] == cli.EXIT_REFUSED


def test_a_list_of_criteria_counts_as_stated() -> None:
    assert (
        shaping.owed({
            "description": TRIGGER,
            "acceptance_criteria": ["one", "two"],
            "requirements": ["a requirement"],
        })
        == ()
    )


def test_an_empty_list_owes_the_section() -> None:
    assert shaping.ACCEPTANCE_HEADING in shaping.owed({
        "description": TRIGGER,
        "acceptance_criteria": [],
        "requirements": ["a requirement"],
    })


@pytest.mark.parametrize(
    "description",
    [
        "When, I want, so I can",
        "When ... , I want ... , so I can ...",
        "When a release starts, I want a patch, so I can TODO.",
        "When a release starts, I want a patch, so I can tbd.",
        "When a release starts, I want a patch, so I can `<outcome>`.",
        "When, I want a patch, so I can ship safely.",
        "When a release starts, I want, so I can ship safely.",
        "When a release starts, I want to, so I can ship safely.",
        "When a release starts, I want a patch, so I can.",
        "When a release starts, I want a patch, so I can <outcome>.",
        "As a, I want, so that",
        "As a, I want a patch, so that releases are safe.",
        "As a maintainer, I want, so that releases are safe.",
        "As a maintainer, I want a patch, so that.",
        "As a maintainer, I want a patch, so that <benefit>.",
        "When a release starts, I want a patch, so I can\n\n## Evidence\n\nTests passed.",
    ],
)
def test_incomplete_story_intent_stays_captured_but_cannot_start(
    ledger: Path, capsys: pytest.CaptureFixture[str], description: str
) -> None:
    record, captured = _create(
        capsys,
        ledger,
        "--description",
        description,
        "--acceptance",
        "the gate exits zero",
        "--requirements",
        "standard library only",
    )
    assert captured["owed"] == [shaping.CONTEXT_HEADING, *DEBTS]
    assert shaping.trigger_voice(description) is None
    assert _run(capsys, "dor", str(ledger), record)[0] == cli.EXIT_REFUSED
    assert _run(capsys, "claim", str(ledger), record, "--to", "agent")[0] == cli.EXIT_REFUSED
    assert (
        _run(capsys, "update", str(ledger), record, "--status", "in_progress")[0]
        == cli.EXIT_REFUSED
    )
    assert _run(capsys, "ready", str(ledger))[1]["count"] == 0


@pytest.mark.parametrize("description", [TRIGGER, PERSONA])
def test_trigger_sentence_keeps_the_outcome(description: str) -> None:
    assert shaping.trigger_sentence(description) == description


@pytest.mark.parametrize("criteria", [["one check", "TODO"], ["one check", ""], ["TODO"]])
def test_each_typed_criterion_must_be_filled(
    ledger: Path, capsys: pytest.CaptureFixture[str], criteria: list[str]
) -> None:
    record, captured = _create(
        capsys,
        ledger,
        "--description",
        TRIGGER,
        "--field",
        f"acceptance_criteria={json.dumps(criteria)}",
        "--requirements",
        "standard library only",
    )
    assert captured["owed"] == [shaping.ACCEPTANCE_HEADING, *DEBTS]
    assert _run(capsys, "ready", str(ledger))[1]["count"] == 0
    assert _run(capsys, "dor", str(ledger), record)[0] == cli.EXIT_REFUSED
    assert _run(capsys, "claim", str(ledger), record, "--to", "agent")[0] == cli.EXIT_REFUSED
    assert _run(capsys, "show", str(ledger), record)[1]["status"] == "open"


def test_a_wrapped_sentence_keeps_its_complete_outcome() -> None:
    wrapped = TRIGGER.replace(", I want", ",\nI want").replace(", so I can", ",\nso I can")
    assert shaping.trigger_sentence(wrapped) == TRIGGER


@pytest.mark.parametrize(
    "description",
    [
        "When I capture a todo, I want to save a task, so I can remember work.",
        "When a task arrives, I want a todo saved, so I can remember work.",
        "When a task arrives, I want it saved, so I can find the todo later.",
        "As a todo app user, I want a task saved, so that I remember work.",
    ],
)
def test_ordinary_todo_words_shape_a_card_that_can_start(
    ledger: Path, capsys: pytest.CaptureFixture[str], description: str
) -> None:
    record, captured = _create(
        capsys,
        ledger,
        "--description",
        description,
        "--acceptance",
        "the saved task is readable",
        "--requirements",
        "standard library only",
    )
    assert captured["owed"] == list(DEBTS)
    recorded_review(cli, ledger, record)
    assert shaping.trigger_sentence(description) == description
    assert _run(capsys, "dor", str(ledger), record)[0] == cli.EXIT_OK
    assert _run(capsys, "ready", str(ledger))[1]["count"] == 1
    assert _run(capsys, "claim", str(ledger), record, "--to", "agent")[0] == cli.EXIT_OK


@pytest.mark.parametrize("marker", ["TODO", "todo", "TBD", "tbd", "TBC", "tbc", "FIXME", "fixme"])
@pytest.mark.parametrize("part", ["situation", "motivation", "outcome"])
def test_a_bare_marker_cannot_state_a_trigger_part(marker: str, part: str) -> None:
    intent = {
        "situation": "a task arrives",
        "motivation": "a task saved",
        "outcome": "remember work",
    }
    intent[part] = marker
    description = "When {situation}, I want {motivation}, so I can {outcome}.".format(**intent)
    assert shaping.trigger_voice(description) is None


def test_plain_context_can_state_the_task_without_a_story_formula() -> None:
    description = (
        "## Context\n\nCards repeat process text and obscure current work. "
        "Show the purpose, current activity and completion checks clearly."
    )
    record = {
        "description": description,
        "acceptance_criteria": "- The card shows purpose, activity and completion checks.",
        "requirements": "- Preserve historical events.",
    }
    assert shaping.owed(record) == ()
    assert shaping.trigger_sentence(description) == description.split("\n\n", 1)[1]


@pytest.mark.parametrize("body", ["", "TODO", "<describe the problem>", "## Progress\nDone"])
def test_plain_context_cannot_be_empty_or_borrow_text_from_another_section(body: str) -> None:
    record = {
        "description": "## Context\n\n" + body,
        "acceptance_criteria": "- The card shows current activity.",
        "requirements": "- Preserve history.",
    }
    assert shaping.CONTEXT_HEADING in shaping.owed(record)


@pytest.mark.parametrize("requirements", [None, "", " "])
def test_distinct_constraints_can_be_omitted(requirements) -> None:
    record = {
        "description": "## Context\n\nA consumer needs a readable table.",
        "acceptance_criteria": "- The table shows current work.",
        "requirements": requirements,
    }
    assert shaping.owed(record) == ()


@pytest.mark.parametrize("requirements", ["TODO", "TBD", "- ", "<the constraint>"])
def test_supplied_constraints_must_still_be_meaningful(requirements) -> None:
    record = {
        "description": "## Context\n\nA consumer needs a readable table.",
        "acceptance_criteria": "- The table shows current work.",
        "requirements": requirements,
    }
    assert shaping.owed(record) == (shaping.REQUIREMENTS_HEADING,)


def test_a_create_whose_context_holds_a_placeholder_names_it_in_the_remedy(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    record, report = _create(
        capsys,
        ledger,
        "--description",
        "## Context\n\nThe hint names <risk> and nothing else.",
        "--acceptance",
        "When a hint is shown, the tool shall name the risk.",
    )

    assert record.startswith("demo-")
    assert shaping.CONTEXT_HEADING in report["owed"]
    assert "the description reads '<risk>' as an unfilled placeholder" in report["remedy"]


def test_a_criterion_with_a_placeholder_names_it_in_the_remedy(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, report = _create(
        capsys,
        ledger,
        "--description",
        TRIGGER,
        "--acceptance",
        "When a landing runs, it shall print <name> not run.",
    )

    assert "the acceptance criteria reads '<name>'" in report["remedy"]


def test_a_placeholder_in_backticks_is_text_and_names_nothing(
    ledger: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, report = _create(
        capsys,
        ledger,
        "--description",
        "## Context\n\nThe hint names `<risk>` and the outcome is a clear hint.",
        "--acceptance",
        "When a hint is shown, the tool shall name the risk.",
    )

    assert shaping.CONTEXT_HEADING not in report["owed"]
    assert "placeholder" not in report["remedy"]

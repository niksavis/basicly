from __future__ import annotations

from pathlib import Path

import pytest

from tests.test_guard_budget import OTHERS, _judge, guard

CASES_IN_TEXT = {
    "no branch": 'echo "$(case a in esac)"; {c}',
    "after fi": 'x="$(case $m in a) if true; then echo b; fi esac)"; {c}',
    "after done": 'x="$(case $m in a) for i in b; do echo b; done esac)"; {c}',
    "after esac": 'x="$(case $m in a) case $n in b) echo b;; esac esac)"; {c}',
    "exported name": 'x="$(export case; echo a)"; {c}',
    "closed again": 'echo "$(case a in esac)"; {c}; echo "; esac)"',
    "script": "cat > s.sh <<'E'\necho \"$(case a in esac)\"; {c}\nE\nbash s.sh",
}


@pytest.mark.parametrize("form", CASES_IN_TEXT)
@pytest.mark.parametrize(
    ("check_id", "command"), [("discard-guard", "git reset --hard"), *OTHERS.items()]
)
def test_a_case_in_a_text_does_not_hide_the_command_after_it(
    form: str, check_id: str, command: str
) -> None:
    for text in (command, f"({command})"):
        assert _judge(check_id, CASES_IN_TEXT[form].replace("{c}", text)).code == 2, text


@pytest.mark.parametrize(
    ("check_id", "command"),
    [
        ("github-delete-guard", "gh api -X DELETE repos/o/r/git/refs/heads/x"),
        ("local-test-guard", "(uv run pytest)"),
    ],
)
@pytest.mark.parametrize(
    "text",
    [
        'echo "$(case a in esac)"; ',
        'x="$(case $m in a) if true; then echo b; fi esac)"; ',
        'echo "$(case x in a) for f in b; do echo $f; done esac)"; ',
        'echo "$(case x in a) case y in b) echo b;; esac esac)"; ',
        'echo "$(case x in x) [[ a ]] esac)"; ',
        'echo "$(case x in x) ((1)) esac)"; ',
        'echo "$(export case; echo a)"; ',
    ],
)
def test_the_texts_that_hid_a_command_in_the_review_are_refused(
    check_id: str, command: str, text: str
) -> None:
    assert _judge(check_id, text + command).code == 2


@pytest.mark.parametrize(
    "form",
    [
        "bash -c '-x; {c}'",
        "bash -c '- ; {c}'",
        "bash -c '+x; {c}'",
        "bash -c -- '--; {c}'",
        "sh -c '- && {c}'",
        "bash --rcfile -c '{c}'",
    ],
)
@pytest.mark.parametrize(
    ("check_id", "command"), [("discard-guard", "git reset --hard"), *OTHERS.items()]
)
def test_a_text_that_starts_like_an_option_is_read(form: str, check_id: str, command: str) -> None:
    assert _judge(check_id, form.replace("{c}", command)).code == 2


HIDDEN_RUN = 'echo "$(case a in esac)"; (uv run pytest)'


@pytest.mark.parametrize(
    ("name", "text", "command"),
    [
        ("s.sh", HIDDEN_RUN, "bash s.sh"),
        ("s.py", f"import os\nos.system({HIDDEN_RUN!r})", "python3 s.py"),
        ("none", "", "python3 - <<'E'\nimport os\nos.system(" + repr(HIDDEN_RUN) + ")\nE"),
    ],
)
def test_a_case_in_a_script_does_not_hide_the_test_run_after_it(
    tmp_path: Path, name: str, text: str, command: str
) -> None:
    (tmp_path / name).write_text(text, encoding="utf-8")
    checks = tuple(check for check in guard.PRE_CHECKS if check.check_id == "local-test-guard")
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(tmp_path)}

    assert guard.evaluate(checks, payload).code == 2


def test_a_case_behind_an_unknown_program_does_not_hide_a_discard() -> None:
    text = "acme bash -c 'echo \"$(case a in esac)\"; { git reset --hard; }'"

    assert _judge("discard-guard", text).code == 2


def test_a_case_in_a_text_does_not_count_a_test_run_twice() -> None:
    text = "x=$(case a in a) echo b;; esac); vitest run a.test.ts; vitest run a.test.ts"

    assert _judge("local-test-guard", text).code == 0
    assert _judge("local-test-guard", f"{text}; vitest run a.test.ts").code == 2

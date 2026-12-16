from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from basicly.config import unknown_config_keys

SCRIPT_PATH = Path(__file__).resolve().parents[2] / ".basicly" / "core" / "hooks" / "commit-msg.py"


def _load_commit_msg_module():
    script_path = SCRIPT_PATH
    spec = importlib.util.spec_from_file_location("commit_msg_hook", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_validate_accepts_valid_conventional_message() -> None:
    module = _load_commit_msg_module()
    assert module.validate("chore(basicly): update generated manifest")


def test_validate_rejects_invalid_type_scope_and_trailing_punctuation() -> None:
    module = _load_commit_msg_module()
    assert not module.validate("chote(word description): message;")


def test_validate_rejects_scope_with_spaces() -> None:
    module = _load_commit_msg_module()
    assert not module.validate("chore(word description): message")


def test_validate_rejects_uppercase_description_start() -> None:
    module = _load_commit_msg_module()
    assert not module.validate("chore(scope): Message")


def test_validate_rejects_too_short_description() -> None:
    module = _load_commit_msg_module()
    assert not module.validate("fix: ab")


def test_validate_allows_merge_and_revert_subjects() -> None:
    module = _load_commit_msg_module()
    assert module.validate("Merge branch 'main' into feature")
    assert module.validate('Revert "bad commit"')


def test_validate_allows_trailing_beads_issue_id() -> None:
    module = _load_commit_msg_module()
    assert module.validate("feat(basicly): add fragment loader (basicly-idr)")


def test_validate_allows_multiple_trailing_beads_issue_ids() -> None:
    module = _load_commit_msg_module()
    assert module.validate("fix: correct sorting order (basicly-idr, basicly-abc)")


def test_validate_allows_dotted_hierarchical_beads_issue_id() -> None:
    module = _load_commit_msg_module()
    assert module.validate("fix: resolve one core root from config (basicly-zrj.8)")
    assert module.validate("chore: close packaging epic after children complete (basicly-zrj.4.1)")
    assert module.validate("feat: add gate (basicly-ed2, basicly-zrj.8)")


def test_validate_rejects_malformed_trailing_parenthetical() -> None:
    module = _load_commit_msg_module()
    assert not module.validate("fix: correct sorting order (not an id)")


def test_validate_allows_breaking_change_bang_without_scope() -> None:
    module = _load_commit_msg_module()
    assert module.validate("feat!: drop support for legacy config")


def test_validate_allows_breaking_change_bang_with_scope() -> None:
    module = _load_commit_msg_module()
    assert module.validate("feat(basicly)!: remove deprecated config format")


def test_validate_allows_breaking_change_bang_with_issue_id() -> None:
    module = _load_commit_msg_module()
    assert module.validate("feat(basicly)!: remove deprecated config format (basicly-idr)")


def test_disallowed_description_chars_names_capitals_and_dots() -> None:
    module = _load_commit_msg_module()
    assert module.disallowed_description_chars("add Font Awesome v4 icons") == ["F", "A"]
    assert module.disallowed_description_chars("restamp the install to 0.2.0") == ["."]
    assert module.disallowed_description_chars("all lowercase and hyphen-ok") == []


def _run_hook(
    message: str, tmp_path: Path, event: dict[str, object] | None = None
) -> subprocess.CompletedProcess[str]:
    msg_file = tmp_path / "COMMIT_EDITMSG"
    msg_file.write_text(message, encoding="utf-8")
    event_file = tmp_path / "event.json"
    event_file.write_text(json.dumps(event or {}), encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(SCRIPT_PATH), str(msg_file)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "GITHUB_EVENT_PATH": str(event_file)},
        cwd=tmp_path,
    )


def test_hook_error_names_the_offending_character(tmp_path: Path) -> None:
    proc = _run_hook("chore: restamp the install to 0.2.0 (basicly-dlxk)", tmp_path)
    assert proc.returncode == 1
    assert "'.'" in proc.stderr
    assert "commit body" in proc.stderr


def test_hook_accepts_a_valid_message(tmp_path: Path) -> None:
    proc = _run_hook("chore: restamp the install (basicly-dlxk)", tmp_path)
    assert proc.returncode == 0
    assert "disallowed character" not in proc.stderr


def test_hook_error_says_a_record_id_belongs_in_the_trailing_id(tmp_path: Path) -> None:
    proc = _run_hook(
        "chore(tracker): record the uora5dm.3 landing (basicly-qpr2xmr.3.17)", tmp_path
    )
    assert proc.returncode == 1
    assert "'.'" in proc.stderr
    assert "trailing (id)" in proc.stderr


def test_hook_error_for_a_capital_only_names_no_record_id(tmp_path: Path) -> None:
    proc = _run_hook("chore: add Font support (basicly-dlxk)", tmp_path)
    assert proc.returncode == 1
    assert "trailing (id)" not in proc.stderr


SUBJECT = "refactor(usage): remove usage lane-split and the lane logs it read (basicly-oevyl3b)"
AI_LINES = [
    "Co-Authored-By: Claude <noreply@anthropic.com>",
    "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>",
    "co-authored-by: Claude Opus 4.8 (1M context) <noreply@anthropic.com>",
    "Co-Authored-By: Some Name <noreply@anthropic.com>",
    "Co-authored-by: Codex <codex@openai.com>",
    "Co-authored-by: OpenAI Codex <noreply@openai.com>",
    "Co-authored-by: gpt-5.5-codex <someone@example.invalid>",
    "Co-authored-by: Copilot <1+Copilot@users.noreply.github.com>",
    "Co-authored-by: copilot-swe-agent[bot] <1+Copilot@users.noreply.github.com>",
    "Co-authored-by: GitHub Copilot",
    "\U0001f916 Generated with [Claude Code](https://claude.com/claude-code)",
    "Generated with Claude Code",
    "Generated with Claude Code (https://claude.com/claude-code)",
    "Generated by GitHub Copilot.",
    "Generated using Codex CLI",
    "_Generated by [Claude Code](https://claude.ai/code)_",
    "Co-authored-by: anthropic-code-agent[bot] <2+Claude@users.noreply.github.com>",
    "Co-authored-by: openai-code-agent[bot] <2+Codex@users.noreply.github.com>",
    "Co-authored-by: chatgpt-codex-connector[bot] <3+a[bot]@users.noreply.github.com>",
    "Co-authored-by: Copilot Autofix powered by AI <4+b[bot]@users.noreply.github.com>",
    "Co-authored-by: claude[bot] <5+claude[bot]@users.noreply.github.com>",
    "Co-authored-by: Claude",
]
HUMAN_LINES = [
    "Co-Authored-By: Ada Example <ada@example.invalid>",
    "Co-authored-by: Claude Example <claude@example.invalid>",
    "Co-authored-by: Claude <claude.example@example.invalid>",
    "Co-authored-by: Claude Codesmith <smith@example.invalid>",
    "Co-authored-by: renovate[bot] <6+renovate[bot]@users.noreply.github.com>",
    "generated by Codex.",
    "# Generated with Claude Code",
    "Co-authored-by: Ada Example <ada@anthropic.com>",
    "Generated with .scripts/docs_claims.py --fix",
    "Generated with Claude Code in mind, the skill text is shorter now.",
    "The hook refuses a Generated with Claude Code line.",
    "`Co-Authored-By: Claude <noreply@anthropic.com>` is refused.",
    "Refuse a Co-Authored-By: Claude line.",
]


@pytest.mark.parametrize("line", AI_LINES)
def test_a_line_that_credits_an_ai_tool_is_refused_and_named(tmp_path: Path, line: str) -> None:
    proc = _run_hook(f"{SUBJECT}\n\nThe command is removed.\n\n{line}\n", tmp_path)

    assert proc.returncode == 1
    assert f"remove this line from the commit message: {line}" in proc.stderr


@pytest.mark.parametrize("line", HUMAN_LINES)
def test_a_human_co_author_and_prose_about_the_rule_pass(tmp_path: Path, line: str) -> None:
    proc = _run_hook(f"{SUBJECT}\n\n{line}\n", tmp_path, {"pull_request": {"body": line}})

    assert proc.returncode == 0, proc.stderr


def test_a_merge_commit_that_credits_an_ai_tool_is_refused(tmp_path: Path) -> None:
    proc = _run_hook(f"Merge pull request #1 from a/b\n\n{AI_LINES[0]}\n", tmp_path)

    assert proc.returncode == 1


@pytest.mark.parametrize("line", AI_LINES)
def test_a_pull_request_body_that_credits_an_ai_tool_is_refused(tmp_path: Path, line: str) -> None:
    event: dict[str, object] = {
        "pull_request": {"title": "fix: a thing", "body": f"Text.\r\n\r\n{line}\r\n"}
    }

    proc = _run_hook(SUBJECT, tmp_path, event)

    assert proc.returncode == 1
    assert f"remove this line from the pull request text: {line}" in proc.stderr
    assert "reopen" in proc.stderr


@pytest.mark.parametrize("event", [{}, {"pull_request": {"title": "fix: a", "body": None}}])
def test_an_event_with_no_pull_request_text_passes(
    tmp_path: Path, event: dict[str, object]
) -> None:
    assert _run_hook(SUBJECT, tmp_path, event).returncode == 0


def test_one_config_line_turns_the_ai_credit_check_off(tmp_path: Path) -> None:
    (tmp_path / "basicly.toml").write_text("[hooks.ai-credit]\nenabled = false\n", "utf-8")

    proc = _run_hook(f"{SUBJECT}\n\n{AI_LINES[0]}\n", tmp_path)

    assert proc.returncode == 0, proc.stderr
    assert unknown_config_keys(tmp_path) == []


@pytest.mark.parametrize(
    "text", ["[hooks.ai-credit]\nenable = false\n", '[hooks.ai-credit]\nenabled = "no"\n', "["]
)
def test_a_broken_ai_credit_setting_is_refused_and_named(tmp_path: Path, text: str) -> None:
    (tmp_path / "basicly.toml").write_text(text, "utf-8")

    proc = _run_hook(SUBJECT, tmp_path)

    assert proc.returncode == 1
    assert "basicly.toml" in proc.stderr
    assert "hooks.ai-credit" in proc.stderr


def test_the_diff_of_a_verbose_commit_is_not_judged(tmp_path: Path) -> None:
    cut = "# ------------------------ >8 ------------------------"

    proc = _run_hook(f"{SUBJECT}\n{cut}\n{AI_LINES[0]}\n", tmp_path)

    assert proc.returncode == 0, proc.stderr


def test_a_long_hostile_line_is_judged_fast(tmp_path: Path) -> None:
    line = "co-authored-by:" + " " * 100_000 + "<noreply@" * 10_000

    started = time.monotonic()
    proc = _run_hook(f"{SUBJECT}\n\n{line}\n", tmp_path)

    assert proc.returncode == 0
    assert time.monotonic() - started < 2


def test_a_pull_request_text_below_a_scissors_line_is_judged(tmp_path: Path) -> None:
    body = f"# ------------------------ >8 ------------------------\n{AI_LINES[0]}"

    proc = _run_hook(SUBJECT, tmp_path, {"pull_request": {"body": body}})

    assert proc.returncode == 1


def test_a_machine_file_cannot_turn_the_check_off(tmp_path: Path) -> None:
    (tmp_path / "basicly.local.toml").write_text("[hooks.ai-credit]\nenabled = false\n", "utf-8")

    proc = _run_hook(SUBJECT, tmp_path)

    assert proc.returncode == 1
    assert "move hooks.ai-credit to basicly.toml" in proc.stderr

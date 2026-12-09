from __future__ import annotations

import argparse
import json
import os
import shlex
import time
from typing import TYPE_CHECKING, Any

import pytest

from tests.test_kit_vault_share import bare
from tests.test_kit_vault_write import (
    _cli,
    _environment,
    _seeded,
    vault_claim,
    vault_share,
    vault_write,
)
from tests.test_orch_pace import commands as pace_commands
from tests.test_orch_pace import snapshot, state_store, tracker, window

if TYPE_CHECKING:
    from pathlib import Path

__all__ = ["_environment", "bare"]


@pytest.mark.parametrize(
    ("environ", "given", "expected"),
    [
        ({"BASICLY_TRACKER_SESSION": "t", "ORCH_SESSION_ID": "o"}, "flag", "flag"),
        ({"BASICLY_TRACKER_SESSION": "t", "ORCH_SESSION_ID": "o"}, None, "t"),
        ({"ORCH_SESSION_ID": "o", "CLAUDE_CODE_SESSION_ID": "c"}, None, "o"),
        ({"BASICLY_TRACKER_SESSION": "", "CLAUDE_CODE_SESSION_ID": "c"}, None, "c"),
        ({"CODEX_THREAD_ID": "x", "CLAUDE_CODE_SESSION_ID": "c"}, None, "x"),
        ({"COPILOT_AGENT_SESSION_ID": "p", "CLAUDE_CODE_SESSION_ID": "c"}, None, "p"),
        (
            {
                "BASICLY_TRACKER_SESSION": "${BASICLY_TRACKER_SESSION}",
                "COPILOT_AGENT_SESSION_ID": "p",
            },
            None,
            "p",
        ),
        ({}, None, ""),
    ],
)
def test_the_session_is_the_flag_then_the_tracker_session_then_the_agent_session(
    environ: dict[str, str], given: str | None, expected: str
) -> None:
    assert vault_write.session_of(environ, given) == expected


def test_the_cli_ledger_claim_takes_the_session_flag_its_refusal_names(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _seeded(tmp_path, bare)
    for name in ("BASICLY_TRACKER_SESSION", *vault_write.vault_session.FALLBACKS):
        monkeypatch.delenv(name, raising=False)

    nameless = _cli(repo.root, "claim", ".basicly/ledger", repo.record)
    refused = json.loads(nameless.stdout)
    named = _cli(repo.root, "claim", ".basicly/ledger", repo.record, "--session", "s9")
    held = vault_claim.holder(repo.clone, repo.record)
    _cli(repo.root, "unassign", ".basicly/ledger", repo.record, "--session", "s9")
    printed = shlex.split(refused["next"])
    ran = _cli(repo.root, *printed)

    assert nameless.returncode == vault_claim.FIX, nameless.stdout + nameless.stderr
    assert f"{refused['next']}`" in refused["fix"]
    assert named.returncode == 0, named.stdout + named.stderr
    assert held[1] == "s9"
    assert printed[:2] == ["claim", repo.record]
    assert ran.returncode == 0, ran.stdout + ran.stderr
    assert vault_claim.holder(repo.clone, repo.record)[1] == printed[-1]


@pytest.mark.parametrize(
    "variable",
    ["CLAUDE_CODE_SESSION_ID", "ORCH_SESSION_ID", "CODEX_THREAD_ID", "COPILOT_AGENT_SESSION_ID"],
)
def test_the_fenced_cli_claim_takes_the_agent_session_when_no_tracker_session_is_set(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, variable: str
) -> None:
    repo = _seeded(tmp_path, bare)
    monkeypatch.delenv("BASICLY_TRACKER_SESSION", raising=False)
    monkeypatch.setenv(variable, "agent-7")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "safe.bareRepository")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "explicit")

    began = time.monotonic()
    done = _cli(repo.root, "claim", ".basicly/ledger", repo.record)
    wall = time.monotonic() - began

    assert done.returncode == 0, done.stdout + done.stderr
    assert vault_claim.holder(repo.clone, repo.record)[1] == "agent-7"
    shown = json.loads(done.stdout)
    timing = shown["timing"]
    assert 0 <= wall - timing["total_s"] <= 0.2
    parts = ("claim_s", "note_s", "pace_s", "other_s")
    assert sum(timing[name] for name in parts) == pytest.approx(timing["total_s"], abs=0.01)
    assert shown["slow"] == sorted(name for name in parts if timing[name] > 0.5)


def test_a_cli_claim_keeps_its_pace_start_note_off_the_tracker(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _seeded(tmp_path, bare)
    now = int(time.time())
    usage = tmp_path / "usage"
    usage.mkdir()
    reading = window(30.0, [[now, 30.0]], resets=now + 3600)
    document = {"format": snapshot.FORMAT, "version": snapshot.VERSION, "writer": "test"}
    snapshot.write(
        usage / "test.json", {**document, "written_at": now, "windows": {"five_hour": reading}}
    )
    monkeypatch.setenv(snapshot.DIR_ENV, str(usage))
    monkeypatch.setenv(state_store.ROOT_ENV, str(tmp_path))
    monkeypatch.delenv("BASICLY_TRACKER_SESSION", raising=False)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "agent-7")

    claimed = _cli(repo.root, "claim", ".basicly/ledger", repo.record)
    queued = _pace_notes(repo)
    vault_share.share(repo.clone, repo.state, plan=vault_share.Plan(time.time, urgent=True))
    shared = _pace_notes(repo)
    found = tracker(repo.root, lambda argv: _cli(repo.root, *argv[2:]).stdout)
    done = argparse.Namespace(record=repo.record, moment="done", by="landing")

    assert claimed.returncode == 0, claimed.stdout + claimed.stderr
    assert queued == []
    assert shared == []
    kept = (tmp_path / "pace-notes.jsonl").read_text(encoding="utf-8")
    assert '"text": "[pace start] five_hour=30.0 ' in kept
    assert "change=0.0" in pace_commands.note(done, repo.root, dict(os.environ), now, found)


def _pace_notes(repo: Any) -> list[str]:
    shown = _cli(repo.root, "show", ".basicly/ledger", repo.record)
    assert shown.returncode == 0, shown.stdout + shown.stderr
    notes = [note["text"] for note in json.loads(shown.stdout)["comment_log"]]
    return [text for text in notes if text.startswith("[pace start]")]

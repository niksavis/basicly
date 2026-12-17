from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

KIT = Path(__file__).resolve().parents[1] / ".basicly/core/kit/tracker"


def _claims() -> Any:
    spec = importlib.util.spec_from_file_location("claims_under_test", KIT / "claims.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["claims_under_test"] = module
    spec.loader.exec_module(module)
    return module


claims = _claims()


def _states(status: str, holder: str, resolution: str = "") -> dict[str, Any]:
    fields = {claims.HOLDER_FIELD: holder, "close_resolution": resolution}
    return {"acme-1a2b": SimpleNamespace(status=status, fields=fields)}


def _check(states: dict[str, Any], message: str, changed: list[str], committer: str) -> None:
    context = claims.CommitContext(committer, ".basicly/ledger", "cli.py")
    claims.refuse_commit(states, message, changed, context)


@pytest.mark.parametrize(
    ("states", "message", "committer"),
    [
        (_states("open", ""), "feat: a acme-1a2b", "Dev A"),
        (_states("open", "Dev A"), "feat: a acme-1a2b", "Dev A"),
        (_states("in_progress", "Dev B"), "feat: a acme-1a2b", "Dev A"),
        (_states("in_progress", ""), "feat: a acme-1a2b", "Dev A"),
        (_states("closed", "Dev B"), "feat: a acme-1a2b", "Dev A"),
        (_states("closed", "Dev A", "cancelled"), "feat: a acme-1a2b", "Dev A"),
        (_states("in_progress", "Dev A"), "feat: a", "Dev A"),
        (_states("in_progress", "Dev A"), "feat: a acme-zz99", "Dev A"),
        (_states("in_progress", "Dev A"), "feat: a acme-1a2b", ""),
        ({}, "feat: a acme-1a2b", "Dev A"),
    ],
)
def test_a_code_commit_without_a_held_record_is_refused(
    states: dict[str, Any], message: str, committer: str
) -> None:
    with pytest.raises(claims.UnclaimedError):
        _check(states, message, ["src/app.py"], committer)


@pytest.mark.parametrize("status", ["in_progress", "closed"])
def test_a_code_commit_that_names_a_held_record_passes(status: str) -> None:
    _check(_states(status, "Dev A"), "feat: a acme-1a2b", ["src/app.py"], "Dev A")


def test_a_ledger_commit_needs_no_claim() -> None:
    _check(_states("open", ""), "chore: file", [".basicly/ledger/events-a.jsonl"], "Dev A")


def test_the_refusal_names_the_state_and_the_claim_command() -> None:
    with pytest.raises(claims.UnclaimedError) as refused:
        _check(_states("open", ""), "feat: a acme-1a2b", ["src/app.py"], "Dev A")

    text = str(refused.value)
    assert "acme-1a2b is open and held by nobody" in text
    assert "Claim the record first: cli.py claim .basicly/ledger acme-1a2b" in text
    assert len(text) < 240

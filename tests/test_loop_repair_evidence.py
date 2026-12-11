from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from basicly import loop, policy
from basicly.config import PolicyConfig

CONFIG = PolicyConfig(required_gates=("verify",), max_rework=2)

FAILING_CHECK = json.dumps([
    "python",
    "-c",
    "import sys; sys.stdout.write('E   assert 1 == 2\\n'); sys.exit(1)",
])


@pytest.fixture(autouse=True)
def _no_tracker_writes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loop.merge, "commit_tracker_state", lambda *_a, **_k: True)
    monkeypatch.setattr(loop, "_write", lambda *_a, **_k: SimpleNamespace(stdout="{}"))
    monkeypatch.setattr(loop.rubrics, "load_rubrics", lambda *_a, **_k: [])
    monkeypatch.setattr(policy, "record_rework", lambda *_a, **_k: 1)
    monkeypatch.setattr(loop, "lane_rework_spent", lambda *_a, **_k: 1)
    monkeypatch.setattr(loop, "_hold_for_this_session", lambda _ctx: None)
    monkeypatch.setattr(loop.process_confirmation, "confirm", lambda *_a: None)
    monkeypatch.setattr(
        policy, "spend_status", lambda *_a, **_k: policy.SpendStatus(None, 0, False)
    )
    monkeypatch.setattr(
        policy,
        "record_finding_set",
        lambda _r, _i, _g, found: policy.Convergence(
            policy.PROGRESSING, policy._finding_signature_and_truncation(found)[0], (), 0
        ),
    )

from __future__ import annotations

from pathlib import Path

import pytest

from basicly import handover_claims, own_cleanup_run, owned_store
from tests.own_cleanup_fixture import SESSION, cleanup, install_ledger, make_repo

RECORD = "acme-a1"
NOTE = "[session handover 2026-12-12] [new facts] STATE: built. NEXT: review."
UNASSIGN = f"python3 .basicly/core/kit/tracker/cli.py unassign .basicly/ledger {RECORD}"


def _event(kind: str, at: float, session: str = SESSION) -> dict[str, object]:
    return {"kind": kind, "record": RECORD, "writer": "w1", "session": session, "at": at}


def _claims(*found: dict[str, object], noted: str = "1970-01-01T00:03:20+00:00", closed=()):
    holders = owned_store.packaged_kit("vault_fold").fold(found).records
    notes = {RECORD: [{"text": NOTE, "created_at": noted}]}
    return handover_claims.Claims(holders, frozenset(closed), notes)


def _end(main: Path, home: Path, monkeypatch: pytest.MonkeyPatch, claims: object) -> list[str]:
    monkeypatch.setattr(handover_claims, "read", lambda _main: claims)
    return cleanup(main, home, end=True)


def test_cleanup_end_refuses_a_handed_over_claim_until_the_holder_gives_it_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_ledger(monkeypatch)
    main = make_repo(tmp_path)
    claim = _event("claim", 100.0)

    with pytest.raises(SystemExit) as refused:
        _end(main, tmp_path / "home", monkeypatch, _claims(claim))

    assert RECORD in str(refused.value)
    assert f"`{UNASSIGN}`" in str(refused.value)
    lines = _end(main, tmp_path / "home", monkeypatch, _claims(claim, _event("unassign", 300.0)))
    assert own_cleanup_run.KNOWN_LIMIT in lines


def test_cleanup_without_end_does_not_check_handed_over_claims(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_ledger(monkeypatch)
    main = make_repo(tmp_path)
    monkeypatch.setattr(handover_claims, "read", lambda _main: _claims(_event("claim", 100.0)))

    lines = cleanup(main, tmp_path / "home")

    assert own_cleanup_run.KNOWN_LIMIT in lines


@pytest.mark.parametrize(
    ("found", "noted", "closed"),
    [
        ([_event("claim", 300.0)], "1970-01-01T00:03:20+00:00", ()),
        ([_event("claim", 100.0)], "1970-01-01T00:03:20+00:00", (RECORD,)),
        ([_event("claim", 100.0, session="another")], "1970-01-01T00:03:20+00:00", ()),
    ],
    ids=["note-before-the-claim", "closed-record", "another-session"],
)
def test_a_claim_the_note_does_not_hand_over_is_not_refused(
    found: list[dict[str, object]], noted: str, closed: tuple[str, ...]
) -> None:
    claims = _claims(*found, noted=noted, closed=closed)

    assert handover_claims.held(claims, SESSION) == []


def test_an_unread_vault_is_reported_and_does_not_refuse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_ledger(monkeypatch)
    main = make_repo(tmp_path)

    def unread(_main: Path) -> handover_claims.Claims:
        raise OSError("vault offline")

    monkeypatch.setattr(handover_claims, "read", unread)

    lines = cleanup(main, tmp_path / "home", end=True)

    assert any(
        line.startswith(handover_claims.UNREAD) and "vault offline" in line for line in lines
    )


def test_a_repository_without_a_vault_is_not_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_ledger(monkeypatch)
    main = make_repo(tmp_path)

    lines = _end(main, tmp_path / "home", monkeypatch, None)

    assert not any(line.startswith(handover_claims.UNREAD) for line in lines)

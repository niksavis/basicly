from __future__ import annotations

import json
from pathlib import Path

import pytest

from basicly import claude_attribution, cli

DEFAULT = {"commit": "", "pr": "", "sessionUrl": False}


def _settings(root: Path, data: dict[str, object]) -> Path:
    path = root / ".claude" / "settings.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_an_install_in_an_empty_repository_turns_the_attribution_off(tmp_path: Path) -> None:
    assert claude_attribution.default_attribution(tmp_path) is True

    path = tmp_path / ".claude" / "settings.json"
    written = path.read_bytes()
    assert json.loads(written) == {"attribution": DEFAULT}
    assert claude_attribution.default_attribution(tmp_path) is False
    assert path.read_bytes() == written


def test_a_false_old_key_gets_the_default_and_every_other_key_stays(tmp_path: Path) -> None:
    held = {"includeCoAuthoredBy": False, "model": "opus"}
    path = _settings(tmp_path, held)

    assert claude_attribution.default_attribution(tmp_path) is True
    assert json.loads(path.read_text(encoding="utf-8")) == {**held, "attribution": DEFAULT}


@pytest.mark.parametrize(
    "held",
    [
        {"attribution": {"commit": "Co-authored by us"}},
        {"attribution": {}},
        {"includeCoAuthoredBy": True},
        {"includeCoAuthoredBy": False, "attribution": {"pr": "x"}},
    ],
)
def test_a_choice_of_the_user_is_kept(tmp_path: Path, held: dict[str, object]) -> None:
    path = _settings(tmp_path, held)
    before = path.read_bytes()

    assert claude_attribution.default_attribution(tmp_path) is False
    assert path.read_bytes() == before


def test_the_permissions_step_of_an_install_writes_the_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    assert cli.main(["permissions-build"]) == 0

    path = tmp_path / ".claude" / "settings.json"
    assert json.loads(path.read_text(encoding="utf-8"))["attribution"] == DEFAULT

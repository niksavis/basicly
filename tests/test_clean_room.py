from __future__ import annotations

import json
from pathlib import Path

import yaml

from basicly import clean_room

REPO_ROOT = Path(__file__).parent.parent
FROZEN_CEILING = 19
PASSING = {
    "threshold": {"max_run_words": 12, "shingle_words": 8, "max_share": 0.02},
    "passed": True,
    "files": [{"file": "skill.yaml", "longest_run": 0, "share": 0.0, "over": False}],
}


def _skill(root: Path, name: str, source: str) -> None:
    folder = root / ".basicly/core/skills" / name
    folder.mkdir(parents=True, exist_ok=True)
    entry = {"source": source, "parts": [{"text": "Rule", "from": "origin.md"}]}
    data = {"name": name, "upstream": [entry]}
    (folder / "skill.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")


def _scan(root: Path, pair: str, data: dict) -> None:
    path = root / clean_room.CLEAN_ROOM_DIR / f"{pair}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _frozen(root: Path, pairs: list[str]) -> None:
    path = root / clean_room.FROZEN_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump({"retirer": "demo-1", "pairs": pairs})
    path.write_text(text, encoding="utf-8")


def test_an_upstream_entry_without_a_stored_scan_is_refused(tmp_path: Path) -> None:
    _skill(tmp_path, "alpha", "pstack")

    problems = clean_room.violations(tmp_path)

    assert len(problems) == 1
    assert "no stored clean-room scan" in problems[0]
    assert "alpha--pstack.json" in problems[0]


def test_a_passing_scan_at_the_default_limits_clears_the_entry(tmp_path: Path) -> None:
    _skill(tmp_path, "alpha", "pstack")
    _scan(tmp_path, "alpha--pstack", PASSING)

    assert clean_room.violations(tmp_path) == []


def test_a_failed_scan_or_looser_limits_are_refused(tmp_path: Path) -> None:
    _skill(tmp_path, "alpha", "pstack")
    _skill(tmp_path, "beta", "pstack")
    failed = {**PASSING, "passed": False}
    looser = {**PASSING, "threshold": {**PASSING["threshold"], "max_run_words": 20}}
    _scan(tmp_path, "alpha--pstack", failed)
    _scan(tmp_path, "beta--pstack", looser)

    problems = clean_room.violations(tmp_path)

    assert any("alpha--pstack.json" in p and "did not pass" in p for p in problems)
    assert any("beta--pstack.json" in p and "looser limits" in p for p in problems)


def test_the_frozen_list_only_shrinks(tmp_path: Path) -> None:
    _skill(tmp_path, "alpha", "pstack")
    _skill(tmp_path, "beta", "pstack")
    _frozen(tmp_path, ["alpha--pstack", "beta--pstack", "gone--pstack"])
    _scan(tmp_path, "beta--pstack", PASSING)

    problems = clean_room.violations(tmp_path)

    assert not any("alpha--pstack" in p for p in problems)
    assert any("beta--pstack" in p and "remove it from the frozen list" in p for p in problems)
    assert any("gone--pstack" in p and "names no upstream entry" in p for p in problems)


def test_the_repository_passes_with_a_frozen_list_that_never_grows() -> None:
    data = yaml.safe_load((REPO_ROOT / clean_room.FROZEN_FILE).read_text(encoding="utf-8"))

    assert data["retirer"] == "basicly-eohs6tw"
    assert len(data["pairs"]) <= FROZEN_CEILING
    assert clean_room.violations(REPO_ROOT) == []

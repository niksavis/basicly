from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import yaml

from basicly import clean_room

REPO_ROOT = Path(__file__).parent.parent
SCAN_SCRIPT = REPO_ROOT / ".basicly/core/skills/clean-room/scripts/similarity_scan.py"
FROZEN_CEILING = 14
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
    folder = root / ".basicly/core/skills" / pair.partition("--")[0]
    data = {"target_sha256": clean_room.folder_digest(folder), **data}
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


def test_a_scan_of_a_skill_that_changed_after_the_scan_is_refused(tmp_path: Path) -> None:
    _skill(tmp_path, "alpha", "pstack")
    _scan(tmp_path, "alpha--pstack", PASSING)
    (tmp_path / ".basicly/core/skills/alpha/notes.md").write_text("new", encoding="utf-8")

    problems = clean_room.violations(tmp_path)

    assert len(problems) == 1
    assert "alpha--pstack.json" in problems[0]
    assert "is stale" in problems[0]


def test_a_scan_without_a_target_hash_is_refused(tmp_path: Path) -> None:
    _skill(tmp_path, "alpha", "pstack")
    _scan(tmp_path, "alpha--pstack", {**PASSING, "target_sha256": None})

    problems = clean_room.violations(tmp_path)

    assert len(problems) == 1
    assert "holds no target_sha256" in problems[0]


def test_the_scan_script_and_the_gate_hash_a_skill_folder_alike(tmp_path: Path) -> None:
    _skill(tmp_path, "alpha", "pstack")
    folder = tmp_path / ".basicly/core/skills/alpha"
    (folder / "references").mkdir()
    (folder / "references" / "a.md").write_text("one two", encoding="utf-8")
    (folder / "image.png").write_bytes(b"not text")
    source = tmp_path / "source.md"
    source.write_text("unrelated words", encoding="utf-8")
    stored = tmp_path / ".basicly/core/clean-room/alpha--pstack.json"
    stored.parent.mkdir(parents=True)

    done = subprocess.run(
        [
            sys.executable,
            "-B",
            str(SCAN_SCRIPT),
            "--source",
            str(source),
            "--target",
            str(folder),
            "--json",
            str(stored),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert done.returncode == 0, done.stderr
    assert json.loads(stored.read_text(encoding="utf-8"))["target_sha256"] == (
        clean_room.folder_digest(folder)
    )
    assert clean_room.violations(tmp_path) == []


def _load_scan_script():
    spec = importlib.util.spec_from_file_location("clean_room_scan_under_test", SCAN_SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_scan_script_and_the_gate_hash_the_same_file_suffixes() -> None:
    assert _load_scan_script().TEXT_SUFFIXES == clean_room.TEXT_SUFFIXES


def test_crlf_and_lf_line_ends_give_the_same_hash_in_the_script_and_the_gate(
    tmp_path: Path,
) -> None:
    lf = tmp_path / "lf"
    crlf = tmp_path / "crlf"
    for folder, end in ((lf, "\n"), (crlf, "\r\n")):
        folder.mkdir()
        (folder / "skill.yaml").write_bytes(f"name: a{end}rule: b{end}".encode())
    script = _load_scan_script()

    assert clean_room.folder_digest(lf) == clean_room.folder_digest(crlf)
    assert script.digest([lf]) == script.digest([crlf]) == clean_room.folder_digest(crlf)

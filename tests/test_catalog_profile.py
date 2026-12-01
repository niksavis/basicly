from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from basicly import catalog_profile


def _toml(root: Path) -> dict:
    return tomllib.loads((root / "basicly.toml").read_text(encoding="utf-8"))


def test_a_repository_without_a_recorded_profile_gets_full(tmp_path: Path) -> None:
    assert catalog_profile.recorded(tmp_path) == "full"
    assert catalog_profile.includes(tmp_path, "skills")


def test_record_writes_under_the_catalog_table_and_keeps_its_other_keys(tmp_path: Path) -> None:
    (tmp_path / "basicly.toml").write_text(
        '[catalog]\ntechnologies = ["python"]\n\n[delivery]\nadapter = "pr"\n', encoding="utf-8"
    )

    catalog_profile.record(tmp_path, "gates-only")

    data = _toml(tmp_path)
    assert data["catalog"] == {"technologies": ["python"], "profile": "gates-only"}
    assert data["delivery"] == {"adapter": "pr"}
    assert not catalog_profile.includes(tmp_path, "instructions")
    assert catalog_profile.includes(tmp_path, "hooks")


def test_record_replaces_a_recorded_profile(tmp_path: Path) -> None:
    (tmp_path / "basicly.toml").write_text('[catalog]\nprofile = "gates-only"\n', encoding="utf-8")

    catalog_profile.record(tmp_path, "full")

    assert _toml(tmp_path)["catalog"] == {"profile": "full"}


def test_record_adds_a_catalog_table_when_there_is_none(tmp_path: Path) -> None:
    (tmp_path / "basicly.toml").write_text('[delivery]\nadapter = "pr"\n', encoding="utf-8")

    catalog_profile.record(tmp_path, "gates-only")

    assert _toml(tmp_path)["catalog"] == {"profile": "gates-only"}


def test_an_unknown_recorded_profile_is_refused_by_name(tmp_path: Path) -> None:
    (tmp_path / "basicly.toml").write_text('[catalog]\nprofile = "lean"\n', encoding="utf-8")

    with pytest.raises(catalog_profile.ProfileError, match=r"'lean'.*full, gates-only"):
        catalog_profile.recorded(tmp_path)


def test_remove_empty_stops_at_a_folder_that_holds_a_file(tmp_path: Path) -> None:
    (tmp_path / ".claude" / "skills").mkdir(parents=True)
    (tmp_path / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    (tmp_path / ".agents" / "skills").mkdir(parents=True)

    catalog_profile.remove_empty(tmp_path / ".claude" / "skills", tmp_path)
    catalog_profile.remove_empty(tmp_path / ".agents" / "skills", tmp_path)

    assert (tmp_path / ".claude" / "settings.json").is_file()
    assert not (tmp_path / ".claude" / "skills").exists()
    assert not (tmp_path / ".agents").exists()
    assert tmp_path.is_dir()

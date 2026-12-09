from __future__ import annotations

from pathlib import Path

from basicly import upstreams


def _skill(root: Path, block: str) -> tuple[Path, object]:
    folder = root / ".basicly/core/skills/widget"
    folder.mkdir(parents=True)
    (folder / "skill.yaml").write_text(block, encoding="utf-8")
    return folder, upstreams.load_yaml(folder / "skill.yaml")


def test_an_entry_names_its_parts_with_one_kind_and_an_origin(tmp_path: Path) -> None:
    folder, data = _skill(
        tmp_path,
        "upstream:\n"
        "  - source: kit\n"
        "    whole: widget\n"
        "    parts:\n"
        "      - file: references/a.md\n"
        "        from: [one, two]\n",
    )

    entries, problems = upstreams.skill_entries(folder, data, tmp_path)

    assert problems == []
    assert entries == [
        upstreams.Entry(
            "widget", "kit", "widget", (upstreams.Part("file", "references/a.md", ("one", "two")),)
        )
    ]


def test_an_entry_without_parts_or_a_part_without_an_origin_is_reported(tmp_path: Path) -> None:
    folder, data = _skill(
        tmp_path,
        "upstream:\n"
        "  - source: kit\n"
        "  - source: kit\n"
        "    parts:\n"
        "      - file: references/a.md\n"
        "        text: two kinds\n"
        "        from: one\n"
        "      - section: Heading\n",
    )

    _, problems = upstreams.skill_entries(folder, data, tmp_path)

    assert sum("lists no parts" in problem for problem in problems) == 1
    assert sum("exactly one of file, section or text" in problem for problem in problems) == 2


def test_an_upstream_that_misses_a_field_is_reported_and_left_out(tmp_path: Path) -> None:
    path = tmp_path / upstreams.UPSTREAMS_FILE
    path.parent.mkdir(parents=True)
    path.write_text("upstreams:\n  kit:\n    name: kit\n", encoding="utf-8")

    found, problems = upstreams.load_upstreams(tmp_path)

    assert found == {}
    assert len(problems) == 1 and "'kit' misses" in problems[0] and "license_text" in problems[0]

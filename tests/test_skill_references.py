from __future__ import annotations

import re
from pathlib import Path

import pytest

from basicly.schema import ValidationError
from basicly.skill_source import SKILLS_SOURCE_DIR, discover_skills
from basicly.skills import (
    GENERATED_MARKER,
    RETIRED_REASON_PREFIX,
    UNMANAGED_REASON_PREFIX,
    Enabled,
    check_synced_skills,
    resolve_skill_roots,
    sync_skills,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
_SCOPED = "resource_technologies:\n  references/zsh.md: [zsh]\n"
_TABLE = (
    "instructions: |\n  # Tools\n\n  Pick a tool.\n\n  | Tool | Reference |\n  | --- | --- |\n"
    "  | jq | [jq](references/jq.md) |\n  | zsh | [zsh](references/zsh.md) |\n"
)


def _skill(repo: Path, extra: str = _SCOPED, body: str = _TABLE) -> Path:
    folder = repo / SKILLS_SOURCE_DIR / "tools"
    (folder / "references").mkdir(parents=True)
    (folder / "references" / "jq.md").write_text("# jq\n", encoding="utf-8")
    (folder / "references" / "zsh.md").write_text("# zsh\n", encoding="utf-8")
    source = folder / "skill.yaml"
    source.write_text(
        f"schema_version: 1\nname: tools\ninvocation: model\ndescription: Tools.\n{extra}{body}",
        encoding="utf-8",
    )
    return source


def test_a_selection_without_the_technology_drops_the_reference_and_its_row(
    tmp_path: Path,
) -> None:
    _skill(tmp_path)
    roots = resolve_skill_roots(tmp_path, roots=[".claude/skills"])
    folder = roots[0] / "tools"

    sync_skills(tmp_path, roots, selection=frozenset({"zsh"}))
    assert (folder / "references" / "zsh.md").is_file()
    assert "references/zsh.md" in (folder / "SKILL.md").read_text(encoding="utf-8")

    _result, pruned = sync_skills(tmp_path, roots, selection=frozenset({"python"}))

    body = (folder / "SKILL.md").read_text(encoding="utf-8")
    assert pruned == [folder / "references" / "zsh.md"]
    assert "references/zsh.md" not in body and "| jq | [jq](references/jq.md) |" in body
    assert (folder / "references" / "jq.md").is_file()
    assert check_synced_skills(tmp_path, roots, selection=frozenset({"python"})) == []
    assert (folder / "references" / "zsh.md", "missing") in check_synced_skills(
        tmp_path, roots, selection=frozenset({"zsh"})
    )


def test_no_selection_projects_every_scoped_reference(tmp_path: Path) -> None:
    _skill(tmp_path)
    roots = resolve_skill_roots(tmp_path, roots=[".claude/skills"])

    sync_skills(tmp_path, roots)

    assert (roots[0] / "tools" / "references" / "zsh.md").is_file()
    assert check_synced_skills(tmp_path, roots) == []


@pytest.mark.parametrize(
    ("extra", "body", "refusal"),
    [
        ("resource_technologies:\n  references/nope.md: [zsh]\n", _TABLE, "'references/nope.md'"),
        ("resource_technologies:\n  references/zsh.md: []\n", _TABLE, "no technologies"),
        ("resource_technologies:\n  references/zsh.md: [zhs]\n", _TABLE, "unknown technologies"),
        ("resource_technologies: [references/zsh.md]\n", _TABLE, "must map a resource path"),
        (
            _SCOPED,
            "instructions: |\n  # Tools\n\n  Read references/zsh.md for zsh.\n",
            "not a table row or a list item",
        ),
    ],
)
def test_a_wrong_resource_scope_is_refused_by_name(
    tmp_path: Path, extra: str, body: str, refusal: str
) -> None:
    _skill(tmp_path, extra, body)

    with pytest.raises(ValidationError, match=re.escape(refusal)):
        discover_skills(tmp_path)


def test_a_generated_skill_without_a_source_is_retired_and_a_hand_written_one_stays(
    tmp_path: Path,
) -> None:
    _skill(tmp_path)
    roots = resolve_skill_roots(tmp_path, roots=[".claude/skills", ".agents/skills"])
    old = []
    for root in roots:
        retired = root / "tool-jq" / "SKILL.md"
        retired.parent.mkdir(parents=True)
        retired.write_text(f"---\nname: tool-jq\n---\n{GENERATED_MARKER}\n\nold\n", "utf-8")
        old.append(retired)
    mine = roots[0] / "tool-mine" / "SKILL.md"
    mine.parent.mkdir(parents=True)
    mine.write_text("---\nname: tool-mine\n---\n\nmine\n", encoding="utf-8")
    reasons = dict(check_synced_skills(tmp_path, roots))
    assert all(reasons[path].startswith(RETIRED_REASON_PREFIX) for path in old)

    _result, pruned = sync_skills(tmp_path, roots)

    assert set(old) <= set(pruned) and not any(path.parent.exists() for path in old)
    assert mine.is_file() and mine not in pruned
    remaining = check_synced_skills(tmp_path, roots)
    assert [path for path, _ in remaining] == [mine]
    assert remaining[0][1].startswith(UNMANAGED_REASON_PREFIX)


def test_the_cli_tools_table_links_every_reference_it_ships() -> None:
    cli_tools = next(skill for skill in discover_skills(REPO_ROOT) if skill.slug == "cli-tools")
    shipped = {
        path.relative_to(cli_tools.source_dir).as_posix()
        for path in (cli_tools.source_dir / "references").glob("*.md")
    }
    linked = set(re.findall(r"\]\((references/[a-z-]+\.md)\)", cli_tools.instructions))

    assert shipped == linked
    assert len(shipped) == 21
    assert {resource for resource, _ in cli_tools.resource_technologies} <= shipped
    assert not [s.slug for s in discover_skills(REPO_ROOT) if s.slug.startswith("tool-")]


def _cli_tools_rows() -> dict[str, list[str]]:
    cli_tools = next(skill for skill in discover_skills(REPO_ROOT) if skill.slug == "cli-tools")
    rows = [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in cli_tools.instructions.splitlines()
        if line.lstrip().startswith("|")
    ]
    return {row[0]: row for row in rows[2:]}


def _commands(reference: str) -> list[str]:
    text = (REPO_ROOT / f".claude/skills/cli-tools/references/{reference}.md").read_text("utf-8")
    blocks = re.findall(r"```bash\n(.*?)```", text, re.DOTALL)
    return [line for block in blocks for line in block.splitlines() if line]


@pytest.mark.parametrize(
    ("task", "tool"),
    [
        ("GitHub pull requests, runs and releases", "gh"),
        ("Find secrets before a commit", "gitleaks"),
        ("Compare the run time of commands", "hyperfine"),
        ("Query CSV, JSON or Parquet files with SQL", "duckdb"),
        ("Run a container", "podman"),
        ("Check GitHub workflow files", "actionlint"),
        ("Replace text in files", "sed"),
        ("Call an HTTP API", "curl"),
    ],
)
def test_the_cli_tools_table_gives_each_task_a_tool_and_a_fallback(task: str, tool: str) -> None:
    row = _cli_tools_rows()[task]
    assert row[1].strip("`").split()[0] == tool
    assert len(row) == 4
    assert all(row)


def test_the_cli_tools_skill_names_no_dropped_tool() -> None:
    folder = REPO_ROOT / ".claude" / "skills" / "cli-tools"
    named = {
        path.name: found
        for path in folder.rglob("*.md")
        if (found := re.findall(r"\b(?:sd|xh|typos)\b", path.read_text(encoding="utf-8")))
    }
    assert not named


def test_each_gitleaks_command_hides_the_secret_that_it_finds() -> None:
    commands = [line for line in _commands("gitleaks") if "gitleaks " in line]
    assert len(commands) >= 4
    for line in commands:
        words = line.split()
        assert "--redact" in words
        assert not {"-v", "--verbose"} & set(words)


def test_the_sed_reference_edits_in_place_with_gnu_sed_and_on_macos() -> None:
    commands = _commands("sed")
    assert any("sed -i.bak " in line for line in commands)
    assert any("sed -i '' " in line for line in commands)


@pytest.mark.parametrize("host_root", [".agents/skills", ".claude/skills"])
def test_selective_procedures_are_retrievable_in_a_fresh_consumer(
    tmp_path: Path, host_root: str
) -> None:
    consumer_root = tmp_path / host_root
    opted = frozenset({"catalog-authoring", "harness-loop", "skill-creator"})
    result, pruned = sync_skills(REPO_ROOT, [consumer_root], enabled=Enabled(skills=opted))
    assert result.written
    assert not pruned
    for slug in (
        "catalog-authoring",
        "cli-tools",
        "conventional-commits",
        "test-discipline",
        "session-finish",
        "harness-loop",
        "work-tracker",
        "skill-creator",
    ):
        folder = consumer_root / slug
        body = (folder / "SKILL.md").read_text(encoding="utf-8")
        linked = set(re.findall(r"\]\((references/[^)#]+\.md)(?:#[^)]*)?\)", body))
        assert linked, slug
        installed = {path.relative_to(folder).as_posix() for path in folder.rglob("*.md")}
        assert linked <= installed
        assert {name for name in installed if name.startswith("references/")} <= linked
        for relative in linked:
            text = (folder / relative).read_text(encoding="utf-8")
            assert text.strip(), relative
            assert (REPO_ROOT / SKILLS_SOURCE_DIR / slug / relative).read_text(
                encoding="utf-8"
            ) == text
    tracker = consumer_root / "work-tracker"
    tracker_entry = (tracker / "SKILL.md").read_text(encoding="utf-8")
    assert "references/write.md" in tracker_entry
    contract = (tracker / "references/write.md").read_text(encoding="utf-8")
    assert "Requirements add distinct" in contract
    assert "Leave Requirements empty when no distinct constraints apply" in contract
    assert "comments add <id>" in contract
    loop_entry = (consumer_root / "harness-loop/SKILL.md").read_text(encoding="utf-8")
    assert "Ordinary work stays with one owner" in loop_entry
    assert "work outside the controller" in loop_entry

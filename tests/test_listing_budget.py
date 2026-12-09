from __future__ import annotations

from pathlib import Path

from basicly import listing_budget
from basicly.skill_source import discover_skills


def _skill(root: Path, slug: str, description: str, extra: str = "") -> None:
    path = root / ".basicly/core/skills" / slug / "skill.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"schema_version: 1\nname: {slug}\ninvocation: model\n"
        f'description: "{description}"\n{extra}'
        "instructions: |\n  # x\n\n  text\n",
        encoding="utf-8",
    )


def _hosts(root: Path) -> dict[tuple[str, str], listing_budget._Host]:
    return {(host.name, host.unit): host for host in listing_budget.hosts(root)}


def _codex_line(root: Path, slug: str, description: str) -> str:
    path = (root / ".agents/skills" / slug / "SKILL.md").resolve().as_posix()
    return f"- {slug}: {description} (file: {path})\n"


def test_each_host_takes_its_budget_from_the_one_place_it_is_set(tmp_path: Path) -> None:
    hosts = _hosts(tmp_path)

    assert hosts["Claude Code", "characters"].budget == 20000
    assert hosts["Codex", "characters"].budget == 8000 - 400
    assert hosts["Codex", "tokens"].budget == 5168


def test_a_listing_over_both_budgets_names_both_hosts(tmp_path: Path) -> None:
    for index in range(60):
        _skill(tmp_path, f"filler-{index}", "x" * 400)

    warnings = listing_budget.listing_budget_warnings(tmp_path)

    assert [warning.split(" skill listing")[0] for warning in warnings] == [
        "Claude Code",
        "Codex",
        "Codex",
    ]
    assert "20000-character budget" in warnings[0]
    assert "7600-character budget" in warnings[1]
    assert "5168-token budget" in warnings[2]


def test_codex_writes_each_skill_as_its_own_line_with_the_absolute_path(tmp_path: Path) -> None:
    _skill(tmp_path, "pdf-tools", "Reads PDFs. Use when a task reads a PDF.")
    entries = discover_skills(tmp_path)
    hosts = _hosts(tmp_path)

    codex = listing_budget.listing_cost(entries, hosts["Codex", "characters"])

    assert codex == len(
        _codex_line(tmp_path, "pdf-tools", "Reads PDFs. Use when a task reads a PDF.")
    )


def test_codex_refuses_a_listing_over_8000_characters_and_accepts_one_under_its_reserve(
    tmp_path: Path,
) -> None:
    over = tmp_path / "over"
    under = tmp_path / "under"
    for index in range(30):
        _skill(over, f"filler-{index:02d}", "x" * 200)
        _skill(under, f"filler-{index:02d}", "x" * 100)
    hosts_over = _hosts(over)
    over_cost = listing_budget.listing_cost(
        discover_skills(over), hosts_over["Codex", "characters"]
    )
    under_cost = listing_budget.listing_cost(
        discover_skills(under), _hosts(under)["Codex", "characters"]
    )

    assert over_cost > 8000
    assert under_cost < 7600
    assert any("7600-character budget" in w for w in listing_budget.listing_budget_warnings(over))
    assert listing_budget.listing_budget_warnings(under) == []


def test_codex_counts_tokens_as_bytes_over_four_rounded_up(tmp_path: Path) -> None:
    hosts = _hosts(tmp_path)
    tokens = hosts["Codex", "tokens"]

    assert tokens.cost("abcd\n") == 2
    assert tokens.cost("é\n") == 1
    assert tokens.cost("éé\n") == 2


def test_codex_refuses_a_listing_over_2_percent_of_the_window_in_tokens(tmp_path: Path) -> None:
    over = tmp_path / "over"
    under = tmp_path / "under"
    for index in range(50):
        _skill(over, f"filler-{index:02d}", "x" * 400)
    for index in range(10):
        _skill(under, f"filler-{index:02d}", "x" * 400)

    over_tokens = listing_budget.listing_cost(
        discover_skills(over), _hosts(over)["Codex", "tokens"]
    )
    under_tokens = listing_budget.listing_cost(
        discover_skills(under), _hosts(under)["Codex", "tokens"]
    )

    assert over_tokens > 5168
    assert under_tokens < 5168
    assert any("5168-token budget" in w for w in listing_budget.listing_budget_warnings(over))
    assert not any("token budget" in w for w in listing_budget.listing_budget_warnings(under))


def test_a_skill_only_a_person_starts_leaves_the_claude_listing_only(tmp_path: Path) -> None:
    _skill(
        tmp_path,
        "deploy",
        "Deploys. Use when a person deploys.",
        "claude:\n  disable-model-invocation: true\n",
    )
    entries = discover_skills(tmp_path)
    hosts = _hosts(tmp_path)

    assert listing_budget.listing_cost(entries, hosts["Claude Code", "characters"]) == 0
    assert listing_budget.listing_cost(entries, hosts["Codex", "characters"]) > 0


def test_the_codex_remedy_names_only_cuts_that_shrink_the_codex_listing(tmp_path: Path) -> None:
    for index in range(40):
        _skill(tmp_path, f"filler-{index}", "x" * 100)

    (codex, *_) = listing_budget.listing_budget_warnings(tmp_path)

    assert codex.startswith("Codex skill listing")
    assert "or set disable-model-invocation" not in codex
    assert "Codex lists a skill marked disable-model-invocation too" in codex


def test_the_claude_code_remedy_still_offers_disable_model_invocation(tmp_path: Path) -> None:
    for index in range(60):
        _skill(tmp_path, f"filler-{index}", "x" * 400)

    claude, *_codex = listing_budget.listing_budget_warnings(tmp_path)

    assert claude.startswith("Claude Code skill listing")
    assert "set disable-model-invocation on a skill that only a person starts" in claude


def test_the_listing_counts_only_the_technology_skills_the_install_projects(
    tmp_path: Path,
) -> None:
    for index in range(10):
        _skill(tmp_path, f"filler-{index:02d}", "x" * 120)
    _skill(tmp_path, "wsl", "y" * 6000, "technologies: [wsl]\n")
    (tmp_path / "basicly.toml").write_text(
        '[catalog]\ntechnologies = ["python"]\n', encoding="utf-8"
    )

    assert listing_budget.listing_budget_warnings(tmp_path) == []

    (tmp_path / "basicly.toml").write_text('[catalog]\ntechnologies = ["wsl"]\n', encoding="utf-8")

    assert listing_budget.listing_budget_warnings(tmp_path) != []


def test_with_no_selection_the_listing_counts_a_technology_skill_only_with_its_marker(
    tmp_path: Path,
) -> None:
    for index in range(10):
        _skill(tmp_path, f"filler-{index:02d}", "x" * 120)
    _skill(tmp_path, "wsl", "y" * 6000, "technologies: [wsl]\n")
    _skill(tmp_path, "python", "z" * 6000, "technologies: [python]\n")

    assert listing_budget.listing_budget_warnings(tmp_path) == []

    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'x'\n", encoding="utf-8")

    assert listing_budget.listing_budget_warnings(tmp_path) != []


def test_the_listing_counts_an_opt_in_skill_only_when_basicly_toml_lists_it(
    tmp_path: Path,
) -> None:
    for index in range(10):
        _skill(tmp_path, f"filler-{index:02d}", "x" * 120)
    _skill(tmp_path, "agent-mail", "y" * 9000, "opt_in: true\n")

    assert listing_budget.listing_budget_warnings(tmp_path) == []

    (tmp_path / "basicly.toml").write_text('[catalog]\nskills = ["agent-mail"]\n', encoding="utf-8")

    assert listing_budget.listing_budget_warnings(tmp_path) != []

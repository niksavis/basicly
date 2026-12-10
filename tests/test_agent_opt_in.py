from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from basicly import catalog_lint, config
from basicly.agents import CLAUDE_AGENTS_ROOT, check_synced_agents, sync_agents
from tests.test_agents import _agent_yaml, _write_agent

if TYPE_CHECKING:
    from pathlib import Path


def _repo(tmp_path: Path, catalog: str) -> Path:
    source = tmp_path / ".basicly/core/agents"
    _write_agent(source, "auditor")
    _write_agent(source, "curator", _agent_yaml("curator", extra="opt_in: true\n"))
    (tmp_path / "basicly.toml").write_text(catalog, encoding="utf-8")
    return tmp_path


def _projected(repo: Path) -> list[str]:
    root = repo / CLAUDE_AGENTS_ROOT.path
    return sorted(path.name for path in root.glob("*.md"))


def test_an_opt_in_agent_ships_only_when_basicly_toml_lists_it(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "[catalog]\n")
    sync_agents(repo, opted=config.load_opt_in_agents(repo))
    assert _projected(repo) == ["auditor.md"]
    assert check_synced_agents(repo, opted=config.load_opt_in_agents(repo)) == []

    (repo / "basicly.toml").write_text('[catalog]\nagents = ["curator"]\n', encoding="utf-8")
    reasons = {reason for _, reason in check_synced_agents(repo, opted=frozenset({"curator"}))}
    assert reasons == {"missing"}
    sync_agents(repo, opted=config.load_opt_in_agents(repo))
    assert _projected(repo) == ["auditor.md", "curator.md"]
    assert check_synced_agents(repo, opted=config.load_opt_in_agents(repo)) == []

    (repo / "basicly.toml").write_text("[catalog]\n", encoding="utf-8")
    _result, pruned = sync_agents(repo, opted=config.load_opt_in_agents(repo))
    assert _projected(repo) == ["auditor.md"]
    assert any(path.name == "curator.md" for path in pruned)


def test_an_unknown_opt_in_agent_name_is_refused(tmp_path: Path) -> None:
    repo = _repo(tmp_path, '[catalog]\nagents = ["curatr", "auditor"]\n')
    with pytest.raises(ValueError, match="names 'auditor', which is not an opt-in agent"):
        sync_agents(repo, opted=config.load_opt_in_agents(repo))
    problems = catalog_lint._opt_in_agent_violations(repo)
    assert any("'curatr'" in problem and "curator" in problem for problem in problems)

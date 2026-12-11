from __future__ import annotations

import json
from pathlib import Path

import pytest

from basicly import macos_gate, release
from tests.release_repo_fixture import _git, seeded

FAILED = {
    "databaseId": 2,
    "event": "schedule",
    "createdAt": "2026-11-19T03:17:00Z",
    "url": "run/2",
    "headSha": "a" * 40,
}


def _answer(listed: bool, conclusion: str):
    def answer(argv: list[str]) -> str | None:
        if not listed:
            return None
        if argv[:2] == ["run", "list"]:
            workflow = argv[argv.index("--workflow") + 1]
            return json.dumps([FAILED] if workflow == "compatibility.yml" else [])
        job = {"name": "Consumer hooks on macos-latest", "status": "completed"}
        return json.dumps({"jobs": [{**job, "conclusion": conclusion}]})

    return answer


@pytest.mark.parametrize(
    ("listed", "conclusion", "said"),
    [(True, "failure", "did not pass"), (False, "", macos_gate.NOT_CHECKED)],
)
def test_a_failed_or_unread_macos_check_never_refuses_and_is_recorded_in_the_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, listed: bool, conclusion: str, said: str
) -> None:
    repo = seeded(tmp_path)
    monkeypatch.setattr(release, "_regenerate", lambda _root: None)
    workflow = repo / macos_gate.WORKFLOW
    workflow.parent.mkdir(parents=True, exist_ok=True)
    workflow.write_text("        os: [ubuntu-latest, macos-latest]\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "chore: declare a macos job")
    monkeypatch.setattr(macos_gate.gh_cli, "run", _answer(listed, conclusion))
    plan = release.plan_release(repo, "0.6.0", date="2026-07-26")

    result = release.run_release(repo, plan, issue_id="fx-1")

    assert not result.refused
    assert any(step.startswith("note: ") and said in step for step in result.steps)
    changelog = (repo / "CHANGELOG.md").read_text(encoding="utf-8")
    section = changelog[changelog.index("## v0.6.0") :]
    assert "### Platform checks" in section
    assert said in section

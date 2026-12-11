from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from basicly import cli
from basicly.catalog import bundled_catalog_root, iter_catalog_files
from tests.markdownlint_runtime_fixture import provision_markdownlint_double

REPO_ROOT = Path(__file__).resolve().parent.parent
OLD_RELEASE = "v0.12.2"
CORE = Path(".basicly") / "core"
STATE = Path(".basicly") / "state" / "install.json"
KIT_EVENTS = "kit/tracker/events.py"
DROPPED_SKILL = "skills/tool-git/skill.yaml"
EDITED_FRAGMENT = "targets/claude.yaml"


def _old_core(consumer: Path) -> Path:

    archive = subprocess.run(  # nosec B603 B607
        ["git", "-C", str(REPO_ROOT), "archive", OLD_RELEASE, CORE.as_posix()],
        capture_output=True,
        check=True,
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(consumer, filter="data")
    return consumer / CORE


def _install(consumer: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return _basicly(consumer, "install", *args)


def _basicly(consumer: Path, *args: str) -> subprocess.CompletedProcess[str]:

    return subprocess.run(  # nosec B603
        [sys.executable, "-m", "basicly.cli", *args],
        cwd=consumer,
        env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
    )


def _catalog(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes() for path in iter_catalog_files(root)
    }


def _every_file(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_old_shipped_files_update_without_force(tmp_path: Path) -> None:
    consumer = tmp_path / "consumer"
    core = _old_core(consumer)
    provision_markdownlint_double(consumer)
    assert not (consumer / STATE).exists()
    assert (core / DROPPED_SKILL).is_file()
    assert (core / KIT_EVENTS).read_bytes() != (bundled_catalog_root() / KIT_EVENTS).read_bytes()

    result = _install(consumer)

    assert result.returncode == 0, result.stderr
    assert "hand-edited" not in result.stderr
    assert "unknown origin" not in result.stderr
    assert _catalog(core) == _catalog(bundled_catalog_root())
    assert not (core / DROPPED_SKILL).exists()


def test_upgrade_preserves_consumer_runtime_without_claiming_it(tmp_path: Path) -> None:
    provision_markdownlint_double(tmp_path)
    installed = _install(tmp_path)
    assert installed.returncode == 0, installed.stdout + installed.stderr
    relative = "kit/tracker/.basicly/usage/tool-usage.json"
    runtime = tmp_path / CORE / relative
    runtime.parent.mkdir(parents=True, exist_ok=True)
    before = b'{"consumer-owned": true}\n'
    runtime.write_bytes(before)

    updated = _install(tmp_path)

    assert updated.returncode == 0, updated.stdout + updated.stderr
    assert runtime.read_bytes() == before
    assert relative not in json.loads((tmp_path / STATE).read_text())["core"]


def test_a_real_hand_edit_is_still_kept_without_force(tmp_path: Path) -> None:
    core = _old_core(tmp_path / "consumer")
    edited = core / EDITED_FRAGMENT
    edited.write_text(edited.read_text(encoding="utf-8") + "# local\n", encoding="utf-8")

    report = cli._sync_catalog(bundled_catalog_root(), core, None, force=False, dry_run=True)

    assert report.skipped_edits == [EDITED_FRAGMENT]
    assert KIT_EVENTS in report.updated
    assert DROPPED_SKILL in report.deleted
    assert report.kept_unknown == []


def test_a_mixed_core_is_refused_before_writing(tmp_path: Path) -> None:
    consumer = tmp_path / "consumer"
    core = _old_core(consumer)
    provision_markdownlint_double(consumer)
    events = core / KIT_EVENTS
    events.write_text(events.read_text(encoding="utf-8") + "LOCAL_NOTE = 1\n", encoding="utf-8")
    before = _every_file(consumer)

    result = _install(consumer)

    assert result.returncode != 0
    assert "would mix kit modules that cannot load together" in result.stderr
    assert f"kept: {KIT_EVENTS}" in result.stderr
    assert "module 'basicly_tracker_kit_events' has no attribute" in result.stderr
    assert _every_file(consumer) == before


def test_force_replaces_the_hand_edited_kit_module_of_a_mixed_core(tmp_path: Path) -> None:
    consumer = tmp_path / "consumer"
    core = _old_core(consumer)
    provision_markdownlint_double(consumer)
    events = core / KIT_EVENTS
    events.write_text(events.read_text(encoding="utf-8") + "LOCAL_NOTE = 1\n", encoding="utf-8")

    result = _install(consumer, "--force")

    assert result.returncode == 0, result.stderr
    assert _catalog(core) == _catalog(bundled_catalog_root())


def test_guidance_install_and_upgrade_preserve_local_and_scoped_rules(tmp_path: Path) -> None:
    provision_markdownlint_double(tmp_path)
    overlay = tmp_path / ".basicly-local/fragments/user/project/consumer.fragment.yaml"
    overlay.parent.mkdir(parents=True)
    overlay.write_text(
        "schema_version: 1\nid: consumer-contract\ndescription: Consumer contract.\n"
        "category: project\napplies_to: [all]\nstatus: active\n"
        "title: Consumer Contract\nbody: |\n  - Preserve the consumer-specific invariant.\n",
        encoding="utf-8",
    )
    scoped = overlay.with_name("scoped.fragment.yaml")
    scoped.write_text(
        "schema_version: 1\nid: consumer-scoped\ndescription: Scoped consumer contract.\n"
        "category: project\napplies_to: [all]\nstatus: active\n"
        'scope:\n  paths: ["app/**/*.py"]\n'
        "title: Consumer Scoped\nbody: |\n  - Preserve the path-specific invariant.\n",
        encoding="utf-8",
    )
    local_before = {path: path.read_bytes() for path in (overlay, scoped)}

    for _ in range(2):
        result = _install(tmp_path)
        assert result.returncode == 0, result.stdout + result.stderr
        text = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
        assert "Preserve the consumer-specific invariant." in text
        assert "One record, one branch, one pull request" in text
        assert "If you think a gate is wrong, say so and stop." in text
        assert "Decide small, reversible things yourself." in text
        assert "read or write a `.env*` file" in text
        assert "Never skip, weaken or bypass a test, lint, type check or hook" in text
        assert "Preserve the path-specific invariant." in text
        claude = (tmp_path / ".claude/CLAUDE.md").read_text(encoding="utf-8")
        assert claude.splitlines()[1:] == ["# CLAUDE.md", "", "@../AGENTS.md"]
        assert not (tmp_path / ".github/copilot-instructions.md").exists()
        rule = (tmp_path / ".claude/rules/consumer-scoped.md").read_text(encoding="utf-8")
        assert "app/**/*.py" in rule
        assert "Preserve the path-specific invariant." in rule
        assert {path: path.read_bytes() for path in (overlay, scoped)} == local_before


def test_a_hand_written_agent_file_is_refused_before_any_projection(tmp_path: Path) -> None:
    consumer = tmp_path / "consumer"
    _old_core(consumer)
    provision_markdownlint_double(consumer)
    hand_written = consumer / ".claude/agents/reviewer.md"
    hand_written.parent.mkdir(parents=True)
    hand_written.write_text("---\nname: reviewer\n---\n\nMy own reviewer.\n", encoding="utf-8")

    result = _install(consumer)

    assert result.returncode != 0
    assert "refusing to overwrite hand-written agent file(s)" in result.stderr
    assert "reviewer.md" in result.stderr
    assert (
        hand_written.read_text(encoding="utf-8") == "---\nname: reviewer\n---\n\nMy own reviewer.\n"
    )
    assert not (consumer / ".github/agents").exists()
    assert not (consumer / ".claude/CLAUDE.md").exists()
    assert not (consumer / "AGENTS.md").exists()


UNIT_STATES = {
    "technology": (("--technologies", "python,node"), ("--technologies", "python"), ""),
    "orchestration": (
        ("--technologies", "python"),
        ("--technologies", "python"),
        "[orchestration]\nenabled = {}\n",
    ),
}
DERIVED = (".basicly/state/install.json", ".basicly/state/permissions.json")


def _consumer(root: Path, toml: str, settings: dict | None = None) -> Path:
    provision_markdownlint_double(root)
    (root / "basicly.toml").write_text(toml, encoding="utf-8")
    if settings is not None:
        (root / ".claude").mkdir(parents=True, exist_ok=True)
        (root / ".claude/settings.json").write_text(json.dumps(settings), encoding="utf-8")
    return root


def _projected(root: Path) -> dict[str, bytes]:
    return {
        name: body
        for name, body in _every_file(root).items()
        if "__pycache__" not in name and name not in DERIVED
    }


def _folders(root: Path) -> set[str]:
    return {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_dir()}


@pytest.mark.parametrize("unit", sorted(UNIT_STATES))
def test_a_unit_switched_off_leaves_what_a_fresh_install_of_the_rest_leaves(
    tmp_path: Path, unit: str
) -> None:
    on_args, off_args, section = UNIT_STATES[unit]
    switched = _consumer(tmp_path / "switched" / "consumer", section.format("true"))
    assert _install(switched, *on_args).returncode == 0
    with_unit = _projected(switched)
    (switched / "basicly.toml").write_text(section.format("false"), encoding="utf-8")
    fresh = _consumer(tmp_path / "fresh" / "consumer", section.format("false"))
    stale = _basicly(switched, "permissions-check")

    for consumer in (switched, fresh):
        result = _install(consumer, *off_args)
        assert result.returncode == 0, result.stdout + result.stderr

    without = _projected(fresh)
    assert {k: v for k, v in with_unit.items() if k != "basicly.toml"} != {
        k: v for k, v in without.items() if k != "basicly.toml"
    }
    assert (stale.returncode != 0) is (unit == "orchestration")
    assert ("Agent(orchestrator)" in stale.stdout + stale.stderr) is (unit == "orchestration")
    assert _projected(switched) == without
    assert _folders(switched) == _folders(fresh)


def test_a_hand_written_rule_stays_when_its_unit_is_switched_off(tmp_path: Path) -> None:
    section = UNIT_STATES["orchestration"][2]
    hand = {"permissions": {"deny": ["Agent(orchestrator)"]}}
    consumer = _consumer(tmp_path, section.format("true"), hand)
    assert _install(consumer, "--technologies", "python").returncode == 0
    (consumer / "basicly.toml").write_text(section.format("false"), encoding="utf-8")

    result = _install(consumer, "--technologies", "python")

    assert result.returncode == 0, result.stdout + result.stderr
    settings = json.loads((consumer / ".claude/settings.json").read_text(encoding="utf-8"))
    assert "Agent(orchestrator)" in settings["permissions"]["deny"]


ALWAYS_ON = (".claude/CLAUDE.md", "AGENTS.md", ".github/copilot-instructions.md")


def test_gates_only_projects_no_always_on_instruction_file(tmp_path: Path) -> None:
    consumer = _consumer(tmp_path, "")

    result = _install(consumer, "--technologies", "python", "--profile", "gates-only")

    assert result.returncode == 0, result.stdout + result.stderr
    projected = _projected(consumer)
    assert not [name for name in ALWAYS_ON if name in projected]
    assert not [
        name
        for name in projected
        if name.startswith((".claude/skills/", ".agents/skills/", ".claude/agents/"))
        or name.startswith((".github/agents/", ".claude/output-styles/"))
    ]
    assert "lefthook.yml" in projected
    assert json.loads(projected[".claude/settings.json"])["permissions"]["deny"]
    for check in ("check", "skills-check", "styles-check", "agents-check"):
        assert _basicly(consumer, check).returncode == 0, check


@pytest.mark.parametrize(("before", "after"), [("gates-only", "full"), ("full", "gates-only")])
def test_a_switched_profile_matches_a_fresh_install_of_the_new_profile(
    tmp_path: Path, before: str, after: str
) -> None:
    switched = _consumer(tmp_path / "switched" / "consumer", "")
    fresh = _consumer(tmp_path / "fresh" / "consumer", "")
    assert _install(switched, "--technologies", "python", "--profile", before).returncode == 0

    for consumer in (switched, fresh):
        result = _install(consumer, "--technologies", "python", "--profile", after)
        assert result.returncode == 0, result.stdout + result.stderr

    assert _projected(switched) == _projected(fresh)
    assert _folders(switched) == _folders(fresh)


def test_no_profile_installs_what_the_full_profile_installs(tmp_path: Path) -> None:
    plain = _consumer(tmp_path / "plain" / "consumer", "")
    full = _consumer(tmp_path / "full" / "consumer", "")

    assert _install(plain, "--technologies", "python").returncode == 0
    assert _install(full, "--technologies", "python", "--profile", "full").returncode == 0

    toml = "basicly.toml"
    assert 'profile = "full"' in (full / toml).read_text(encoding="utf-8")
    assert {k: v for k, v in _projected(plain).items() if k != toml} == {
        k: v for k, v in _projected(full).items() if k != toml
    }


def test_an_unknown_profile_is_refused_by_name(tmp_path: Path) -> None:
    result = _install(_consumer(tmp_path, ""), "--profile", "tracker-lite")

    assert result.returncode == 2
    assert "tracker-lite" in result.stderr
    assert "gates-only" in result.stderr
    assert not (tmp_path / ".basicly").exists()

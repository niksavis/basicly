from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from basicly.hooks import HookSpec, load_hook_specs
from basicly.lefthook_config import managed_config

CORE_HOOKS = Path(__file__).parent.parent / ".basicly" / "core" / "hooks"


def _entry(spec: HookSpec) -> dict:
    merged = yaml.safe_load(managed_config([spec], ".basicly/core/hooks"))
    command = merged[spec.stage]["commands"]["basicly-dispatch"]
    return json.loads(command["env"]["BASICLY_HOOK_SPECS"])[0]


def test_a_declared_scope_reaches_the_rendered_config() -> None:
    spec = HookSpec(id="h", script="h.py", stage="pre-commit", files="^docs/")

    assert _entry(spec)["files"] == "^docs/"


def test_no_scope_leaves_pre_commits_default() -> None:
    spec = HookSpec(id="h", script="h.py", stage="pre-commit", always_run=True)

    entry = _entry(spec)
    assert entry["files"] == ""
    assert entry["always_run"] is True


def test_catalog_lint_is_scoped_and_not_always_run() -> None:
    specs = {spec.id: spec for spec in load_hook_specs(CORE_HOOKS)}
    catalog_lint = specs["catalog-lint"]

    assert catalog_lint.files, "catalog-lint declares no scope"
    assert not catalog_lint.always_run, "always_run overrides the scope it declares"


def test_the_scope_covers_the_sources_the_lint_reads() -> None:
    specs = {spec.id: spec for spec in load_hook_specs(CORE_HOOKS)}
    pattern = re.compile(specs["catalog-lint"].files)

    for path in (
        ".basicly/core/skills/python/skill.yaml",
        ".basicly/core/fragments/project/x.fragment.yaml",
        ".basicly-local/fragments/user/x.fragment.yaml",
        "basicly.toml",
    ):
        assert pattern.search(path), f"{path} is outside the scope"
    for path in ("README.md", "src/basicly/cli.py", "basicly.toml.bak"):
        assert not pattern.search(path), f"{path} is inside the scope"


def test_manifest_lists_every_catalog_hook() -> None:
    specs = load_hook_specs()
    ids = {spec.id for spec in specs}
    assert ids == {
        "markdownlint",
        "identity-guard",
        "hook-contracts",
        "pre-commit-script",
        "catalog-lint",
        "secret-scan",
        "tracker-path-scan",
        "internal-info-scan",
        "internal-info-scan-commit-msg",
        "kit-boundary",
        "no-comments",
        "git-env-check",
        "discard-guard",
        "credential-read-guard",
        "credential-read-guard-codex",
        "credential-read-guard-copilot",
        "local-test-guard",
        "local-test-guard-codex",
        "local-test-guard-copilot",
        "github-delete-guard",
        "github-delete-guard-codex",
        "github-delete-guard-copilot",
        "windows-program-guard",
        "windows-program-guard-codex",
        "windows-program-guard-copilot",
        "step-nudge",
        "headroom-guard",
        "commit-msg-script",
        "tracker-commit-msg-script",
        "tracker-claim-script",
        "pre-push-script",
        "orch-commit-note",
        "protect-generated",
        "protect-generated-commit",
        "unsplit-loop-guard",
        "pipe-status-guard",
        "pkill-self-match",
        "lefthook-guard",
        "bare-var-guard",
        "rg-replace-guard",
        "tool-usage",
        "token-redaction",
        "step-record",
        "step-failure",
        "step-prompt",
        "step-stop",
        "tool-usage-copilot",
        "session-brief",
        "session-start",
        "session-start-copilot",
        "tracker-fold",
        "lane-cleanup",
        "tier-injection",
        "protect-generated-codex",
        "session-start-codex",
    }

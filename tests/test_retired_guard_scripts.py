from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from tests.markdownlint_runtime_fixture import provision_markdownlint_double
from tests.test_cli import REPO_ROOT, run_basicly_consumer

RETIRED = (
    "unsplit-loop-guard.py",
    "pipe-status-guard.py",
    "pkill-self-match.py",
    "lefthook-guard.py",
    "bare-var-guard.py",
    "rg-replace-guard.py",
    "discard-guard.py",
    "credential-read-guard.py",
    "local-test-guard.py",
    "protect-generated.py",
)
CONFIGS = (
    ".claude/settings.json",
    ".basicly/lefthook.yml",
    "lefthook.yml",
    ".codex/hooks.json",
    ".github/hooks/basicly.json",
)
FROZEN_CONFIG = REPO_ROOT / "tests" / "fixtures" / "git_checks" / "lefthook.yml"


def _consumer(tmp_path: Path) -> Path:
    consumer = tmp_path / "consumer"
    consumer.mkdir()
    provision_markdownlint_double(consumer)
    installed = run_basicly_consumer(consumer, "install")
    assert installed.returncode == 0, installed.stderr
    return consumer


def _named(consumer: Path) -> list[str]:
    return sorted(
        f"{config}: {name}"
        for config in CONFIGS
        if (consumer / config).is_file()
        for name in RETIRED
        if name in (consumer / config).read_text(encoding="utf-8")
    )


def _left(consumer: Path) -> list[str]:
    hooks = consumer / ".basicly" / "core" / "hooks"
    return [name for name in RETIRED if (hooks / name).exists()]


def _ship_the_old_release(consumer: Path) -> None:
    state_path = consumer / ".basicly" / "state" / "install.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    for name in RETIRED:
        script = consumer / ".basicly" / "core" / "hooks" / name
        script.write_text("retired = True\n", encoding="utf-8")
        digest = hashlib.sha256(script.read_bytes()).hexdigest()
        state["core"][f"hooks/{name}"] = f"sha256:{digest}"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    shutil.copyfile(FROZEN_CONFIG, consumer / ".basicly" / "lefthook.yml")


def test_a_fresh_install_names_no_retired_guard_script(tmp_path: Path) -> None:
    consumer = _consumer(tmp_path)

    assert _named(consumer) == []
    assert _left(consumer) == []


def test_an_upgrade_from_the_release_that_shipped_them_leaves_no_trace(tmp_path: Path) -> None:
    consumer = _consumer(tmp_path)
    _ship_the_old_release(consumer)
    assert _named(consumer) != []
    assert _left(consumer) == list(RETIRED)

    upgraded = run_basicly_consumer(consumer, "install")

    assert upgraded.returncode == 0, upgraded.stderr
    assert _named(consumer) == []
    assert _left(consumer) == []

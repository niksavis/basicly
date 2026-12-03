from __future__ import annotations

import importlib.util
import sys
import tempfile
from pathlib import Path
from typing import Any


def _load(name: str) -> Any:
    key = "basicly_tracker_kit_" + name
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, Path(__file__).with_name(name + ".py"))
    if spec is None or spec.loader is None:
        raise ImportError(name + ".py is missing from beside vault_join.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[key] = module
    spec.loader.exec_module(module)
    return module


vault_config = _load("vault_config")
ledger_freeze = _load("ledger_freeze")


def wanted(ledger: Path) -> Any:
    config = vault_config.load(ledger.parent.parent)
    if config is None or (config.path.parent / ledger_freeze.LEDGER).resolve() != ledger.resolve():
        return None
    if ledger.is_file() or ledger.with_name(ledger_freeze.ARCHIVE).exists():
        return None
    if ledger.is_dir() and ledger_freeze.fingerprint(ledger):
        return None
    return config


def _check_vault(config: Any) -> None:
    vault_init = _load("vault_init")
    url, allow_file = vault_init.vault_clone.vault_source(config.vault)
    with tempfile.TemporaryDirectory(prefix="basicly-vault-join-") as folder:
        try:
            found = vault_init.heads(url, allow_file, vault_init.git_runner.run, Path(folder))
        except vault_init.git_runner.GitRunnerError as exc:
            raise vault_config.ConfigError(
                f"git cannot read the vault {url} that {vault_config.CONFIG_PATH} names; "
                "check the address and your git login"
            ) from exc
    if not found:
        raise vault_config.ConfigError(
            f"the vault {url} that {vault_config.CONFIG_PATH} names is empty; remove that file, "
            f"then run vault-init --vault {url} --prefix {config.prefix} --yes"
        )


def join(ledger: Path, *, dry_run: bool) -> str:
    config = wanted(ledger)
    if config is None:
        return ""
    ledger_freeze.source_path(ledger)
    _check_vault(config)
    if dry_run:
        return f"would connect this project to its vault with the prefix {config.prefix}"
    ledger_freeze.freeze(ledger, config.vault, config.prefix, {})
    return f"connected this project to its vault with the prefix {config.prefix}"

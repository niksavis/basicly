from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / ".scripts" / "check_docs_index.py"


def _load():
    spec = importlib.util.spec_from_file_location("check_docs_index", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_docs_index"] = module
    spec.loader.exec_module(module)
    return module


def test_every_document_under_docs_is_named_by_the_documentation_set() -> None:
    unlisted = _load().unlisted(REPO)

    assert unlisted == [], (
        f"documents conventions.md §8 does not name - index or delete them: {unlisted}"
    )

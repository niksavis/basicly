from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".scripts" / "check_docs_index.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_docs_index", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_docs_index"] = module
    spec.loader.exec_module(module)
    return module


gate = _load()


def _repo(tmp_path: Path, index: str, *documents: str) -> Path:
    conventions = tmp_path / "docs" / "architecture" / "conventions.md"
    conventions.parent.mkdir(parents=True)
    conventions.write_text(index, encoding="utf-8")
    for name in documents:
        path = tmp_path / "docs" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# a document\n", encoding="utf-8")
    return tmp_path


def test_a_document_the_index_names_is_listed(tmp_path: Path) -> None:
    repo = _repo(
        tmp_path, "the set: guide/known.md and docs/how-to/", "guide/known.md", "how-to/x.md"
    )

    assert gate.unlisted(repo) == []
    assert gate.main(repo) == 0


def test_a_planted_document_the_index_does_not_name_is_refused_by_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path, "the set: guide/known.md", "guide/known.md", "guide/planted.md")

    assert gate.unlisted(repo) == ["guide/planted.md"]
    assert gate.main(repo) == 1
    assert "guide/planted.md" in capsys.readouterr().err


def test_a_missing_index_is_an_error_and_not_a_pass(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "docs").mkdir()

    assert gate.main(tmp_path) == 1
    assert "conventions.md" in capsys.readouterr().err

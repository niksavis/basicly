from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from harness_trial_repository import FORMS, apply_fix, install_hidden, materialize
from harness_trial_runner import grade


def _tail(result: dict[str, Any], workspace: Path) -> str:
    text = f"{result.get('error', '')}{result.get('stderr', '')}{result.get('stdout', '')}"
    return text.replace(str(workspace), "{workspace}").replace(str(Path.home()), "~")[-1200:]


def _run(case: dict[str, Any], workspace: Path, timeout: float) -> list[dict[str, Any]]:
    install_hidden(case, workspace)
    found = []
    for command in case["hidden_checks"]:
        result = grade(workspace, command, timeout)
        found.append({"outcome": result["outcome"], "tail": _tail(result, workspace)})
    return found


def validate(case: dict[str, Any], form: str, timeout: float) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="repository-case-") as temporary:
        workspace = Path(temporary) / "workspace"
        materialize(case, workspace, form)
        before = _run(case, workspace, timeout)
        apply_fix(case, workspace, form)
        after = _run(case, workspace, timeout)
    return {
        "case": case["id"],
        "form": form,
        "before": before,
        "after": after,
        "valid": any(row["outcome"] == "failed" for row in before)
        and all(row["outcome"] == "passed" for row in after),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Show that each repository case fails at its base and passes at its fix"
    )
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--case", action="append")
    parser.add_argument("--form", action="append", choices=sorted(FORMS))
    parser.add_argument("--timeout", type=float, default=900)
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text(encoding="utf-8"))["cases"]
    chosen = [case for case in cases if not args.case or case["id"] in args.case]
    results = [
        validate(case, form, args.timeout)
        for case in chosen
        for form in (args.form or sorted(FORMS))
    ]
    json.dump(results, sys.stdout, indent=2)
    print()
    return 0 if results and all(row["valid"] for row in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())

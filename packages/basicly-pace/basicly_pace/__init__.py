from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent


def _installer():
    cached = sys.modules.get("basicly_kit_installer")
    if cached is not None:
        return cached
    for candidate in (_HERE / "installer.py", _HERE.parents[1] / "kit_installer.py"):
        if not candidate.is_file():
            continue
        spec = importlib.util.spec_from_file_location("basicly_kit_installer", candidate)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        sys.modules["basicly_kit_installer"] = module
        spec.loader.exec_module(module)
        return module
    raise SystemExit("the kit installer is missing from beside this package")


installer = _installer()
installer.require_runtime("basicly-pace")


KIT = installer.Kit(
    command="basicly-pace",
    name="pace",
    directory=_HERE / "kit",
    module="basicly_pace_kit_cli",
)


HOST_VERBS = ("init", "uninstall", "status")


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] and args[0] in HOST_VERBS and any(a.split("=")[0] == "--host" for a in args):
        return installer.load_kit_module(KIT.directory, KIT.cli_file, KIT.module).main(args)
    return installer.run(KIT, args or ["show"])

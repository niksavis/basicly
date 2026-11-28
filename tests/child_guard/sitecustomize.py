import json
import os
import sys
from pathlib import Path

_SPEC = os.environ.get("BASICLY_TEST_READ_GUARD")


def _guard(prefixes: tuple[str, ...], flag: str) -> None:
    def audit(event: str, args: tuple[object, ...]) -> None:
        if event != "open" or not isinstance(args[0], str | os.PathLike):
            return
        path = os.fspath(args[0])
        if isinstance(path, bytes):
            path = os.fsdecode(path)
        found = (
            os.path.normcase(str(Path(path).absolute())),
            os.path.normcase(str(Path(path).resolve())),
        )
        if any(
            seen == prefix or seen.startswith(prefix + os.sep)
            for seen in found
            for prefix in prefixes
        ):
            with Path(flag).open("a", encoding="utf-8") as record:
                record.write(found[0] + "\n")

    sys.addaudithook(audit)


if _SPEC:
    _held = json.loads(_SPEC)
    _guard(tuple(_held["prefixes"]), str(_held["flag"]))

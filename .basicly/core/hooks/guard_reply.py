from __future__ import annotations

import json

from guard_shell import Outcome, refuse


def combine_output(outputs: list[str]) -> str:
    nonempty = [out for out in outputs if out.strip()]
    if len(nonempty) < 2:
        return "".join(nonempty)
    merged: dict = {}
    for out in nonempty:
        value = json.loads(out)
        if not isinstance(value, dict):
            raise ValueError("agent hook response must be a JSON object")
        for key, item in value.items():
            if key == "hookSpecificOutput":
                target = merged.setdefault(key, {})
                for name, data in item.items():
                    if name == "additionalContext" and name in target:
                        target[name] += "\n" + data
                    elif name in target and target[name] != data:
                        raise ValueError(f"conflicting agent hook response: {name}")
                    else:
                        target[name] = data
            elif key == "additionalContext" and key in merged:
                merged[key] += "\n" + item
            elif key in merged and merged[key] != item:
                raise ValueError(f"conflicting agent hook response: {key}")
            else:
                merged[key] = item
    return json.dumps(merged) + "\n"


def closed_refusal(check_id: str, error: Exception) -> Outcome:
    detail = " ".join(str(error).split())[:200]
    return refuse(
        f"{check_id}: refusing this command: the check failed ({type(error).__name__}: {detail}), "
        "so it cannot tell if the command is safe. Write the command in a simpler form, or split "
        "it into several commands. If it still fails, report this message as a basicly defect."
    )

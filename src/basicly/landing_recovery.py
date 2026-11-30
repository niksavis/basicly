from __future__ import annotations

from typing import TYPE_CHECKING

from . import ci_landing, delivery_pr, gh_cli

if TYPE_CHECKING:
    from pathlib import Path


def recover(
    root: Path,
    lane: str,
    record: str,
    base: str,
    gh: ci_landing.Gh = gh_cli.run,
) -> str | None:
    clock = ci_landing.Clock()
    fields = "number,url,headRefName,headRefOid,mergeCommit"
    argv = ["pr", "list", "--state", "merged", "--base", base, "--limit", "50", "--json", fields]
    listed = delivery_pr._read(gh, argv, f"list the merged pull requests of {lane}")
    prefix = f"{delivery_pr.BRANCH_PREFIX}/{lane}/"
    rows = listed if isinstance(listed, list) else []
    found = next(
        (
            pr
            for pr in rows
            if isinstance(pr, dict) and str(pr.get("headRefName")).startswith(prefix)
        ),
        None,
    )
    if found is None:
        return f"no merged pull request of lane {lane} into {base}; nothing landed to confirm"
    merged = found.get("mergeCommit")
    commit = str(merged.get("oid") or "") if isinstance(merged, dict) else ""
    candidate = ci_landing.Candidate(lane, record, base, str(found.get("headRefOid") or ""))
    try:
        delivery_pr._require_fetched(root, base, commit)
        runs = [_green(gh, candidate, flow, clock) for flow in delivery_pr.workflows(root)]
    except delivery_pr.PrDeliveryError as error:
        return f"{found.get('url')} merged, but its landing evidence cannot be rebuilt: {error}"
    tree = delivery_pr._git(root, "rev-parse", f"{candidate.head}^{{tree}}")[1]
    if delivery_pr._git(root, "rev-parse", f"{commit}^{{tree}}")[1] != tree:
        return f"{found.get('url')} merged as {commit[:12]}, whose tree differs from its head"
    delivery_pr._write_evidence(root, candidate, base, commit, runs)
    return None


def _green(
    gh: ci_landing.Gh, candidate: ci_landing.Candidate, flow: str, clock: ci_landing.Clock
) -> str:
    state = delivery_pr._finished(gh, flow, delivery_pr._run(gh, candidate, flow, clock), clock)
    if refused := ci_landing.verdict(state, candidate, flow, delivery_pr.RETRY):
        raise delivery_pr.PrDeliveryError(refused)
    return str(state.get("url"))

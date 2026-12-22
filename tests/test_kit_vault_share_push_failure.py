from __future__ import annotations

import contextlib
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_share import (
    _ids,
    _machine,
    _no_ci,
    _refusing,
    _share,
    _write,
    bare,
    git_runner,
    vault_clone,
    vault_queue,
    vault_share,
)

__all__ = ["_no_ci", "bare"]


def _timing_out(args: list[str], cwd: Path, **options: Any) -> str:
    if "push" in args:
        raise git_runner.GitTimeoutError("the push passed its timeout")
    return git_runner.run(args, cwd, **options)


def test_a_timed_out_share_push_says_it_timed_out_and_keeps_the_queue(
    tmp_path: Path, bare: Path
) -> None:
    clone, state = _machine(tmp_path, bare, "m1")
    _write(clone, state, 2, "a")

    with pytest.raises(vault_share.ShareError) as refused:
        _share(clone, state, runner=_timing_out)

    assert "the share push timed out on attempt 5" in str(refused.value)
    assert "refused" not in str(refused.value)
    assert len(vault_queue.pending(clone.folder / vault_queue.QUEUE_NAME)) == 2


def test_a_rejected_share_push_names_git_s_reason(tmp_path: Path, bare: Path) -> None:
    clone, state = _machine(tmp_path, bare, "m1")
    _write(clone, state, 1, "a")
    pushes: list[int] = []

    with pytest.raises(vault_share.ShareError) as refused:
        _share(clone, state, runner=_refusing(pushes))

    assert "the vault refused the share 5 times; git said: rejected;" in str(refused.value)
    assert "timed out" not in str(refused.value)


def test_a_push_that_lands_while_a_lock_blocks_the_local_copy_leaves_each_event_once(
    tmp_path: Path, bare: Path
) -> None:
    clone, state = _machine(tmp_path, bare, "m1")
    _write(clone, state, 1, "first")
    _share(clone, state)
    before = _ids(bare)
    written = _write(clone, state, 3, "a")
    lock = clone.bare / f"{vault_clone.HEAD_REF}.lock"
    lock.touch()

    with contextlib.suppress(git_runner.GitRunnerError, vault_share.ShareError):
        _share(clone, state)
    landed = _ids(bare) - before
    lock.unlink()
    shown = _share(clone, state)

    assert landed == Counter(dict.fromkeys(written, 1))
    assert shown["pending"] == 0
    assert _ids(bare) == before + landed

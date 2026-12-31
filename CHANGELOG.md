# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres
to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## v0.82.0 - 2026-12-31

Delta: v0.81.12..v0.82.0

This release helps agents that work in a repository with basicly to go on without a wrong stop, and stops one kind of test run that they should not start.

- A project can now protect a test suite that starts with a program of its own, such as `python3 scripts/run_tests.py`. Set `test_run = true` on its check in `basicly.toml`, with `modes = ["full"]`. When an agent then starts this command on a workstation, the local test guard refuses it and names the check. `basicly verify` and CI run the check as before (basicly-1gya320).
- The skill `worktree-isolation` now tells an agent to work in a lane of `basicly worktree create` by its path. Before, an agent could call the Claude Code tool `EnterWorktree` on the lane. Claude Code then asked a person for permission, and the session stopped until the answer came (basicly-h7c75b0).
- When a `git pull` removes old saved folders of merged lanes, the log now names the pull hook and the session that made each folder. The output names each removed folder and its age at the end. What a pull removes did not change, and `docs/how-to/run-parallel-lanes.md` now says it: folders of every session that are 7 days old, when the lane folder is gone and no unmerged branch of the lane is left (basicly-2yqkrlp).
- The pace kit no longer says `hold` because the week, projected to its reset, fills too fast. When 50% of the weekly limit was used at the start of the 5-hour window, the week can lower the target of that window. `show` and the hook name the target. Beside a 5-hour window, the week itself now says `steady` from 90% used, not `hold`, and `finish` from 95% as before. The text of `hold` now says to finish and save the running task first. A host that has only a weekly window now gets `start`, `steady` or `fewer` from the projection, and `hold` from 90% used (basicly-3yyovaf).
- `orch pace` uses the same target for the 5-hour window. When the week reaches the stop of the day that `orch pace` computed, it no longer says `close idle`. It says `hold` from 90% of the week used and `close idle` from 95%. A stop of the day that you set yourself works as before. `orch send --order` still refuses a new order at the stop of the day, from 50% of the week used on or when you set the stop (basicly-3yyovaf).

What you do after the upgrade: nothing, unless your test suite starts with a program of its own. Then add the key. An older version of basicly refuses a configuration file with this key, so upgrade each clone and the CI first.

Known limits:

- The test guard compares the words of the command one by one. A variable or a known program before it, such as `uv run`, and the number of workers at the end make no difference. Almost every other spelling runs. `docs/how-to/wire-up-the-verify-gate.md` shows what it reads.
- The log names the session that made a folder only when that session is known.
- The pace kit lowers the target only after it measured the price of a 5-hour window in points of the week. Until then the target stays as you set it.
- The known faults of v0.81.12 are still there. They touch the tracker. The notes of v0.81.12 describe each one, with what to do where something helps (basicly-mjcxpob, basicly-n95qunm, basicly-l2id55e, basicly-5eonif6).

We tested this version on Linux, WSL included. We did not test it on Windows or macOS.

### Added

- The local test guard now knows a test suite that starts with a program of your own. Set `test_run = true` on its full-mode check under `[[verify.checks]]`. The guard then refuses this command when an agent starts it on a workstation, and the refusal names the check. It compares the words one by one, so another spelling passes, also one test file after the command. (basicly-1gya320)

### Changed

- The removal log says more about each cleanup. When a pull starts the cleanup through the post-merge hook, `trigger` names the hook. `made_by` names the session that made a saved leftover, when that session is known. The output of `basicly worktree prune-merged` now lists the removed folders last, so the kept ones do not hide them. (basicly-2yqkrlp)

### Fixed

- The pace kit no longer says `hold` from the projection of the week while the 5-hour window has room. From 50% on, the week lowers the target of the 5-hour window, and `show` and the hook name that target. `orch pace` uses the same target. `orch send --order` still refuses a new order at the stop of the day. (basicly-3yyovaf)

- The skill `worktree-isolation` now says how to work in a lane of `basicly worktree create`: by its path, and never with the Claude Code tool `EnterWorktree`, which asks a person for permission there and stops the session. The text of `basicly worktree bg-isolation` says the same. (basicly-h7c75b0)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.81.12 - 2026-12-30

Delta: v0.81.11..v0.81.12

This release helps when many agents ask for the ready list at the same moment, directly after a task changed. One call computes the list and the others use it. Before, each call computed the list itself (basicly-a9crh3o).

We measured 50 calls at once on GitHub, directly after a change, with 10,000 records in a vault, five times for each version:

- The last answer came after 5.6 s. With v0.81.11 it came after 16.4 s. Both are the middle value of five.
- With v0.81.11, 23 of the 250 calls gave no list. The errors that we read named a lock that was busy for more than 5 s. With this version each call gave a list.
- Each list that a call gave showed the last change, in both versions.

One call alone is not faster. When no task changed since the last list, 50 calls at once take as long as before.

Known faults in this version:

- When a `ready` call is stopped but not ended while it computes the list, each later `ready` call with the same options takes 30 s longer. End the stopped process (basicly-mjcxpob).
- Two versions of the tracker on one computer can use different locks. When both change one vault at the same moment, two tasks can get the same outside reference. No event is lost. After the upgrade, use one version on the computer (basicly-n95qunm).
- A Git call that takes too long can end `update` or `unassign` with a Python traceback. Run the command again (basicly-l2id55e).
- When many claims run at once, a claim can seldom stop with exit 6 although no line is damaged. Claim again (basicly-l2id55e).
- After a search, or after a killed command, the tracker can build the local copy again and not report lines that this copy had lost. The claim still uses the right lines (basicly-5eonif6).

Two limits of our plan are not reached yet with 10,000 records. One write with its push takes about 0.7 s on GitHub, and the limit is 0.5 s. When 50 agents ask for the ready list at once, the last answer takes about 4 s, and directly after a change about 5.6 s. The limit is 1 s.

We tested this version on Linux, WSL included. We did not test it by hand on Windows or macOS.

### Changed

- When many calls of `basicly-tracker ready` with the same options run at once directly after a change, one call computes the list and the others use it. When that call hangs, other calls can wait about 30 seconds or end with an error. (basicly-a9crh3o)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.81.11 - 2026-12-30

Delta: v0.81.10..v0.81.11

This release makes single changes of a task faster when several agents share one big task list in a vault. While one agent changes a task, the other agents wait less.

These changes no longer build the whole list again: start a task, change its type, give it an outside reference (`external_ref`), replace it by another task, unlink it, move it to another parent, and delete it. Each one now reads only the tasks that its checks need, and reads them before it takes the lock (basicly-rbrziwx).

In one run on GitHub with 10,000 records in a vault, `update` with an outside reference took 0.24 s and held the lock for 0.006 s. The old way took 2.47 s and held the lock for 0.87 s in the same run. A start by a second agent took 0.31 s. We did not measure the other changes of this first group with 10,000 records.

Some changes still read the whole list. With 10,000 records such a change takes 2 to 3 s and holds the lock for about 1 s:

- a change that must look at more than 200 tasks, or at 12 or more levels of parents,
- the start of a task that has children,
- `create` or `child` with `--status in_progress`,
- an outside reference that does not look like `gh-12` or a URL, for example one with a space,
- `migrate-fields`,
- a change in a repository with the setting `overseer_check`,
- a change that finds a line in the vault in a form that the fast way does not know.

The changes in this second list now wait up to 30 s for the lock. Before, they gave up after 5 s.

Known faults in this version:

- Two versions of the tracker on one computer can use different locks. When both change one vault at the same moment, two tasks can get the same outside reference. No event is lost. After the upgrade, use one version on the computer (basicly-n95qunm).
- A Git call that takes too long can end `update` or `unassign` with a Python traceback. Run the command again (basicly-l2id55e).
- When many claims run at once, a claim can seldom stop with exit 6 although no line is damaged. Claim again (basicly-l2id55e).
- After a search, or after a killed command, the tracker can build the local copy again and not report lines that this copy had lost. The claim still uses the right lines (basicly-5eonif6).

Two limits of our plan are not reached yet with 10,000 records. One write with its push takes about 0.6 s on GitHub, and the limit is 0.5 s. When 50 agents ask for the ready list at once, the last answer takes about 3.7 s, and the limit is 1 s.

We tested this version on Linux, WSL included. We did not test it by hand on Windows or macOS.

### Fixed

- Starting, retyping, replacing, unlinking and moving a record, and naming an outside reference, no longer rebuild the whole list of a shared project. With 10,000 records such a write now holds the lock for a moment, so other agents wait less. A record that has children or more than 200 relatives can still need the whole read (basicly-rbrziwx).

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.81.10 - 2026-12-29

Delta: v0.81.9..v0.81.10

This release makes claims faster when many agents claim at once in a big task list. In one run on GitHub with 10,000 records in a vault, 50 sessions claimed 50 different tasks at once. The last answer came after 6.6 s. The limit that we set is 10 s. With 0.81.8 the same scenario took 18.5 s in another run (basicly-zs4jy6g).

Before, each claim compared the whole local copy of the vault with Git. Now a command that builds or extends the copy stores a checksum of it, and a claim trusts the copy only when the checksum fits. A changed, shortened or replaced copy does not fit. The claim then compares the copy with Git as before. When lines are lost or changed, it stops with exit 6 and prints the repair command, `fsck --repair --vault URL`.

Agents with version 0.81.6 or later and agents with this version can claim in one vault at the same time. A run on GitHub with 0.81.6 found one holder for each task and no missing event.

A write with a vault no longer reads the whole list because some task holds a text about an escaped letter, such as a backslash with `u007f`. In our own list one such text made each comment take 2.1 to 3.1 s. After the repair three comments took 0.9 to 1.2 s (basicly-e0ggxc0).

Two limits of our plan are not reached yet with 10,000 records. One write with its push takes about 0.6 s on GitHub, and the limit is 0.5 s. A write that reads the whole list, such as `update` with an outside reference (`external_ref`), takes about 1.7 to 2.1 s.

Known faults in this version:

- A Git call that takes too long can end `update` or `unassign` with a Python traceback. Run the command again (basicly-l2id55e).
- When many claims run at once, a claim can seldom stop with exit 6 although no line is damaged. We saw it once in 1,506 claims. Claim again (basicly-l2id55e).
- After a search, or after a killed command, the tracker can build the local copy again and not report lines that this copy had lost. The claim still uses the right lines (basicly-5eonif6).

We tested this version on Linux, WSL included. We did not test it by hand on Windows or macOS.

### Changed

- With a vault, many claims at the same time end sooner. A command that writes the local copy now stores a checksum beside it, and a claim trusts the copy only with that checksum. Without it, the claim compares the copy with Git: right lines in another form are built again, and lost or changed lines stop the claim, which names `fsck --repair --vault URL`. (basicly-zs4jy6g)

### Fixed

- With a vault, a write no longer reads the whole list because some task holds a text about an escaped letter, such as a backslash with `u007f`. One such text in the shared list made the writes slow in each project of that list. (basicly-e0ggxc0)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.81.9 - 2026-12-29

Delta: v0.81.8..v0.81.9

This release repairs the pace kit, `basicly-pace`. Before, it told workers to stop while a 5-hour window still had room, so percent was lost. Now it aims at 100 percent at the reset. For a window of at most one day it compares what is left with the use of the last 30 minutes, and gives one of five words (basicly-a17uujc).

- `start`: at this speed less than 95 percent is used at the reset, or the window is too young for a measured speed. One more session or helper fits.
- `steady`: 95 to 105 percent. Go on and start nothing beside it.
- `fewer`: more than 105 percent. The line says how many of the working sessions fit, at least one. A session that works alone goes on without helpers.
- `hold`: 90 percent is used. Go on with small tasks.
- `finish`: 95 percent is used, or the limit is less than 15 minutes away and comes before the reset. Save first, then go on in small steps.

The weekly window keeps its rule: at its guard it can still say `hold`, also while the 5-hour window says `fewer`. `basicly-pace resume --host claude` now names short turns, 50 minutes apart, when the resume is more than about 55 minutes away. They keep the prompt cache of a resting session warm. `basicly-pace status --host claude` says when the installed copy is older than the command.

What you do after the upgrade, on each computer:

```sh
uv tool install 'git+https://github.com/niksavis/basicly@v0.81.9#subdirectory=packages/basicly-pace'
basicly-pace init --host claude
```

The hook runs from an installed copy, and only `init` renews that copy. For Codex, run `basicly-pace init --host codex`. Do both when you use both. Without a terminal, add `--yes`. In a repository that holds its own copy of the kit, run `basicly-pace update`, with `--with-instructions` when you use its always-on text. A script that reads the advice gets two new words, `steady` and `fewer`.

Known limits: at `fewer`, each session reads the same line, and a person or the leading agent decides which session rests. After a session stops, its use still counts for up to 30 minutes, so the hook can send more sessions to rest than necessary, and the window then ends below 100 percent. Without a fresh reading of the weekly window, the kit can still say `steady` (basicly-sf28qib). Helpers, other computers and sessions without the hook are not counted. A resting session that takes a turn to keep its cache warm counts as working for 15 minutes. The kit cannot see how long the prompt cache of a session lives. Its times fit a cache of 60 minutes. The advice can change often when the projection is near 95 or 105 percent.

This release is tested on Linux, WSL included. Windows and macOS are not tested by hand.

### Fixed

- `basicly-pace` now aims at 100 percent at the reset. For a window of at most one day it compares the burn of the last 30 minutes with the percent left. New advice: `steady` (start nothing beside it) and `fewer` (how many sessions fit). `finish` now means: save first, then go on in small steps. `resume` names short turns that keep the cache warm. `status` names an older copy. (basicly-a17uujc)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.81.8 - 2026-12-29

Delta: v0.81.7..v0.81.8

This release lets `basicly worktree cleanup` remove a finished lane without a hand. A lane is a Git worktree that basicly made. When the commits of the lane are on `origin/main` and its folder is clean, the command now removes it without `--force`, also when a lock is left over (basicly-c3bkw7a). A left-over lock is the lock of basicly without lane metadata, or on Linux the lock of a Claude Code session whose process ended. Before, such a lane stayed, also with `--force`. In most containers basicly cannot prove that a session ended, so that lock stays there.

What changes for your lanes after the upgrade:

- On Linux, a lane stays while another process works in its folder, also with `--force`. The message names the process. End it, then run the cleanup again.
- Without `--force`, a lane stays when another worktree lies inside its folder. The message gives the command that removes the inner worktree, with the unlock step when it is locked.
- A lock that is not from basicly and not from an ended Claude Code session stays, also with `--force`. `basicly worktree cleanup` gives its reason and the unlock command. The lock that basicly sets on each new lane does not protect the lane from basicly.
- `basicly worktree cleanup` now also removes the folder of a clean lane with a left-over lock that is not merged. Without `--force`, it keeps the branch.

`--force` discards the unsaved work and the unmerged commits of a lane. It now does this also when the lock of the lane is left over. Use it only for a lane that you want to lose.

Known limits: basicly sees working processes only on Linux, and only those of the same computer or container. On WSL it does not see Windows programs. A process that only has a file of the lane open does not count. The printed command for an inner worktree also deletes its ignored files and its commits that no branch holds, so read what is in it first. A lane is still no safe place for work that exists nowhere else. When you moved the folder of a worktree or its disk is not mounted, basicly can drop its staged files and its commits that no branch holds (basicly-m6q54g8). Ignored files such as `.env` or notes can go with a finished lane. Push work, or copy it out of the lane, as soon as you want to keep it.

This release is tested on Linux, WSL included. Windows and macOS are not tested by hand.

### Fixed

- `basicly worktree cleanup` removes a merged, clean lane without `--force` when its lock is left over from basicly or from an ended Claude Code session. Such a lock no longer stops `--force`. On Linux, `worktree cleanup`, `prune`, `prune-merged` and `basicly cleanup` keep a lane in which another process works, and name it. A lock from another source stays, and `worktree cleanup` gives the unlock command. (basicly-c3bkw7a)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.81.7 - 2026-12-26

Delta: v0.81.6..v0.81.7

This release makes the task list fast when it is big. The numbers are for a vault with 10,000 records, measured in six runs on GitHub with the code of this release. A write without a push takes 0.27 to 0.36 s, not about 3 s, and 50 writes at once are all stored after 5.1 to 7.1 s (basicly-p9fipan.66270). One claim takes 0.72 to 1.04 s, not about 3 s. When 50 sessions claim at once, the last answer comes after 17 to 22 s, and exactly one session holds a task that all of them want (basicly-3zz2mt4). Cleanup also keeps the work of a stopped rebase, merge or cherry-pick (basicly-c2xqzvq).

What you notice after the upgrade: the answer of a write names its push in `push` and `push_s`. The files of the vault keep their form, so 0.81.6 and 0.81.7 can use one vault at the same time, and you can upgrade the computers in any order. In a test with 25 sessions of each version and 2,000 records, no claim was lost and no task had two holders. When many sessions write at once, 0.81.6 can still refuse a write after it waited 5 s or 30 s for a lock. It says so and stores nothing. Run the write again, or upgrade that computer. While a git operation is stopped in any worktree, `basicly worktree cleanup` without `--force` and the sweeps delete no branch and name that worktree. Finish or abort the operation, then run the cleanup again.

Limits that this release does not reach yet (basicly-p9fipan.50076):

- A write that also pushes, about one in 180 s, takes 0.59 to 0.74 s. One of three earlier runs took 1.9 s. The limit is 0.5 s.
- A start by update, retype, outside reference, supersede, `undep`, `reparent`, delete and migrate take 1.5 to 2.6 s, measured with the outside reference. The limit is 0.5 s. For about 0.8 to 1.3 s of this time, other writes wait.
- The ready list takes 3.6 to 4.8 s while 50 sessions read it. The limit is 1.0 s.
- The last of 50 different claims at once is done after 11.8 to 20.4 s. The target is 10 s.

One claim alone is not safely below its target of 1.0 s yet: two of the six runs took 1.02 and 1.04 s.

Known limit: a lane is still no safe place for work that exists nowhere else. basicly can remove a lane with such work, also when `git status` in the lane is clean. For example, `basicly worktree prune` removes a finished lane together with the files that `.gitignore` hides, and keeps no copy of them. When the folder of a worktree was moved or its disk is not mounted, basicly can drop its staged files and its commits that no branch holds (basicly-m6q54g8). Push work, or copy it out of the lane, as soon as you want to keep it.

This release is tested on Linux, WSL included. Windows and macOS are not tested by hand. No text of this release was tested with a real Codex session.

### Changed

- With a vault, a claim reads only the lines of its task. With 10,000 records one claim takes about 1 s, not 3 s, and the last of 50 claims at once is done after about 20 s. The first valid claim still wins, and each other session still gets the name of the holder. (basicly-3zz2mt4)

- With a vault, most tracker writes read only the lines they need: about 0.3 s, not 3 s, with 10,000 records. A start by update, retype, outside reference, supersede, `undep`, `reparent`, delete and migrate still take about 2 s. An answer names a push in `push` and `push_s`; such a write, about one in 180 s, can take over 0.5 s. A ready list with 50 readers takes about 4 s. (basicly-p9fipan.66270)

### Fixed

- While a rebase, `git am`, merge, cherry-pick, revert or bisect is stopped in any worktree of the repository, a sweep of merged lanes now deletes no branch, and `basicly worktree cleanup` without `--force` keeps the lane with it. Before, a stopped rebase could lose its autostash edit or its branch, because `git status` did not show it. (basicly-c2xqzvq)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.81.6 - 2026-12-26

Delta: v0.81.5..v0.81.6

This release makes cleanup keep more work that `git status` does not show. `basicly worktree cleanup` without `--force` and the sweep of merged lanes now keep a lane in which a submodule was checked out, and a lane with an edit of a file marked `assume-unchanged` or `skip-worktree` (basicly-qog1f26). Nine skills and two agents work when you copy them into a repository without basicly; five of these skills changed for this (basicly-bqdlxl9). Copy `swarm` together with `council`, `hill-climb` and `root-cause`, because these three use its scripts. The skill `cli-tools` names six more tools and no longer names `sd`, `xh` and `typos` (basicly-5rj8ssb).

What you notice after the upgrade: cleanup keeps more lanes and says why. A lane in which a submodule was checked out stays until you remove it yourself. First push what you want to keep, also from the submodule. `git add` and `git commit -a` leave out an edit of a file marked `assume-unchanged` or `skip-worktree`, and do not always say so. `git ls-files -v` marks such a file with a small letter or with `S`. Copy it out of the lane. Then, when the lane is on its own branch, `basicly worktree cleanup NAME --force` removes the lane and its local branch, unless another lane is based on that branch. It keeps no copy of what is still in the folder, and none of commits that you did not push. When `basicly worktree prune` would otherwise remove such a lane, it keeps the lane, reports it as failed and exits with code 1.

Known limit: a lane is still no safe place for work that exists nowhere else. basicly can remove a lane with such work, also when `git status` in the lane is clean. For example, `basicly worktree prune` removes a finished lane together with the files that `.gitignore` hides, and keeps no copy of them. This is not new in this release.

Known issue, older than this release: basicly can delete the work of a stopped operation (basicly-c2xqzvq). This holds for a rebase, `git am`, merge, cherry-pick, revert or bisect that is stopped in any worktree of the repository. basicly can delete the branch that the operation needs. It can also remove a merged lane with a stopped rebase, together with the edit that `--autostash` saved. `git status` does not show that edit.

The safe way: do not leave such an operation stopped. Finish or abort it in every worktree before a cleanup. basicly also cleans up on its own, for example after a `git pull` in the main checkout. Commit an edit before you start a rebase, and do not leave it to `--autostash`.

One manual step in the repository `terminal`: this release takes the guides `sd.md`, `typos.md` and `xh.md` out of the skill `cli-tools`, and `terminal` carries a copy of that skill. So the first commit after the upgrade stops there. Run `uv run python .scripts/bundle_cli_tools_skill.py`, then `git add -A terminal_setup/templates/cli-tools`, and commit again.

What to do: push work, or copy it out of the lane, as soon as you want to keep it. Do not wait for the merge or the cleanup. The same holds for every other worktree of the repository when its folder was moved or its disk is not mounted: basicly can then drop its staged files and its commits that no branch holds (basicly-m6q54g8).

This release is tested on Linux, WSL included. Windows and macOS are not tested. No text of this release was tested with a real Codex session.

### Changed

- The skill `cli-tools` names six more tools: `gh`, `gitleaks`, `hyperfine`, `duckdb`, `podman` and `actionlint`. Its table no longer names `sd`, `xh` and `typos`; `sed` replaces text and `curl` calls an HTTP API. It also shows two short forms for a search in long lines and for the structure of a large code file. (basicly-5rj8ssb)

- `basicly consumer-proof --throwaway-vault` can run one manual step that a consumer declares in `[release.consumers.hook_repair]`. It runs only after the exact refusal that the consumer names, and only for the files that it lists. Then the whole hook must pass. The result names the step and the files. (basicly-erl0fqd)

- Nine skills (`swarm`, `council`, `hill-climb`, `falsify-first`, `root-cause`, `blast-radius`, `test-discipline`, `plain-english`, `interface-facts`) and the agents `reviewer` and `researcher` work when you copy them into a repository without basicly. Copy `swarm` together with `council`, `hill-climb` and `root-cause`, because these three use its scripts. Where they name another basicly agent, they also name a general-purpose agent to use without it. (basicly-bqdlxl9)

### Fixed

- `basicly worktree cleanup` without `--force` keeps a lane in which a submodule was checked out, as `git worktree remove` does. It also keeps a lane with an edit of a file marked `assume-unchanged` or `skip-worktree`. `git status` does not show such work, and before, the cleanup deleted it. (basicly-qog1f26)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.81.5 - 2026-12-25

Delta: v0.81.4..v0.81.5

This release makes cleanup keep more branches. `basicly worktree cleanup` without `--force` now deletes the branch of a lane only when the history of the base holds its last commit. Before, it also deleted an unmerged branch when a later commit had removed the content of its commits. The base is its copy on `origin`, so push the base first (basicly-mp7d44b). The Stop hook asks for a review as before. It now also says what a session does when its role may not start agents (basicly-jnxt0tx).

What you notice after the upgrade: `basicly worktree cleanup` now keeps a branch that landed by a squash or a rebase, because the base does not hold its last commit. `basicly worktree prune` and the close of its record can still delete that branch. Read it with the `git log -p` command from the message, and add `-m` to see the changes of a merge commit. When you need none of it, `basicly worktree cleanup NAME --force` removes the local branch. The branch on `origin` stays. `--force` also discards everything that is still in the folder of the lane, without a copy.

Known limit: a lane is no safe place for work that exists nowhere else. When basicly removes a lane, it can delete such work, also when `git status` in the lane is clean. For example, `basicly worktree cleanup` can remove a lane whose submodule holds a commit that was never pushed. Other commands, the close of a record and a `git pull` in the main checkout can remove a lane too. This is not new in this release.

What to do: push work, or copy it out of the lane, as soon as you want to keep it. Do not wait for the merge or the cleanup. Push the commits of a submodule to the remote of that submodule. Before each `basicly worktree cleanup`, and always before `--force`, run `git status` and `git log` in each submodule of the lane, also in nested ones. The same holds for every other worktree of the repository when its folder was moved or its disk is not mounted: basicly can then drop its staged files and its commits that no branch holds (basicly-qog1f26 and basicly-m6q54g8).

A smaller limit: when `origin/HEAD` names an old default branch, cleanup can delete the local copy of the real one. The branch on `origin` stays, and `git remote set-head origin --auto` corrects the name (basicly-m6q54g8).

This release is tested on Linux, WSL included. Windows and macOS are not tested. The new text of the Stop hook was not tested with a real Codex session.

### Changed

- The Stop hook asks for a reviewer as before, and now names a second way. A session whose role guard forbids agents asks the session that directs it for a review by a worker, and reports that no reviewer ran until one has. (basicly-jnxt0tx)

### Fixed

- `basicly worktree cleanup` without `--force` deletes a lane branch only when the base holds its last commit. The base is its copy on `origin`, so push it first. A branch that landed by a squash or a rebase now stays, and `basicly worktree cleanup NAME --force` removes the local one. (basicly-mp7d44b)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.81.4 - 2026-12-25

Delta: v0.81.3..v0.81.4

This release shows the reason of a refusal first and closes gaps in the guard for commands that discard work. When the guard refuses a call in Claude Code, the session now sees the reason and the fix first. Before, the long start command of the hook stood in front, and the reason could be cut off (basicly-p2eti4a.68772). The guard now refuses `git reset --hard`, `git stash`, a force push and similar commands also in a loop, a condition, brackets or a function, and in a script that the same command writes with a heredoc (basicly-48owx7z). An approval with a date that does not exist gets the real reason (basicly-wphnlni). `basicly worktree cleanup` removes a lane whose folder holds another branch, when that branch is merged and the folder is clean. A tag with the name of a branch can no longer make cleanup delete unmerged commits (basicly-b1mahud).

What you notice after the upgrade: the guard refuses some loops, conditions and scripts that passed before. An approval counts only for a git command that starts a line or follows a separator such as `;`.

Some gaps stay. In its list of refused calls, Claude Code cuts each reason at about 500 characters, so a very long command can hide the fix there. The error of the call itself shows it whole (basicly-qr0pz0b). When the guard cannot start, for example without Python, the start command still stands first. The guard is not a complete reader of shell text: a command behind `git submodule foreach`, behind `git rebase --exec`, or behind a keyword that directly follows two closing brackets still passes (basicly-jema75e). Cleanup still refuses a merged lane when its folder holds another branch and its base is `origin/main`. Four cases can still lose the name of a branch or its commits (basicly-mp7d44b). `--force` on a lane without a lane record removes the folder and its unmerged branch, as before. Cleanup without `--force` deletes the own branch of a lane when a later commit removed the content of its unmerged commits, as before. When a second folder rebases or bisects the merged branch, cleanup deletes the name of that branch, and the rebase cannot end normally. When the base of a lane is a symbolic ref to the branch in its folder, cleanup deletes that branch although nothing else holds its commits.

The new form of a refusal is for Claude Code only; a refusal in Codex and Copilot looks as before. The new guard refusals for loops, conditions, brackets, functions and heredoc scripts hold in all three tools. They were not tested with a real Codex session. This release is tested on Linux, WSL included. Windows and macOS are not tested.

### Fixed

- The discard guard now refuses `git reset --hard`, `git stash`, a force push and its other commands also in a loop, a condition, brackets, a function or a script that a heredoc of the same command writes. It also reads the script of `bash -euo pipefail -c`. An approval counts only for a git command that starts a line or follows a separator such as `;`. (basicly-48owx7z)

- `basicly worktree cleanup` now removes a lane whose folder holds another branch, when that branch is merged and the folder is clean. When the folder of a lane with a lane record holds another branch, and that branch is not merged or the folder has unsaved work, cleanup names the branch and the reason and removes nothing, also with `--force`. When the folder holds the own branch of the lane, `--force` discards its unmerged commits and unsaved work, as before. A tag with the name of a branch can no longer make cleanup delete unmerged commits. (basicly-b1mahud)

- A refusal of `guard.py` in Claude Code now shows its reason first. Before, the long hook command stood in front, and a script call could cut the reason off. The guard refuses the same calls, and the settings do not change. (basicly-p2eti4a.68772)

- The discard guard names the real reason when it refuses an approval whose date or time does not exist, for example `2026-13-45T99:99Z`. Since 0.81.3 it refused with "a check could not finish"; releases before 0.81.3 let the command pass. (basicly-wphnlni)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.81.3 - 2026-12-24

Delta: v0.81.2..v0.81.3

This release makes the guard for shell commands stricter. When one of its checks fails, the guard now refuses the command, and the other checks still run. Before, a command that made a check fail could pass that check. A crafted command with very long variable values could even end the guard before the other checks gave their refusal. An older version of an agent then ran the command. The check for local test runs and the check for GitHub deletes now stop at 2,000,000 letters, with the values of variables written out, and refuse the command (basicly-hfrw7av).

What you notice after the upgrade: a refusal that says that a check could not finish. Split such a command into several commands, or give a long text from a file.

Two gaps stay as they were. The guard has no limit of time, so a command with one very long word can take many seconds. Copilot stops a hook after 30 seconds and then runs the command (basicly-7o4enjj). A Python program that is nested more than 326 levels deep and then runs the whole test suite still passes the guard (basicly-8p1zpt7).

The texts about `basicly tracker search` now say that a Codex or Copilot session searches its own project only (basicly-evpg0m1). This release is tested on Linux, WSL included. Windows and macOS are not tested.

### Fixed

- The tracker guidance now says that a Codex or Copilot session searches its own project only, and that through MCP only Claude Code gets every project. (basicly-evpg0m1)

- The guard now refuses a shell command that it cannot check to its end, for example one with very long variable values. Before, such a command could end the guard early, and an older agent version then ran the command without the refusal. (basicly-hfrw7av)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.81.2 - 2026-12-24

Delta: v0.81.1..v0.81.2

This release finds a record by its words and makes the tracker faster and quieter. `basicly tracker search WORDS` searches every project of the vault, open and closed, and shows the line that holds the words. In a Codex or Copilot session it searches its own project only (basicly-iyqyrru). On a very large vault a search for a common word can take more than a second. The first tracker command after an update is faster (basicly-cuefq3y), and two versions of basicly on one machine no longer build the record list again at each switch (basicly-nfws3ri). A slow push gives no false alarm (basicly-z9i1m87).

What you notice after the upgrade: `basicly hooks-check` now fails outside CI when a git hook is missing or is not the launcher of basicly (basicly-onchl0k). To repair a missing launcher, run `basicly hooks-build`. A clone stops when one of its git hooks calls Lefthook and basicly did not write that hook. There `basicly hooks-build` leaves the git hooks as they are, ends with exit code 1 and prints two commands. `basicly install` writes its other files first and then does the same. The command with `--back-up` moves your hooks to a backup folder, the one with `--keep` runs them before the checks. Run one of them. This can also stop a CI job that worked before: when the job runs `lefthook install` before `basicly install`, the install now ends with exit code 1, although all files are complete. Remove `lefthook install` from the job, because the basicly launcher starts Lefthook itself. Or run the printed `--back-up` command in the job before `basicly install`. The first tracker call after the upgrade builds the record list one time. This release is tested on Linux, WSL included. Windows and macOS are not tested.

### Added

- `basicly tracker search WORDS` finds records by any word that was written in them, in every project of the vault, open and closed. Each hit shows the line that holds the words. In a Codex or Copilot session the command searches its own project only. The MCP tool `tracker_search` searches every project for Claude Code, and its own project for every other client. The board API searches its own project. (basicly-iyqyrru)

### Fixed

- `basicly worktree create` and `basicly worktree cleanup` no longer replace the git hooks when another version of basicly installed the repository. They leave the hooks as they are and print both versions and the command that repairs the difference. (basicly-2htwyk1)

- The first tracker command after an update is faster: an update rebuilds the stored list only when it changes a file that builds that list. A whole rebuild takes less than half of the time and says so in one line, and a read after a write is a third faster. (basicly-cuefq3y)

- Two versions of basicly on one machine no longer slow each other down. Each version keeps its own stored record list, so a switch does not build it again. A list that no version used for three days is removed. The first call after this update builds the list once. (basicly-nfws3ri)

- `basicly hooks-check` now fails when a git hook is not the basicly launcher; in CI a clone that never had one passes with a note. When Lefthook replaced the launchers, `basicly hooks-build` changes nothing and prints two commands: `--back-up` moves those hooks away, `--keep` runs them before the checks. It no longer moves `.old` hooks that you wrote. (basicly-onchl0k)

- **A slow push gives no false alarm.** When git needs more time than a tracker write has, the write now says in one line that the push is not confirmed yet. After the next fetch, `ready`, `sync` and the session start say `not shared since HH:MM` with the number of entries, but only when the vault does not hold them (basicly-z9i1m87).

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.81.1 - 2026-12-23

Delta: v0.81.0..v0.81.1

This release repairs a commit that never ends. After `pre-commit install` ran in a repository that has the git hooks of basicly, `git commit` could hang, or fail each time (basicly-miqteh0). To repair such a repository, stop the commit with Ctrl-C, upgrade basicly and run `basicly install` there. When a saved hook is in the way, the install changes nothing and prints a complete `mv` command. Run that command, then run `basicly install` again. When the repository keeps its own checks in `.pre-commit-config.yaml`, the commit works again, but `basicly install` still ends with exit code 1 and names the migration to `lefthook.yml`. With this release you can run `pre-commit install` again without a hang. The checks can then run two times in one commit. With a shared vault, the first tracker command after a write is faster (basicly-bk49rb3). This release is tested on Linux, WSL included. Windows and macOS are not tested.

### Fixed

- With a shared vault, the first tracker command after a write is faster: the tracker now adds the changed records to its stored view, and it no longer builds a second view that nothing reads. Before, it built the whole view again from all vault events after each write and each share. (basicly-bk49rb3)

- `git commit` no longer hangs after `pre-commit install` renamed a git hook launcher of basicly to `<stage>.legacy`. Upgrade with `basicly install`. When a saved hook is in the way, the install names the command that moves it. With your own checks in `.pre-commit-config.yaml`, the hang is gone too, but the install still ends with exit code 1 and names the migration. (basicly-miqteh0)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.81.0 - 2026-12-23

Delta: v0.80.0..v0.81.0

Every user of a shared vault must upgrade. A comment, title or description can now hold a line separator that some pasted text brings, and an older version refuses to list a vault with such a text (basicly-i1scsvf). A tracker write that stops inside a line, for example on a full disk, no longer breaks later commands (basicly-bi81emt.15). The brief of an orchestrator session stays valid when a helper agent compacts its context (basicly-5uf77oa). The Overseer agent ends its session when the seat hook refuses it (basicly-0ude5d3). The refusal of `git stash` names the true reason (basicly-qs3sys4). This release is tested on Linux, WSL included. Windows and macOS are not tested.

Known fault, the repair is planned for v0.81.1: `git commit` can hang, or fail each time, after `pre-commit install` ran in a repository that has the git hooks of basicly (basicly-miqteh0). Stop the commit with Ctrl-C and open the folder that `git rev-parse --git-path hooks` prints. When `pre-commit.legacy` there holds the line `# basicly Lefthook launcher`, run `mv pre-commit.legacy pre-commit` in that folder. The checks of basicly then run again, and a hook that basicly saved before stays in `pre-commit.basicly-original`. Do not run `pre-commit install` there again before the repair is installed.

### Fixed

- The Overseer agent now ends its session when the seat hook refuses it. Before, its text told it to run `steer-it overseer check` itself. Only the person or the orchestrator runs that check. (basicly-0ude5d3)

- When a helper agent inside an orchestrator session compacts its context, the brief of the session now stays valid. Before, `orch decide`, `approve`, `send`, `report` and `start` refused until `orch brief` ran again. A compaction of the session itself still voids the brief. (basicly-5uf77oa)

- A tracker write that stops inside a line, for example on a full disk, no longer breaks later commands. The next write drops the incomplete line, keeps every complete event before it and says so. For a broken line that an older version left, `fsck` names the file, the line and the repair. (basicly-bi81emt.15)

- A comment, title or description with a line or paragraph separator, as some pasted text holds, is stored and read as one event. Before, vault mode lost the comment without an error and a ledger became unreadable. A vault queue line that cannot be read is kept and named. Upgrade every user of a shared vault: an older version refuses to list a vault with such a comment. (basicly-i1scsvf)

- The refusal of a `git stash` command now names the true reason: all worktrees of a repository share one list of stashes, so a pop can take the entry of another session, and a drop or a clear deletes entries. The guard refuses the same commands as before. (basicly-qs3sys4)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.80.0 - 2026-12-22

Delta: v0.79.0..v0.80.0

The tool guard now refuses more commands, in Claude Code, Codex and Copilot. It refuses a delete of a repository, a release, a tag or a branch through `gh api`; the owner runs such a delete outside an agent session (basicly-t7gbmh7). It refuses a whole local suite of `unittest`, `cargo`, `go`, `node` or `vitest`, a test in a loop, a third run of the same tests in one call, more than 4 workers, and artificial load. A whole `pytest` suite behind a Python option no longer passes. A call that only asks `pytest` for its help now passes, as does a changed test file that you name by its absolute path (basicly-wqju0f6). One `pytest` call may now name more than 5 test files, when each one is changed or is a test named exactly after a changed module. The guard reads the text of one call. It does not read a `curl` or GraphQL delete, and the same tests in many separate calls pass. A tracker write now pushes before it fetches, so it no longer warns about a failed push when the vault is reachable (basicly-p2eti4a.62939). A git command of the tracker that passes its deadline now gets 1 second to remove its own lock file (basicly-m0f2pfp). `basicly-tracker init` now changes nothing when the tool on PATH has a version that does not fit (basicly-p2eti4a.12189), and `--scope project` leaves your home folder alone (basicly-p2eti4a.41854). This release is tested on Linux, WSL included. Windows and macOS are not tested.

### Changed

- The `orchestration` skill now says that the person approves a diff, a file text or a change list only after an agent that did not write it finds no fault in it, and that a rename starts with a search of all files for the old name. (basicly-p2eti4a.99479)

### Fixed

- When a git command of the tracker passes its deadline, the tracker now asks git to stop and waits up to 1 second before it kills it. Git then removes its own lock file. Before, the kill could leave a lock in the vault clone that blocked every later sync. Native Windows still kills at once. A lock that is already there still waits for a person. (basicly-m0f2pfp)

- `basicly-tracker init` now checks the version of the `basicly-tracker` on PATH before it writes. When that version does not fit, it changes nothing in the repository. Before, it left a ledger and a commit hook that the older tool refuses. (basicly-p2eti4a.12189)

- `basicly-tracker init --scope project` no longer writes the tracker skill into the home folder. Before, it replaced an older personal `basicly-tracker` skill without a question, and stopped halfway when that skill was your own. A personal skill now stays as it is; `basicly-tracker init --user` still updates it. (basicly-p2eti4a.41854)

- A tracker write no longer warns about a failed push when the vault is reachable. It now pushes at once and fetches only when another clone wrote first; its events then stay saved and go with the next write. The fetch before each push used up the 3 seconds that a write waits. A push that fails for another reason still warns. (basicly-p2eti4a.62939)

- The guard that refuses `pgrep -f` with a plain pattern now says what `pgrep` does: it can list its own shell as a match. Before, the text said that `pgrep` kills that shell. The same commands are refused as before. (basicly-p2eti4a.66281)

- The local test guard now refuses what it let through: a whole suite behind a Python option such as `-X utf8`, a whole suite of `unittest`, `cargo`, `go`, `node` or `vitest`, more than 5 of their files when one is unchanged, a test in a loop, a third run of the same tests in one call, more than 4 workers, and artificial load. Any number of changed test files may run. (basicly-wqju0f6)

### Security

- The tool guard now refuses a delete of a repository, a release, a tag or a branch through `gh api`, in each spelling of the method, in Claude Code, Codex and Copilot. Before, it passed. A delete whose full target the command does not show is refused too. Reads and other deletes, for example of a label or a workflow run, pass. (basicly-t7gbmh7)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.79.0 - 2026-12-22

Delta: v0.78.0..v0.79.0

The orchestration texts now name the program STEER-IT and call its command `steer-it`. Before you upgrade a workspace with orchestration on, check that `steer-it overseer --help` works. Without that command, the seat hook checks nothing and the tool guard refuses every tool call, so the Overseer cannot work (basicly-p2eti4a.15162). A workspace with orchestration off needs nothing. The output style Tired Engineer and the skill `plain-english` ask for the style of ASD-STE100 and claim no conformance. The skill `release-process` now lets an "Ask first" list of the repository win over its own release rule (basicly-p2eti4a.32043). The README of `basicly-tracker` has a prompt again that a coding agent follows to install the tracker (basicly-9pyaygb.77740). Claude Code followed it to the end in a test repository on Linux. The Codex guard now refuses a tool call when the guard itself cannot start. It needs Codex 0.173.0 or later. After the upgrade, trust the changed hook in Codex with `/hooks`, because Codex does not run it before that (basicly-3yvfyog). This release is tested on Linux, WSL included. Windows and macOS are not tested.

### Added

- The README of `basicly-tracker` has a prompt again that you copy into a coding agent. The agent installs the tracker, sets the id prefix, lists the ready work and serves the page. (basicly-9pyaygb.77740)

### Changed

- The Overseer agent, the orchestrator agent, the `orchestration` skill and the lessons ruleset now name the program STEER-IT and call its command `steer-it`. Before you upgrade a workspace with orchestration on, check that `steer-it overseer --help` works: the seat hook and the tool guard of the Overseer need that command. (basicly-p2eti4a.15162)

- The output style Tired Engineer and the skill `plain-english` now ask for the style of ASD-STE100 and claim no conformance. The style asks for an update at each new part of long work. The skill `release-process` now says that an "Ask first" list of the repository wins over its rule that an agent may release. (basicly-p2eti4a.32043)

### Fixed

- The Codex guard now refuses a tool call when the guard itself cannot start, and names the remedy when `guard.py` is missing or `python3` is older than 3.14. Before, the call ran in Codex. Copilot now shows the same remedy. It needs Codex 0.173.0 or later. After the upgrade, trust the changed hook in Codex with `/hooks`. Tested with Codex 0.179.0 on Linux. (basicly-3yvfyog)

- The output style schema now says when `keep_coding_instructions` has an effect: only on the full Claude Code system prompt. Opus 5.6, Opus 5.5 and Fable 5.2 get the shorter prompt, where the value changes nothing. (basicly-p2eti4a.15162)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.78.0 - 2026-12-17

Delta: v0.77.2..v0.78.0

The tracker now says why it cannot sync. `claim` and `sync` print the error of git and name the lock file that blocks the vault clone, with its age. A write warns when the last sync failed or when a write waits longer than 5 minutes. A stale lock still blocks the sync until a person removes it (basicly-m0f2pfp). The agent guard now refuses a start of `powershell.exe`, `pwsh.exe` or `cmd.exe` from WSL with a bypassed execution policy, an encoded command, a hidden window or a script file. A setting refuses every start; it is off by default. The guard has five known gaps. Arguments held in a shell variable pass. `cmd.exe /c` with a nested `powershell` that names a script without `-File` passes. A program that starts the `.exe` by itself passes. Text after a nested quote can be refused. `bash -n` on a file that holds such a start is refused (basicly-m35p16z). This release is tested on Linux, WSL included. Windows and macOS are not tested.

### Added

- The agent guard now refuses a start of `powershell.exe`, `pwsh.exe` or `cmd.exe` from WSL with a bypassed execution policy, an encoded command, a hidden window or a script file, because a virus scanner reads it as malware. Set `refuse_every_start = true` under `[hooks.windows-programs]` to refuse every start. Native Windows: not affected, not tested. (basicly-m35p16z)

### Fixed

- When the tracker cannot sync with its vault, it now says why. `claim` and `sync` print the error of git, and the lock file that blocks the vault clone with its age. Each write warns when the last sync failed or when a write waits longer than 5 minutes. Before, `comment` reported success and said nothing. (basicly-m0f2pfp)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.77.2 - 2026-12-17

Delta: v0.77.1..v0.77.2

In Claude Code, in a repository with a tracker, the agent now sees the command that claims its record at the first edit of a session. Before, it learned of a missing claim only at the commit. The notice comes once in a session. For every agent, the refusal of an unclaimed record is shorter. The commit hook refuses the same cases as before (basicly-693m1du).

### Changed

- In Claude Code, in a repository with a tracker, the first edit of a session now shows the claim command once, so the agent can claim its record before the commit. For every agent, the refusal of an unclaimed record is shorter. The commit hook refuses the same cases as before. (basicly-693m1du)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.77.1 - 2026-12-17

Delta: v0.77.0..v0.77.1

The Stop hook now asks an agent to check the task again when it changed files after a review. Before, a fix for a review finding could break behavior that the task asks for, and nothing looked at it. Now the next Stop asks the agent to run each acceptance criterion on the changed code and to name each one that it could not check. The check does not see a change that a shell command makes (basicly-lczl8kq). The hook also asks for no review when the agent wrote only scratch files, agent memory or the ledger. `basicly install` no longer sets a prompt cache lifetime, so Claude Code chooses it for your billing. An upgrade keeps a value that is already there (basicly-p2eti4a.90541). For a person who keeps consumers of basicly: `basicly consumer-proof --shard K/N` runs one part of a proof, so the parts can run at the same time (basicly-p2eti4a.63828).

### Added

- **`basicly verify --ci --shard K/N --shard-check NAME` lets a check split its own work.** The named check runs in every shard and gets `--shard K/N` added to its command. `basicly consumer-proof --shard K/N` runs one part of a consumer, so a release proof can use parallel runners (basicly-p2eti4a.63828).

### Changed

- **`basicly consumer-proof` prints how long each step took.** At its end it prints one `time:` line for each consumer and for each command, so a slow release proof shows which command is slow (basicly-p2eti4a.63828).

- **`basicly install` sets no prompt cache lifetime.** Claude Code now chooses it for your billing. An upgrade keeps `promptCacheTtl` and `subagentPromptCacheTtl` that are there; remove both lines to get the new behavior. For long sessions on an API key, add `"promptCacheTtl": "1h"` to `.claude/settings.json` (basicly-p2eti4a.90541).

### Fixed

- **A change after a review is checked against the task again.** When an agent edits files after a reviewer agent started, the next Stop asks it to run every acceptance criterion on the changed code, and asks again only after a new edit. Scratch files, the ledger and agent memory no longer count as an edit, also for the first request for a review (basicly-lczl8kq).

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.77.0 - 2026-12-16

Delta: v0.76.0..v0.77.0

A small task in a repository with a tracker costs less. Two commands now carry it: `start` makes and claims the task, and `finish` records the result of the check, closes the task and prints the commit. In six measured runs of one small delivery the mean fell from 61 to 33 seconds and from 0.424 to 0.311 USD, and all six runs were accepted (basicly-xwf7p9p). Two hooks interrupt less. The Stop hook asks for a lesson after three refusals and no longer after one (basicly-p2eti4a.76570). The pipe guard lets a cut file list stand before another list (basicly-p2eti4a.99563). A refused claim now names the missing `git add` step (basicly-s0qwaoz). In a ledger with 3,000 records `basicly session start` took 9 seconds instead of 40 and prints one count for kept items (basicly-p2eti4a.23527). After an update, replace an older personal copy of the tracker skill, because its text still teaches the longer commands.

### Added

- A task that you deliver now needs two tracker commands. `start` files and claims the task. `finish` takes what your check printed, records the evidence, closes the task and prints the commit subject. The commit refusals and `basicly tracker --help` name the `start` command. (basicly-xwf7p9p)

### Changed

- `basicly session start` prints one count for the items that its cleanup keeps and no longer one line for each. It still prints each failed step and each removal. It also loads the tracker kit once, not once for each record, so it starts several times faster in a large ledger. (basicly-p2eti4a.23527)

- The Stop hook asks for the skill correct or session-finish after three refusals or after the same command failed twice. One or two refusals ask for nothing. (basicly-p2eti4a.76570)

- The pipe-status guard lets a pipeline that only lists or reads files end in `head` or another filter before `&&` when each command after it also only lists. Every other use stays refused, and the refusal names the ways out. (basicly-p2eti4a.99563)

### Fixed

- A commit refused for a missing claim now leads to a commit in one step: the refusal says when the claim is only not staged and prints `git add`, and else prints the claim and the `git add` command together. (basicly-s0qwaoz)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.76.0 - 2026-12-16

Delta: v0.75.0..v0.76.0

Two changes save time and usage. First, work that stops for a usage window now goes on by itself: the pacing kit tells the agent to save its state and to plan one resume at the reset. `basicly-pace resume --host claude` prints the time, and `--wait` waits until the reset passed. Claude Code uses a job in the open session, Codex runs the command that waits. A closed session is not covered (basicly-ag9h1uo). Second, the rules `Done` and `Work` ask for a record, a branch, a commit and a pull request only when the task asks to deliver. In a trial a small change then cost 33 to 48 percent less; fewer of these runs left a test file, 2 of 8 against 6 of 8 (basicly-4gtwwsw.79597). The session start hook prints nothing in a repository without a tracker record (basicly-t685rkh). After an update, run `basicly-pace init --host claude` (or `codex`) again to get the new hook text.

### Added

- **Held work goes on by itself after the usage reset.** At `hold` or `finish` the pacing kit tells the agent to plan one resume, with the exact time. `basicly-pace resume --host claude` prints it, and `--wait` waits until the reset passed. A closed session is not covered. (basicly-ag9h1uo)

### Changed

- **A task that asks only for a change no longer triggers the whole delivery.** The rules "Done" and "Work" ask for a record, a branch, a commit and a pull request only when the task asks to deliver. In a trial of 16 runs this cut the cost of a small change by 33 to 48 percent. (basicly-4gtwwsw.79597)

- The install commands of the pacing kit name a release, as those of the tracker and the board do. Each release moves them. (basicly-llzdpx9)

- **The session start hook prints nothing in a repository that holds no tracker record.** Agents no longer look for tracker work that does not exist. (basicly-t685rkh)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.75.0 - 2026-12-16

Delta: v0.74.11..v0.75.0

This release adds the pacing kit `basicly-pace`, which works with and without basicly. It shows how fast each usage window of Claude Code and Codex fills, and gives one advice: `start`, `hold` or `finish` (basicly-wcn7duo). `basicly-pace init --host claude` (or `codex`) sets it up for one user: it shows each change first, keeps your own status line, and adds a hook that tells the agent about a new advice (basicly-txzjet8, basicly-abbxjdr). `uninstall --host` leaves the settings file byte for byte as it was. Your own limits go into one file (basicly-20gxdmo). To get it without basicly, run `uv tool install 'git+https://github.com/niksavis/basicly@v0.75.0#subdirectory=packages/basicly-pace'`. `basicly install` puts the kit into `.basicly/core/kit/pace`; there the command is `python3 .basicly/core/kit/pace/cli.py init --host claude`. The Windows commands are not tested on a real Windows host. For maintainers, `basicly release` now makes the tag only when a consumer proof passed on the same files (basicly-ezukks5).

### Added

- `basicly-pace` reads its limits from one TOML file per user, `~/.config/basicly/pace.toml`, or the file that `BASICLY_PACE_CONFIG` names. `basicly-pace settings` prints the values in use. A wrong value is refused by name and gives no advice. (basicly-20gxdmo)

- `basicly-pace init --host claude` (or `codex`) sets up the pacing kit for one user: the hook, the recording status line around your own, and the skill. It shows each change first. `uninstall --host` leaves the settings file byte for byte as it was. (basicly-abbxjdr)

- `basicly-pace hook --host claude` (or `codex`) gives the agent one line when the advice changes, and one when a weekly window reaches the guard. Else it prints nothing. It never blocks the work. (basicly-txzjet8)

- **The new `basicly-pace` kit shows how fast each usage window fills.** It prints the used percent, the burn, the percent at the reset and one advice per host: `start`, `hold` or `finish`. It reads Claude Code and Codex numbers on this machine and prints `unknown` when a reading is missing. Run it with `uvx`; it needs no basicly (basicly-wcn7duo).

### Changed

- The skill and the always-on text of `basicly-pace` say what an agent does at each advice: take the next task, start nothing new, or save the work and stop. (basicly-1d2vf06)

- `basicly release` refuses to tag a merged release while no green `consumer-proof.yml` run tested the same files as HEAD, or while gh cannot read the runs. A repository without that workflow sees no change. (basicly-ezukks5)

### Fixed

- `basicly consumer-proof` can prove a version that is not published yet: a consumer command that fetches its pinned basicly wheel gets the wheel under proof. Before, it got a 404 or the old published wheel. (basicly-ezukks5)

- `basicly-pace` on a Python older than 3.14 ends with one line that names the command that works, and not with a traceback. (basicly-llzdpx9)

- `orch-statusline-tap` stores a used percent above 100 as 100. Before, it dropped the reading, so `orch pace` could not see a used-up window. (basicly-wcn7duo)

- `basicly-pace` says `hold` and not `finish` when the projection passes the target but the limit is not near. `finish` comes from the used percent, or when the limit is at most 15 minutes away at the current burn. (basicly-yusafkh)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.74.11 - 2026-12-16

Delta: v0.74.10..v0.74.11

This patch release keeps AI tools out of your commit authorship, as a default that you can change. The commit-message hook and CI refuse a co-author line or a `Generated with` line that names an AI tool, and the instruction files carry the same rule (basicly-kjnftjz). To turn off both, set `enabled = false` under `[hooks.ai-credit]` in `basicly.toml` and run `basicly install`. The install also writes an empty `attribution` into `.claude/settings.json`; to turn the attribution of Claude Code on, set your own `attribution` there (basicly-05c7nir). A session now starts a shipped agent at the first try, because each agent file for Claude Code names the model alias of its tier (basicly-p2eti4a.94436). The generated tracker bootstrap passes `ruff format` again (basicly-au6kc6m), and the consumer proof runs the pre-commit hook of the consumer (basicly-a3y5xk4). Run `basicly install` to get the changes.

### Added

- **`basicly install` turns off the AI attribution of Claude Code by default.** It writes `attribution` with empty texts and no session link to `.claude/settings.json`. An `attribution` that you set stays, and `includeCoAuthoredBy: true` stays in force. To turn the attribution on, set one of them in that file. (basicly-05c7nir)

- **basicly refuses a line that credits an AI tool as author.** The commit-message hook names each co-author or `Generated with` line for Claude, Anthropic, Codex, OpenAI or Copilot to remove. CI checks new commits and the pull request text too. A human co-author passes. The instruction files carry the rule. To turn off both, set `enabled = false` under `[hooks.ai-credit]` in `basicly.toml`. (basicly-kjnftjz)

### Fixed

- **`basicly consumer-proof --throwaway-vault` runs the consumer's own pre-commit hook** on the staged install before the CI commands, as a real install commit does. A tracker hook sees an empty local vault, never the real one. A hook that fails also fails the proof. (basicly-a3y5xk4)

- **The generated `.basicly/tracker-bootstrap.py` passes `ruff format` again.** With v0.74.10 the longer version made the install write a layout that `ruff format --check` refuses, so an install commit could fail in a repository that checks that file. Run `basicly install`. (basicly-au6kc6m)

- **A first call of a shipped agent is no longer refused in Claude Code.** Each generated file in `.claude/agents` now names the model alias of its tier, such as `model: opus`, so the call needs no model. A call that names a model keeps it. `orchestrator` and `overseer` name no model, because a person starts them. Run `basicly install` to update the agents. (basicly-p2eti4a.94436)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.74.10 - 2026-12-16

Delta: v0.74.9..v0.74.10

This patch release shortens the descriptions of 15 skills and 6 agents, so that a session in a consumer repository starts with about 900 fewer tokens (basicly-3ui37co). The skill and agent bodies are unchanged and still load on demand. Run `basicly install` to update the skills and agents.

### Changed

- A session starts with about 900 fewer tokens in a consumer repository: the descriptions of 15 skills now have at most 150 characters and of 6 agents at most 200. The skill and agent bodies are unchanged and still load on demand. (basicly-3ui37co)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.74.9 - 2026-12-15

Delta: v0.74.8..v0.74.9

This patch release makes the end-of-session check name the reviewer model, so that the suggested review starts at the first try (basicly-zmdyktb). The reviewer now sizes its work by the change and was 31 percent cheaper on 3 paired replays, with the same known defects found (basicly-q3bbvu1). CI and the release checks run on Linux only (basicly-20ogpkg). Run `basicly install` to update the hooks and agents.

### Changed

- CI and the release checks run on Linux only for now. The macOS and Windows installs stay, but no workflow tests them before a release, and the release notes say that macOS is not declared. (basicly-20ogpkg)

- The `reviewer` agent sizes its work by the change: 12 tool calls up to 200 lines, 20 up to 500, 40 above; a `security` or full review has no limit. It was 31 percent cheaper on 3 paired replays, with the same known defects found. It rated two known defects minor and passed where the old review failed. It preloads only `falsify-first`. (basicly-q3bbvu1)

### Fixed

- The Claude Code Stop hook that asks for the reviewer agent now names the model the tier hook wants, such as `model "opus"`, so the first reviewer call is no longer refused. Without a model map it names no model, as before. A broken tier kit keeps the reminder and prints one line that names the fault. (basicly-zmdyktb)

### Platform checks

- macOS not declared in .github/workflows/compatibility.yml

## v0.74.8 - 2026-12-14

Delta: v0.74.7..v0.74.8

This patch release makes the Claude Code guard hook for Edit, Write and NotebookEdit block the tool call when it cannot run, as the main guard hook already does. Run `basicly install` to update `.claude/settings.json`.

### Fixed

- The Claude Code guard hook for Edit, Write and NotebookEdit now blocks the tool call when it cannot run (no Python, a missing guard.py or a crash), like the main guard hook. Before, Claude Code let the edit go ahead. Run `basicly install` to update `.claude/settings.json`. (basicly-k5ary5v)

### Platform checks

- macOS passed on the older commit 9e020277e8a3, not on the release commit 078e9d961439 (<https://github.com/niksavis/basicly/actions/runs/49375921186>)

## v0.74.7 - 2026-12-14

Delta: v0.74.6..v0.74.7

This patch release points Claude Code sessions at the right skill and agent with one-line hints and one end-of-session check, adds a rule against writing private facts about a person, and makes two refusals name their fix.

### Added

- Claude Code hooks now point an agent at the right skill or agent: one-line hints for test-discipline and root-cause, and one Stop block per session that asks for the reviewer agent, validate-as-consumer, and correct or session-finish after a refused or repeated failing command. (basicly-ptohg9o)

### Changed

- **AGENTS.md gains a rule against private facts about a person.** The Never list now forbids writing who employs someone, their clients, which account, plan or company pays for a tool, or any personal detail, and asks to name a tool by its vendor only (basicly-c5a0tde).

### Fixed

- **The session start names a broken tracker setting.** When `.basicly-tracker.toml` lacks a setting, the SessionStart hook prints the missing setting and its form, not only `ConfigError` (basicly-4vrza48).

- `tracker review` now names an angle-bracket word in a criterion and says to put it in backticks, in place of the misleading 'has no criterion text'. (basicly-8ge9nis)

### Platform checks

- macOS passed on the older commit 66aa704fc404, not on the release commit bc0a643ee53c (<https://github.com/niksavis/basicly/actions/runs/49147409140>)

## v0.74.6 - 2026-12-13

Delta: v0.74.5..v0.74.6

This patch release refuses private facts in commits with no setup and admits the committer on a root LICENSE copyright line.

### Added

- **The commit scan refuses private facts with no setup.** `internal-info-scan` now ships a phrase list for wording that says which employer or company pays for a tool, checks commit messages as well as staged lines, and finds the local `[[privacy.denied]]` list of the main checkout from a lane. The reviewer agent gains a `privacy` lens (basicly-c5a0tde).

### Fixed

- **identity-guard admits the committer on a root LICENSE copyright line.** A line `Copyright (c) YEAR NAME` in a root `LICENSE`, `LICENSE.md`, `LICENSE.txt` or `COPYING` may name your git user.name or basicly.holder; the name anywhere else stays refused (basicly-jc4plzs).

### Platform checks

- macOS passed on the older commit 7a82612d385b, not on the release commit 790c1b80a3da (<https://github.com/niksavis/basicly/actions/runs/49143518759>)

## v0.74.5 - 2026-12-13

Delta: v0.74.4..v0.74.5

This patch release makes the served board answer page reads at once after a vault move or a board write.

### Changed

- **The served board answers page reads at once after a vault move.** `basicly tracker serve` builds each view in a background thread, fetches every 25 s and serves the page reads from the last built view, so a head move or a board write no longer makes a read wait for a rebuild (basicly-r6k9x0s).

### Platform checks

- macOS passed on the older commit 660981146bf8, not on the release commit 3b6d6e966ba0 (<https://github.com/niksavis/basicly/actions/runs/49124625950>)

## v0.74.4 - 2026-12-13

Delta: v0.74.3..v0.74.4

This patch release lets the local test guard run the tests a change needs.

- **The local test guard admits the tests a change needs.** It runs a test file a held record plans in review, and up to 5 test files named after a changed module or importing it, also beside changed files in one run. A run with no file, a folder or an unrelated unchanged file is still refused (basicly-4gtwwsw.38909).

### Changed

- **The local test guard admits the tests a change needs.** It runs a test file a held record plans in review, and up to 5 test files named after a changed module or importing it, also beside changed files in one run. A run with no file, a folder or an unrelated unchanged file is still refused (basicly-4gtwwsw.38909).

### Platform checks

- macOS passed on the older commit 731dce7e797b, not on the release commit 1fb6b209bced (<https://github.com/niksavis/basicly/actions/runs/49115679901>)

## v0.74.3 - 2026-12-13

Delta: v0.74.2..v0.74.3

This patch release makes the all-projects tracker read faster and stops confirm from refusing real test output.

- **Faster all-projects read.** `basicly tracker list --json --all-projects` folds the vault events once and ranks each project with its own template. The output is the same, and a 4,000-record vault read went from about 6 s to about 3.7 s (basicly-1tvn88k).
- **Confirm accepts real output that names pending.** `confirm` ignores JSON keys and search match lines with a path when it looks for a not-run result, so real output that holds the word pending is accepted (basicly-x31rtw1).

### Changed

- **Faster all-projects read.** `basicly tracker list --json --all-projects` folds the vault events once and ranks each project with its own template, instead of refolding every event once per project. The output is the same; on a 4,000-record vault the read went from about 6 s to about 3.7 s (basicly-1tvn88k).

### Fixed

- **Confirm accepts real output that names pending.** Kit `confirm` no longer refuses a result as not run when the word sits in a JSON key or in a match line that starts with a path and a line number. A placeholder such as `pending`, `will run after landing` or `10:15: not run` is still refused (basicly-x31rtw1).

### Platform checks

- macOS passed on the older commit a27071176712, not on the release commit fb23bde57843 (<https://github.com/niksavis/basicly/actions/runs/49109143553>)

## v0.74.2 - 2026-12-13

Delta: v0.74.1..v0.74.2

This patch release lets the engine share queued tracker writes.

- **Share queued tracker writes from the engine.** `basicly tracker sync --urgent` shares this clone's queued vault writes, then fetches. It reads the vault from `.basicly-tracker.toml` (basicly-gztrzkb).

### Fixed

- **Share queued tracker writes from the engine.** `basicly tracker sync --urgent` shares this clone's queued vault writes, retrying until `--deadline`, then fetches. It reads the vault from `.basicly-tracker.toml`, so no session needs the kit form with `--vault` (basicly-gztrzkb).

### Platform checks

- macOS passed on the older commit 4039edd87954, not on the release commit 7a5c97fc7032 (<https://github.com/niksavis/basicly/actions/runs/49101639984>)

## v0.74.1 - 2026-12-13

Delta: v0.74.0..v0.74.1

This patch release fixes two tracker writes: a link added again after its removal is written again, and a record the engine creates always carries a type.

- **A link added again is written again.** In the tracker kit, `dep` after an `undep` of the same link now writes the link again (basicly-dsnt771).
- **Engine-created records carry a type.** `basicly tracker write -- create` records the `feature` type when no `--type` is given, and refuses a type outside the declared set (basicly-v40zwlg).

### Fixed

- **A link added again is written again.** In the tracker kit, `dep` after an `undep` of the same link wrote no event and left the link missing. A link and its retraction now get a fresh event generation, like a status or a field, so `dep`, `undep`, `dep` holds the link again (basicly-dsnt771).

- **Engine-created records carry a type.** `basicly tracker write -- create`, with or without `--parent`, records `issue_type` `feature` when no `--type` is given, so it owes the same review as before, and refuses a type outside the declared set with the list of types. Records the engine creates no longer slip past the parent-type rule untyped (basicly-v40zwlg).

### Platform checks

- macOS passed on the older commit 8b91f8bd8024, not on the release commit ebb9cc22eb47 (<https://github.com/niksavis/basicly/actions/runs/49017029954>)

## v0.74.0 - 2026-12-12

Delta: v0.73.2..v0.74.0

This minor release adds a tracker kit command that moves a record to another parent, and makes the generated-file guard read only header markers.

- **Move a record to another parent.** The kit `reparent RECORD NEW-PARENT` removes the old parent link and adds the new one in one write. A record whose dotted id names its parent stays where it is. The move writes its link events at a fresh generation, so a kit that predates event generations cannot read them; update every machine that shares the vault (basicly-92d823k).
- **Header-only guard.** The guard against hand edits of generated files counts the marker only where a header comment line starts, in the first 30 lines. A file that only quotes the words is no longer refused, and agent files with the marker at line 16 are now protected (basicly-97p7m0m).

### Added

- **Move a record to another parent.** The tracker kit has a `reparent RECORD NEW-PARENT` command. It retracts the old parent link and adds the new one in one write. It refuses a record with no parent, a record whose dotted id names its parent, and a parent its type may not sit under (basicly-92d823k).

### Fixed

- **Generated-file guard reads only header markers.** The guard that refuses edits of generated files counts the marker only where a header comment line starts (`<!--`, `#` or `//`, after a byte order mark or spaces), in the first 30 lines. A file that only quotes the words is no longer refused, and agent files with the marker at line 16 are now protected (basicly-97p7m0m).

### Platform checks

- macOS passed on the older commit ab2f86e51ec2, not on the release commit 8aa910d0d6ab (<https://github.com/niksavis/basicly/actions/runs/49009957702>)

## v0.73.2 - 2026-12-12

Delta: v0.73.1..v0.73.2

This patch release makes a session give back its claims when it hands over, and makes a tracker search that finds nothing fail.

- **Handover gives back the claim.** `basicly cleanup --end` refuses while the session still holds an open record that carries its handover note, and names the plain `unassign` command. The session-finish steps give the claim back before the cleanup (basicly-o8p1zko).
- **Empty search fails.** `basicly tracker list --query` exits 1 when no record matches and still prints the empty result. The kit `list` keeps exit 0 (basicly-u39wohn).

### Changed

- **`basicly tracker list --query` exits 1 when no record matches.** It still prints the empty result. A script can now test the exit code. Without `--query` an empty list exits 0, and the kit `list` still exits 0 (basicly-u39wohn).

### Fixed

- **Handover releases its claim.** `basicly cleanup --end` refuses while the session still holds an open record that carries its session handover note, and names the plain `unassign` command. The session-finish steps now write the note, give the claim back, then clean up, so the next session needs no take-over (basicly-o8p1zko).

### Platform checks

- macOS passed on the older commit a7e71b215fe5, not on the release commit 40b70e818902 (<https://github.com/niksavis/basicly/actions/runs/48990424504>)

## v0.73.1 - 2026-12-12

Delta: v0.73.0..v0.73.1

This patch release fixes two input problems of the `north-star` align script.

- **Goal record from the engine.** `align.py` refuses the short output of `basicly tracker show --json` with exit 2 and names the command that prints the whole goal record. The skill names `basicly tracker show GOAL-ID` beside the kit command (basicly-utv3kgc).
- **Goal areas.** One repository can now have more than one goal line, each with its own anchor epic. `align.py` reads its ready set once and counts a record for its nearest anchor (basicly-w113jia).

### Fixed

- **North-star goal input.** `align.py` now refuses the short output of `basicly tracker show --json` with exit 2 and names the command that prints the whole goal record. The skill names `basicly tracker show GOAL-ID` beside the kit command (basicly-utv3kgc).

- **North-star goal areas.** A goal record can now give one repository more than one goal line, each with its own anchor epic. `align.py` reads the ready set of that repository once, counts a record for its nearest anchor, and refuses an anchor on two lines or a repository given twice to `--ready` (basicly-w113jia).

### Platform checks

- macOS passed on the older commit e08df3959663, not on the release commit c0e3a904b015 (<https://github.com/niksavis/basicly/actions/runs/48982946419>)

## v0.73.0 - 2026-12-12

Delta: v0.72.0..v0.73.0

This minor release adds the `north-star` skill, removes the multi-lane supervisor that v0.72.0 deprecated, and makes `basicly build` refuse an engine that differs from the installed catalog.

- **North-star skill.** A new skill keeps one standing goal in one tracker record and ends each run with one decision package. Its `align.py` script exits 1 when a ready record serves no anchor epic of the goal (basicly-k2nthbk).
- **Supervisor removed.** `basicly loop supervise` and `basicly loop stop` exit 2 as unknown commands. Run `basicly loop run <id>` for each record and watch with `basicly loop session` (basicly-sjds6xd). `basicly usage lane-split` is removed with the lane logs it read (basicly-oevyl3b).
- **Retired config keys.** `[runner] lane_log_sessions` and `[runner] lane_token_ceiling` now print a warning in `basicly loop preflight`. The next release refuses them, so remove them from `basicly.toml` (basicly-sjds6xd).
- **Build version check.** `basicly build` writes nothing and exits 1 when the engine version differs from the version that installed the core catalog (basicly-6iss73v).
- **Release checks.** `basicly release-checks` stores whether the live-ledger tests ran or were skipped (basicly-9kyzdk6).
- **Push-time checks in this repository.** The pre-push hook runs the docs-index rule (basicly-wcam7oc) and six repository invariants as a script (basicly-01px61s).

### Added

- **New `north-star` skill.** It keeps one standing goal in one tracker record, refines it, derives the backlog, and ends with one decision package. `scripts/align.py` exits 1 when a ready record serves no anchor epic of the goal or an anchor has no ready work (basicly-k2nthbk).

### Changed

- `basicly release-checks` stores the lines it printed, including whether the live-ledger tests ran or were skipped, in the result file for the head, and the release procedure asks the cut session to quote that line in the release record (basicly-9kyzdk6).

### Removed

- `basicly usage lane-split` is removed with its module. It read lane transcripts that nothing writes since `loop supervise` went (basicly-oevyl3b).

- `basicly loop supervise` and `basicly loop stop` are removed and exit 2 as unknown commands; run `basicly loop run <id>` for each record and watch with `basicly loop session`. The lane token ceiling and lane logs went with them: `[runner] lane_log_sessions` and `lane_token_ceiling` now warn and are refused next release. `loop session --json` drops `holder` and `supervised`. (basicly-sjds6xd)

### Fixed

- `basicly build` writes nothing and exits 1 when the engine version differs from the version that installed the core catalog. It names the pinned `uvx --from <wheel> basicly build` command and `basicly install`, instead of stamping the new version and leaving `basicly check` to fail (basicly-6iss73v).

### Platform checks

- macOS passed on the older commit aea69c4091fa, not on the release commit db4f7bc6e341 (<https://github.com/niksavis/basicly/actions/runs/48856012684>)

## v0.72.0 - 2026-12-11

Delta: v0.71.3..v0.72.0

This minor release deprecates the multi-lane supervisor and lets a repository run chosen checks at push time. It also fixes the ready list and three tracker messages.

- **Supervisor deprecated.** `basicly loop supervise` prints a warning that names the replacement, `basicly loop run <id>` for each record (basicly-gtb19bg.30.2). `basicly loop stop` is deprecated with it and has no replacement (basicly-h542nau). Both still work and are removed in a later release.
- **Checks at push time.** A verify check with `push = true` in `basicly.toml` runs in the pre-push hook after the fast checks. This repository sets it on `noqa-debt` and `module-size` (basicly-q4imz9d).
- **Overseer records.** An overseer record can close as cancelled without an after-measurement when its description has a `## Cancelled` section (basicly-ppsouma).
- **Fixes.** A record with status `blocked` no longer shows in `basicly tracker ready` (basicly-4jfd85d). Three error messages and one help line no longer name the retired `br` command (basicly-vkh0.42.14).

### Added

- A verify check can carry `push = true` in `basicly.toml`. The pre-push hook then runs it after the fast checks; a repository with no such check prints nothing extra. This repository sets it on `noqa-debt` and `module-size`. (basicly-q4imz9d)

### Changed

- `basicly loop supervise` is deprecated. It prints a warning on stderr that names the replacement, `basicly loop run <id>` for each record, and it is removed in a later release. (basicly-gtb19bg.30.2)

- `basicly loop stop` is deprecated with `basicly loop supervise`. It still stops a running supervisor, prints a warning on stderr that no replacement is planned, and is removed in a later release. (basicly-h542nau)

- An overseer record can be closed as cancelled without an after-measurement when its description has a `## Cancelled` section with who decided, the UTC time, the record id and the sentence `No change was built.`. A completed close still needs the measurement. (basicly-ppsouma)

### Fixed

- A record with status `blocked` no longer shows in `basicly tracker ready`, so a session that takes the top of the ready list does not start it. `basicly tracker blocked` and the board still list it. (basicly-4jfd85d)

- Three error messages and one help line no longer name `br`, the retired tracker command. The help test now matches the name as a whole word. (basicly-vkh0.42.14)

### Platform checks

- macOS passed on the older commit bc91e4289130, not on the release commit 07830d9c2dbe (<https://github.com/niksavis/basicly/actions/runs/48842241347>)

## v0.71.3 - 2026-12-11

Delta: v0.71.2..v0.71.3

This patch release moves the Overseer seat guidance to steerly and makes lanes harder to lose. Session start now names the next task to take, and several reports are clearer.

- **Steerly seat.** The orchestration skill and the overseer and orchestrator agents name the steerly seat commands, such as `steerly overseer check` and `steerly seat release --handover` (basicly-9zx1q7a).
- **Next task at session start.** Session start in Claude Code and Codex names the first ready task that nobody holds, with the command that claims it (basicly-gtb19bg.32687).
- **Lanes keep their owner.** `orch start` gives each worker its name as `BASICLY_TRACKER_SESSION`, so a restarted worker owns its own lanes (basicly-m7o7mp4). `basicly worktree create` locks each lane against a plain `git worktree remove` (basicly-zpempu8).
- **Clearer reports.** `basicly worktree prune` reports removed lanes correctly when the removal log write fails (basicly-158ks3x, basicly-waku334). `fsck --vault` names the `fetch --vault` command on a machine without the vault (basicly-bi81emt.18). A ledger with unreadable lines prints one `fsck` command you can run (basicly-7ui8b7z). A verify check that cannot start shows the `uv run` form (basicly-1xkwn5d). The tracker and board clean up their own old unpacked copies (basicly-vajr9uo.1).

### Added

- Session start in Claude Code and Codex now names the first ready task that nobody holds, with the command that claims it and the commit subject form. (basicly-gtb19bg.32687)

### Changed

- The orchestration skill names the steerly seat commands: `steerly overseer check`, `steerly overseer sleep`, `steerly seat release --handover`, `steerly seat stop --request` and the `steerly overseer hook` and `guard`. The Overseer seat now lives in the steerly state folder, so `steerly status` shows it. (basicly-9zx1q7a)

- `orch start` gives a worker its name as `BASICLY_TRACKER_SESSION`, so a new session under the same worker name owns that worker's lanes. It refuses a worker name outside `[A-Za-z0-9][A-Za-z0-9._-]{0,127}`, and a printed start line begins with `env BASICLY_TRACKER_SESSION=NAME`. (basicly-m7o7mp4)

- The single-file tracker and board now remove their own old unpacked copies from `basicly-kits` in your cache folder when they unpack a new version. A copy used in the last 24 hours stays. (basicly-vajr9uo.1)

- `basicly worktree create` now locks each lane (needs git 2.33), so a plain `git worktree remove` refuses it. `worktree cleanup` and the prune commands lift only the lock that basicly set. To remove a lane by hand, run `git worktree unlock PATH`, then `git worktree remove PATH`. (basicly-zpempu8)

### Fixed

- `basicly worktree prune` no longer stops without printing its results when the removal log write for a stale session fails. It names the session and branch so you can add the log entry by hand, and exits 1. (basicly-158ks3x)

- When a `basicly verify` check cannot start its command and the repository has a `.venv`, the failure now shows the same command with `uv run` in front. (basicly-1xkwn5d)

- The error for a ledger with unreadable lines now prints one `fsck` command you can run: with your configured vault address, or with the local ledger folder when no vault is configured. (basicly-7ui8b7z)

- `fsck --vault` on a machine with no copy of that vault now says so and prints the `fetch --vault` command to run, instead of a Python trace that blamed a missing git. (basicly-bi81emt.18)

- `basicly worktree prune` no longer says a removed lane failed when only the removal log write fails. It reads removed, names the lane, head commit and bundle so you can add the log entry by hand, and prune still exits 1. (basicly-waku334)

### Platform checks

- macOS passed on the older commit 271907109a5a, not on the release commit c105957cb99b (<https://github.com/niksavis/basicly/actions/runs/48809428451>)

## v0.71.2 - 2026-12-11

Delta: v0.71.1..v0.71.2

This patch release makes installed markdown pass more markdownlint rules and makes stale install pins visible. It also makes two diagnostics more specific.

- **Markdown that lints.** Installed agents, output styles, `CLAUDE.md` and skill references pass MD041 and MD033 (basicly-fmgwtwi). `basicly install` and `basicly check` list the generated paths that your markdownlint config does not ignore, so MD013 does not fail on them without notice (basicly-oqfllj4).
- **Stale pins fail a check.** The `install-pins` check fails when an install pin names an older release than the newest published one, and names the fix (basicly-k87ko14).
- **Clearer diagnostics.** The vault commit hook names why it could not reach the vault (basicly-4c39ln0), and `similarity_scan.py --stored` writes a scan in its stored form (basicly-wraz1z7).

### Changed

- When the vault commit hook cannot reach the vault, its reply now has an `unreached` field that names the error, such as a git timeout or a folder that another process holds. Before, it said only `reached: false`. (basicly-4c39ln0)

### Fixed

- Installed markdown now passes markdownlint MD041 and MD033 under default rules: agents, the output style, `CLAUDE.md` and skill references start with a heading, and placeholders are in backticks. MD013 is still open (basicly-oqfllj4). (basicly-fmgwtwi)

- The `install-pins` check now fails when the newest release is published and an install pin still names an older one, and it names the pin files and the `basicly release-pins` command. It runs after each release and once a day. (basicly-k87ko14)

- `basicly install` and `basicly check` now list the generated paths that your own markdownlint config does not ignore, so MD013 (line length) does not fail on them without notice. basicly does not edit your config. (basicly-oqfllj4)

- `similarity_scan.py --stored` writes the clean-room scan in the form that a repository stores: run lengths and no shared text. Before, a stale scan had to be edited by hand. (basicly-wraz1z7)

### Platform checks

- macOS passed on the older commit 88cc1a19d64d, not on the release commit 17384d8ec6db (<https://github.com/niksavis/basicly/actions/runs/48798906551>)

## v0.71.1 - 2026-12-11

Delta: v0.71.0..v0.71.1

This patch release closes a risk in v0.71.0: `basicly worktree prune --approve` can remove a lane that has no commits of its own, including a live empty lane. Upgrade, and until then run prune only with `--dry-run` (basicly-gxoq3bq).

- **Prune keeps fresh lanes.** A lane whose head lies on the main line classes as fresh and is kept, unless its lane metadata names a closed record (basicly-gxoq3bq).
- **Tracker fixes.** The vault view rebuilds after a kit upgrade (basicly-61rv9ot), and `basicly-tracker init` refuses outside a git repository before it writes a file (basicly-vn9cpa4).

### Fixed

- After a tracker kit upgrade in a vault repository, the next read rebuilds the view. Before, `show` and `ready` could serve the view that the old kit built until the next vault write. (basicly-61rv9ot)

- `basicly worktree prune` no longer counts a lane with no commits of its own as merged. Such a lane, or one that landed by fast-forward, classes as fresh and is kept, even with `--approve`, unless its lane metadata names a closed record. Before, an empty lane made minutes earlier could be removed. (basicly-gxoq3bq)

- `basicly-tracker init` in a folder without a git repository now refuses before it writes any file and says to run `git init`. Before, it added lines to `.gitattributes` and `.gitignore` and then failed. (basicly-vn9cpa4)

### Platform checks

- macOS passed on the older commit c971bda60107, not on the release commit fca7297862d9 (<https://github.com/niksavis/basicly/actions/runs/48787905148>)

## v0.71.0 - 2026-12-11

Delta: v0.70.2..v0.71.0

This minor release gives every worktree lane a recorded owner and adds `basicly worktree prune`, which sorts harness branches by their owner record, bundles unmerged work and removes only finished lanes. It also makes macOS support best effort at release time.

- **Lane ownership and cleanup.** `basicly worktree create` needs `--record` and stores the owner in git config. `basicly worktree prune` and a record close remove only the lanes this session made, bundle unmerged work with only the commits main lacks, and exit 1 when an action does not complete (basicly-s9896uv, basicly-z2dzup3).
- **macOS optional at release.** `basicly release` no longer refuses on macOS. A failed, unread or older macOS check goes into the release notes under Platform checks (basicly-y3j9i4o).
- **Orchestrator kit.** `orch goal check` names the exact board task the owner confirms (basicly-9ph21no), and `orch brief` prints the principal's standing instructions first (basicly-df58922).
- **Fix.** `basicly release-pins` can commit again (basicly-gtb19bg.30.2).

### Added

- `orch brief` prints the principal's standing instructions first: the section of `.basicly-local/orchestrator/memory.md` whose heading starts with `## Principal's standing instructions`, cut at 10,000 bytes, or "none found". The brief limit rises to 30,000 bytes. (basicly-df58922)

- `basicly worktree prune [--json] [--dry-run] [--approve BRANCH]` sorts each harness branch by its owner record, bundles unmerged work before it removes it and deletes only at the checked head. A record close runs it for that record's lanes. It acts alone only on lanes this session made. (basicly-s9896uv)

### Changed

- The `basicly-tracker` README starts with local mode: install a pinned release, then create, review, claim, confirm and close a record. A table names each local state, its message and the next command. (basicly-4zsx3bk.6)

- `orch goal check` prints the exact board task the owner confirms, `Goal DAY REPO [DIGEST12]: GOAL` with a why line, each at most 200 characters, before the set command. A pending `orch goal set` names the same title. (basicly-9ph21no)

- **`basicly worktree create` records who owns a lane.** It needs `--record RECORD` (a NAME that is a record id is its own record) and stores the record, session, purpose and an experiment's expiry of at most 3 days in git config, so a later cleanup can decide (basicly-s9896uv).

- macOS support is best effort. `basicly release` no longer refuses on macOS. It records under `### Platform checks` in the release notes a failed, unread or undeclared macOS check, or a pass on an older commit, with the run and its commit. The tag run keeps the macOS job with `continue-on-error`. (basicly-y3j9i4o)

### Fixed

- **`basicly release-pins` can commit.** Its commit subject named the version, which the commit-msg hook refuses, so the pin move never committed; the subject now names no version and the body names the old and new pins (basicly-gtb19bg.30.2).

- `basicly release` writes the macOS run link in the Platform checks note as an autolink with blank lines around the section, so the cut commit passes the markdownlint hook. Before, every cut with a macOS note failed MD034. (basicly-purs1zj)

- `basicly worktree create` refuses a `--record` that the tracker does not hold, and a `--record` that differs from a NAME that is itself a record. It writes the lane metadata before `git worktree add` and restores the earlier keys when the add fails. Every create refusal exits 2. (basicly-s9896uv)

- `basicly worktree prune` now writes the bundle note on the record with the tracker's `comments add` verb, bundles only the commits origin's default branch lacks and names that base commit, replaces a same-name bundle only after the new one verifies, and exits 1 when an action did not complete. (basicly-z2dzup3)

### Platform checks

- macOS passed on the older commit a30da73d111b, not on the release commit 639a76472c25 (<https://github.com/niksavis/basicly/actions/runs/48739491264>)

## v0.70.2 - 2026-12-11

Delta: v0.70.1..v0.70.2

This patch release removes five commands deprecated since v0.42.0 and makes install pins wait for a published release. `basicly catalog review`, `basicly health`, `basicly rubric eval`, `basicly runner run` and `basicly usage forecast` now exit 2 as unknown commands (basicly-gtb19bg.30.2). `basicly release` no longer moves the install pins; `basicly release-pins` moves them once the release is published, and the Pages site deploys only then (basicly-k0ib5z2, basicly-f8zr091).

- **Removed:** five deprecated commands, each with a named replacement (basicly-gtb19bg.30.2).
- **Changed:** install pins move after publication with `basicly release-pins` (basicly-k0ib5z2).
- **Fixed:** the Pages site waits for the release it pins (basicly-f8zr091), and shipped skills, agents and skill scripts name no opt-in skill or agent (basicly-4gtwwsw.69184).

### Changed

- **Install pins move only after the release publishes.** `basicly release` no longer rewrites the install pins; `basicly release-pins VERSION` moves them once `gh` shows the release published, and an install-pins workflow fails a change that pins an unpublished release (basicly-k0ib5z2).

### Removed

- **Five commands deprecated in v0.42.0 are removed:** `basicly catalog review` (use `catalog verify`), `basicly health`, `basicly rubric eval`, `basicly runner run` (use `loop run`) and `basicly usage forecast` (use `usage outcomes`). Each now exits 2 as an unknown command (basicly-gtb19bg.30.2).

### Fixed

- **No opt-in names left in shipped skills, agents and skill scripts.** The reviewer agent and a root-cause example no longer name opt-in agents, and swarm climb errors start with `swarm climb:`. `basicly catalog lint` now also reads the Python scripts of shipped skills for opt-in skill names (basicly-4gtwwsw.69184).

- **The Pages site waits for the release it pins.** A release PR merge no longer deploys install pins for a tag that is not published yet; the site deploys once the release workflow publishes that tag (basicly-f8zr091).

## v0.70.1 - 2026-12-10

Delta: v0.70.0..v0.70.1

This patch release fixes a v0.70.0 defect. Default skills and agents named skills that v0.70.0 made opt-in, so a consumer agent that followed such a name found nothing; `basicly catalog lint` now refuses that reference (basicly-4gtwwsw.50650). A refused commit now names every failed check at once (basicly-gtb19bg.26323).

- **Fixed:** no shipped skill or agent names an opt-in skill (basicly-4gtwwsw.50650).
- **Changed:** the commit hooks report all failed checks together (basicly-gtb19bg.26323).

### Changed

- A refused commit now names every failed check at once: the pre-commit and commit-msg hooks run all their checks, the fast checks ignore `fail_fast`, and a closing line lists the failed checks and says to repair all of them, stage the repairs and commit again. Pre-push and `basicly verify` still stop at the first failure when `fail_fast` is set. (basicly-gtb19bg.26323)

### Fixed

- **Shipped skills and agents no longer name an opt-in skill.** find-skills, plain-english, session-finish, work-tracker, swarm, root-cause, blast-radius and the architect and researcher agents named skills a consumer does not get by default. `basicly catalog lint` now refuses such a reference (basicly-4gtwwsw.50650).

## v0.70.0 - 2026-12-10

Delta: v0.69.4..v0.70.0

This release cuts what a basicly session loads before it starts work. Eleven maintainer and engine skills and the six engine role agents are now opt-in, so a newly installed consumer loads 17 skills instead of 28 and 6 agents instead of 12; a repository that uses one of them names it under `[catalog] skills` or `[catalog] agents` in basicly.toml (basicly-4gtwwsw.47359, basicly-4gtwwsw.42071). A tracker comment no longer moves a record's holder, and `unassign` releases at once (basicly-gf29eak).

- **Leaner sessions:** opt-in maintainer skills (basicly-4gtwwsw.47359) and opt-in engine role agents (basicly-4gtwwsw.42071).
- **Tracker:** a stable holder date and an immediate `unassign` (basicly-gf29eak).
- **This repository's checks:** `basicly verify` runs vulture (basicly-ic69a6k), and the pre-commit check `verify-counts` compares the architecture check counts (basicly-hn4lhis).

### Added

- **This repository's pre-commit verify checks the architecture check counts.** When `basicly.toml`, a `basicly.d` fragment or `docs/architecture/architecture.md` is staged, the pre-commit check `verify-counts` compares the check count per mode and in total with section 36.2 and names each stale count (basicly-hn4lhis).

### Changed

- **The six engine role agents are now opt-in.** curator, decider, decomposer, implementer, retrospector and validator ship only when `[catalog] agents` in basicly.toml names them, which halves the agent list a session loads. Without them the loop runs each phase with no role agent (basicly-4gtwwsw.42071).

- **Eleven maintainer and engine skills are now opt-in.** best-practices-audit, catalog-authoring, clean-room, create-verification-skill, decompose-plan, harness-loop, hill-climb, maintain-verification-skill, release-process, skill-creator and tier-injection ship only when `[catalog] skills` in basicly.toml names them, which cuts the skill list a session loads by 39% (basicly-4gtwwsw.47359).

- **This repository's `basicly verify` runs vulture.** When a staged file under `src` or `.scripts` changes, `basicly verify` runs the CI command `vulture --min-confidence 60 src .scripts`, about 1 s, so a name read only through `asdict` is found before the push when you run it. The pre-commit hook does not run vulture, and CI still does (basicly-ic69a6k).

### Fixed

- **A tracker comment no longer moves a record's holder, and `unassign` releases at once.** In vault mode, `tracker show` dates the holder from the claim, so a comment no longer resets its `since`. `unassign` and `unassign --take` share the release before they answer, so `show` and the commit-msg check see no holder (basicly-gf29eak).

## v0.69.4 - 2026-12-10

Delta: v0.69.3..v0.69.4

This release refuses a forced discard hidden behind a git alias: the discard-guard expands `git -c alias.NAME=VALUE NAME` before it judges the command (basicly-vm2phe3). Each scripted removal by `basicly worktree prune-merged`, `basicly worktree cleanup NAME`, `basicly cleanup` or a record close now adds one line to `basicly-removals.jsonl` in the git common dir (basicly-4eygvlc). The swarm and orchestration skills carry three wording items from the workspace copies (basicly-vw2k2mr).

### Added

- **Each scripted removal of a lane, branch or scratch folder is logged.** `basicly worktree prune-merged`, `basicly worktree cleanup NAME`, `basicly cleanup` and a record close add one JSON line to `basicly-removals.jsonl` in the git common dir, with the path, branch, last commit, UTC time and remover, and print the file (basicly-4eygvlc).

### Changed

- **The swarm skill names the principal, and says when `collect.py` keeps an agent-written file.** The orchestration skill calls the delete script a principal script (basicly-vw2k2mr).

### Fixed

- **The discard-guard expands a git alias set with `-c alias.NAME=VALUE`.** `git -c alias.x=clean x -f` and the same form for reset, checkout, stash and force-push are now refused as the plain command is (basicly-vm2phe3).

## v0.69.3 - 2026-12-10

Delta: v0.69.2..v0.69.3

This release fixes two false refusals of the local-test-guard: it follows every leading `cd` of a command, so a test file changed in a lane worktree is judged in that lane (basicly-fc1xidr), and it reads the holder from `BASICLY_HOLDER` before `git config basicly.holder`, so a held record's planned test file runs on a clone that names its holder only in the environment (basicly-7vkmjx3). `basicly worktree prune-merged` removes more merged lanes and old scratch folders, and `basicly worktree scratch RECORD` makes a registered scratch folder (basicly-7wd1aiv).

### Changed

- `basicly worktree prune-merged` now removes merged lanes that hold only Python caches or nested dependency folders, lanes with no session file, registered scratch folders of closed records and preserved archives older than 7 days. `basicly worktree scratch RECORD` makes a registered scratch folder. A record close removes its scratch folders. (basicly-7wd1aiv)

### Fixed

- **local-test-guard reads the holder from `BASICLY_HOLDER` before `git config basicly.holder`, as the tracker does.** A clone that names its holder only in the environment can now run a test file that a held record plans in its review (basicly-7vkmjx3).

- **local-test-guard follows every leading `cd` of a command.** A command that starts with `cd A && cd B &&`, as a Code Mode `$` with `.cwd()` sends, is judged in folder B, so a test file changed in a lane worktree is no longer refused as unchanged (basicly-fc1xidr).

## v0.69.2 - 2026-12-10

Delta: v0.69.1..v0.69.2

This release fixes the Claude deny rule for `git clean -f`, which also refused git lines whose lane path holds the word clean; it now matches only a `clean` subcommand with a force flag (basicly-fsojzas). The falsify-first and hill-climb skills now carry stored clean-room scans, so 7 pairs remain frozen (basicly-tudvq0u, basicly-qz5fbm1). `orch overseer sleep` prints the one-shot wake for the next cadence tick, and the Overseer releases its seat with a handover record event id (basicly-z8trf0y).

### Changed

- **The hill-climb skill now carries a stored clean-room scan.** Its metric climb reference was reworded where it shared runs of words with the pinned upstream, including the list of performance moves. It passes the similarity scan and left the frozen list (basicly-qz5fbm1).

- **The falsify-first skill now carries a stored clean-room scan.** Its measurement reference and one skill passage were reworded where they shared runs of words with the pinned upstream. It passes the similarity scan and left the frozen list (basicly-tudvq0u).

- The Overseer kit now prints a one-shot wake at `orch overseer sleep`, requires `orch overseer release --handover RECORD#ev-ID` after the done message, and `orch overseer stop --wait` prints that handover. The Overseer guard admits only that release form and reads `#` inside a word as part of the word. (basicly-z8trf0y)

### Fixed

- **The Claude deny rule for `git clean -f` no longer refuses a git line whose lane path holds the word clean.** The rule now matches only a `clean` subcommand with a force flag (basicly-fsojzas).

## v0.69.1 - 2026-12-09

Delta: v0.69.0..v0.69.1

This release keeps a merged lane whose own commits name an open record: the post-merge prune reads the record ids in the subjects of the lane's own commits, so a lane whose name lacks its record id is no longer removed while that record is open (basicly-29vozw9). The find-skills skill now carries a stored clean-room scan, so 9 pairs remain frozen (basicly-a2b7awy).

### Changed

- **The find-skills skill now carries a stored clean-room scan.** Its search examples were rewritten with new requests, a made-up sample result and a new word list, since they shared runs of words with the pinned upstream. It passes the similarity scan and left the frozen list (basicly-a2b7awy).

### Fixed

- The post-merge lane prune keeps a merged, clean lane when a subject of its own commits names an open record, so a lane named without its record id (for example `kit-0690` with commits for `dev-0vqd86`) is no longer removed while that record is open (basicly-29vozw9).

## v0.69.0 - 2026-12-09

Delta: v0.68.1..v0.69.0

This release removes merged lanes without an agent: after a pull moves main, a post-merge git hook and `basicly session start` remove each local lane that is merged, clean and held by no open record, and never force it (basicly-ras5uap). A stale clean-room scan now fails `basicly catalog lint`, the scan hash ignores line ends, and nine more catalog skills carry a stored scan, so 10 pairs remain frozen (basicly-zejpfgx, basicly-eohs6tw, basicly-kwel8f4, basicly-ip4g9jo, basicly-e04to87, basicly-hi6gg00, basicly-k8b7l8m). `orch pace` keeps its usage notes on this machine, and a tracker read waits up to 30 s for another session's write (basicly-6opyzp1, basicly-sduq53u).

### Added

- **Merged lanes are removed by a git hook, not by an agent.** After a pull moves main, the post-merge hook and `basicly session start` remove each lane that is merged into origin's default branch, clean, not live, held by no open record and has commits of its own. Removal is local only and never forced. Each kept lane gets one line (basicly-ras5uap).

### Changed

- **The blast-radius skill now carries a stored clean-room scan.** Five sentences of its skill text were reworded where they shared runs of words with the pinned upstream, so it passes the similarity scan and left the frozen list (basicly-e04to87).

- **Five catalog skills now carry a stored clean-room scan, and the scan hash is stable across line ends.** decompose-plan, no-comments, python, session-finish and skill-creator passed the similarity scan and left the frozen list. The scan hash reads CRLF as LF, so a Windows checkout does not make a stored scan stale (basicly-eohs6tw, basicly-kwel8f4).

- **The correct skill now carries a stored clean-room scan.** Its instructions were reworded where they shared runs of words with the pinned upstream, and it now says "kind" of mistake throughout. It passes the similarity scan and left the frozen list (basicly-hi6gg00).

- **The best-practices-audit skill now carries a stored clean-room scan.** Its prose-audit reference was reworded where it shared runs of words with the pinned upstream, so it passes the similarity scan and left the frozen list (basicly-ip4g9jo).

- **The create-verification-skill skill now carries a stored clean-room scan.** Its text and its formal verification reference are rewritten, and its example map uses a new made-up app, Pantry. It passes the similarity scan and left the frozen list (basicly-k8b7l8m).

- **A stale clean-room scan now fails `basicly catalog lint`.** The scan script's `--json` output holds `target_sha256`, a hash of the scanned skill folder. The gate recomputes it and refuses a scan with no hash or a hash that no longer matches, so a skill edited after its scan must be scanned again (basicly-zejpfgx).

### Fixed

- `orch pace` keeps the `[pace start]` and `[pace done]` usage notes in the local orch state folder (`pace-notes.jsonl`), not as tracker comments, so usage numbers stay on this machine. `orch pace import` copies the old notes from the tracker once, read-only, so the cost table keeps its history (basicly-6opyzp1).

- A tracker read waits up to 30 s, not 5 s, for the vault view lock that another session's write holds, so release-checks and the live-ledger tests no longer fail with LockUnavailableError while another session writes to the tracker (basicly-sduq53u).

## v0.68.1 - 2026-12-09

Delta: v0.68.0..v0.68.1

This release closes a gap in the Bash guards: a command inside a runner such as `trun`, `bash -c`, `env` or `timeout` is now checked as the bare command is, and a nest deeper than 8 runners is refused. It adds the `clean-room` skill and a catalog lint gate that refuses an outside source without a stored similarity scan. It also adds cleanup-after-merge rules to the `orchestration` skill, and stops the tier kit installer from writing a second Agent hook beside the guard.

### Added

- The `orchestration` skill gains a section on cleanup after a merge: one cleanup step per tool call, `git ls-remote` before a remote branch delete, a leftover remote branch listed for the principal, and a refused step sent to the principal; the start prompt of a worker names those steps (basicly-0mec7uq).

- **New `clean-room` skill.** It brings an idea from another project into this repository without its words: source facts, a fit test, a requirement list, a writer who never read the source, and a similarity scan before review. The scan script moves into the skill as `scripts/similarity_scan.py`, so consumers get it. The `researcher` agent carries the skill (basicly-tfg6b6l.75627).

- **`basicly catalog lint` refuses an upstream entry without a stored clean-room scan.** Each skill and source pair needs `.basicly/core/clean-room/SKILL--SOURCE.json`, the `--json` output of the clean-room skill's `scripts/similarity_scan.py`, passed at the default limits. The pairs that existed before the gate sit in a frozen list that can only shrink (basicly-tfg6b6l).

### Fixed

- The tier kit installer no longer writes a second Agent hook entry when the basicly guard already runs tier injection, so `basicly install` followed by `basicly hooks-build` leaves `.claude/settings.json` unchanged, and `basicly hooks-check` reports a direct tier entry beside the guard. (basicly-b7ucwr6)

- The Bash guards now also check the command inside a runner: `trun`, `bash -c`, `sh -c`, `env` (with `-S`), `timeout`, `nice`, `taskset`, `nohup`, `exec`, `command`, `stdbuf` and `xargs`, nested up to 8 deep. A deeper nest is refused. A wrapped credential read, full local test run, discard or force-push is refused as the bare command is (basicly-xoc789i).

## v0.68.0 - 2026-12-09

Delta: v0.67.0..v0.68.0

This release lets `migrate --to-vault --retire` finish for a project that began on the vault, and lets `basicly release` resume a merged release: the cut makes no tag, and the same command on main tags the merge commit. It moves every third-party credit out of the skill folders into one generated notices file, adds a section on suppressions to `no-comments`, and refuses shell commands that read or write `.env` files.

- Tracker: `migrate --to-vault --retire` removes the empty archive of a project that began on the vault instead of refusing with "source holds no events" (basicly-mk4e3cb).
- Release: the cut makes no tag; after the merge, `basicly release X --issue ID` on main tags the merge commit and prints the push, and `release-checks` takes the newest tag that origin publishes as its base (basicly-sxbd313).
- Skills and credits: skill folders carry no licence file or credit line, `basicly skills-build` writes `.basicly/THIRD_PARTY_NOTICES.md`, and `basicly catalog lint` refuses a stale notices file (basicly-rdbsjnx); `no-comments` gains a section on suppressions and warning comments (basicly-3cy6wa0.28529).
- Guard: the credential-read guard refuses a Bash or PowerShell command that reads or writes a `.env` or `.env.*` file (basicly-57fwau1).

### Added

- The `no-comments` skill gains a section on suppressions and warning comments: fix the code behind a suppression of a correctness or security finding, keep a suppression only for code this repository cannot change, with its rule code and reason, and turn a "do not change this" comment into a check (basicly-3cy6wa0.28529).

- The credential-read guard now refuses a Bash or PowerShell command that reads or writes a `.env` or `.env.*` file, because the Read and Edit deny rules for those files do not bind a shell command. (basicly-57fwau1)

### Changed

- Skill folders carry no licence file or credit line. Each adapted skill names its sources in an `upstream` entry of `skill.yaml`, `basicly skills-build` writes `.basicly/THIRD_PARTY_NOTICES.md` for the projected skills, and `basicly catalog lint` refuses a licence file, a credit line, a part that does not exist and a stale notices file (basicly-rdbsjnx).

### Fixed

- **`migrate --to-vault --retire` retires the empty archive of a project that began on the vault.** When the marker lists no files and the archive holds only `.keep`, the retire checks the vault configuration and removes the archive. It no longer refuses with "source holds no events". Any other archive still gets the full check against the vault (basicly-mk4e3cb).

- **`basicly release` resumes a merged release.** The cut makes no tag. After the merge, the same command on main tags the merge commit and prints the push. It names `git tag -d` for a stale local tag that origin does not hold and never runs it. `release-checks` takes the newest tag that origin publishes as its base. (basicly-sxbd313)

## v0.67.0 - 2026-12-09

Delta: v0.66.0..v0.67.0

This release makes `skill-creator` basicly's own MIT text and moves every pstack credit into one `THIRD_PARTY_NOTICES.md` file. A default install now projects fewer skills: four skills are opt-in, and the technology skills follow the files in the repository. It also adds the formal verification and prose audit references from pstack, follows the Claude Fable 5.2 prompting guidance in `plain-english` and the tired-engineer style, and fixes a lost acceptance criterion in the tracker and a stray `uv.lock` in new lanes.

- Skills and credits: `skill-creator` is rewritten clean-room, with its own trigger and benchmark scripts and no Apache-2.0 text (basicly-r83o2ld); the 13 skills with pstack parts carry no licence file, and `THIRD_PARTY_NOTICES.md` names each adapted part (basicly-rdbsjnx).
- Smaller installs: agent-mail, harness-client, repair-in-place and retention-probe ship only when `[catalog] skills` lists them (basicly-uw6i7ek); python and node ship only beside their project file (basicly-uw6i7ek).
- New references: formal verification in the verification skills (basicly-3cy6wa0.56978), a prose audit in `best-practices-audit` (basicly-3cy6wa0.81660), reflect steps in `session-finish` (basicly-3cy6wa0.65739), and document modes in `plain-english` (basicly-3cy6wa0.96043).
- Writing rules: `plain-english` asks for one fact in each short sentence instead of a word limit (basicly-eelmcz4), and the tired-engineer style follows the Fable 5.2 guidance (basicly-9m3vp3i).
- Fixes: the tracker keeps every repeated `--acceptance` and `--requirements` flag (basicly-ycyvxbd); `basicly worktree create` leaves no untracked `uv.lock` (basicly-q5hmx58); `basicly check` counts feature fragments in their own budget (basicly-tj5xzir); the tracker README describes the ledger archive retire (basicly-02qz7ek).

### Added

- `create-verification-skill` and `maintain-verification-skill` gain formal verification references, adapted from pstack (MIT): choose a model checker, prover or code verifier by the question, prove each property can fail, keep findings as findings, and bring a model or proof back in line with the code after a refactor. (basicly-3cy6wa0.56978)

- The `best-practices-audit` skill gains a prose audit, adapted from pstack no-prose (MIT): classify each instruction claim, propose a check for what a check can enforce, keep guardrails, and prune the rest by a blinded ablation. (basicly-3cy6wa0.81660)

- **Opt-in skills.** agent-mail, harness-client, repair-in-place and retention-probe still ship, but an install projects them only when `[catalog] skills` in `basicly.toml` lists them. A default install lists 27 skills instead of 31, and its Codex listing shrinks by about 990 characters (basicly-uw6i7ek).

### Changed

- The session-finish skill gains reflect steps, adapted from pstack reflect (MIT): read the session for lasting lessons, keep only those that change a future agent's work, send enforceable ones to the tracker, and wait for approval before a skill edit. (basicly-3cy6wa0.65739)

- `plain-english` adds the document modes (tutorial, how-to, reference, explanation), more sentence rules and a list of AI writing patterns to remove, adapted from pstack unslop and technical-writing (MIT, Copyright (c) 2026 Lauren Tan). (basicly-3cy6wa0.96043)

- The `tired-engineer` output style follows the current Anthropic prompting guidance for Claude Fable 5.2: no hard sentence-length limit, a short paragraph for connected ideas, a one-line plan and updates in long work, and decision options that name the exact action. (basicly-9m3vp3i)

- The `plain-english` skill asks for one fact in each short sentence instead of a hard limit of 20 or 25 words, because the Fable 5.2 prompting guide says such a limit makes its prose choppy. (basicly-eelmcz4)

- **skill-creator is now basicly's own MIT text.** A clean-room rewrite replaces the Apache-2.0 adaptation: new references, a `trigger_check.py` that measures real-host triggering and a `benchmark.py` that compares arms. The Apache viewer, report and loop scripts are gone. `.scripts/similarity_scan.py` checks rewritten text against an outside source. (basicly-r83o2ld)

- `basicly check` counts fragments that require an enabled feature, such as the orchestration rules, in their own 10240-byte budget instead of the 4096-byte shared core, so a workspace with orchestration enabled passes while those rules stay always-on and word for word. Consumers without the feature see no change. (basicly-tj5xzir)

- **Technology skills follow the repository.** With no `[catalog] technologies` recorded, the python skill ships only beside `pyproject.toml`, node only beside `package.json`, and wsl only when selected. A Python repository without `pyproject.toml` must select python to keep the skill (basicly-uw6i7ek).

### Fixed

- The tracker README says that `migrate --to-vault --retire` removes `.basicly/ledger-archive/` and marks the guard retired, instead of telling you to keep the archive. (basicly-02qz7ek)

- `basicly worktree create` no longer leaves an untracked `uv.lock` in a project that does not track one, so `orch install` no longer commits it. `uv sync` still builds the lane's `.venv`. (basicly-q5hmx58)

- The 13 basicly skills that took a few parts from pstack no longer carry a pstack LICENSE.txt or a skill-wide credit. A new `THIRD_PARTY_NOTICES.md` names the exact adapted parts and the pstack MIT licence once; all other content of these skills is original basicly work. (basicly-rdbsjnx)

- The tracker `create`, `update` and `child` commands keep every repeated `--acceptance` and `--requirements` flag, one criterion per line. Before, only the last one was stored and the others were lost without a warning (basicly-ycyvxbd).

## v0.66.0 - 2026-12-08

Delta: v0.65.0..v0.66.0

This release adopts the verification skills of pstack (cursor/plugins at fed69df5, MIT, Copyright (c) 2026 Lauren Tan) into the catalog, adapted to basicly and each with its MIT notice and pin. Four skills are new, ten existing skills gain rules, and catalog lint now measures the Codex skill listing the way Codex does (basicly-2k3ql5a). Each adapted rule keeps a test, gate or hook change ask-first.

- New skills: `correct` stops a mistake that agents repeat, at the highest level that works (basicly-3cy6wa0.30810); `create-verification-skill` writes a project verify skill and proves it once (basicly-3cy6wa0.37278); `maintain-verification-skill` audits that skill against the current app (basicly-3cy6wa0.31186); `blast-radius` proves the one fact a change is safe because of (basicly-c9xv45g).
- Diagnosis and planning: `root-cause` adds the legitimate-state test and a fix contract (basicly-3cy6wa0.15086); `decompose-plan` orders children so each ends in a checkable state and moves every caller before an old internal API is deleted (basicly-3cy6wa0.67537); `falsify-first` checks a number the agent produced (basicly-3cy6wa0.50273).
- Proof and review: `validate-as-consumer` checks the real artifact and lands only verified pull requests (basicly-3cy6wa0.33814); `test-discipline` puts the failing regression test before the fix (basicly-3cy6wa0.40332); `swarm` gains an interrogate mode and an inconclusive verdict (basicly-3cy6wa0.68335); `skill-creator` gains a controlled experiment for a skill change (basicly-3cy6wa0.16734); `hill-climb` gains a metric climb (basicly-3cy6wa0.47026).
- Code and records: `python` adds types that refuse bad states (basicly-3cy6wa0.26332); `work-tracker` adds a decision trail of record comments that are never edited (basicly-3cy6wa0.17338).
- Fixes: the pre-push hook no longer reuses a check pass for a pushed range it has not checked (basicly-ll7omim); council voters write their own vote files (basicly-o0n60ts); `orch decide` refuses an action whose command is not on PATH (basicly-sog5i3o); catalog lint counts only the skills the install projects (basicly-uw6i7ek).

### Added

- The `work-tracker` skill gains a decision-trail reference, adapted from pstack show-me-your-work (MIT): a long or unattended run writes one comment for each decision on its record, with why, evidence and result, never edits one, and checks the trail against the run before it hands back. (basicly-3cy6wa0.17338)

- A new skill, correct, makes a mistake that agents keep repeating impossible: architecture, then types, then a lint that names the fix, then a test, rules last, each check proven on a real past mistake, adapted from pstack (MIT). (basicly-3cy6wa0.30810)

- A new skill, maintain-verification-skill, audits a project-local verify skill and its feature map against the current app, with one source reader per feature, a live drive of every feature and at most one pull request of proven corrections, adapted from pstack (MIT). (basicly-3cy6wa0.31186)

- **create-verification-skill writes a project verify skill.** It reads the repository, writes Launch, Doctor, Drive, Evidence and Cleanup steps and a feature map, and proves the result by running it once. Adapted from pstack create-verification-skill (MIT, Copyright (c) 2026 Lauren Tan). (basicly-3cy6wa0.37278)

- The hill-climb skill has a metric climb for code with one measured number: a frozen harness, a baseline, one subagent change per attempt kept only past the noise with the tests green, and a decision log, adapted from the pstack hillclimb playbook (MIT). (basicly-3cy6wa0.47026)

- Added the `blast-radius` skill, adapted from pstack (MIT): after a change is written, it names the one fact the change is safe because of and proves it by running real code on a five-step proof ladder (basicly-c9xv45g).

- `orch decide` refuses an action line whose first word is not a command on PATH, probes `basicly`, `orch` and `gh` subcommands with `--help` in the checkout of `--repo`, and refuses a merge revert that does not name the kept parent's full id. `orch approve --diff-file FILE --sha256 HEX` takes an exact diff whose text holds angle brackets. (basicly-sog5i3o)

### Changed

- **catalog lint measures the Codex skill listing as Codex does.** It checks 8000 characters in the Codex line format with the absolute skill path, less 400 for Codex's own skills, and 2% of the window in tokens, citing the Codex source (basicly-2k3ql5a).

- The `root-cause` skill adds the pstack legitimate-state test, rival causes ruled out by runtime evidence, a search for every place with the same fault, and a fix contract for the owner who fixes (adapted from cursor/plugins pstack, MIT). (basicly-3cy6wa0.15086)

- The skill-creator skill has a controlled-experiment reference for deciding whether a skill change helps: blinded candidates, a preregistered control arm, deterministic checks before a blind judge, repeated trials and a transcript check, adapted from the pstack eval playbook (MIT). (basicly-3cy6wa0.16734)

- The `python` skill adds pstack type rules: a type per meaning, external data parsed where it enters, illegal states made unwritable, every variant handled with `assert_never`, and types derived from the schema that owns the shape (adapted from cursor/plugins pstack, MIT). (basicly-3cy6wa0.26332)

- The validate-as-consumer skill now checks the real artifact, builds a rerunnable check, lands only verified pull requests with a patch-id check of old verdicts, and proves visual parity by image diff, adapted from pstack (MIT). (basicly-3cy6wa0.33814)

- The test-discipline skill now covers a failing regression test before a fix, a behavior pin before a refactor, and operations that are safe to run again. The text is adapted from pstack (cursor/plugins at fed69df5, MIT, Copyright (c) 2026 Lauren Tan), and the skill ships its LICENSE.txt. (basicly-3cy6wa0.40332)

- **falsify-first checks a number the agent produced.** It names the limiter, rules out errors, unrun work and untuned sides, keeps runs, spread and limiter with the number, and tests a shared premise after two failed fixes. Adapted from three pstack skills (MIT, Copyright (c) 2026 Lauren Tan). (basicly-3cy6wa0.50273)

- The `decompose-plan` skill orders children so each ends in a state you can check, cuts a sweep into checked units, and plans moving every caller and deleting an old internal API in the same wave (adapted from cursor/plugins pstack, MIT). (basicly-3cy6wa0.67537)

- The swarm skill gains an interrogate mode, a playbook for large work, and an inconclusive verdict: `swarm.py check` exits 1 on it, and a brief names the commit SHAs and the measurement method, adapted from pstack (MIT). (basicly-3cy6wa0.68335)

- The swarm brief now carries the pstack MIT notice and pin for the recheck rules it adapts. (basicly-gijf9mo)

### Fixed

- The release-process skill and its procedure now say the same thing about `basicly usage release`: it prints each record's dispatches, agent time and tokens since the previous tag (basicly-ib89fri).

- The pre-push hook no longer reuses a check pass from an earlier commit or another push for a pushed range it has not checked. The reuse key now carries the pushed range, so a check that scans the pushed commits runs on every new range, and a new branch with no base on the remote never reuses. (basicly-ll7omim)

- Council voters now write their own vote file `DIR/STANCE.md` with an agent type that can write, and swarm collect keeps a vote file the agent wrote unless `--replace` is given, so a council no longer counts written votes as not run. The orchestration, council and swarm texts name the human the principal. (basicly-o0n60ts)

- **catalog lint follows the install's technology selection.** The listing budget counts only the skills the install projects, and an unknown `[catalog] technologies` value fails the lint with the error the install stops on (basicly-uw6i7ek).

## v0.65.0 - 2026-12-07

Delta: v0.64.0..v0.65.0

This release makes the release itself harder to break. `basicly release` refuses a cut until `uv run basicly release-checks` passed on the exact HEAD, when the repository declares `local_only` record checks (basicly-nzwp9cn). `release-checks` now builds the wheel and runs the tutorial walk, so a stale tutorial stops the cut before the tag, not in the tag workflow as it did for v0.63.0 (basicly-sxxxzpb). `basicly cleanup --backups` now also lists a bundle whose branch was delivered by a merge commit (basicly-fo6sga5). A broken release-checks result now gives a named refusal instead of a crash (basicly-gflqjnn). The vendored hook fixtures no longer hold machine paths, so a consumer portability lint passes after install (basicly-7wwi4m5).

### Changed

- `basicly release` refuses a cut when the repository declares `local_only` record checks and no passing `uv run basicly release-checks` run is recorded for the exact HEAD; `release-checks` records its result for HEAD on a clean tree (basicly-nzwp9cn).

- `basicly release-checks` builds the wheel and runs the tutorial walk when the repository has `.scripts/tutorial_walk.py`, and fails when the walk fails. A stale tutorial now stops the cut before the tag, not in the tag workflow (basicly-sxxxzpb).

### Fixed

- The vendored hook fixtures no longer hold POSIX temp or home folder paths, so a consumer portability lint passes after `basicly install`; a test keeps them out (basicly-7wwi4m5).

- `basicly cleanup --backups` now lists a bundle whose branch was delivered by a merge commit, when every own commit on the branch (merges excluded) names the record; a fast-forward or unmerged branch stays unlisted, and nothing is deleted (basicly-fo6sga5).

- `basicly release` refuses by name, with `uv run basicly release-checks` as the repair, when the recorded release-checks result is not readable JSON, instead of crashing. `basicly release-checks` on a dirty tree names the first changed path (basicly-gflqjnn).

## v0.64.0 - 2026-12-07

Delta: v0.63.1..v0.64.0

This release retires the last readers of the landing artifact that basicly no longer writes (basicly-4sgxjey). The tracker kit no longer offers `close --landed`: confirm a merged record with `confirm --evidence` and close it with `--reason`. The flow view counts records closed as completed. `basicly cleanup --backups` lists only lanes and bundles whose commits are all on upstream and deletes nothing. `basicly usage release` no longer prints landing lines.

### Removed

- The tracker kit no longer offers `close --landed`; confirm a merged record and close it with `--reason`. The flow view counts records closed as completed. `basicly cleanup --backups` lists only lanes and bundles whose commits are all on upstream, and `basicly usage release` no longer prints landing lines. (basicly-4sgxjey)

## v0.63.1 - 2026-12-07

Delta: v0.63.0..v0.63.1

This release publishes the changes of v0.63.0, which was tagged but never published: its release workflow failed in the tutorial walk, because the first-loop tutorial still expected basicly to land a branch. Read the v0.63.0 section below for the landing core removal and the `basicly.toml` sections to delete. The first-loop tutorial now delivers the change by a pull request and `gh pr merge` (basicly-e4c2nyf). `basicly tracker verdict` and `basicly tracker merge` let a second reviewer record a verdict on the exact diff of a pull request, and merge it only on that verdict with green CI (basicly-p2eti4a.19433).

### Added

- Added `basicly tracker verdict` and `basicly tracker merge`: a reviewer other than the record's holder records a verdict on the sha256 of the pull request's exact diff, and `merge` runs `gh pr merge --merge --match-head-commit` only on a passing verdict for that diff with green CI on the head, then writes a decision comment (basicly-p2eti4a.19433).

### Fixed

- The first-loop tutorial delivers the change by a pull request and `gh pr merge`, as basicly no longer lands a branch. v0.63.0 was tagged but not published, because its tutorial walk still expected a landed lane; v0.63.1 is the first release with the E6-S2a changes. (basicly-e4c2nyf)

## v0.63.0 - 2026-12-07

Delta: v0.62.0..v0.63.0

This release removes the landing core: basicly no longer lands a branch itself. Push the branch, open a pull request and merge it with `gh pr merge` once CI is green on its head (basicly-p2eti4a.86947). `basicly worktree merge` and the loop land step refuse and name that route, and `worktree merge-queue`, `worktree unlock` and `release --delivery` are gone. `basicly release` cuts and tags locally; deliver the release commit by pull request and push the tag after the merge. Delete `[delivery]` and `[landing]` from `basicly.toml` after the upgrade, because `basicly loop preflight` now reports them as unknown sections. CI still refuses every tracker read at run time through `verify --ci`, while the pre-push ledger-lock refusal and the `basicly check` workflow lint are removed.

### Removed

- Removed the landing core: `worktree merge` refuses and names the pull request route; `worktree merge-queue`, `worktree unlock`, `release --delivery`, the pre-push ledger-lock refusal and the `basicly check` workflow lint are gone. Delete `[delivery]` and `[landing]` from `basicly.toml`. `basicly release` tags locally (basicly-p2eti4a.86947).

## v0.62.0 - 2026-12-07

Delta: v0.61.0..v0.62.0

This release makes every agent hook start fast with plain Python and makes the always-on instructions light. Claude Code, Codex and Copilot now run their tool-call checks in one process, `guard.py`, read from one rule table, so a tool call starts no uv and no Lefthook process (basicly-p2eti4a.10962, basicly-p2eti4a.60488, basicly-p2eti4a.29294, basicly-p2eti4a.24969). Git hooks start their checks the same way; run `basicly hooks-build` after the upgrade (basicly-88qw3cu, basicly-o5hwiel). The shared core of AGENTS.md is now about 4 KB, and `basicly check` fails above its size limits (basicly-p2eti4a.82183). Tracker reads no longer wait on the network, and `basicly tracker ready` answers in about half the time (basicly-p2eti4a.32686, basicly-n7o5ixk). The import from other trackers and the `basicly board` command are removed; 0.61.0 is the last version with them (basicly-8vyhd4a, basicly-p2eti4a.42308).

### Added

- A new Claude Code session can start with the quoted prompts of the last unfinished session of the same clone. It is off by default; switch it on with `config .basicly/ledger set session_brief true`, then run `basicly hooks-build`. The prompts stay on your machine for 7 days, with secrets masked. (basicly-gtb19bg.43991)

### Changed

- `.claude/CLAUDE.md` now holds only `@../AGENTS.md`, so Claude loads the core once, and basicly no longer renders `.github/copilot-instructions.md`, because Copilot reads `AGENTS.md`. Copilot code review inside an IDE reads only that file, so it loses the core rules. (basicly-44twugc)

- Claude session start now runs `guard.py claude start`: it prints the ready count, the top 3 ready records and a pointer to `basicly session start` in under 300 ms from the stored ready answer, and refreshes the vault in the background. The handover, blocked records, grants and decisions stay in `basicly session start`. (basicly-6sr35wk)

- Git hooks now start `git_checks.py` with plain Python through `.basicly/core/hooks/run-python.sh`, and Lefthook runs the checks the same way, so the hook runner starts no uv process on a commit or a push. Run `basicly hooks-build` after the upgrade. (basicly-88qw3cu)

- The release-process skill now fits on one page: notes, green main, dry run, cut, confirm and report. The basicly tag workflow reuses the full checks that quality-gates passed on the tagged commit, so a release page publishes in about 2 minutes instead of about 5 (basicly-bwydsxf).

- Every Claude hook now runs through `guard.py` with plain Python: tier-injection and the write-path headroom note at PreToolUse, tool-usage and token redaction at PostToolUse, and the opt-in session brief at UserPromptSubmit. A fresh clone answers its first tool call without uv, Lefthook or any setup step. (basicly-lx8p8oy)

- `basicly tracker ready` answers in about 0.45 s instead of about 1.0 s on a warm vault view. It stores its result beside the view and reuses it until the view or the tracker kit changes. The output is the same, byte for byte. (basicly-n7o5ixk)

- `basicly hooks-build` now moves the unread `*.old` files in `.git/hooks` to `.git/hooks/basicly-backup/` and prints each name. A Git hook launcher starts no uv process: with an old-shape `.basicly/lefthook.yml` or no `run-python.sh` it refuses the commit and names `basicly hooks-build`. (basicly-o5hwiel)

- Claude Code now runs the ten tool-call checks in one Python process, `guard.py`, on PreToolUse for Bash, Edit, Write, MultiEdit, NotebookEdit, Read and Grep. The Lefthook runtime group runs only the other checks, so a Bash call starts no uv and no Lefthook process. Run `basicly hooks-build` to update `.claude/settings.json`. (basicly-p2eti4a.10962)

- The guard and the Claude deny list now read one rule table for force-push, discard and credential rules, a new `guard-parity` check fails when Claude, Codex or Copilot allows what another refuses, and Claude's PowerShell tool now runs the credential-read and local-test guards. (basicly-p2eti4a.24969)

- Copilot now runs every tool-call check that fits its tools through `guard.py` and sees each refusal reason. Its three hook files in `.github/hooks/` become one, `basicly.json`. Copilot denies every tool call when `python3` (Windows: `py -3.14`) is missing or older than 3.14; install Python 3.14 (basicly-p2eti4a.29294).

- A tracker read no longer waits on the network. When the vault view is stale, `basicly tracker ready` answers from it and prints the view's age to stderr once the last fetch is over 30 s old. A write still fetches first. The new `basicly tracker sync` fetches now and fails by name when the vault is unreachable. (basicly-p2eti4a.32686)

- Codex now runs every tool-call check that fits its tools (10 instead of 3) through `guard.py`, called with `python3` on Linux and `py -3.14` on Windows in place of the encoded PowerShell launcher. After you upgrade, trust the changed project hooks once with `/hooks` in Codex; until then no basicly hook runs there (basicly-p2eti4a.60488).

- The always-on instructions are now a light core of about 4 KB: Never, Ask first, Done, Work and Checks that run, plus a project block. `basicly check` fails when the shared core exceeds 4,096 bytes, a project block 2,048 bytes or a rendered file 6,144 bytes; a consumer with a larger local block must shorten it on upgrade. (basicly-p2eti4a.82183)

- The `repair-in-place` skill now carries the mistake-proofing rules, and the `cli-tools` skill carries the rule to count a scripted replacement, so they stay available when the always-loaded instructions shrink. (basicly-p2eti4a.87294)

- Tests now prove that two clones can create, claim, note and close records in one file vault at the same time with no lost write and no merge conflict, and that a second holder who claims the same record is refused by the first holder's name. (basicly-s1hn4nm)

- `basicly install` now sets the tracker id prefix when the ledger has none: from the origin repository name when a remote exists, else from the folder name. It writes the prefix to the committed ledger, so create, ready and close work right after install in every clone. A prefix that is already set is kept. (basicly-wofc7fs)

- The tracker kit's edge and provenance key names now live in a new kit module, `ledger_keys.py`, so the legacy import module can be removed. The stored values are unchanged, and existing ledgers read and pass fsck as before. (basicly-zakpia5)

### Removed

- Removed the import from other trackers: the kit and engine `import` commands, the beads, br and beans readers, the install import offer, the `--import`, `--mirror` and `--end-mirror` init flags, ledger `sync DIR`, the board mirror notice, `migrate --from beads|br|beans`, and the shadow differential audit. Version 0.61.0 is the last version with them. (basicly-8vyhd4a)

- The ten per-check guard scripts that no hook ran any more are removed from the core; `guard.py` runs those checks for Claude Code, Codex and Copilot, and their refusal cases are now guard fixtures. (basicly-p2eti4a.24969.61513)

- The `basicly board` command is gone, with its cockpit page, the board snapshot schema and the `board-schema` and `board-foreign` checks; `basicly loop session --json` no longer prints `grant_level`. The tracker web view stays: run `basicly tracker serve` (basicly-p2eti4a.42308).

### Fixed

- When two branches write the same comment or claim and merge, `basicly-tracker resolve` now repairs the ledger and keeps both writers. `compact` and `fsck` print that command. Before, no command repaired it. (basicly-bi81emt.14)

- `sync --vault` now fetches the vault head when its queue is empty, so after each clone syncs, each clone sees the other clones' writes without a separate `fetch --vault`. (basicly-hvjgw6j)

- The session brief no longer drops the newest earlier session when two sessions saved their prompts in the same second. A session that follows another now counts as the newer one, whatever the folder order. (basicly-lgs71nx)

- Tracker writes from released engines 0.61.0 and earlier work again with the current kit. The kit keeps the edge and provenance key names those engines read, as attributes only, until no supported engine reads them. (basicly-q14ze7o)

- An offline `sync --vault` now exits 1 with one error that names the events still queued: with an empty queue it reports that it could not fetch the vault head, and an urgent sync that passes its deadline names the queued count. (basicly-z8ol47o)

## v0.61.0 - 2026-12-04

Delta: v0.60.0..v0.61.0

This release makes one shared tracker work for more agents and more repositories. Two people or two machines that each add a child to one record no longer get the same id, which hid one of the two tasks (basicly-bi81emt.13). `vault-init --vault ADDRESS --prefix NAME` now also attaches a second repository to an existing vault, and shows the projects in it before it changes anything (basicly-bi81emt.2). The next commands that the tracker prints run as typed (basicly-bi81emt.8). `config .basicly/ledger set overseer_check true` switches on a check of `overseer` records (basicly-02fzp7n.4), also in a repository with a vault, where the new file `.basicly-tracker-settings.json` must be committed (basicly-0v388d4).

### Added

- `config .basicly/ledger set overseer_check true` makes the tracker refuse an `overseer` record without its value sections, with a classifier refusal as its failure, or closed with no after-measurement commit. At most two can have the status in progress; a vault claim does not set that status. `orch pace` shows the overseer share of the five_hour window. (basicly-02fzp7n.4)

- `vault-init --vault ADDRESS --prefix NAME` now also attaches a second repository to an existing vault. Without `--yes` it shows the projects in that vault and changes nothing. (basicly-bi81emt.2)

### Fixed

- In a repository with a vault, `config set` now switches `overseer_check` on and refuses every other setting by name. It ended in a stack trace before. (basicly-0v388d4)

- Two people or two machines that each add a child to one record no longer get the same id, which hid one of the two tasks. A new child gets a random number of five digits, such as `acme-a1b2.48213`. Existing ids stay the same. (basicly-bi81emt.13)

- The next commands that the tracker prints now run as typed. The version refusal, an unsettled claim, a retracted vault, `blocked`, `refine-sheet` and the import report named commands with a missing argument or an unknown option. (basicly-bi81emt.8)

## v0.60.0 - 2026-12-04

Delta: v0.59.0..v0.60.0

This release lets a Codex session write to the tracker from its sandbox: the sandbox needs to open only the folder of one vault (basicly-bi81emt.10), and `basicly tracker describe --json --vault-folder` prints that folder (basicly-bi81emt.11). `basicly-tracker mcp-config --client copilot` prints the entry that connects a Copilot session to the tracker (basicly-4zsx3bk.5). Each event in a local ledger now names the session that wrote it (basicly-4zsx3bk.13), and a refused claim prints commands that run as they are (basicly-mz1yxbd, basicly-bi81emt.3). `migrate --to-vault --retire` removes the frozen ledger archive after a check of every event; update every checkout first, because an older version refuses the new marker (basicly-taa6dud). The session start hook runs when the installed basicly is newer than the pinned version (basicly-l1thuf6).

### Added

- `basicly-tracker mcp-config --client copilot` prints the MCP entry for Copilot, and `basicly-tracker init --repo-skills` writes the tracker skill to `.agents/skills`. (basicly-4zsx3bk.5)

- `basicly tracker describe --json --vault-folder` prints the folder of the repository's vault on this machine in the field `folder`. It runs only the installed basicly, so a sandbox launcher can trust the code that answers. (basicly-bi81emt.11)

- `migrate LEDGER --to-vault --retire` removes the frozen `.basicly/ledger-archive` folder after it checks every event against the vault again. Update the tracker kit and `basicly` in every checkout first, because an older version refuses the new marker. (basicly-taa6dud)

### Changed

- Each event that a command writes to a local tracker ledger, except an import, now names the session that wrote it, so the work of Claude Code, Codex and Copilot can be told apart. Version 0.58.1 still reads and writes such a ledger. (basicly-4zsx3bk.13)

### Fixed

- The tracker writes a record from a sandbox that can write only the folder of one vault, and the `status` command of the tracker kit in a repository prints that folder in the field `folder`. (basicly-bi81emt.10)

- A vault claim that loses to another holder now prints one takeover sequence, `unassign ID --take --vault URL, then claim ID --vault URL`, in both the refused text and the `next` field; before, `next` named only the release. (basicly-bi81emt.3)

- The session start hook now runs when the installed basicly is newer than the version a repository pins, and no hook message tells you to install an older basicly. (basicly-l1thuf6)

- A vault claim with no agent session now prints a claim command that runs as it is, with the vault and a new session id, in place of a `NAME` to fill in. (basicly-mz1yxbd)

## v0.59.0 - 2026-12-04

Delta: v0.58.1..v0.59.0

This release gives each Codex and Copilot session its own name in the tracker, and a Copilot session can write to the tracker vault with no setup (basicly-4zsx3bk.3, basicly-4zsx3bk.12). Breaking: in a local ledger, a second session with the same holder name can no longer claim a record that another session holds; pass `--take` for a handover. `basicly release` can finish a release that merged but got no tag (basicly-nlhdigk). The permission catalog denies the plain forms of the gate bypass and the overseer as a subagent (basicly-cjroixt, basicly-qs7smc0), and the orchestrated-session rule says when a session deletes what it made (basicly-f5ohahl).

### Changed

- The tracker now reads the session id of Codex and Copilot, so each of their writes names its own session. A second session with the same holder name can no longer claim a record that another session holds in a local ledger: pass `--take` for a handover. (basicly-4zsx3bk.3)

- The permission catalog denies `git push` and `git commit` with `--no-verify` or `--no-gpg-sign` in the plain form too. (basicly-cjroixt)

- The orchestrated-session rule says that the session that completed a record deletes its worktrees, branches, backups and temporary files in the same session. (basicly-f5ohahl)

- With orchestration enabled, the permission catalog denies `Agent(overseer)`, because the overseer runs only as a main session. (basicly-qs7smc0)

### Fixed

- A Copilot session can now write to the tracker vault with no setup. Copilot sets a Git option that refuses bare repositories, and the tracker now names its own clone to Git explicitly. (basicly-4zsx3bk.12)

- `basicly release` with the pr delivery resumes a release whose commit merged but got no tag. When a workflow failed on that commit, the refusal names the way to repair it. (basicly-nlhdigk)

## v0.58.1 - 2026-12-04

Delta: v0.58.0..v0.58.1

This patch release lets agents run `basicly cleanup` without a permission prompt and denies its force form (basicly-p03cic8). `orch decide` now refuses a landing decision that the landing command would refuse: `--close` without `--delivery pr` or `--mode ci`, a lane with merge commits above its base, or a base branch that does not exist (basicly-2dmgp7b).

### Changed

- `orch decide` refuses a `basicly worktree merge` action before the decision is written when `--close` has neither `--delivery pr` nor `--mode ci`, when the lane holds merge commits above its base, or when its base branch does not exist. (basicly-2dmgp7b)

- The permission catalog allows `basicly cleanup` without a prompt and denies its force form. (basicly-p03cic8)

## v0.58.0 - 2026-12-04

Delta: v0.57.11..v0.58.0

This release adds `basicly cleanup`. A session removes its own merged worktrees, branches and scratch folders with one command, and each artifact that stays names the reason (basicly-7ekf8jf). `basicly cleanup --dry-run` lists the verdicts and deletes nothing. `orch pace` now prints how many tokens the live Orchestrator session reads per turn, and advises a handover above 150000 (basicly-f3o1ler).

### Added

- Add `basicly cleanup`. It removes a session's own worktrees and branches when the session made them, they are landed (patch-equivalent counts, a merge commit does not) and clean, and no live session or open record uses them. Each kept artifact names the failed condition. `--dry-run` changes nothing. `--end` also removes scratch folders. `--discard LANE` bundles an unmerged branch first. (basicly-7ekf8jf)

- `orch pace` prints the context size of the live Orchestrator session in tokens, and advises a handover to a new session above 150000 tokens. (basicly-f3o1ler)

## v0.57.11 - 2026-12-04

Delta: v0.57.10..v0.57.11

This patch release makes the tracker search find words in any order. `tracker list --query "conflict merge"` now finds each record that holds both words, so agents and people find a record without its exact words in order. A query can return more records than before, and the `tracker_list` MCP tool returns summaries (basicly-l56ye1i). `basicly release` pushes the tag only after every workflow that the merge commit starts is green, and its dry run names those workflows (basicly-jvcu50i).

### Fixed

- `basicly release` pushes the tag only after every workflow that the merge commit starts on the base branch is green. The dry run names those workflows. (basicly-jvcu50i)

- Tracker search finds words in any order. `tracker list --query "conflict merge"` returns each record that holds both words, or longer words that start with them, in any field or comment. The `tracker_list` MCP tool now returns summaries; use `tracker_show` for detail. (basicly-l56ye1i)

## v0.57.10 - 2026-12-04

Delta: v0.57.9..v0.57.10

This patch release makes the first steps with basicly easier. A create with no id prefix and a claim with no holder name now print the exact command to run, install says how to add the `basicly` command, and an old Python is told which version it needs. The commit command that install prints leaves out files that you had staged (basicly-o82kmi2). In a repository with no tracker record, you can commit a basicly upgrade without a claim. A commit that also holds a hand edit or any other file still needs a record (basicly-t90rkrp).

### Changed

- New users get commands they can paste: a create with no id prefix and a claim with no holder name the exact command, install says how to add the `basicly` command, and an old Python is told which version it needs. The commit command that install prints leaves out files that you had staged. (basicly-o82kmi2)

### Fixed

- In a repository with no tracker record, you can commit a basicly upgrade without a claim. A commit that also holds a hand edit or any other file still needs a record. (basicly-t90rkrp)

## v0.57.9 - 2026-12-03

Delta: v0.57.8..v0.57.9

This patch release makes basicly install in a new empty repository. One `basicly install` works without Node: it turns the Markdown check off in the new `basicly.toml`, prints how to turn it on, and prints the two commands for the first commit, which the hooks accept. Existing projects keep their Markdown check (basicly-bdmdgn6). A new project now joins an existing shared vault: write `.basicly-tracker.toml` with the `vault` and a new `prefix`, then run install (basicly-frwva71). The always-on instructions hold a short Writing Style section, and Copilot loads the shared text once (basicly-gtb19bg.68). `orch-overseer-guard` keeps the Overseer inside its own lane (basicly-02fzp7n.2), and a vault claim reports its whole time and is about 3 seconds faster (basicly-biqcqtz).

### Added

- `orch-overseer-guard` keeps the Overseer inside its own lane. It refuses a write, a commit or a shell command outside the allowed paths and commands, and it refuses a call that it cannot read. (basicly-02fzp7n.2)

### Changed

- Always-on instructions now hold a short Writing Style section, and Copilot loads the shared text once when the generated files are identical. (basicly-gtb19bg.68)

### Fixed

- `basicly install` works in a new empty repository without Node. It turns the Markdown check off in the new `basicly.toml` and prints how to turn it on. Existing projects keep their check. Install also prints two commands for the first commit, and the hooks accept it. (basicly-bdmdgn6)

- **A vault claim reports its whole time and is faster.** The claim report adds `total_s`, `note_s`, `pace_s`, `other_s` and a `slow` list of each part over 0.5 s. The orch pace start note is now written inside the claim process, not by a second tracker process, which cut about 3 s from a measured claim (basicly-biqcqtz).

- `basicly install` now connects a new project to an existing shared vault. Write `.basicly-tracker.toml` with the `vault` and a new `prefix`, then run install. The tracker kit installer does the same. (basicly-frwva71)

## v0.57.8 - 2026-12-03

Delta: v0.57.7..v0.57.8

This patch release adds the Overseer, one session that improves the orchestration from measured evidence. `orch start --role overseer` prints the start line with the model of the workspace, and the new `overseer` agent and its reference in the orchestration skill hold its loop, its record template and its limits (basicly-02fzp7n.3). One Overseer runs at a time, under exactly one live Orchestrator on the same machine: `orch-overseer-hook` refuses every tool call of any other overseer session and fails closed, and `orch overseer check` reports and stops a seat whose Orchestrator is gone (basicly-02fzp7n.1).

### Added

- One Overseer at a time: `orch-overseer-hook` admits an overseer agent session only under exactly one live Orchestrator on the same machine, renews its lease on each tool call and refuses every tool call of a second one; `orch overseer check|stop|sleep|release` manage the seat, and `orch lessons end-session` refuses while an Overseer lease is live. (basicly-02fzp7n.1)

- Orchestration kit: the `overseer` agent gated by `orch-overseer-hook`, reference `overseer.md`, Overseer steps for the orchestrator, ruleset entries, and `orch start --role overseer` (workspace model; Codex and Copilot refused). (basicly-02fzp7n.3)

## v0.57.7 - 2026-12-02

Delta: v0.57.6..v0.57.7

This patch release repairs the Orchestrator's retro gate and tightens the orchestration kit. Each `SessionStart` of an Orchestrator session now appends to an append-only start log instead of rewriting `started_at`, so a resumed session no longer locks `orch send`, `decide` and `approve` behind a retro it cannot write (basicly-4act08k). `orch decide` and `orch approve` give two decisions in one second their own stamps and relay files (basicly-qpr2xmr.3.43), a voided brief names its cause (basicly-qpr2xmr.3.44), `orch status` shows a session blocked by a git hook (basicly-qpr2xmr.3.45), and `orch approve` needs a board task for an item the person approves (basicly-qpr2xmr.3.48). `orch pace` names the sessions to stop when the five-hour projection is over 100% (basicly-qpr2xmr.3.42), and `orch send --order` carries today's stop line and refuses a new order at the stop (basicly-d3k86c1). The orchestrator tracker guard follows a plain `cd` to the workspace and refuses a write to another vault (basicly-kobnu5w), and its refusal names the cwd and the reset command (basicly-qpr2xmr.3.46). The orchestration skill asks for evidence before a claim (basicly-qpr2xmr.3.47), the swarm skill collects each reply from the agent's output file (basicly-4dokmth), the standalone vault commit hook prints one notice line (basicly-ivg3hdi), and `worktree merge --close` closes the record after a landing from the lane's own engine (basicly-se5m5vh).

### Added

- **The swarm skill collects each reply from the agent's output file.** `scripts/collect.py --lens LENS --dir DIR --output FILE` writes the agent's last reply as `DIR/LENS.md` and refuses an output with no reply; the skill now keeps the artifact under review outside `DIR` (basicly-4dokmth).

- **`orch pace` names the sessions to stop when the five-hour projection at reset is over 100%.** Its `stop:` line lists idle sessions first, then working sessions from the lowest priority, down to the number that fits (basicly-qpr2xmr.3.42).

### Changed

- `orch send --order` adds today's stop line from `orch pace` to the order's limits. `orch send --order` and `orch start --role worker` refuse a new order at or over today's stop and name `orch pace`; a `--purpose repair|stop` exempt use still passes. (basicly-d3k86c1)

- **The orchestration skill asks for evidence before a claim.** It tells the orchestrator to cite a tool's file:line before it states how the tool behaves, to start a design proposal with an inventory of existing code, to pass the model on every Agent call, and to reset the working folder before a tracker write (basicly-qpr2xmr.3.47).

- `orch approve` refuses an item the person approves, such as `reversible-delete`, `rule-change`, `deploy` or `settings-file-edit`, unless `--board-task ID` names the board task that shows it to the person, and the relay carries `Board task: ID`; the `orch decide` refusal of these items names that route. (basicly-qpr2xmr.3.48)

### Fixed

- Each `SessionStart` of an Orchestrator session appends one line to the append-only `.orchestrator/starts.jsonl` and no longer rewrites `started_at`; `orch retro add`, `--for-session` and the retro lock read runs from that log, so a resumed session neither skips a retro nor takes another run's records. (basicly-4act08k)

- **The standalone vault commit hook prints one notice line, not the JSON report.** A commit that it accepts with a warning now shows one stderr line that starts with `notice:` and names the claim command to run, as the Lefthook runner does. A refusal still shows the refusal and the next command (basicly-ivg3hdi).

- The orchestrator tracker guard lets a plain `cd` to the workspace, or the workspace ledger path, decide where a tracker write lands. It keeps the session folder in the check for any `cd` or wrapper it cannot follow, reads every kit write verb and `--vault`, and refuses a write to another vault. (basicly-kobnu5w)

- `orch decide` and `orch approve` now give a second decision in the same second the next free second as its entry stamp and its own relay file, so it no longer fails after its entry is written, and `orch void` and the one-use check of `orch accept` tell the two apart. (basicly-qpr2xmr.3.43)

- **orch names what voided the Orchestrator's brief.** When a session start, such as a context compaction, voids an earlier `orch brief`, `orch decide` and the other gated commands now refuse with the start's source and time, the time of the voided brief, and `run: orch brief` (basicly-qpr2xmr.3.44).

- `orch status` now shows a session as `blocked`, with the stage and check that refused, after a git hook refuses its commit or push. Before, such a session still showed as `working`. The next successful commit or push, or `orch state set --state`, clears it. (basicly-qpr2xmr.3.45)

- **orch-guard names the cwd and the reset command.** When it refuses an Orchestrator tracker write because the session cwd is inside a project, the refusal now names that cwd and the exact `cd <workspace>` command that resets it (basicly-qpr2xmr.3.46).

- **`basicly worktree merge --close` now closes the record after a landing run from the lane's own engine.** It still prints the command that cleans up the lane from the base and exits 1 until that cleanup runs (basicly-se5m5vh).

## v0.57.6 - 2026-12-01

Delta: v0.57.5..v0.57.6

This patch release keeps agents away from credential stores, adds install profiles and lands a lane that is behind main without a rebuild. A new credential-read-guard hook refuses a command that reads the GitHub, Copilot, Claude Code or Codex credential store, and a token-redaction hook hides GitHub tokens in command output (basicly-i0yyjj1). Four Read deny rules for the same stores are now projected into `.claude/settings.json` (basicly-nsq2469). `basicly install --profile gates-only` installs only the hooks and permissions (basicly-gtb19bg.29.2), and switching `[orchestration]` off removes what it projected (basicly-gtb19bg.29.3). `basicly worktree merge --delivery pr` replays a lane that is behind `origin/main` and refuses a conflict or a changed diff (basicly-mjugs61). A pre-commit hook now sees exactly the staged tree (basicly-bi5t8q6). The tracker kit prints daily flow metrics with `cli.py flow` (basicly-6the8p5), mark-ready accepts a record claimed through a vault (basicly-0xk0yd0), and tracker commands no longer refuse after uv relinks the same wheel (basicly-r591i7x). basicly never writes or runs a Lefthook older than the checkout's pin (basicly-balh9i8), and worktree merge refuses a Lefthook pin raise before the merge starts, so the base is never left mid-merge (basicly-90xjln8). worktree cleanup no longer refuses a lane whose Lefthook binary the engine cannot verify (basicly-ms8h7p3). `orch pace` plans for the five-hour window first, with a weekly guard (basicly-zckf25d).

### Added

- The tracker kit prints daily flow metrics with `cli.py flow .basicly/ledger --days 7`: records delivered per UTC day (closed after a ci-verified landing), their median lead time from first claim to close, and the oldest open record that `mark-ready` marked. (basicly-6the8p5)

- `basicly install --profile gates-only` installs only the git hooks, agent hooks and permissions: no always-on instructions, skills, agents or output styles. `--profile full`, the default, installs everything, and switching profiles removes what the other profile projected. (basicly-gtb19bg.29.2)

- Agents can no longer print a credential store: a new `credential-read-guard` hook refuses a Bash command, Read or Grep that reads, or a Grep of a folder that holds, `~/.copilot/config.json`, `~/.config/gh/hosts.yml`, `~/.claude/.credentials.json` or `~/.codex/auth.json`, and a `token-redaction` hook replaces a GitHub token in Bash output with `[redacted:github-token]`. (basicly-i0yyjj1)

- **`basicly worktree merge --delivery pr` lands a lane behind `origin/main` without a rebuild.** It replays the lane onto `origin/main` in a candidate worktree, never moves the lane branch, and refuses a conflict or a changed three-dot diff. A lane that changes the engine gets the command to run from the candidate (basicly-mjugs61).

- **basicly projects four Read deny rules for credential stores.** `permissions.yaml` gains the `credential-read` deny rule, and `basicly permissions-build` writes `Read(~/.copilot/config.json)`, `Read(~/.config/gh/hosts.yml)`, `Read(~/.claude/.credentials.json)` and `Read(~/.codex/auth.json)` into `.claude/settings.json`, beside the credential-read-guard hook (basicly-nsq2469).

### Changed

- **`orch pace` plans for the five-hour window first.** A `five_hour target` line shows the projection against 100% at the reset and the working sessions that reach it. The seven-day budget and stop hold sessions only from `weekly_guard_from_pct` in `pace.json` (default 50% used); below it a `weekly guard` line says it does not bind (basicly-zckf25d).

### Fixed

- **mark-ready accepts a record claimed through a vault.** A vault claim leaves the record open in the tracker view, so mark-ready refused it as not in progress. An open record that has a holder now counts as in progress, so its holder can mark it ready for delivery (basicly-0xk0yd0).

- **`basicly worktree merge` no longer leaves the base mid-merge on a Lefthook pin raise.** Before it merges a lane, or fast-forwards after a pull request, that raises `min_version`, it installs the bundled Lefthook in the base when that meets the pin, and otherwise refuses before the merge starts and names the command (basicly-90xjln8).

- **basicly never writes an older Lefthook over a newer pin.** When the checkout's `.basicly/lefthook.yml` pins a newer `min_version` than the running basicly bundles, `hooks-build` refuses before it writes and names the install command; `worktree create` and `cleanup` refuse before they change anything; a binary that meets the pin stays (basicly-balh9i8).

- **A pre-commit hook now sees exactly the staged tree.** Untracked files no longer enter the hook snapshot. A commit without the hook files is refused with `git add lefthook.yml .basicly/lefthook.yml .basicly/core/hooks`; install prints it too (basicly-bi5t8q6).

- **Switching `[orchestration]` off now removes what it projected.** `basicly install` removes the `Agent(orchestrator)` deny rule and the empty `.agents/roles/` folder. Only rules that basicly adds from this version on, recorded in `.basicly/state/permissions.json`, are removed; a hand-written rule stays, and so does a rule an older version added (basicly-gtb19bg.29.3).

- **`basicly worktree cleanup` no longer refuses a lane when the engine cannot verify its Lefthook binary.** An engine without its prepared Lefthook artifacts now archives the lane's `.basicly/bin` and removes the lane without `--force`; an untracked file still refuses and is named (basicly-ms8h7p3).

- **Tracker commands no longer refuse when uv installs the same wheel again by hard link.** A new link changes only a kit file's change time; the kit loader now reads the files again and loads when their bytes are unchanged. A rewrite during loading still refuses, also one that keeps the size and restores the modification time (basicly-r591i7x).

## v0.57.5 - 2026-12-01

Delta: v0.57.4..v0.57.5

This patch release fixes the hook runner and the pull request landing. basicly bundles Lefthook 2.2.3, so an install no longer writes the older 2.2.2 runner over a checkout that pins 2.2.3 (basicly-td3ejm0). A refused pull request push prints git's own output, with secrets and machine paths redacted (basicly-fcitete). The pull request push runs from a checkout whose Lefthook meets the pushed pin, so a Lefthook bump lands with no manual binary copy (basicly-nfyxlc0).

### Changed

- **basicly bundles Lefthook 2.2.3.** The bundled hook runner moves from 2.2.2 to 2.2.3, each asset checked against the upstream checksums file. Lefthook 2.2.4 is skipped: it splits a quoted `{1}` argument at a space, and 2.2.3 passes it whole (basicly-td3ejm0).

### Fixed

- **A refused pull request push now shows why.** `basicly worktree merge --delivery pr` prints the last lines of git's own output, such as the pre-push hook's cause, beside the refusal, with secrets and machine paths redacted (basicly-fcitete).

- **A Lefthook version bump lands without a manual binary copy.** The pr delivery push runs from the base checkout when its Lefthook meets the pushed pin, and otherwise from the lane worktree, so the pre-push hook no longer refuses a lane that raised the pin (basicly-nfyxlc0).

## v0.57.4 - 2026-11-30

Delta: v0.57.3..v0.57.4

This patch release makes Orchestrator decisions safer to relay. `orch goal check` runs every check of `orch goal set` and prints the digest before the owner is asked (basicly-p565dkr). `orch decide` and `orch approve` write each relay to a file and print only its path, and `orch relay send` sends that file unchanged, so a refused decision is never relayed (basicly-20sy4xi). `orch decide --pr-base` takes a pull request push, its merge and the base push as one action that `orch accept` compares (basicly-9k9ysd8).

### Added

- **`orch goal check` checks a goal before the owner is asked.** `orch goal check --repo NAME --goal TEXT --proof COMMAND [--replace]` runs every check of `orch goal set`, prints the goal digest and writes nothing. It never calls the confirmation source, so a proof without the repository name is refused before a board task exists (basicly-p565dkr).

### Changed

- **`orch decide` and `orch approve` write the relay to a file, not the screen.** Each writes its message to a new file under `relays/` in the orch store only after the record write succeeds, and prints the path and entry stamp. `orch relay send --file PATH --to NAME` sends that file unchanged through the mail adapter, so a refused decision can never be relayed (basicly-20sy4xi).

- **`orch decide --pr-base BRANCH` takes a pull request push, its merge and the base push as one action.** A push to the base branch is accepted only after a `gh pr merge N` line for the same pull request, and a refused push names this command form instead of leaving the merge to the reason (basicly-9k9ysd8).

## v0.57.3 - 2026-11-30

Delta: v0.57.2..v0.57.3

This patch release makes the release report tell verification and publication apart for a landing through a pull request. A pr delivery landing now records the CI wait as a `verify` stage and the GitHub merge as a `merge` stage, and `basicly usage release TAG` labels them verification and publication (basicly-ffo5okw).

### Changed

- **A pr delivery landing records the CI wait and the GitHub merge as separate stages.** The landing timing now shows a `verify` stage for the CI proof and a `merge` stage for the merge, and `basicly usage release` labels them verification and publication (basicly-ffo5okw).

## v0.57.2 - 2026-11-30

Delta: v0.57.1..v0.57.2

This patch release makes the release report explain repeated landings and fixes two orchestration tools. `basicly usage release TAG` now shows how long each landing waited for the landing lock (basicly-3vew9sd) and names why a check ran again after a failed landing (basicly-rhq1dqu). `orch pace` keeps the active work from before a five_hour reset and lets a stored owner stop rule the daily state (basicly-or5vxco). The Orchestrator guard refuses edits and tracker writes inside a housed project from any folder, and now sees shell commands (basicly-vv5aet5).

### Added

- `basicly worktree merge` records how long a landing waited for the landing lock, and `basicly usage release` prints that queue wait per landing (`unknown` for older landings) and each failed landing with the start of the next one (basicly-3vew9sd).

- **`basicly usage release` names why a check ran again.** After a landing that did not merge, the report prints a `rerun:` line per check with the changed inputs that verify found, or the redacted result line of the failed landing, or says the reason is unknown for older entries (basicly-rhq1dqu).

### Fixed

- **`orch pace` keeps the active work from before a five_hour reset, and a stored stop rules the today state.** A reset no longer cuts the active time to a few minutes and the burn to a near-zero window average. With an owner stop for today, the today line says over or under today's stop; the budget stop is shown only as information (basicly-or5vxco).

- **The Orchestrator guard refuses edits and tracker writes inside a housed project from any folder.** An Edit from a session folder inside a project, and a tracker write (comment, create, claim, close, update) whose folder, cd, -C, --directory or ledger path is in a project, are refused with the project named. Reads pass. The orchestrator agent hands Bash to the guard (basicly-vv5aet5).

## v0.57.1 - 2026-11-30

Delta: v0.57.0..v0.57.1

This patch release makes landings and releases safer to run side by side, and adds a release report. `basicly release` holds the landing lock for its whole run (basicly-y123jhz), `basicly worktree create` forks a lane from the fetched upstream of its base (basicly-a2rzvz3), and `basicly worktree merge --close` resumes after a GitHub merge that left no landing evidence (basicly-d1exn2t). `basicly usage release TAG` reports each record's landing stages and tokens (basicly-2fzw3jk), and `orch decide` warns on a bare `gh pr merge` in a landing-tool repository (basicly-2hhswid).

### Added

- `basicly usage release <tag>` reports each record of a release: its landing stages, landings that did not merge, dispatch time and tokens (uncached, cached read, cached write, output; never cost), and the release window beside the lanes' landing time. Missing data prints `unknown` (basicly-2fzw3jk).

- `orch decide` warns when a `push` action names a bare `gh pr merge` for a repository listed in `tool_repos` of `landing.json` in the orch store, and names `basicly worktree merge LANE --bead ID --delivery pr`: only the landing tool writes the landing-verification artifact that the tracker close needs. (basicly-2hhswid)

### Fixed

- **`basicly worktree create` forks a lane from the fetched upstream of its base.** When the base tracks a remote branch, the lane starts from it after a fetch, not from local commits another session has not pushed. The tool prints the commit it forked from and lists each local commit it left out. A failed fetch refuses and names the command to rerun (basicly-a2rzvz3).

- `basicly worktree merge --close` resumes after an interruption between the GitHub merge and the landing evidence: it rebuilds the evidence from the merged pull request and its green runs, without a second merge. Evidence written before 0.57.0 is named as such, with the manual confirm and close (basicly-d1exn2t).

- **`basicly release` holds the landing lock for its whole run.** A `basicly worktree merge` started during a release refuses and names the release. A release refuses to start while a landing holds the lock, and names that lane (basicly-y123jhz).

## v0.57.0 - 2026-11-30

Delta: v0.56.1..v0.57.0

This release adds `basicly worktree merge --close`, which confirms a landed record from the landing workflows and closes it without a local test run, and tightens the Orchestrator kit. `orch send --order` and `orch start --role worker` need a goal of today (basicly-r0rnpgq), `orch approve` takes the settings-file-edit class (basicly-8f1fpmw), and `orch pace` prints a daily seven-day budget (basicly-3tzo1ma). The discard-guard hook refuses every force-push in an agent session (basicly-0xbq6hb), the pre-commit hook fails a commit whose fixer fails (basicly-shx1113), and help and refusals name the tracker, not the retired `br` binary (basicly-vkh0.42, basicly-kudncgc).

### Added

- The discard-guard hook refuses `git push` with `--force`, `-f`, `--force-with-lease`, `--force-if-includes` or a `+refspec` in an agent session; no approval prefix passes it, because a force-push stays with the owner. The refusal names the route: `basicly worktree merge NAME --bead ID --delivery pr` pushes the new head to a `pr/` branch. (basicly-0xbq6hb)

- `orch approve` and `orch decide` know the item class `settings-file-edit`, an edit of a harness settings or hooks file such as `settings.json` or `.codex/hooks.json`: `orch approve` relays the person's approval of it, and `orch decide` refuses it and names `orch approve`. (basicly-8f1fpmw)

- `basicly worktree merge NAME --bead ID --close` confirms the record from the landing workflows that proved the merged tree and closes it, without a local test run. It refuses by name a planned check those workflows do not run. A second run of a landed lane does only the missing confirm or close (basicly-efx5o7w).

### Changed

- `orch pace` measures the 7-day burn over the active time of the last 3 hours, drops the 7-day projection at reset, and adds a `seven_day today` line: daily budget, use since 00:00 UTC, today's stop (or an owner stop from `pace.json`) and `over daily budget`. The 5-hour burn also shows the last 30 minutes; a 7-day hold makes the sessions line `no new session`. (basicly-3tzo1ma)

- The `decompose`, `policy scaffold` and `loop` help and the tracker comment refusal name the tracker, not the retired `br` binary (basicly-kudncgc).

- `orch send --order` and `orch start --role worker` now need `--repo NAME` and refuse a project with no goal of today. `--purpose repair|stop --purpose-record ID` with an open record passes without a goal at most 3 times a UTC day; each use is written on the orchestration record and counted in `orch brief`, and the fourth is refused and names `orch goal set`. (basicly-r0rnpgq)

- Refusals of the tracker write seam and the `basicly verify` help now name the tracker, not the retired `br` binary: `tracker create names no title` replaces `br create names no title`, and `--issue` records a tracker gate (basicly-vkh0.42).

### Fixed

- The pre-commit hook fails the commit when a `fix_command` exits non-zero or cannot start, and names the check and its exit code; before, it printed the exit and went on. A check with `inputs` and no `staged_suffix` passes the staged paths to its `fix_command` only with `fix_paths = true`, as before 0.55.0. (basicly-shx1113)

## v0.56.1 - 2026-11-30

Delta: v0.56.0..v0.56.1

This patch release closes a gap in the local-test guard and corrects one v0.56.0 note. The guard strips assignments, `taskset` and runners such as `nice` or `uv run` in any order, so a whole-suite or folder run behind `nice taskset -c 0-3` is refused, and it reads the `taskset` cpu list right. `basicly release` prints one `orch install --release` line with a `NAME=RECORD` placeholder, not one per project kit (basicly-qi3nl7j).

### Fixed

- **The local-test guard finds a test set behind any mix of prefixes.** It strips assignments, `taskset` and runners such as `nice` or `uv run` in any order, so `nice taskset -c 0-3 pytest` is refused. The v0.56.0 note was wrong: `basicly release` prints one `orch install --release` line with a `NAME=RECORD` placeholder (basicly-qi3nl7j).

## v0.56.0 - 2026-11-30

Delta: v0.55.0..v0.56.0

This release makes `basicly release` end with the commands that install the new version, and lets the local-test guard run the planned checks of a held record. The release and its dry run print the global `basicly` install, the global `orch` install and the `orch install --release` line for each project kit (basicly-q0w5rr5). The guard reads held records at status open as well as in progress, and a `taskset -c LIST` prefix no longer hides a whole-suite run from it (basicly-b48jst1).

### Added

- `basicly release` and its dry run end with the commands that install the new version: the global `basicly` install, the global `orch` install and the `orch install --release` line for each project kit (basicly-q0w5rr5).

### Fixed

- **The local-test guard runs the planned checks of a held record after its lane merged, and refuses a test set behind taskset.** It now reads held records at status open as well as in_progress, so a planned `pytest FILE -k NAME` of a claimed record runs; a `taskset -c LIST` prefix no longer hides a whole-suite or folder run from it (basicly-b48jst1).

## v0.55.0 - 2026-11-29

Delta: v0.54.0..v0.55.0

This release lets the Orchestrator answer the write approvals of a delegated Claude Code turn, and records the owner's daily goals. `orch delegate --vendor claude --approvals orchestrator` runs the turn with a permission prompt tool, so each Write or Edit inside the lane waits for `orch approval answer ID allow|deny`; Bash, other tools, paths outside the lane, settings and hook files, and no answer within 600 s are denied (basicly-qpr2xmr.4.11). `orch goal set` stores one owner-confirmed goal per project per day on the orchestration record through a confirmation source, and `orch brief` prints today's goals (basicly-003qj5g).

### Added

- `orch goal set --repo NAME --goal TEXT --proof COMMAND [--replace]` stores one owner-confirmed goal per workspace project per day on the orchestration record, through the confirmation source `.orchestrator/bin/confirm`; with none it refuses and names the remedy. `orch brief` prints today's goals. (basicly-003qj5g)

- **A delegated Claude Code turn can ask the Orchestrator before it writes.** `orch delegate --vendor claude --approvals orchestrator` sends each Write or Edit inside the lane to `orch approval answer ID allow|deny`; Bash, other tools, outside paths, settings and hook files, and no answer in 600 s are denied (basicly-qpr2xmr.4.11).

## v0.54.0 - 2026-11-29

Delta: v0.53.0..v0.54.0

This release makes the Orchestrator record a retrospective in every session. `orch retro add` writes one retro comment on the orchestration record and refuses improvement ids that do not exist, lack the label `orchestration-kit` or predate the session, and `orch lessons end-session` refuses an Orchestrator session without one (basicly-gdrqq3r). When a session ends without a retro anyway, the next Orchestrator session cannot relay until `orch retro add --for-session` records it (basicly-79gdxnz).

### Added

- **A missed retrospective locks the next Orchestrator session.** When the previous Orchestrator session ended with no retro comment, `orch decide`, `approve`, `send`, `report`, `start` and `void` refuse until `orch retro add --for-session S` records it. Its ids must be created between that session's start and the current one. Sessions from older kits do not lock (basicly-79gdxnz).

- **`orch retro add` records a session retrospective, and the Orchestrator cannot end a session without one.** It writes one retro comment on the orchestration record and refuses an improvement id that does not exist, lacks the label `orchestration-kit` or predates the session. `orch lessons end-session` refuses the Orchestrator session that has no retro comment (basicly-gdrqq3r).

## v0.53.0 - 2026-11-29

Delta: v0.52.0..v0.53.0

This release makes parallel agent sessions claim work without failing. A joined claim no longer takes over a slow but working share, so concurrent claims under CPU load land instead of ending unsettled (basicly-w4wq0qt). `basicly verify --ci --shard` keeps listed tests in shards of their own (basicly-7c7x4se). The local-test guard now runs in Codex and Copilot sessions and refuses a run over an unchanged test file (basicly-1co00la, basicly-86kkguk). `basicly check` refuses a verify check that puts tests or a whole-folder fixer into the git hooks (basicly-cgy5s8z). orch gains `cleanup-check`, `owner-delete`, decision facts and a one-use `accept` (basicly-vw03z6i, basicly-mws2d57, basicly-i290mll, basicly-397uh20).

### Added

- **The local-test guard also runs in Codex and Copilot sessions.** Codex runs it on its Bash tool, and Copilot on its bash and powershell tools, where it denies with `permissionDecision: "deny"` and the same reason. A command that starts with `cd DIR &&` is now checked against that checkout (basicly-1co00la).

- **`basicly check` refuses a verify check that puts a test run or a whole-folder fixer into the git hooks.** A check in mode fast or staged that runs pytest, vitest, jest or `npm test`, a `fix_command` that runs a test runner, and a `fix_command` that names a folder are each refused by name, with the change to make (basicly-cgy5s8z).

- **Decisions name their facts, and a changed fact voids a relay.** `orch decide --fact` lists the facts; `orch void --stamp` voids an open relay, and `orch accept` refuses it (basicly-i290mll).

- **`orch owner-delete` writes a verify-first delete script for the owner.** The script checks every archive before it deletes anything; the kit itself deletes nothing (basicly-mws2d57).

- **`orch decide --pr-head` checks a pull request push.** A decision that pushes to a pull request must name its head branch, and the pushed branch must equal it (basicly-oi6d2zq).

- **`orch cleanup-check` shows what a delete would lose.** For each path it prints the git status, the commits on no remote branch and the repositories that borrow its objects, and exits 1 when it finds any. It runs only read-only git (basicly-vw03z6i).

### Changed

- **`basicly verify --ci --shard` keeps listed tests in shards of their own.** No two tests named in `tests/shard_apart.json` share a CI shard, and the suite and the check placement read the same list. A list longer than the shard count is refused by name. Here, the load-sensitive claim tests no longer run beside the heavy concurrency tests (basicly-7c7x4se).

- **The local-test guard refuses a run over a test file the branch did not change.** A single-file `pytest` run is allowed when git shows the file changed, staged or untracked, when it differs from the merge-base with `origin/main`, or when an in-progress record you hold plans it in review; otherwise the guard names the file and the allowed form (basicly-86kkguk).

- **`basicly release-checks` runs no pytest check except the live-ledger tests.** It names each other local pytest check as not run, because CI runs them, and it runs the live-ledger tests on at most 4 workers when their inputs changed since the last tag (basicly-b4nbnik).

- **The waivers census no longer runs in the local git hooks.** It runs in mode full only, and as a local-only check every landing still runs it, so a docs-only commit or push is faster (basicly-pyi864n).

- **The live-ledger tests no longer run in the local git hooks.** pytest-live-ledger runs in mode full only. `basicly release-checks` still runs it before a cut, and ledger-fsck still checks the ledger on each commit that changes it (basicly-yczozzq).

### Fixed

- **`orch accept` refuses a relay it has already accepted.** It records the entry stamp of each accepted one-use decision or approval in the Orchestrator store, and a second accept of the same stamp is refused with the time of the first use. A refused accept does not use up the relay (basicly-397uh20).

- **A pre-commit fixer runs only for the staged files its check covers.** When no staged file matches a check's inputs, its fix command no longer runs, and when files match, only those files are passed and one line names the fixer. A docs-only commit in a consumer no longer reformats whole folders (basicly-lw88b8p).

- **A joined claim no longer takes over a slow but working share.** The share that leads on a clone now writes its progress stamp before and after each git step, so the other sessions on that clone take over only when one git step has made no progress for 5 s. Under CPU load, concurrent claims land again instead of ending unsettled (exit 4) (basicly-w4wq0qt).

## v0.52.0 - 2026-11-28

Delta: v0.51.0..v0.52.0

This release makes landings safe to run on this machine and makes the tracker and orch explain their refusals. A landing no longer runs a local test set, refuses a lane engine older than its base and names a lock whose process is gone. `basicly install --overwrite-scaffolds` no longer replaces a scaffold you edited. The Orchestrator must run `orch brief` first, and `orch start` needs `--role`.

- Landing: a local-only pytest check is not run in a landing, and a failed local check prints its redacted detail, last lines and log path (basicly-ntiyc0p). A landing from a lane whose head lacks the base commit stops before any check, and a dead lock holder is named with the unlock command (basicly-lcqkdj7).
- Install: the bare `--overwrite-scaffolds` refuses before any write when a scaffold was edited, and a named file keeps its old text in a backup (basicly-3vp4pv1).
- Tracker: the remedy names the placeholder text that leaves a record owing (basicly-2ygpes6), and the write seam names every verb it accepts (basicly-i1qclzg).
- Orchestrator: `orch brief` comes first (basicly-i64gkax), `orch start` needs `--role` (basicly-sn2i491) and starts workers through the session adapter (basicly-aq3oty2), `orch approve` takes the owner's own words for a gate exception (basicly-aed6ydf), `--project-record` covers housed projects (basicly-n0imjbe), the guard hook refuses `core.hooksPath` (basicly-xtq1ndq), and refusals name every failing risk and the resolved repository (basicly-pdbwf9u, basicly-s64vu7b). `orch send --order` says "printed, not sent" (basicly-4fp1vv3). The orchestration skill gains a "Checks before you act" list (basicly-d3hmlqh).

### Added

- **The Orchestrator runs `orch brief` first.** Until `orch brief` ran in the Orchestrator session, `orch decide`, `approve`, `send`, `report` and `start` refuse by name, and each owner turn gets one line naming the missing start steps; `orch status`, `state`, `record`, `accept` and `brief` stay open (basicly-i64gkax).

- `orch decide` and `orch approve` take `--project-record` for a housed project record, and `orch accept` accepts a relay on that record. (basicly-n0imjbe)

- **The orch guard hook refuses a command that sets `core.hooksPath`.** In the Orchestrator session a Bash command that turns hooks off or redirects them is refused before it runs, and the orchestration skill says never to disable hooks, even in a read-only command (basicly-xtq1ndq).

### Changed

- `orch send --order` prints "printed, not sent" before the order, so nobody takes the printed order for a delivered one. (basicly-4fp1vv3)

- `orch start --role worker` starts the session through the workspace session adapter `.orchestrator/bin/session`, and refuses by name when there is none. (basicly-aq3oty2)

- **The orchestration skill has a "Checks before you act" list.** It says to run `orch status` before acting on an idle notice, to check git state before a cleanup proposal, to name full commit hashes in proofs and to run workspace tracker writes with an explicit folder (basicly-d3hmlqh).

- **A refused orch record write names the repository it resolved.** When the ledger holds no such record, the refusal names the repository orch wrote to and says to run orch from the repository that holds the record (basicly-s64vu7b).

- **`orch start` needs `--role`.** A call such as `orch start --name X` with no `--role` now fails with a usage error; it used to print a command that started a second orchestrator. `orch start` also refuses `--role orchestrator` while an Orchestrator session is live, and a printed launch command starts with "printed, not started" (basicly-sn2i491).

### Fixed

- **The tracker names the placeholder that leaves a record owing Context or criteria.** A record whose description or criteria hold text such as `<risk>` or `TODO` is still written, and its remedy now names each placeholder text and says to put literal angle-bracket text in backticks or reword it. (basicly-2ygpes6)

- **`basicly install --overwrite-scaffolds` no longer replaces a scaffold you edited.** With no name it refuses before any write when a scaffold differs from the text install last wrote there, names each file and prints `basicly install --overwrite-scaffolds <file>`; naming the file replaces it and keeps the old text in a backup that never overwrites an older one. (basicly-3vp4pv1)

- **`orch approve` takes the person's own words for a test, gate or hook change.** The approval is good for one use and refuses `--diff`; `orch decide` still needs `--council` for those items, and a refused approve names the command that takes the item (basicly-aed6ydf).

- **The tracker names every write form it accepts.** `basicly tracker write --` now lists review and confirm when it refuses an unknown verb, and `cli.py comment --help` in a vault repository also names the ledger form `cli.py comment DIRECTORY RECORD --text TEXT`. (basicly-i1qclzg)

- **A landing refuses to run a lane engine older than its base, and names a dead lock.** When the merge runs from a lane whose head lacks the base commit, it stops before any check, names both commits and prints the rebase command. A landing lock whose process is gone is named with `basicly worktree unlock --lane LANE`. (basicly-lcqkdj7)

- **A landing runs no local test set and shows why a local check failed.** A local-only pytest check is skipped with one line naming the owner rule. A failed one prints its redacted detail, last 15 lines and log path; exit 126 is named an infrastructure error. (basicly-ntiyc0p)

- `orch decide` and `orch approve` name every failing `--risk` in one refusal and print an example command that passes. (basicly-pdbwf9u)

## v0.51.0 - 2026-11-27

Delta: v0.50.0..v0.51.0

This release makes local hooks fast and the tracker cheaper to read. Local hooks now run only seconds-long checks of staged files, and CI runs the rest. A warm read of a vault-backed tracker costs about 0.25 CPU s in place of 2. The always-on instructions are 16 percent shorter. Seven verification skills and seven more agents pin a Claude Code effort level. `orch delegate --list` shows what each coding-agent adapter can do.

- Hooks: local hooks run only seconds-long staged checks, and 24 checks move to mode `full` in CI (basicly-1513mc2). The local-test-guard hook allows a redirection such as `2>&1` after one test file (basicly-kdrlpaz). A pre-commit job that deletes or renames a file no longer fails the commit (basicly-w7xw7d9). The tracker claim block escapes its paths (basicly-7b2t44m).
- Tracker: a warm `basicly tracker items` on a vault-backed ledger checks its cache first and caches the template, so it costs about 0.25 CPU s and 48 MB (basicly-d1jt69u, basicly-upl5dtl).
- Worktree: `basicly worktree merge --delivery pr` waits for every pull_request workflow before it merges (basicly-2gtixnl), and `basicly worktree cleanup` deletes a landed lane's retry and PR branches on origin (basicly-dtpch5y).
- Guidance: CLAUDE.md goes from 11891 to 9998 characters and catalog lint refuses every emphasis marker (basicly-43ys5ak, basicly-a1gy5du). The `harness-loop` and `swarm` skills follow the current Anthropic prompting guidance (basicly-qag8oms, basicly-na5at2u). The Tired Engineer style repeats each command and fact in full (basicly-5n3vn14). The `designer` agent applies terminal UI rules (basicly-vec4m5f).
- Effort: seven verification skills pin effort `high` (basicly-29aakqv), seven more agents pin an effort level, and catalog loading refuses an unknown effort value (basicly-h3muqik).
- Orchestrator: each coding-agent adapter declares its capabilities, and a turn that needs an undeclared one is refused before any process starts (basicly-qpr2xmr.4.10).
- Orchestrator tools need a reinstall from the tag, because `uv tool upgrade` ignores a tag pin: `uv tool install --force "basicly-orch @ git+https://github.com/niksavis/basicly@v0.51.0#subdirectory=packages/basicly-orch"`.

### Added

- Seven more catalog agents pin a Claude Code effort level: `auditor`, `researcher` and `designer` run at high, `decider`, `curator` and `validator` at medium, and `tester` at low. Catalog loading now refuses a `claude.effort` value outside low, medium, high, xhigh and max on an agent or a skill (basicly-h3muqik).

- **`orch delegate --list` shows each coding-agent adapter, its origin and its capabilities.** Each adapter declares `names_session`, `resumes_read_only`, `read_only` and `lane_edits`. A turn that needs an undeclared capability is refused before any process starts. A broken plugin in `basicly_orch.adapters` is refused by name, and the built-in agents still run (basicly-qpr2xmr.4.10).

### Changed

- **Local hooks run only seconds-long checks of staged files; CI runs the rest.** Upgrade note: 24 checks move to mode `full`; markdownlint lints only staged files in your configured globs, and basicly-gates.yml has no full-scope lint step; docs/how-to/wire-up-the-verify-gate.md names each (basicly-1513mc2).

- Seven verification skills (`root-cause`, `falsify-first`, `repair-in-place`, `validate-as-consumer`, `interface-facts`, `decompose-plan`, `best-practices-audit`) pin Claude Code effort `high` for the turn they load in. A live probe on Claude Code 2.1.332 showed that a skill's effort applies when the model loads it (basicly-29aakqv).

- **The always-on instructions are 16 percent shorter, and catalog lint refuses every emphasis marker.** Skill pointers and procedure detail move into the skills they name, duplicates go, and the emphasis budget drops to 0. With the Kanban rewrite of basicly-a1gy5du, CLAUDE.md goes from 11891 to 9998 characters (basicly-43ys5ak).

- The Tired Engineer output style now tells the agent to repeat in full each command and fact a message needs, so a reader never has to look back at an earlier message. (basicly-5n3vn14)

- **The Agentic Kanban rules use fewer words.** The same 11 rules and every limit stay; the fragment goes from 2886 to 2608 characters (basicly-a1gy5du).

- The best-practices-audit checklist asks for at most one short reason per skill rule, and a test keeps the harness-loop and swarm safety rules and the high effort pins of the seven verification skills. (basicly-na5at2u)

- The `harness-loop` and `swarm` skills follow the current Anthropic prompting guidance: each rule gives one short reason, absolute wording stays only for destructive or hook-blocked actions, delegation is limited to parallel work and blind review, and harness-loop is about 9% shorter (basicly-qag8oms).

- The `designer` agent now applies sourced terminal UI rules: a key for every action and a keyboard path for every mouse action, focus marked without colour alone, a press that never scrolls the view, number keys 6 to 9 for recommended buttons, `NO_COLOR` and theme-safe contrast, a key footer with `?` help, and a terminal checklist in its output (basicly-vec4m5f).

### Fixed

- `basicly worktree merge --delivery pr` now waits for every pull_request workflow that runs on the head, honouring its branch and path filters, before it merges; compatibility is no longer left running at the merge (basicly-2gtixnl).

- The tracker's commit-msg claim block escapes the ledger path and kit paths, so a path with shell syntax is never run; an installed hook keeps the old block until the next install (basicly-7b2t44m).

- `basicly tracker items` on a vault-backed ledger checks its cache before it folds the vault, so a warm call costs about 0.5 CPU s instead of 2 (basicly-d1jt69u).

- `basicly worktree cleanup` now also deletes a lane's retry branches (`harness/<lane>-N`) and PR branches (`pr/<lane>/<head>`) on origin when their head is an ancestor of, or patch-equivalent to, the default branch, one guarded push each. It keeps every other one and prints why, with the exact command to run (basicly-dtpch5y).

- The local-test-guard hook no longer reads a shell redirection such as `2>&1` or `> out.txt` as a test path, so a pytest run over one test file with a redirection is allowed; runs over a folder or several unchanged files stay refused (basicly-kdrlpaz).

- A warm read of a vault-backed tracker no longer parses the vault's event file to find the template; the template is cached on the file's bytes, so a warm `basicly tracker items` costs about 0.25 CPU s and 48 MB (basicly-upl5dtl).

- A pre-commit job that deletes or renames a tracked file and stages it no longer fails the commit with a trace: the staged snapshot now removes the old path from the checkout, and a changed path missing from the snapshot is refused by name (basicly-w7xw7d9).

## v0.50.0 - 2026-11-27

Delta: v0.49.6..v0.50.0

This release makes the tracker refuse instead of guess. A tracker read that fails, a ledger line that is not an event, and fsck on a frozen ledger now stop with a named cause and the command that fixes it, where before they showed an empty or wrong tracker. **Breaking:** a claim no longer records your git `user.name`. Choose a pseudonym once with `git config basicly.holder PSEUDONYM`, or the claim refuses. `orch pace` now says how many sessions to start or hold. A release no longer needs a local full run: a nightly job proves main in the public consumers on GitHub, a cut refuses while its failure issue is open, and `basicly release-checks` replaces the local landing verify.

- Release: the local consumer proof before a cut is gone. The nightly `consumer-proof.yml` job installs a wheel of main in handily and terminal and runs their own CI, and `basicly release` refuses while its `consumer-proof` issue is open; it does not prove a tracker commit through a consumer's hooks with its vault (basicly-5afceaa). `basicly release-checks` runs the record checks alone, and the live-ledger tests only when their inputs changed since the last tag (basicly-e67wwwe, basicly-ns7ab3r).
- Breaking, tracker: `claim`, `assign`, `update --status in_progress` and the engine loop refuse when no `--to`, `BASICLY_HOLDER` or `basicly.holder` names a pseudonym, so no real name enters the ledger. Remedy: `git config basicly.holder PSEUDONYM` (basicly-d6cfl4v).
- Tracker reads: a failed read is refused by name in the engine readers, the release-note and waiver gates, the review gate, the frozen forecast, the board, record lookups and session start (basicly-wutgzws, basicly-309ouz7), and a ledger line that is not an event is named with its file and line (basicly-1jlh5si).
- Tracker writes: two branches never share a shard file (basicly-qlf1ed3), a vault commit names only records of its own prefix (basicly-0ma7n7w), the vault hooks name queued events and `sync --vault` (basicly-vrqrkxy), `vault-init` keeps `--prefix` (basicly-bi81emt.1), `fsck` on the frozen ledger names `fsck --vault` (basicly-jw1kmii), a claim after `unassign --take` lands without a manual sync (basicly-n0wy4ny), and a `close --landed` follow-up accepts a recorded run (basicly-zr6f16f).
- Orchestrator: `orch pace` prints a `sessions:` line (basicly-zidiwg9).
- CI: the Lefthook download retries (basicly-fv2vn39), and a CI landing rerun reports its own run (basicly-7pclh13).
- Orchestrator tools need a reinstall from the tag, because `uv tool upgrade` ignores a tag pin: `uv tool install --force "basicly-orch @ git+https://github.com/niksavis/basicly@v0.50.0#subdirectory=packages/basicly-orch"`.

### Added

- `orch pace` prints a `sessions:` line that names how many sessions to start, to hold or to let finish, from the needed rate `(100 - used) / hours to reset` against the measured burn per working session. With no working session or no measured burn, as right after a reset, it uses `session_rate_pct_per_hour` from `pace.json` in the orch store (default 5%/h) and says so. (basicly-zidiwg9)

### Changed

- **A record lookup, the comment texts and session start refuse a failed tracker read by name.** read_record and require_record no longer report a record as missing, all_comment_texts no longer reads as empty, session start names the cause in place of the bootstrap advice, and the tuning report says the tracker was not read (basicly-309ouz7).

- **Breaking: a claim needs a pseudonymous holder.** `claim`, `assign`, `update --status in_progress` and the engine loop no longer record your git `user.name`. With no `--to`, `BASICLY_HOLDER` or `basicly.holder`, they refuse. Remedy: run `git config basicly.holder PSEUDONYM` once (basicly-d6cfl4v).

- `basicly release` no longer needs a local consumer proof. A nightly `consumer-proof.yml` workflow proves main in the public consumers with `consumer-proof --only NAME --throwaway-vault`; a release refuses while its failure issue is open. `basicly release-checks` runs the record checks, and the live-ledger tests only when their inputs changed since the last tag (basicly-e67wwwe).

### Fixed

- The vault commit-msg hook adds or lists only records with the prefix that `.basicly-tracker.toml` names, so a commit in one project of a shared vault is never stamped with a record of another project. (basicly-0ma7n7w)

- **A ledger line that is not an event is refused by name, not dropped.** Before, a merge-conflict marker or a hand edit in a ledger file made every read skip that line, so a record showed a wrong state and only fsck noticed. Reads now name each file and line and the fsck command (basicly-1jlh5si).

- **The review gate, the frozen forecast and the board refuse a failed tracker read by name.** Before, a read failure gave the review lenses no findings, dropped the frozen forecasts and drew an empty board. They now raise the same named read error as the other tracker readers; a checkout with no tracker still reads as empty (basicly-309ouz7).

- A git hook that fails on an unexpected error now prints the error message and the hook file and line, with machine paths removed, not only the error type (basicly-5f4hb6g).
- basicly's own git reads, such as the board's `git status`, no longer rewrite the index, so a commit hook that runs the board tests no longer fails (basicly-5f4hb6g).

- **A CI landing rerun reports its own run.** `basicly worktree merge --mode ci` now finds the run of the `land/` ref it just dispatched, not the earlier failed run on the same commit (basicly-7pclh13).

- Tracker: `vault-init` keeps `--prefix` in its preview next command, and in a checkout with no tracker it refuses `--yes` without `--prefix` before it pushes, so a new repository is never left with a published vault it cannot attach to (basicly-bi81emt.1).

- `lefthook_artifacts.py --download` now tries a timed-out or failed Lefthook artifact download up to 3 times, after 5 s and 15 s waits, with the 60 s read timeout unchanged and no new try after 240 s for all downloads; a final failure names the host, the attempts and the limits. (basicly-fv2vn39)

- **fsck on the frozen ledger file of a vault consumer names the vault command.** `fsck .basicly/ledger` printed a Python traceback; it now exits 2 with one line that names `fsck --vault URL` (basicly-jw1kmii).

- A vault `claim` after `unassign --take` now lands even when the take was not shared yet, because the claim shares the queued release first. If the release still cannot be shared, the claim exits 4 and names `sync --vault URL`. A held record now names `unassign R --take`, not the refused `claim --take` (basicly-n0wy4ny).

- The nightly `consumer-proof.yml` job prepares the pinned Lefthook files, runs `npm ci` in each consumer, uploads its logs on failure, and with `--throwaway-vault` proves install plus each consumer's CI, without a vault commit. `basicly consumer-proof` names the real build log and prints the end of each failed consumer log (basicly-ns7ab3r).

- **Two branches never write to the same tracker shard file.** Before, `feat/a` and `feat-a`, names sharing their first 64 characters, and detached worktrees shared one `pending-*.jsonl` file. A name that is not a plain file name, or ends like a hashed name, now gets a short hash (basicly-qlf1ed3).

- The vault `stop` and `session-end` hooks name each event they leave queued and print the `sync --vault` command that shares it, and a queued write now names `sync --vault`, the command the kit has, instead of `share --vault`. (basicly-vrqrkxy)

- **A tracker read that fails is now refused by name, not read as an empty tracker.** Before, a broken or unreadable ledger made every reader see no records, so checks such as the release-note and waiver gates passed against nothing. The error names the cause and the `fsck` command; a repository with no tracker still reads as empty (basicly-wutgzws).

- `close --landed` now titles the follow-up for a `null` criterion "Prove a criterion of X by a test or a recorded run", and its criterion accepts a test or a recorded run, because some criteria, such as a timing or a deleted remote branch, cannot be shown by a test. (basicly-zr6f16f)

## v0.49.6 - 2026-11-26

Delta: v0.49.5..v0.49.6

This release changes how work is delivered. basicly's own lanes and releases now go through a pull request with CI green on the exact head. A task, bug or chore closes in one tracker call from its landing evidence. A commit that names a record another session holds is now refused. The Orchestrator gets session pacing and a cheap keep-alive.

- Delivery: `worktree merge --delivery pr` lands a lane through a pull request (basicly-ybun19f), closes the pull requests it replaced (basicly-iqc0k85), counts failed runs by tree (basicly-18mhacz.3), deletes a rebased branch whose patches are all on the base (basicly-18mhacz.5), and basicly's own repository uses it (basicly-18mhacz.1); `basicly release --delivery pr` tags GitHub's merge commit only after main is green (basicly-18mhacz.2).
- Tracker: a commit that names a record another session holds is now refused; the message names the holder and the commands to take it over or claim it (basicly-qpr2xmr.3.29).
- Tracker: `close ID --landed COMMIT --tests JSON` closes a task, bug or chore in one call from its landing evidence, and a task starts without a review; a criterion with no test opens a follow-up record that keeps the parent open, and `close --superseded-by` closes a replaced record (basicly-18mhacz).
- Tracker: two tracker sessions that write at the same moment no longer crash one of them with FileNotFoundError (basicly-pl4ybu0).
- Release: `basicly consumer-proof` works in a vault consumer again; it uses only a record this session holds, of that consumer's prefix, and refuses by name with the claim command otherwise (basicly-wwns2vd).
- Verify: staged checks also type-check the importers of a changed module (basicly-18mhacz.4) and run the guidance wording tests when guidance files change (basicly-gtb19bg.12).
- Orchestrator: `orch pace` names the sessions that fit until the reset, `orch status` shows each session's time since its last request, and `orch keepalive` pings only needed sessions (basicly-scpjhge); `orch automode` writes the auto mode rules (basicly-qpr2xmr.3.41); `orch delegate` runs read-only on the cheapest tier, saves each failed turn, keeps Copilot in its lane (basicly-qpr2xmr.4.7, basicly-qpr2xmr.4.8, basicly-qpr2xmr.4.9) and can bill Claude Code to a Console budget with a spend ledger (basicly-m5xnjsr).
- Skills: the council, swarm and hill-climb scripts draw a Mermaid diagram only where the reply view renders it (basicly-604lr63).
- Orchestrator tools need a reinstall from the tag, because `uv tool upgrade` ignores a tag pin: `uv tool install --force "basicly-orch @ git+https://github.com/niksavis/basicly@v0.49.6#subdirectory=packages/basicly-orch"`.

### Added

- **`basicly release --delivery pr` delivers a release through a pull request.** It commits the release, lets GitHub merge it when every landing workflow is green on the exact head, tags the merge commit only once it is on `origin/main` and its push run there is green, and pushes only the tag; the lander behaviour is unchanged (basicly-18mhacz.2).

- **A pr delivery closes the pull requests it replaced.** After a merge, and in `basicly worktree cleanup NAME`, every other open `pr/NAME/` pull request is closed with a comment that names the merged one, and its branch is deleted when its head is on the base or the base holds every path it changed (basicly-iqc0k85).

- `orch delegate --billing console` runs Claude Code on an Anthropic Console budget from `console.json` in the orch store: models, effort and a bare or profile mode per tier, a per-run cap and a month budget. Each run's `total_cost_usd` goes to the spend ledger `spend.jsonl`, and a run that could pass the month budget is refused by name. (basicly-m5xnjsr)

- `orch automode plan` and `orch automode apply` write the Claude Code auto mode rules that an orchestrated workspace needs (lane git work, guarded landing, guarded cleanup, release tags) from one compact source. They name each permission rule that would block a generated command. They also check that Claude Code reads every planned entry, and keep a backup. (basicly-qpr2xmr.3.41)

- `orch delegate --read-only` runs Claude Code, Codex or Copilot read-only in the repository root with no lane, and `--tier cheap` picks the cheapest model of each coding agent from the tier map `tiers.json` in the orch store. (basicly-qpr2xmr.4.7)

- `orch delegate` saves each non-zero exit of a coding agent as a JSON file under `delegations/failures/` in the orch store, with the prompt hidden, and names the file in its refusal; a redacted copy can become a replay fixture for the usage-limit patterns. (basicly-qpr2xmr.4.8)

- `orch delegate` lets Copilot edit only its lane: a write rule for the lane path, a short shell allow list, deny rules for git push, reset, checkout, rm and URLs, and no temp folder; it prints the rules and refuses any allow-all, yolo, autopilot or bypass flag for every coding agent. (basicly-qpr2xmr.4.9)

- **`orch pace` names how many working sessions fit until the 5-hour reset, `orch status` shows each session's time since its last request, and `orch keepalive` pings only the sessions marked needed after the reset, before 55 minutes, with one fixed text.** herdr is an optional adapter; without it the command names the sessions to ping (basicly-scpjhge).

- **`basicly worktree merge --delivery pr` lands a lane through a pull request.** It keeps every check of `--mode ci`, waits for every landing workflow on the exact head, lets GitHub merge it with `--match-head-commit` and writes the landing evidence, so `close --landed` works. The lander stays the default; `[delivery] adapter = "pr"` selects it (basicly-ybun19f).

### Changed

- **basicly's own repository lands its lanes through pull requests.** Its `basicly.toml` sets `[delivery] adapter = "pr"`; the engine default stays the lander, so other repositories do not change, and `--delivery lander` is the fallback (basicly-18mhacz.1).

- **Staged verification type-checks the importers of a changed module.** When a commit changes a Python module, the staged pyright run also checks the modules that import it, so a signature change that breaks a caller fails before the landing (basicly-18mhacz.4).

- **A task, bug or chore starts without a review and closes by its landing evidence in one call.** `close ID --landed COMMIT --tests JSON` needs the landing-verification artifact of that commit and a test file or `null` per criterion; a `null` opens a follow-up that holds the parent open. `close --superseded-by` closes a replaced record. Epics and releases keep the full review (basicly-18mhacz).

- The council, swarm and hill-climb scripts, and the new `mermaid.py plan` and `mermaid.py chain` for decompose-plan and root-cause, print a Mermaid diagram only when a fresh capability file shows that handily reply-view draws it; without the file they print plain text and no diagram (docs/design/capability-file.md). (basicly-604lr63)

### Fixed

- **A pr delivery counts failed runs by tree and refuses a retry of a failed head.** An empty commit can no longer avoid the rerun limit; a head that already failed is refused before any push, with the commands that give a new head (basicly-18mhacz.3).

- **Cleanup deletes a rebased branch whose patches are all on the base.** `basicly worktree cleanup` and the pr sweep now count a branch as landed when `git cherry` finds an equivalent patch on `origin/BASE` for every commit of it, even after the base changed those files again (basicly-18mhacz.5).

- Local staged verification now runs the guidance wording tests when a fragment, target, template, skill or projected instruction file changes, so a wording conflict shows before the landing. (basicly-gtb19bg.12)

- **Two tracker sessions that write the same vault state file at once no longer crash one of them.** Each write now uses its own temporary file, so a session can no longer lose its rename to another one and exit with FileNotFoundError (basicly-pl4ybu0).

- Vault tracker: the commit-msg hook refuses a commit on a record that another session holds, and names the holder and the take and claim commands. A record with no holder, an unsettled claim or an unreachable vault still passes, now with a `notice:` line (basicly-qpr2xmr.3.29).

- **`basicly consumer-proof` names only a record that this session holds in a vault consumer, of that consumer's prefix.** It asks the consumer's own commit-msg rule, and refuses by name with the claim command when the session holds none or has no session identity; a failed consumer prints its cause (basicly-wwns2vd).

## v0.49.5 - 2026-11-26

Delta: v0.49.4..v0.49.5

This release adds two Orchestrator tools and fixes four faults that cost tool calls today. `orch delegate` hands one turn to another coding agent, and `orch pace` plans the 5-hour usage window from a status line snapshot. A vault claim with a short deadline now settles on a loaded machine, and a comment on a running child no longer restarts its reopened parent.

- Orchestrator: `orch delegate` runs one turn of Claude, Codex or Copilot in its own lane through an adapter plugin (basicly-e44r45l).
- Orchestrator: `orch-statusline-tap` saves the usage snapshot, and `orch pace` prints use, burn rate and advice; claims and landings note the usage on the record (basicly-qpr2xmr.3.39, basicly-qpr2xmr.3.40).
- Orchestrator tools need a reinstall from the tag, because `uv tool upgrade` ignores a tag pin: `uv tool install --force "basicly-orch @ git+https://github.com/niksavis/basicly@v0.49.5#subdirectory=packages/basicly-orch"`.
- Tracker: a vault claim takes the agent session when no tracker session is set (basicly-uyptirb), reserves time for its takeover share (basicly-t5sa3pp), and a parent starts only when a child starts (basicly-sw2kgb4).
- Landing: `worktree merge --mode ci` takes its workflows from the repository and names the real `gh` cause (basicly-lnrkfe3).

### Added

- `orch delegate --vendor claude|codex|copilot --record RECORD --prompt TEXT` hands one turn to another coding agent in its own lane, writes the answer on the record and prints the session id; `--resume SESSION` continues it. Each coding agent is an adapter plugin (entry point group `basicly_orch.adapters`). A usage limit exits 3 and names the reset time. (basicly-e44r45l)

- **`orch pace` plans the 5-hour Claude usage window.** `orch-statusline-tap -- <status line command>` saves the status line usage to one snapshot file and prints the output unchanged. `orch pace` prints the used percent, reset, burn rate, projection at reset and `start`, `hold` or `close idle`. Format: `docs/design/usage-snapshot.md` (basicly-qpr2xmr.3.39).

- **The claim and the landing note the usage, and `orch pace` sums the cost per record type.** A landed vault claim writes `[pace start]` and a merged landing writes `[pace done]` on the record, in vault mode with an orchestrator store and a fresh usage snapshot; a failure never changes the claim or landing. `orch pace` prints the mean and max cost per type (basicly-qpr2xmr.3.40).

### Fixed

- `basicly worktree merge --mode ci` takes its landing workflows from `[landing] workflows` in `basicly.toml`, or else from the one of `quality-gates.yml` and `basicly-gates.yml` that accepts `workflow_dispatch`, and refuses with the key line when both do. It passes `base` only to a workflow that declares it, and names `gh auth login` only when gh is not logged in. (basicly-lnrkfe3)

- **A comment on a running child no longer restarts its reopened parent.** The tracker starts an open parent only when one of its children starts, not on any write to a child, and the write output names each parent it started under `started_parents` (basicly-sw2kgb4).

- **A joined vault claim with a short deadline now settles on a loaded machine.** The claim starts its takeover share while enough time is left for it: the larger of 1.35 s and 1.5 times the longest takeover it has recorded. The 5 s grace for a silent holder is unchanged (basicly-t5sa3pp).

- A vault claim with no `--session` and no `BASICLY_TRACKER_SESSION` now uses `ORCH_SESSION_ID`, else `CLAUDE_CODE_SESSION_ID`, so the fenced `cli.py claim .basicly/ledger RECORD` command runs as written in a Claude Code session. Unassign, comments and the commit-msg hook read the session the same way, so a claim and the hook of one session agree. (basicly-uyptirb)

## v0.49.4 - 2026-11-26

Delta: v0.49.3..v0.49.4

This release lets the Orchestrator install a basicly release into a lane of each repository from one window. It is proved on a scratch clone; the first real run follows this release. A queued vault event of one repository no longer blocks commits in another, and `basicly session start` warns when the running basicly is older than the pinned one.

- Kit upgrade: `orch install --release X.Y.Z --repo NAME=RECORD` installs a release in a lane per repository, commits it through that repository's hooks and prints the exact commit. Each repository needs one existing record; the command never pushes (basicly-d9u8roi).
- Kit upgrade: reinstall basicly-orch from the tag to get `orch install`, because `uv tool upgrade` ignores a tag pin: `uv tool install --force "basicly-orch @ git+https://github.com/niksavis/basicly@v0.49.4#subdirectory=packages/basicly-orch"` (basicly-d9u8roi).
- Vault queue: `tracker-path-scan` scans only this repository's queued events, and the queue refuses the machine user name (basicly-ndlzlv6).
- Session start: a warning names an older running basicly and the command that installs the pinned one (basicly-36fpj8d).

### Added

- `orch install --release X.Y.Z --repo NAME=RECORD` installs a basicly release in a lane of each named repository, commits it through that repository's hooks and prints the exact commit; `--dry-run` writes nothing. `basicly install --lane NAME --dry-run` refuses a dirty lane and names the lane and the release wheel. (basicly-d9u8roi)

### Fixed

- `basicly session start` warns when the running basicly is older than the version the repository pins in `.basicly/state/install.json`. It names both versions and the `uv tool install --force` command for the pinned release wheel. When they match, it says nothing about it. (basicly-36fpj8d)

- **A queued vault event of another repository no longer blocks your commit.** `tracker-path-scan` now scans only queued events whose record has this repository's prefix. A comment that names the machine user name is refused when it is queued, with the repair, so it never reaches the shared queue (basicly-ndlzlv6).

## v0.49.3 - 2026-11-25

Delta: v0.49.2..v0.49.3

This patch release lets a worker session edit CLAUDE.md, AGENTS.md, a skill or an agent for its own record as ordinary work, while settings, hooks and orchestration rule edits still need the person's approval relayed with the exact diff (basicly-1npzooz). An agent may now cut, tag and publish a release when every required workflow is green on the exact commit it tags (basicly-1p8da4b). `basicly worktree cleanup` deletes rebuildable caches instead of copying them and archives `.basicly/usage` instead of refusing, so a merged lane no longer needs `--force` (basicly-8wbmvav). Four refusals now name a command that works, among them the kit `claim --session` flag (basicly-q5a26zo).

### Changed

- The orchestrated-session rule now treats an edit of CLAUDE.md, AGENTS.md, a skill or an agent for the session's own record as ordinary work. Settings, hooks.json, permission rule and orchestration rule edits still need the person's approval, relayed live with the exact diff. (basicly-1npzooz)

- The release-process skill now lets an agent cut, tag and publish a release without a person's approval, when every required workflow is green on the exact commit it tags. It never reruns a workflow until it passes and never deletes, moves or retags a tag (basicly-1p8da4b).

### Fixed

- `basicly worktree cleanup` deletes rebuildable caches, `build/` and the bundled `.basicly/bin` files instead of copying them to `.git/basicly-preserved`. It archives `.basicly/usage` and unrecognized files in those folders instead of refusing, so a merged lane no longer needs `--force`. It refuses to archive past 500 MB. (basicly-8wbmvav)

- Four refusals now name a command that works. Kit `claim`, `assign` and `unassign` on a ledger take the `--session` flag the claim refusal names. `orch report` accepts `working` and says it sends no message. The orchestrator write guard ignores an empty `.git` folder. `basicly tracker claim`, `comment` and `create` name the kit command. (basicly-q5a26zo)

## v0.49.2 - 2026-11-21

Delta: v0.49.1..v0.49.2

This patch release makes worktree cleanup stop asking for `--force` on git-ignored files (basicly-f8sluti). Cleanup copies them to `.git/basicly-preserved/` with a manifest and removes the worktree, deletes a merged lane's remote branch after a fast-forward landing, and runs by itself after a CI-proven landing. `orch lesson add` and `orch lessons end-session` take the member name from the session's orch state record when `ORCH_MEMBER` is unset (basicly-vi2amxd).

### Changed

- `basicly worktree cleanup` no longer stops on git-ignored files such as generated type folders or `*.basicly-bak` backups: it copies them to `.git/basicly-preserved/` and removes the worktree. It deletes a merged lane's remote branch even after a fast-forward landing. `worktree merge --mode ci` now cleans up the lane itself after a CI-proven landing. (basicly-f8sluti)

### Fixed

- After a CI-proven landing run from the lane's own engine (`uv run --project <lane>`), the lander no longer deletes the folder it runs from. It leaves the cleanup to the base and prints `basicly worktree cleanup <lane>`. (basicly-f8sluti)

- `orch lesson add` and `orch lessons end-session` no longer need `ORCH_MEMBER` when the session's orch state record names the member, the same name `orch state set` shows. With no source, they refuse and name each source they tried and the command that sets a name. (basicly-vi2amxd)

## v0.49.1 - 2026-11-21

Delta: v0.49.0..v0.49.1

This patch release finishes the first part of the new workflow (basicly-lkgvml3). `runner_timeout` is now off by default, and no dispatch is killed at a time limit: decider, judge and proposer runs also get a stall note at 30 minutes and keep running. A new post-commit hook writes each commit to the orch session state. `orch --version` prints the installed version. `basicly install` now also sets `promptCacheTtl` to `1h`, so both prompt caches last an hour (basicly-aoc0kqa).

### Added

- `basicly install` now also sets `promptCacheTtl` to `1h` in `.claude/settings.json` when the key is absent, so the main conversation keeps its prompt cache through a pause longer than five minutes. With `subagentPromptCacheTtl`, both caches last an hour. A value you set is kept. Needs Claude Code v2.1.242 or later. (basicly-aoc0kqa)

- `orch --version` prints the installed basicly-orch version, so `orch --version` and `uv tool list` agree. (basicly-lkgvml3)

### Changed

- `runner_timeout` is now off by default. Decider, judge and proposer dispatches also write a stall note at 30 minutes or at a `runner_timeout` you set, and keep running instead of being killed. The commit note moved from the commit-msg hook to a new post-commit hook, so it records only commits that exist. (basicly-lkgvml3)

### Fixed

- The projected orchestrator agent (`.claude/agents/orchestrator.md`, `.github/agents/orchestrator.agent.md`, `.agents/roles/orchestrator.md`) now passes markdownlint MD032, so a consumer with orchestration on can commit it. A test lints all three after an install. (basicly-h08bc6c)

## v0.49.0 - 2026-11-21

Delta: v0.48.0..v0.49.0

This minor release starts the new workflow the owner asked for (basicly-lkgvml3). A landing no longer needs a verified destination or tracker confirmation evidence. CI on the exact commit decides, and a tree whose CI failed once gets one recorded rerun. A lane run that passes `runner_timeout` or goes quiet is reported as stalled and keeps running, so no work is thrown away. The git hooks, the tracker claim and the landing tool write the session's current item and last result to the orch state. A push that only deletes branches or adds no commit runs no pre-push job. basicly-orch now takes the basicly version, so a reinstall from this tag gives `orch brief`, `orch accept` and `orch state set --item --last`.

### Added

- A lane dispatch past runner_timeout or its quiet bound is noted as stalled in the orch state and keeps running instead of being killed. The git hooks, the tracker claim, the landing tool and its CI wait write the session's item and last result to the orch state when an orchestrator store exists. (basicly-lkgvml3)

### Changed

- A landing no longer needs a verified destination or tracker confirmation evidence; CI on the exact commit is the check. A tree whose CI failed once gets one recorded rerun. A stopped merge with the lane tree staged is committed once with hooks on. basicly-orch now takes the basicly version, so `uv tool install --force` from a release installs that release's `orch`. (basicly-lkgvml3)

### Fixed

- A release now rewrites the install pin in the basicly-orch README, so its `uv tool install` line names the new tag. (basicly-fv464wo)

- The landing fingerprint compares tool versions, not launcher bytes, so landing from a lane's own engine no longer stops with a false STALE-BRANCH on tools. The consumer proof also finds a held record whose vault claim left it open. A push that only deletes refs or adds no commit runs no pre-push job. (basicly-lkgvml3)

## v0.48.0 - 2026-11-21

Delta: v0.47.2..v0.48.0

This minor release makes the orchestrator kit usable for a new Orchestrator session: `orch brief` prints a compact start view of the orchestration record in at most 20,000 bytes (basicly-qpr2xmr.3.34), `orch accept` lets a worker check a relayed decision against the exact action it runs (basicly-qpr2xmr.3.35), `orch status` shows a nudge after 30 minutes and folds dead sessions (basicly-qpr2xmr.3.36), and the tracker `confirm` refuses a check whose result says it has not run (basicly-qpr2xmr.3.37). It also publishes the fixes of v0.47.2: v0.47.2 was tagged but not published, because the release tutorial walk fetched the unpublished release wheel through a hook; the walk now puts a basicly shim for the built wheel first on PATH (basicly-opwelh6). Read the v0.47.2 section below for its other changes.

### Added

- The orchestrator kit adds `orch brief`: the newest handover, the owner items after it, the session map and the later notes of the orchestration record, in at most 20,000 bytes, so a new Orchestrator session starts without reading the whole record. (basicly-qpr2xmr.3.34)

- The orchestrator kit adds `orch accept`: a worker checks a relayed decision or approval against the record, repository and exact action it is about to run and the 60-minute limit, and the command refuses by name on any difference. (basicly-qpr2xmr.3.35)

- `orch state set` takes `--item ID` and `--last TEXT [--failed]`, stores them as `item`, `last`, `last_at` and `last_ok`, and `orch status` shows them, so the board and the Orchestrator see each session's record and last result. (basicly-qpr2xmr.3.38)

### Changed

- `orch status` now shows a session as `nudge` after 30 minutes without an update (stale stays at 2 hours) and folds dead sessions into one count line. (basicly-qpr2xmr.3.36)

- The tracker `confirm` now refuses a check whose result says it has not run (for example `pending` or `will run after landing`), so a confirmation records only checks that ran. (basicly-qpr2xmr.3.37)

### Fixed

- The release tutorial walk now puts a basicly shim for the built wheel first on PATH, so a hook in the walk repo finds the pinned version and never fetches the unpublished release asset; v0.47.2 was tagged but not published for this reason. (basicly-opwelh6)

## v0.47.2 - 2026-11-21

Delta: v0.47.1..v0.47.2

This patch release lets `basicly worktree merge` land again: the merge subject now ends with the record id, which the vault commit-msg hook requires, and a refused merge shows what git said (basicly-ttck843). A tracker share now tells a push that timed out from one the vault refused (basicly-nu2yqhl), and `basicly init` sets the project prefix from the folder name (basicly-4zsx3bk.10).

### Changed

- `basicly-tracker init` now sets the id prefix from the repository folder name (letters and digits, at most 12, `work` when none is left), prints it and how to change it, and `config LEDGER set prefix NAME` works on a ledger that does not exist yet, so the first `create` needs no config step. (basicly-4zsx3bk.10)

### Fixed

- A tracker share whose push times out now says that the push timed out, and a refused push now names git's reason, so a failed claim tells a slow vault from a rejection. (basicly-nu2yqhl)

- basicly worktree merge now ends the merge subject with the record id, so the vault commit-msg hook accepts the landing merge, and a failed guarded merge shows what git said (redacted) or that git printed nothing. (basicly-ttck843)

- basicly release now ends the release commit subject with the record id, so the vault commit-msg hook accepts the release commit. (basicly-u5lqc9r)

## v0.47.1 - 2026-11-20

Delta: v0.47.0..v0.47.1

This patch release lets a repository whose tracker moved to a vault land work again. `basicly verify --issue` and dispatch spend recording now write through the vault when `.basicly/ledger` is a vault pointer file, instead of failing with "File exists" (basicly-abi560r).

### Fixed

- `basicly verify --issue` and dispatch spend recording now write through the vault when `.basicly/ledger` is a vault pointer file, instead of failing with "File exists" after a repository moved its tracker to a vault. (basicly-abi560r)

## v0.47.0 - 2026-11-20

Delta: v0.46.6..v0.47.0

This minor release lands lanes on CI, gates a release on a consumer proof and makes the tracker easier to adopt. `basicly worktree merge --mode ci` proves a lane on GitHub runners under a landing lock, and main's push reuses that run (basicly-lzdvz7a, basicly-br1a0vq, basicly-1i3ggc6). `basicly release` refuses a cut until `basicly consumer-proof` passes on the exact commit (basicly-n5k3jv7). The vault migration removes personal data by default, and an imported beads backlog becomes workable in two commands (basicly-4zsx3bk.2.1, basicly-4zsx3bk.8). New hooks stop an agent from discarding uncommitted work, killing its own shell, or rewriting the repository git config or the shared git hooks (basicly-qpr2xmr.3.24, basicly-pm1dzrp, basicly-qpr2xmr.3.26, basicly-qpr2xmr.3.32). Every instruction file carries the Agentic Kanban rules (basicly-3c7haho).

- Landing: CI-proved landings, a landing lock, and a new lane that gets its Lefthook artifact (basicly-lzdvz7a, basicly-br1a0vq, basicly-6c9ez7o).
- Release: a consumer proof of the exact commit before every cut (basicly-n5k3jv7).
- Tracker: safe migration defaults, beads import and refine sheets, mark-ready, and refusals that name the next command without a machine path (basicly-4zsx3bk.2.1, basicly-4zsx3bk.8, basicly-99qfiy3, basicly-lool8t1).
- Safety hooks: discard guard, pkill self-match guard, git config guard and bare Lefthook guard (basicly-qpr2xmr.3.24, basicly-pm1dzrp, basicly-qpr2xmr.3.26, basicly-qpr2xmr.3.32).
- Orchestration: one status list of every session, approvals bound to the Orchestrator session, and council-backed gate decisions (basicly-qpr2xmr.3.22, basicly-g8dccqh, basicly-qpr2xmr.3.28).

### Added

- Every projected instruction file carries the Agentic Kanban rules: done means delivered, stop starting and start finishing, work-in-progress limits per agent and per repository, oldest first, pull, small batches, visible and measured flow, stop the line, help when idle, and explicit policy; the orchestrator kit points to them. (basicly-3c7haho)

- The best-practices audit fetches the Opus 5.5 prompting guide and checks six of its rules on catalog text: no reasoning-in-reply or think-carefully instructions, a checklist for long tasks, named early stops, a confirmation step for risky actions, and tagged pasted text. (basicly-3i052o2)

- An imported beads backlog becomes workable in two commands: the import puts each description under `## Context` and marks a task, bug or chore with one acceptance criterion `size=small`; `refine-sheet` writes a sheet of the records still missing criteria and `apply-sheet` applies the filled sheet in one step, refusing empty lines by id, so the definition of ready stays enforced. (basicly-4zsx3bk.8)

- `swarm.py tally` and `swarm.py check` print one Mermaid diagram of their result, drawn from the result files: the question, each voter or lens, each vote or finding, the decision and the dissent. A voter or lens that did not run shows as not run. The swarm and council skills put it in the final report only. (basicly-86mmya6)

- The tracker kit's `mark-ready RECORD` records that an in_progress record is built and waits for delivery, refused by name for a record that is not in progress, held by someone else or already marked (`--again`, `--clear`); `list --ready-for-delivery` prints the marking time, oldest first. A vault repository refuses it and names `comment` instead. (basicly-99qfiy3)

- `basicly worktree merge` now takes a landing lock: a second landing is refused with the holder's lane, record and lock age, or waits with `--wait MINUTES`; a lock past its 60-minute limit is reported by name and removed only with `basicly worktree unlock --lane LANE`. (basicly-br1a0vq)

- `basicly worktree merge --mode ci` proves a lane on GitHub runners instead of a local full verify: it runs only the checks that read tracker records locally, pushes the rebased lane to a `land/` branch, waits for a first-attempt green `quality-gates` run, merges, pushes the base and deletes the branch; main's push run then reuses that run. (basicly-lzdvz7a)

- `basicly consumer-proof` builds a wheel of HEAD and, in a fresh clone of each `[[release.consumers]]` entry of `basicly.toml`, runs install, a real commit through the consumer's hooks and the consumer's own CI commands. `basicly release` refuses a cut until a passing proof of the exact commit is recorded. (basicly-n5k3jv7)

- A new Claude hook, `pkill-self-match`, refuses `pkill -f` or `pgrep -f` with a plain pattern, which would match and kill the command's own shell. It names the bracket form (`'[m]argin'`) and kill by PID. The cli-tools skill gains four Code Mode lines: Read before edit, no self-matching pkill, a new scratch folder, and Poll instead of sleep loops. (basicly-pm1dzrp)

- `orch status` lists every session in at most 40 columns, with its age and one of working, quiet, stale, dead or needs you, and first counts the open questions to the person. Sessions write their state with `orch state set` and through the Claude Code and Codex hooks; `orch ask` opens a question and `orch approve` closes it. (basicly-qpr2xmr.3.22)

- **A shell command that discards uncommitted work is refused.** A Claude Code hook refuses git checkout --, git restore without --staged, git stash except list and show, git reset --hard and git clean except its dry run. A command that names a fresh approval as BASICLY_APPROVAL=record@stamp passes and is logged (basicly-qpr2xmr.3.24).

- **A bare lefthook run is refused in a basicly checkout.** A Claude Code hook refuses lefthook install, and lefthook run without --no-auto-install, because both rewrite the git hooks every worktree shares and break commit-msg. It names the safe command: python3 .basicly/core/hooks/HOOK.py FILE (basicly-qpr2xmr.3.32).

- `mark-ready` now works in a vault repository too: on a claimed record that was started with `update --status in_progress`, it appends the ready mark through the vault writer with no local event, with the same refusals by name; `list --ready-for-delivery` lists the vault's marked records oldest first. (basicly-ro54qhe)

### Changed

- The pipe-status-guard refusal also names the Code Mode REPL form: run the command with `.nothrow()` and cut its output in JavaScript, so `.exitCode` stays the command's own. (basicly-0eb0vna)

- `orch lesson add` now requires `--scope local` or `--scope basicly` and refuses a lesson without one by name; `orch lessons export` exports only basicly-scope lessons and names the open lessons that have no scope; `orch lesson scope ID local|basicly` scopes an older lesson. (basicly-1dpggot.6)

- `migrate --to-vault` redacts the git name, email, `Name <email>`, login, host and every email outside public domains by default (a github.com handle stays), refuses when the git identity does not resolve or a scan still finds personal data, and a rerun of a fully migrated source reports "already migrated" with exit 0 unless the vault copy holds personal data. (basicly-4zsx3bk.2.1)

- `basicly-tracker --version` prints the package version, `basicly-tracker --help` prints one help whose command list includes `init`, and `init --scope project` writes `AGENTS.md`, `CLAUDE.md` and `.github/copilot-instructions.md` only when you pass `--with-instructions`. (basicly-4zsx3bk.9)

- The orchestrated-session fragment names the core split (landing verify on cores 0-15, other tests on 16-31), cleanup after delivery, the state line, own-window confirmation for settings and CLAUDE.md edits, and rereading changed rules; `orch doctor` parity now also checks working rules and lessons. (basicly-lugw10r)

- **Tracker refusals name the next exact commands.** The claim, confirm and close refusals now end with the commands to run next, in order (review then claim, confirm then close), with the ledger path, the record id and the shape of the `--evidence` JSON (basicly-qpr2xmr.3.21).

- The orch state files carry `"v": 1` and a `platform` field. A session file holds `pid` and `pid_start` only on Linux and only as a pair, so a reader such as the handily board can rely on both or neither. (basicly-qpr2xmr.3.22)

- **A refused commit subject is told where a record id goes.** When the commit-msg hook refuses a dot in the subject, it now adds that a record id goes only in the trailing (id), and that other records and versions go in the body (basicly-qpr2xmr.3.23).

- The orchestrated-session rule keeps a relayed approval of an exact diff or commit good until that diff lands; any change to the diff voids it. A command or one-time bypass stays good for one use within 60 minutes. `orch approve --diff` states the until-landed limit. (basicly-qpr2xmr.3.25)

- The orchestrated-session rule lets an orchestrator decision cover a change that weakens or bypasses a test, gate or hook when the decision names the council run that decided it (at least three blind voters) and its result. `orch decide --council` takes such an item and `orch approve` refuses it; a change to the rule itself still needs the person's relayed approval. (basicly-qpr2xmr.3.28)

- `orch status` names a session that started before the state hook, from the newest custom title or agent name in its transcript, and uses the full terminal width (at least 40 columns) so the now text is no longer cut to a few characters. (basicly-syxnf0d)

- **Cleanup removes landed branches from origin.** `basicly worktree cleanup` deletes the lane branch on origin when origin's base holds every path it changed, with a lease on the delete, and otherwise keeps it and names why. A `--mode ci` landing drops its `land/LANE/N` branches on every ending (basicly-uy4l48h).

### Fixed

- `basicly worktree merge --mode ci` now waits for a run that `gh` cannot read yet, refuses a new run on a tree whose earlier run failed or was cancelled, pushes a new `land/` branch after a changed lane, exits 1 when the base stays unverified or unpushed, and passes the landing guard; the worktree-isolation skill teaches the mode and its `--mode full` fallback. (basicly-1i3ggc6)

- `migrate --to-vault --freeze` removes the ledger's derived caches (`snapshot.jsonl`, `checkpoint-*.jsonl`, `.events.lock`) before it archives the ledger, so `ledger-archive` holds only tracked source files and no untracked file with a user name stays behind. (basicly-2u2yutb)

- **A lane commit counts a claim committed on main.** In a worktree whose ledger redirects to the base checkout, the tracker-claim hook also checks the committed ledger of that checkout, so no tracker commit needs to be copied into a code lane. An uncommitted claim and a record nobody holds are still refused (basicly-4yi9bhq).

- The tracker path scan no longer refuses a commit in a vault repository because the configured holder appears as a claim holder, a snapshot assignee or a contested name. The holder name is exempt only in those slots and only when it equals the configured holder; the same name anywhere else, and any home path, is still refused. (basicly-5v1rrl9)

- **A new lane gets its Lefthook artifact.** basicly worktree create, and a landing before its checks, copy the checksum-verified pinned Lefthook files from the main checkout or another live lane. With no verified copy, the lane gets a note that names the prepare command (basicly-6c9ez7o).

- In a vault repository, tracker-path-scan now scans only the events still waiting in the local queue, so an event already published to the vault no longer blocks every later commit; a queued event with a home path or the user name is still refused, and an unreadable queue is refused. (basicly-ay5ll1l)

- The Claude tier hook no longer changes an Agent call. It denies a call with no `model` and names the model to pass, for example `call Agent again with model: "opus" (tier high, model-map.json)`. Auto mode reviews the new call as written, so it no longer refuses the agent start, or the other calls in the same response, with "no verdict". (basicly-gtb19bg.53)

- A tracker refusal now names the command to run next as `basicly-tracker VERB` when the tracker runs from an installed package, or as the repository-relative kit path, and never prints the machine-local install path that agents could copy into records. (basicly-lool8t1)

- **A hook job can no longer rewrite the repository git config.** Hook jobs run without `GIT_DIR` and `GIT_WORK_TREE` (pre-push also without `GIT_INDEX_FILE`), and a hook run that changes `core.worktree` or `core.bare` is refused with the repair command. A job that read these variables must find the repository from its folder (basicly-qpr2xmr.3.26).

- **The tracker comment forms agree.** The local comment takes --text as well as the positional text. No vault form shows its own name as a second positional in its usage line, and a refused vault comment names the form that works: cli.py comment RECORD --vault URL --text TEXT (basicly-qpr2xmr.3.27).

- **A landing rebuilds a conflicting lefthook.yml.** When two lanes each add a hook, the landing rebase rebuilt only declared generated files, and .basicly/lefthook.yml was not one, so the lane stopped. It is now rebuilt with basicly hooks-build --no-install, and the landing copies the Lefthook artifact in before the rebase (basicly-qpr2xmr.3.30).

- **Cleanup no longer deletes a local branch whose rename did not land.** Before, `basicly worktree cleanup` compared paths with rename detection on. A lane that renamed a file counted as landed when the base held the new name but still had the old one, and cleanup deleted the local branch. It now compares with `--no-renames` and keeps that branch (basicly-uy4l48h).

### Security

- `orch approve` and `orch decide` refuse unless the calling session is the registered Orchestrator session (its Claude Code session id in the orch session store), log every call, and mark each entry with the session; `orch doctor` reports an approval or decision entry that lacks it. (basicly-g8dccqh)

## v0.46.6 - 2026-11-19

Delta: v0.46.5..v0.46.6

This patch lets a repository with a frozen ledger push again, which the vault cutover needs (basicly-gaimph4). Install writes the S603 noqa into `.basicly/tracker-bootstrap.py` only when the repository's ruff selects S603, so a consumer without the S rules commits cleanly (basicly-lstc5qz).

- Vault cutover: the pre-push hook reads the frozen marker before it looks for a ledger lock (basicly-gaimph4).
- Consumers: `basicly check` names a bootstrap whose noqa no longer matches the ruff selection (basicly-lstc5qz).

### Fixed

- The pre-push hook no longer crashes in a repository whose ledger is frozen after a vault migration. It checks the frozen marker first: a valid frozen ledger has no write in flight, so the push goes on. A changed archive or a held lock in a normal ledger still stops the push. (basicly-gaimph4)

- Install writes the S603 noqa into `.basicly/tracker-bootstrap.py` only when the repository's ruff enables S603 (`.ruff.toml`, `ruff.toml` or `pyproject.toml`), so a consumer without the S rules no longer fails RUF100. `basicly check` names a bootstrap whose noqa no longer matches the ruff selection; fix: `basicly install`. (basicly-lstc5qz)

## v0.46.5 - 2026-11-19

Delta: v0.46.4..v0.46.5

This patch fixes two false refusals from 0.46.4, ships the orchestrator kit and splits CI into 12 parallel shards. `basicly check` reads a pre-push hook script before it flags the workflow line that runs it, so a pytest-only script is no longer reported (basicly-c6yppoz). The `kit-boundary` hook judges only the kit files in the commit (basicly-7lrvz5e). A workspace can turn on an `orchestrator` agent with its rule fragment, skill and `orch` commands (basicly-qpr2xmr.3.16, basicly-qpr2xmr.3.17, basicly-qpr2xmr.3.18). `basicly verify --ci --shard K/N` cuts basicly's own CI from about 30 minutes to about 5 (basicly-svtn4op).

- Fixes: `basicly check` and `kit-boundary` refuse only what the commit or the workflow actually does (basicly-c6yppoz, basicly-7lrvz5e).
- Orchestration: off by default; `[orchestration] enabled = true` projects the agent, fragment and skill (basicly-qpr2xmr.3.16, basicly-qpr2xmr.3.17).
- CI: one check per shard, tests split by measured time (basicly-svtn4op).

### Added

- An `orchestrator` agent for the main session of a workspace that directs several project sessions. It is off by default; `[orchestration] enabled = true` in `basicly.toml` projects it for Claude Code and Copilot, writes a Codex role file to `.agents/roles/orchestrator.md`, and denies spawning it as a Claude subagent. (basicly-qpr2xmr.3.16)

- Workspaces with `[orchestration] enabled = true` get an `orchestrated-session` rule fragment (how orders, relayed approvals and orchestrator decisions count, what stays with the person, how to report) and an `orchestration` skill of orchestrator checklists. Fragments and skills can now declare `requires` like agents. (basicly-qpr2xmr.3.17)

- `basicly-orch` gains `orch record`, `orch decide`, `orch approve`, `orch send --order`, `orch report` and `orch start`. Each refuses incomplete input by name, a risk needs a check line in the action, and approve takes only items the person approves through the orchestrator. (basicly-qpr2xmr.3.18)

- Add `basicly verify --mode full --ci --shard K/N`, which runs one of N parts of the CI checks: each pytest check runs only its share of the tests, split by measured test time, and every other check runs in exactly one part. Outside CI the flag is refused. The large-history dispatch brief test now uses the smallest history over its 16 KiB bound and takes seconds instead of minutes. (basicly-svtn4op)

### Changed

- `orch doctor` refuses a Claude Code allow rule that lets a session run `orch`, and checks that each owner rule in the rules file named by `ORCH_RULES_DOC` has a kit entry. The orchestrator agent, fragment and skill carry the full orchestration ruleset, and `orch lessons end-session` refuses a session that wrote no lesson. (basicly-qpr2xmr.3.17)

- `orch doctor` passes a broad allow rule when a deny rule covers `orch approve`, and names that deny rule as the fix. It also refuses Codex rules files that allow `orch approve` (checked with `codex execpolicy check`) and a saved Copilot approval for `orch`. (basicly-qpr2xmr.3.18)

### Fixed

- The `kit-boundary` pre-commit hook judges only the kit files in the commit's index. An untracked kit file, such as one from an unstaged kit update, no longer refuses an unrelated commit. (basicly-7lrvz5e)

- `basicly check` no longer flags a workflow line that runs a pre-push hook script unless that script runs the full checks without `--ci`. It reads the script and names it in the message, so a script that only runs pytest, as in terminal, is not flagged. (basicly-c6yppoz)

- `basicly install` and `basicly agents-build` now refuse, by name and before writing anything, to overwrite an agent file that has no basicly generated marker; rename the hand-written file or the catalog agent of the same name, then run the command again. (basicly-qpr2xmr.3.16)

## v0.46.4 - 2026-11-19

Delta: v0.46.3..v0.46.4

This patch makes CI read no tracker records and moves existing consumers onto that rule. The consumer CI scaffold checks commit message format only and runs `basicly verify --mode full --ci`, which refuses any ledger or vault read by name, also through a worktree redirect (basicly-uora5dm.1, basicly-uora5dm.3). `basicly install` migrates a 0.46.3 `basicly-gates.yml` that still reads records and refuses one it cannot migrate, and `basicly check` names each such workflow line (basicly-uora5dm.4). The new `basicly claude-user` command turns on Claude Code Code Mode in the user settings file (basicly-vqw4x6t).

- CI and records: a frozen repository passes CI with no vault token (basicly-uora5dm.1, basicly-uora5dm.3).
- Upgrade: install keeps a `.basicly-bak` copy of a migrated workflow (basicly-uora5dm.4).
- Claude Code: `basicly claude-user [--advisor MODEL]` sets keys only when they are absent (basicly-vqw4x6t).

### Added

- Add `basicly claude-user`, which turns on Claude Code Code Mode in the user settings file and optionally sets `advisorModel`; a repository cannot carry the Code Mode variable. The `architect` agent now treats the codebase as its own. The Tired Engineer style asks for messages that stand alone and softens the 20-word sentence limit. (basicly-vqw4x6t)

### Changed

- CI never reads tracker records. The CI scaffold checks commit message format only and runs `basicly verify --mode full --ci`, which skips checks marked `local_only = true` and refuses by name any read of the repository's ledger or vault. Local hooks keep the record-id check. A frozen repository now passes CI with no vault token. (basicly-uora5dm.1)

- `basicly install` migrates a `basicly-gates.yml` that runs `tracker-commit-msg.py` or `verify --mode full` without `--ci`, keeps a backup, and refuses by name a workflow it cannot migrate. `basicly check` names each workflow line that reads tracker records, with its fix. (basicly-uora5dm.4)

### Fixed

- The CI records guard now also covers the ledger a worktree redirects to, and its refusal can no longer be caught as a ValueError and turned into an empty tracker. release-notes, spend-accuracy and declared-dependencies are local only. (basicly-uora5dm.3)

## v0.46.3 - 2026-11-17

Delta: v0.46.1..v0.46.3

This patch makes hooks run the installed basicly version instead of an older global one. After a vault freeze, the commit message hook again refuses an unknown record id, vault status names each queued event, and the claim command that the hook prints works for a local vault. Claim retries reuse a validated refresh, and a claim's share now uses the claim's own clock. Known issue: when 13 or more clones claim at the same moment, some claims can miss the 30-second deadline; the release gate tests 9 clones until basicly-g9g6wg3 lands.

### Changed

- The burst claim test in the release gate now runs 9 clones and 36 claims, by the owner's decision of 2026-11-16, because 13 clones pass or fail by chance under load. 13 clones return when basicly-g9g6wg3 lands. (basicly-gtb19bg.43.42)

### Fixed

- The vault `status` command now lists each queued local event that the vault has not received, with its record, event id and age, and `status` appears in the command list (basicly-2nnm0wh).

- After a vault freeze, the commit message hook again refuses a record id that the vault does not hold, with the same message as before the freeze. A message without a record id still reaches the claim check (basicly-5ifjrrl).

- Hooks no longer run an older global basicly against a newer installed kit. Catalog lint runs the installed version through uvx and says so, or refuses and names both versions and the upgrade command when uvx is missing. Session start refuses the same way. The tracker fold advice names the installed version. (basicly-6yhzb3g)

- Reuse validated refreshes during claim retries and retain their verified commit. Losing burst claims can stay queued until the next sync. Status shows the pending count. No event was lost across the 20 trials. (basicly-gtb19bg.43.42)

- A vault command now accepts a `file://` address for a local vault folder, so the claim command that the commit hook prints works as shown (basicly-pt25e62).

## v0.46.1 - 2026-11-16

Delta: v0.46.0..v0.46.1

This patch corrects the catalog output in the first-loop tutorial. Urgent claims reuse completed refreshes while waiting. Failed helper retries preserve time for the publisher to finish. The claim deadline and verification gates stay unchanged.

### Fixed

- Correct the catalog routing result in the first-loop tutorial to match the published catalog. Keep the tutorial validation unchanged. (basicly-gtb19bg.43.33)

- Reuse completed refreshes for waiting urgent publishers. Bound helper retry groups and stop failed helper transports from consuming the publisher response allowance. Keep claim deadlines and safety checks unchanged. (basicly-gtb19bg.43.42)

## v0.46.0 - 2026-11-16

Delta: v0.45.0..v0.46.0

This release adds checked migration from local ledgers to a private backlog vault. Migration preserves the source archive and verifies imported history. The standalone tracker includes MCP tools, agent skills, and user installation. Protected vault clones reject unrelated pushes through native Git hooks. The harness uses canonical vault ownership for its hooks and landing checks. Windows tracker state receives private access controls. Existing projects keep their local storage until migration is explicitly requested.

Code audit and close/reopen suggestions remain deferred. Native Windows supports use after a Linux freeze. Native Windows freeze remains unsupported.

### Added

- The standalone tracker can preview and import ledger, beads, br and beans backlogs into a vault, then export a prefix. Record ids stay intact. Changed payloads receive valid ids with an optional private map. Import checks counts, digests and ledger integrity before publication. (basicly-gtb19bg.43.30)

- Ship MCP tools, client registration, agent launchers and agent skills with tracker 0.3.0 and the harness. Default init to user scope. Keep repository installation explicit. Preserve claim identity and all tracker gates. Refuse evidence commands before the active privacy policy changes their arguments. Publish the standalone wheel with release assets. (basicly-gtb19bg.43.32)

- Add a local migration rehearsal that retains source copies and scratch vaults, compares independent canonical imports, checks integrity and process evidence, counts old beads records, and prepares consumer controls without touching the live vault. (basicly-gtb19bg.43.33)

- List every vault project's records for a board with `basicly tracker list --json --all-projects`, including the captured vault head, read time, canonical holders, priorities and readiness. (basicly-gtb19bg.43.35)

- Add native Git push protection for tracker and manual vault clones. Refuse invalid events, unrelated paths, extra refs and rewritten history. Preserve existing hooks and code pushes. Active retries prevent extra takeovers. Stalled publishers permit takeover within the original deadline. Reuse ancestry queries during validation. Require no extra hook dependency. (basicly-gtb19bg.43.42)

- **New `agent-mail` skill: messages and locks between local coding agents.** A bundled standard-library script gives agents that cannot message each other, such as a Codex and a Claude session, one shared mailbox folder with `init`, `root`, `join`, `send`, `wait`, `read` and `lock`. Nine skill descriptions are shorter to keep the Codex listing size. (basicly-p71af3r)

### Changed

- Clarify agent continuation and evidence rules, scope error handling and approval boundaries, and align skill routing, evaluation and model selection instructions with current guidance. (basicly-azz4whe)

- Repository onboarding commits shared tracker bootstrap and skills. Managed agents refuse implementation without persistent memory; clone/pull startup reuses or provisions tools through uv. Distributed basicly tools require Python 3.14 or later. (basicly-f0voo8o)

- Build the tracker event index once for each readiness batch, reducing board emission CPU while preserving review invalidation and the existing emission cap. (basicly-t31in5n)

### Fixed

- Ledger-form writes on vault-born records now name the correct vault command or the pending lifecycle repair. They leave the queue and local ledger unchanged. (basicly-ak6qrz0)

- Complete ordinary vault record writes through shared engine and standalone admission, show own pending writes with a pending label, preserve canonical claim aliases, validate native comments, and initialize a vault without a personal Git identity. Unsupported forms and legacy raw comments name a real remedy or follow-up. (basicly-bebeo6k)

- Vault claims reserve half a short budget for takeover. Concurrent settlement avoids duplicates, and validated outcomes survive share expiry. Known outcomes stop retries. Claim transports and urgent fetch attempts use only their remaining deadlines. Claim budgets reserve completion time. Urgent batches refresh arrivals after every build and recheck terminal decisions before pushing. (basicly-gtb19bg.43.18)

- Harness hooks read the canonical vault view, preserve frozen ledger archives and refuse unsafe late ledger changes before landing. Commit claim checks use the native vault protocol, including settled claim completion and advisory ownership warnings. (basicly-gtb19bg.43.31)

- The vault view keeps imported holder history and valid event identities. It derives the current holder from vault claims and writes gapless sequences with valid totals. (basicly-gtb19bg.43.39)

- Vault shares start a new segment before the next line crosses the existing size limit. An oversized line refuses before publication and leaves the queue intact. (basicly-gtb19bg.43.40)

- Vault refusals now include one readable sentence for the claim hook and board. A held-record refusal names the holder and the commands to release and claim it. (basicly-gtb19bg.43.41)

- Validate frozen vault bindings before installation writes, complete engine reinstallation without changing archived history, and verify accepted canonical or pending writes while still refusing missing events. (basicly-hd5wbhm)

- Allocate rounded landing stages from cumulative elapsed time so their total cannot exceed the measured landing duration. (basicly-jpl8l3g)

- Keep tracker bootstrap clocks injectable, include its hidden directory in type checks, and preserve session reads with older installed kits. (basicly-jt4g0f9)

- Refuse mixed tracker hook and locator generations with the named reinstall command, preserving frozen data and avoiding attribute-error tracebacks. (basicly-mkgxke1)

- Reduce Linux ledger isolation observer overhead while preserving path and symlink checks. (basicly-pv3inmk)

- Landing verification reads overlapping runtime files once per capture while preserving separate proofs, fresh content and boundary checks. (basicly-tiafl0s)

- Report failing pytest cases immediately so a cancelled CI run retains their names and tracebacks. (basicly-ub42fnu)

- Preserve plain-ledger compatibility, check vault APIs before writes, and isolate each kit generation. Guard migrated or newly configured projects with a tracked ledger file and verified archive. Standalone commit hooks read canonical ownership and select a working Python interpreter. (basicly-wecjejf)

### Security

- Create Windows tracker state with current-user ownership and protected access. Check default file ownership and existing descendants before fetching. Refuse unsafe state while preserving its existing folder and queued events. (basicly-ti5msz2)

## v0.45.0 - 2026-11-13

Delta: v0.44.1..v0.45.0

This release adds an opt-in vault for the tracker: a separate git repository that holds the records of several projects, so many developers and agents can claim and write work without merge conflicts. A repository uses the vault only after `vault-init` writes `.basicly-tracker.toml`; without that file, the tracker reads and writes `.basicly/ledger` as before. The release also tightens the push guardrails, makes the board emission cheaper as the ledger grows, keeps repeated builds from changing the manifest, and improves model routing and evaluation evidence.

### Added

- Hill-climb rounds now record cited finding identities and optional host usage bound to saved replies. Missing values remain unknown. Reports label cost estimates and preserve existing stop rules. (basicly-6jv7d8x)

- `secret-scan` accepts one `generic-secret-assignment` finding when the staged `.secret-scan-allow.toml` lists its path, the sha256 of the line and a reason. The refusal prints that entry and says that a person must read the line first. A changed line, an unknown rule, an empty reason or an entry that matches no line fails the scan by name. (basicly-e9gomvr)

- **The tracker kit gets one module that may run git.** `tracker/git_runner.py` checks commit ids, writer ids and backlog URLs before git runs, allows only the https and ssh protocols, and stops git and its children at a deadline. The `kit-boundary` gate exempts this one file and still refuses `subprocess` in every other kit module (basicly-gtb19bg.43.1).

- The tracker command `fetch --vault VAULT` clones a vault bare into the per-user machine state folder (mode 0700) on first use and fetches its `main` under one lock per clone. A failed fetch is retried once, then the last state is shown with its age. New commits are sorted as `vault-check` does, and `refs/basicly/seen` moves to the head. (basicly-gtb19bg.43.10)

- The tracker command `comment RECORD --vault VAULT --text TEXT` queues a comment beside the vault clone instead of the ledger. A stdlib redactor in the kit replaces credential shapes and absolute paths first. The command prints the queued count, the oldest age and what shares it next; `CI` or `BASICLY_TRACKER_EPHEMERAL` asks for an immediate share. (basicly-gtb19bg.43.11)

- The tracker command `sync --vault VAULT` shares the queued events as one plain-pushed commit on the fetched vault head. A refused push fetches and rebuilds up to 5 times, or until `--deadline` with `--urgent`. A valid `ended` event stops every share and keeps the queue. A share that stops at any step leaves each event in the vault once after the next sync. (basicly-gtb19bg.43.12)

- When a vault head drops commits a clone had seen, the tracker keeps the old tip as `refs/basicly/retracted/N` and refuses to share. `fsck --vault --repair` re-queues lost lines from the local clone, writes `claim-lost` for claims that no longer hold, and processes kept quarantine entries. `--accept-rewrite HEAD --purge` and `reclone --vault` are added. (basicly-gtb19bg.43.13)

- `hook session-start|prompt|stop|session-end --vault` fetches and shares from agent hooks and never fails the agent: start hooks fetch at most every 20 s and share when the 180 s bulk slot is due, end hooks share the whole queue. `status --vault` prints the fetch age, the last event per writer and the queue age without a network call. (basicly-gtb19bg.43.14)

- `claim RECORD --vault VAULT` reserves a record in the vault within one 30 s deadline shared by every git call and answers with a named exit code: 0 landed, 3 held or won elsewhere with the take command, 4 unsettled, 5 vault unreachable, 6 internal error with a log, 7 already yours. The first valid claim wins. (basicly-gtb19bg.43.15)

- `commit-msg --vault VAULT MESSAGE_FILE` refuses a commit message with no record id and no `Record: none` line, and prints the claim command. It adds the id when the session holds exactly one claim, passes git-generated merges, reverts and fixups, warns when the record is not held, and queues a `miss` event when the vault cannot be reached. (basicly-gtb19bg.43.19)

- **`.scripts/bulk_load.py` measures proof T-bulk.** It drives 52 sessions on 13 machines against one local bare vault with `comment --vault` and the prompt hook, reads visibility from a reader that fires its hook every 30 s, and prints p50, p95 and max. With `--gate` it exits 1 above 240 s p95, on an unseen event, a silent session or a queue left after stop (basicly-gtb19bg.43.24).

- **Set up a backlog vault with one command.** `vault-init` takes the git address of an empty repository, suggests the name `backlog-vault`, prints the proposed permissions per host and the files it will push, and pushes the genesis only with `--yes`. A `.basicly-tracker.toml` file then names the vault, so vault commands need no `--vault` flag (basicly-gtb19bg.43.26).

- **Write tracker records through the vault.** When `.basicly-tracker.toml` names a vault, create, update, close, comment, review, confirm and dep queue each ledger event as a vault line of kind `ledger` and leave `.basicly/ledger` unchanged. A new id takes the prefix from that file, and claim and unassign answer with the vault claim exit codes (basicly-gtb19bg.43.28).

- **The tracker reads a vault through a ledger view.** When `.basicly-tracker.toml` names a vault, ready, list, show and session start read a ledger folder under the machine state. It holds the carried ledger events in vault order, takes each holder from the vault fold, shows only the repository prefix, and refuses a shallow clone with the fetch command (basicly-gtb19bg.43.29).

- **The tracker reads a vault repository through its vault view.** When `.basicly-tracker.toml` names a vault, the board, the dependency graph, the gate and label readers and the record readers read the vault view, not `.basicly/ledger`. A vault write mints the seq and id of a record that only the vault holds from that view (basicly-gtb19bg.43.36).

- **The tracker CLI reaches the vault.** `list`, `ready` and `show` read the vault view, and `--all-projects` reads every project. `show --json` prints id, status, holder and links. `create` takes the vault prefix, a refused vault write exits 3, 4, 5 or 7, and `unassign <id> --session` gives a record back. Engine `review` and `confirm` write through the vault (basicly-gtb19bg.43.37).

- A vault claim now carries the holder name from `git config basicly.holder` (or `BASICLY_HOLDER`). The vault view writes that name as the assignee, `vault-show` and `fsck --repair` show it beside the writer id, and a claim without a plain name refuses with the command that sets it. (basicly-gtb19bg.43.38)

- **The tracker kit can check a vault's commits.** `vault-check` sorts each commit of a backlog vault into genesis, format, batch or archive, and quarantines any other commit alone with the rule it breaks, including a line written in another writer's name, an edited line and a merge; nothing after a valid `ended` event counts (basicly-gtb19bg.43.5).

- **The tracker kit can fold a vault into records.** `vault-show` shows a record's holder, status and void events: the earlier valid claim wins, a later claim and an unassign by a non-holder are void, statuses follow the config in force at their position, and an unknown holder-changing kind makes holder commands name the upgrade (basicly-gtb19bg.43.6).

- Claude value comparisons now verify native instruction and skill discovery before accepting task results. They record tokens per accepted task for each arm. Invalid loading keeps known usage and prevents acceptance. (basicly-gtb19bg.49)

### Changed

- Offline evaluations support reviewed effort levels and explicit Fable advisor comparisons. Results record observed models and separate advisor arrangements. A model mismatch prevents acceptance. (basicly-4z0e1y3)

- Specialist instructions now permit bounded recovery from ordinary errors. Repair agents can reread requirements while preserving their approved plan, scope, and gates. (basicly-byczx4u)

- The kit-boundary gate refuses an environment read (`os.environ`, `os.getenv`) in a tracker kit module outside its adapters (cli, commands, process_evidence, settings, git_runner). Writer and holder resolution now take the environment as an argument, so a fold or a check never reads process state. (basicly-gtb19bg.43.7)

- Refresh reviewed model anchors and regenerate every vendor surface from models.dev. Anthropic tiers now resolve to the current family, including Fable 5.2. Unsupported broker cells remain explicit. (basicly-gtb19bg.48)

- The best-practices audit now includes Fable prompting guidance and vendor indexes. Offline discovery reports bounded model-guide candidates without downloading unlisted pages. The workflow distinguishes vendor requirements, recommendations, and repository choices. (basicly-mpzeomz)

- **Claude Code 2.1.322 warns at session start about the two colon refspec deny rules. The warning is expected.** `Bash(git *push* :**)` and `Bash(git *push* +:**)` still deny `git push origin :branch` and `git push origin +:branch`. The only probed quiet rule that denies both also denies every push (basicly-s3yqg13).

### Fixed

- **The board renders when a record waits in the loop with no comment.** An advance ask now always carries `requested_at`, taken from the record's last comment or else from the moment the board is built, so `basicly board` no longer exits 3 on such a record (basicly-5nks6p8).

- **The standalone tracker package parses on its Python floor again.** `vault_init.py` used an except form that Python 3.9 refuses; it now uses a tuple, and a test parses every kit file at the package floor (basicly-6zgw26a).

- Refuse an agent spawn when its declared tier cannot resolve against the installed model map. The refusal names the agent and tier. Optional defaults and explicit model choices retain their behavior. (basicly-9ycgace)

- Repeated builds preserve a clean working tree by omitting the unused wall-clock timestamp from the generated manifest. Existing manifests remain readable. (basicly-e4t2txx)

- **The guardrails now deny `git push -d` and `+` refspec force pushes.** `git push -d origin branch`, `git push origin -d branch` and `git push origin +main` ran before. The new rules name `push` or the remote `origin` or `upstream`, so `git push origin c++fix` and `git push -o "ci.note=fix +1" origin main` still run (basicly-f2zwd26).

- The tier resolver now applies the hook worker-default restriction to environment variables and CLI flags. Invalid defaults return the same reason. Explicit maximum tiers remain available. Agent calls that name the Fable alias receive a warning without changing their input. (basicly-gtb19bg.54)

- A supervisor board emission reads process evidence from one per-record ledger index instead of scanning the whole ledger for each record, so its CPU time no longer grows faster than the ledger (basicly-oaoc9hz).

- **A ledger merge keeps who holds each record.** The `tracker-path-scan` hook and `basicly tracker scrub` accept the holder name in the assignee field and still refuse or redact it everywhere else, so a compaction or worktree merge is no longer refused (basicly-q1a104u).

- **Only the holder can give a claimed record back.** `unassign` is refused when the writer is not the current holder and names that holder; `--by` names who gives it back (default `git config user.name`), and `--take` releases another holder's record on purpose, which the ledger records (basicly-qtmesvv).

### Security

- **A backlog URL can no longer carry an access token.** The tracker kit's `git_runner.remote_url` now refuses any user part on an https URL and allows only a lowercase login name of at most 32 characters on ssh and scp URLs, so a token never enters tracker data (basicly-qlum6ls).

## v0.44.1 - 2026-11-10

Delta: v0.44.0..v0.44.1

This patch lets `CLAUDE_CODE_SUBAGENT_MODEL` serve as a machine-wide default model for subagents. The Claude tier hook used to do nothing when that variable was set; it now keeps writing the model of each tier, so an agent with a declared tier runs on its tier and every other subagent runs on the default.

### Fixed

- **The Claude tier hook now keeps writing the tier model when `CLAUDE_CODE_SUBAGENT_MODEL` is set.** Since Claude Code 2.1.251 that model outranks the variable, so the variable can serve as a machine-wide default for subagents the hook leaves alone. (basicly-gtb19bg.47.5)

## v0.44.0 - 2026-11-10

Delta: v0.43.0..v0.44.0

This release adapts basicly to the Claude 5 family. The `tier-injection` skill now states the role of each model: Opus owns a task, delegated work names a tier, and Fable advises or orchestrates and is never a delegated worker. The Claude tier hook can give an untiered agent start a default tier. Three always-on lines no longer send a small task to a skill.

### Added

- **The Claude tier hook can give an untiered agent start a default tier.** Set `BASICLY_DEFAULT_TIER` to `low`, `medium` or `high` in the `env` block of a Claude settings file: a `general-purpose` start that names no model then runs on that tier. Unset, nothing changes. Another value shows a warning and changes nothing. (basicly-gtb19bg.47.1)

### Changed

- **The `tier-injection` skill states the role of each model.** Opus 5.5 owns a task, delegated work names a tier, and Fable advises or orchestrates and is never a delegated worker; `references/roles.md` gives the measured costs. The `architect` agent moves from tier `maximum` to `high`. The council brief tells a voter to keep `findings` empty. (basicly-gtb19bg.47.1)

- **Three always-on lines no longer send a small task to a skill.** The Harness Loop, Quality Gate and Session Completion lines now name `harness-loop` and `session-finish` only for an owner handoff, a failed check, a release candidate or the end of a session. In a pilot run the agent stopped opening those skills for a one-file change. (basicly-gtb19bg.47.3)

- The README is rewritten for a first-time reader: who basicly is for, requirements, install, first steps and the kits, with detail moved to the docs. Pinned, offline and saved-script installs are now in docs/how-to/upgrade-and-check-drift.md under Install options. (basicly-kg1huyp)

- The landing page at niksavis.github.io/basicly matches the rewritten README: install, what you get, first use and the four kits, with a link to the status page instead of a copied table. (basicly-st5rj6s)

## v0.43.0 - 2026-11-07

Delta: v0.42.0..v0.43.0

This release adds three skills for multi-agent review: `swarm`, `council` and `hill-climb`. Every catalog skill now meets the skill standard, with evals that an independent agent graded. `skills-check`, `catalog lint` and `check` now refuse a skill that breaks the standard.

- Multi-agent review: `swarm` runs fresh agents on lenses and has a teardown mode, `council` decides by blind vote, and `hill-climb` improves an artifact in graded rounds (basicly-gtb19bg.31.4).
- Skill standard: every skill has evals with at least three task cases, and the gate refuses a broken link or an oversize body (basicly-gtb19bg.31.4).

### Added

- New skills `swarm`, `council` and `hill-climb` run fresh agents on lenses, blind votes and graded rounds. The planned `teardown` skill is merged into `swarm` as its teardown mode, which verifies, answers and fixes every finding. `skills-check`, `catalog lint` and `check` refuse a skill with no evals, too few task cases, a broken link or an oversize body. (basicly-gtb19bg.31.4)

### Changed

- Every catalog skill now meets the skill standard, and its task evals were graded by an independent agent. The skills no-comments, work-tracker, decompose-plan, catalog-authoring, session-finish and cli-tools have numbered steps and corrected facts. (basicly-gtb19bg.31.4)

## v0.42.0 - 2026-11-05

Delta: v0.41.0..v0.42.0

This release removes `basicly policy grant`, which v0.41.0 deprecated.
Past grants stay readable in `basicly session start --full`, on the board and in the spend JSON.
Five commands with no recorded use now warn and name their replacement.

- Policy: `basicly policy grant` is removed; use `policy budget` for a token limit (basicly-gtb19bg.30.7).
- CLI: `catalog review`, `health`, `rubric eval`, `runner run` and `usage forecast` are deprecated (basicly-gtb19bg.30.6).

### Deprecated

- Five commands with no recorded use are deprecated and now warn with their replacement: `basicly catalog review` (use `catalog verify`), `basicly health` (use `board`), `basicly rubric eval` (no replacement), `basicly runner run` (use `loop run`) and `basicly usage forecast` (use `usage outcomes`). A later release removes them. (basicly-gtb19bg.30.6)

### Removed

- `basicly policy grant` is removed after its v0.41.0 deprecation. Set a token limit with `basicly policy budget <id> --tokens N`, and read past grants with `basicly session start --full`; the board and the spend JSON still show them. (basicly-gtb19bg.30.7)

## v0.41.0 - 2026-11-05

Delta: v0.40.1..v0.41.0

This release deprecates `basicly policy grant`.
The command has issued no grant since v0.27.0, and a later release removes it.
It now warns on every run and names the commands that replace it.

- Policy: `basicly policy grant` warns that it is deprecated and names `policy budget` and `session start --full` (basicly-gtb19bg.30.5).

### Deprecated

- `basicly policy grant` is deprecated and now warns on every run. It has issued no grant since v0.27.0. Set a token limit with `basicly policy budget <id> --tokens N`, and read past grants with `basicly session start --full`. A later release removes the command. (basicly-gtb19bg.30.5)

## v0.40.1 - 2026-11-05

Delta: v0.40.0..v0.40.1

This patch release fixes two regressions found after v0.40.0.
The standalone comments kit imports again on Python 3.9.
Ordinary worktree cleanup no longer refuses the hook pass cache.

- Comments kit: restore the Python 3.9 floor and guard it with ruff and a test (basicly-gtb19bg.20).
- Worktrees: accept a well-formed hook pass cache during cleanup (basicly-gtb19bg.21).

### Fixed

- The standalone comments CLI runs again on its declared Python 3.9 floor. A 3.14-only except clause broke its import, and the formatter now keeps the kit at Python 3.9 so the clause cannot come back. (basicly-gtb19bg.20)

- Ordinary worktree cleanup now accepts the hook pass cache .basicly/usage/check-passes.json when its entries have the cache's own shape, and still refuses a malformed or unknown artifact. (basicly-gtb19bg.21)

## v0.40.0 - 2026-11-01

Delta: v0.39.0..v0.40.0

Direct local verification now checks staged contents by default.
Declared input rules select the relevant checks.
Parallel checks preserve the staged environment.
Full verification remains an explicit CI command.

- Verification: retain fast-only consumer checks and reject configurations with no local checks (basicly-gtb19bg.12).
- Reliability: preserve snapshot context and prepared environments during parallel checks (basicly-gtb19bg.12).

### Changed

- Make direct local verification check staged contents and declared inputs by default. Preserve snapshot context in parallel checks and keep prepared Python environments stable. Catch missing documentation-index entries locally. (basicly-gtb19bg.12)

## v0.39.0 - 2026-11-01

Delta: v0.38.0..v0.39.0

The evaluator can compare plain agent use, Git gates and full basicly guidance.
A published pilot reports acceptance, elapsed time and tokens for a prepared documentation task.
It does not establish overall benefit or monetary cost.

- Measurement: separate installation from task setup and verify native Codex loading (basicly-gtb19bg.2).
- Reporting: keep failed attempts, setup time and unknown costs visible (basicly-gtb19bg.2).

### Added

- Add separate plain, gates-only and full-basicly evaluator modes. Verify native Codex loading and report cost per independently accepted task. Keep setup time separate and preserve unknown measurements. (basicly-gtb19bg.2)

## v0.38.0 - 2026-11-01

Delta: v0.37.1..v0.38.0

Agents can recover task state with less repeated reporting. New recovery facts
remain visible across later handovers, and oversized worker briefs deliver each
fact once. Local verification guidance scopes checks to staged changes and
reserves full verification for CI.

- Recovery: preserve new facts and use current task views before retrieving history (basicly-gtb19bg.11).
- Command waiting: keep the original execution handle and command status through bounded waits (basicly-gtb19bg.27).

### Changed

- Session startup and worker prompts use current task views. Handoffs marked `[new facts]` retain earlier recovery facts without repeated summaries. Oversized briefs deliver each fact once. Session-finish asks only for new recovery information. Local guidance scopes verification to staged changes and reserves full verification for CI. (basicly-gtb19bg.11)

- The cli-tools skill now links to bounded-wait guidance that keeps one execution handle, preserves completion and cancellation status, and distinguishes bounded waiting from native automatic wake-up. (basicly-gtb19bg.27)

## v0.37.1 - 2026-10-31

Delta: v0.37.0..v0.37.1

The tutorial now matches the hooks installed by the shared-contract preflight release.
A local drift check catches stale tutorial counts when the catalog changes.

- Tutorial: match installed hook counts and detect drift before publication (basicly-gtb19bg.26).

### Fixed

- Correct the tutorial status transcript for the installed Git hook count and check tutorial manager counts against the shipped catalog before a release. (basicly-gtb19bg.26)

## v0.37.0 - 2026-10-31

Delta: v0.36.1..v0.37.0

Commits now catch Python hook syntax and encoding mistakes before a long CI run.
Manual commit-message CI requires an explicit range, preventing accidental scans
of a repository's entire history.

- Hook preflight: validate shared contracts locally without pytest or the engine (basicly-gtb19bg.23).
- CI scope: require bounded manual validation or explicit history-audit opt-in (basicly-gtb19bg.22).

### Added

- Check shipped Python hook syntax and text subprocess encodings before commits, catching shared contract failures locally without launching pytest or requiring the basicly engine in consumer repositories. (basicly-gtb19bg.23)

### Fixed

- Require explicit commit scope for manual CI runs in basicly and newly scaffolded consumer workflows; refuse missing or invalid ranges before message hooks run and require explicit opt-in for full-history audits. (basicly-gtb19bg.22)

## v0.36.1 - 2026-10-31

Delta: v0.36.0..v0.36.1

Coding agents load shorter guidance and skill entries. Detailed test controls, commit
formats and clean-handoff steps now live in linked package references, ready to read
when the task needs them.

- Always-on guidance: shorten orchestration and session instructions (basicly-gtb19bg.3).
- Skills: load detailed test and commit procedures on demand (basicly-gtb19bg.4).
- Tracker guidance: describe parent holds in terms of open children (basicly-gtb19bg.4).

### Changed

- Always-loaded guidance is shorter, with session closeout steps available through the session-finish reference and optional orchestration kept in its skill (basicly-gtb19bg.3).

- Commit and test-discipline skills load detailed procedures from linked references while retaining routing and safeguards. Tracker guidance now says only open children hold a parent (basicly-gtb19bg.4).

## v0.36.0 - 2026-10-31

Delta: v0.35.1..v0.36.0

Release dry runs now build the release candidate and run its commit hooks in a temporary
checkout, so gate failures appear before the source checkout changes. Parents become ready
when their children finish, comment scans avoid excluded trees, and refused releases keep
the failing checks visible.

- Release preview: exercise commit hooks and report their gate counts (basicly-vwh3aq).
- Release errors: retain Lefthook failure lines and reported modified files (basicly-qrstlh).
- Ready work: only unfinished children hold their parent (basicly-gtb19bg.19).
- Check speed: prune excluded directories before scanning (basicly-gtb19bg.12).

### Added

- Release dry runs assemble the candidate in a temporary checkout and run the actual commit hooks, reporting refusals or runner gate counts before changing the source checkout. Git maintenance finishes before temporary checkout cleanup (basicly-vwh3aq).

### Changed

- Comment checks prune excluded directories before scanning, reducing time spent walking dependency and build trees (basicly-gtb19bg.12).

### Fixed

- Parents become ready when all children are closed; blocked lists name only unfinished children, while epic maps retain completed work (basicly-gtb19bg.19).

- Release commit refusals recognize Lefthook summaries and retain every failing check and runner summary despite long passing output (basicly-qrstlh).

## v0.35.1 - 2026-10-30

Delta: v0.35.0..v0.35.1

This release makes commits and pushes fast. A code commit spends about 6 s in its checks
instead of 24 s, because the hooks pass the changed files to each check that declares a
suffix. A push after a code commit and a ledger commit reuses every check instead of
running them again. It also names the real fault when a tracker review is refused.

- Hooks: a check is reused while its declared input files are unchanged
  (basicly-gtb19bg.16).
- Hooks: checks with a staged_suffix read only the changed files with that suffix
  (basicly-gtb19bg.17).
- Tracker: a refused review conversation names its real fault (basicly-bn1i1nh).

### Changed

- A push after a commit that changes only the tracker ledger no longer reruns the checks the code commit already passed. Each check is now reused while the files it declares as inputs are unchanged, instead of only while the whole tree is unchanged. (basicly-gtb19bg.16)

- The pre-commit and pre-push hooks pass the changed files to every check that declares a staged_suffix, and skip it when no changed file has that suffix, so a check such as ruff reads only what the commit or push changes. (basicly-gtb19bg.17)

### Fixed

- A refused tracker review now names the real fault in its Conversation: a missing comment, forked copies, a non-comment event, a repeated seq, or a comment whose angle-bracket text reads as an unfilled placeholder. It no longer blames forks for every case. (basicly-bn1i1nh)

## v0.35.0 - 2026-10-29

Delta: v0.34.1..v0.35.0

This release adds a map for an epic. It lists the open children in the order the work can
run, so a reader sees what can start now and how many steps remain.

- Epic map: a record with children links to a map that lists its open children in waves,
  sets apart children that wait on each other and folds the done ones (basicly-tpr4xre.2).
- Record view: a direct wait no longer says shown above when only a folded chain showed
  it (basicly-tpr4xre.3).

### Added

- An epic or any record with children has a map at #/record/<id>/map. It lists the open children in waves: wave 1 waits on nothing in the epic, each later wave waits only on earlier waves. Children that wait on each other in a circle are set apart, and done children are folded. (basicly-tpr4xre.2)

### Fixed

- The record view no longer marks a direct wait as shown above when another child's folded chain reached it first. The row now shows its own state. (basicly-tpr4xre.3)

## v0.34.1 - 2026-10-29

Delta: v0.34.0..v0.34.1

This release fixes a wrong fact in the tracker list. A cancelled or missing blocker no
longer counts as done, so a row no longer suggests that blocked work can start.

- Tracker list: a cancelled or missing blocker shows as a blocker that still holds the
  record (basicly-s17dnau).

### Fixed

- The tracker list no longer counts a cancelled or missing blocker as done. The row and its status mark name it as a blocker that still holds the record, as the ready list already did. (basicly-s17dnau)

## v0.34.0 - 2026-10-29

Delta: v0.33.1..v0.34.0

This release shows how a record fits into the work around it. The tracker record view
now names the epic that holds a record and what the record waits on, down to the blocker
that can start now.

- Record view: an epic path line above the title, and a Waits on / unblocks block with a
  Show chain toggle and the parent's other waits (basicly-tpr4xre.1).

### Added

- The tracker record view shows the epic path above the title and a Waits on / unblocks block: what the record waits on, which blocker can start now, a Show chain toggle for the whole chain, and what its parent waits on that does not hold it. An epic lists its open children as what it waits on. (basicly-tpr4xre.1)

## v0.33.1 - 2026-10-29

Delta: v0.33.0..v0.33.1

This release makes a push fast. The push hook no longer re-runs the checks the commit
hook already passed for the same tree, so a typical push drops from about 26 seconds of
checks to under 2. Continuous integration still runs the full suite.

- Faster pushes: commit-time passes are reused at push for the same tree and
  interpreter (basicly-zcs4p7f).

### Changed

- A push no longer re-runs the fast checks that the commit hook already passed for the same tree and interpreter; a changed tree, another interpreter or untracked files at commit time run them again (`basicly-zcs4p7f`).

## v0.33.0 - 2026-10-29

Delta: v0.32.0..v0.33.0

This release makes the tracker page and the board wall work better for the people
who watch them. The tracker list now updates while you edit and says when its
connection drops, the board lets an operator change a priority from the ready list,
and the served wall fits its screen. An upgrade dry run over an older core now
finishes.

- Tracker page: live list updates during an edit, a reconnect notice, and a phone
  header that keeps the repository name (basicly-cmv2jgq.2, basicly-02nml8h.5).
- Board wall: change a priority from a ready row (basicly-lc2bd3v.1), and a ready
  list that fits 1440x900 and uses the room on taller screens (basicly-zj36jf0,
  basicly-0mki2bn).
- Upgrades: `basicly install --dry-run` over an older core reports every step
  (basicly-3a1z7w6).

### Added

- The board ready list lets an operator change a record priority from its own row; values other than 0 to 4 are refused before anything runs (`basicly-lc2bd3v.1`).

### Changed

- The tracker page header keeps the repository name on one line on a phone: below 600 px it drops the " · Tracker" suffix (`basicly-02nml8h.5`).

- The tracker list now refreshes while you edit a draft, keeps your scroll position and focused row, and says when the connection to the tracker drops and when it is back (`basicly-cmv2jgq.2`).

### Fixed

- `basicly install --dry-run` over an older core now finishes and reports every step: it reads the ledger merge rules from the engine kit it would install, and a core that no longer validates counts as a step the sync rewrites (`basicly-3a1z7w6`).

- The served board wall fits its screen: without a declared viewport it sizes the ready list for 1440x900, and the ready-list calibration no longer counts the claimed, parked and queue regions twice, so a tall wall shows the rows it has room for (`basicly-zj36jf0`, `basicly-0mki2bn`).

## v0.32.0 - 2026-10-29

Delta: v0.31.1..v0.32.0

This release removes four traps a tracker user meets on install and in daily use. The
commit that installs basicly no longer needs a claimed record, a dependency edge that
voids a review now says so, the tracker page names its repository, and one global
`basicly-tracker` can serve repositories pinned to different versions. Releases also
walk the tutorial against the built wheel.

- Install and daily use: the install commit passes the claim gate (basicly-584ykwo),
  and `dep` explains a voided review (basicly-s4ia3qh).
- Several repositories on one machine: the tracker page and API name the repository
  (basicly-bdwjy4q), and a global tracker runs a repository's pinned copy
  (basicly-q2tb4qj).
- Hooks: a Claude settings entry whose script is gone is reported and removed
  (basicly-g5jpa59).

### Added

- The tracker page names its repository in the header and the browser tab, and `GET /api/v1` returns it as `repository`, so two open trackers are easy to tell apart (`basicly-bdwjy4q`).

### Fixed

- The commit that installs basicly no longer needs a claimed record: the claim hook lets through the commit that first adds the tracker, and every later code commit still needs a claim (`basicly-584ykwo`).

- `hooks-check` now names a Claude settings hook entry whose script under the managed hooks folder is gone, and `hooks-build` removes it; entries for scripts that exist stay (`basicly-g5jpa59`).

- A global `basicly-tracker` of another version now runs the pinned tracker copy that a repository vendors, so one machine can serve repositories pinned to different versions; without a copy it still refuses and names the commands that align it (`basicly-q2tb4qj`).

- When a dependency edge voids a recorded review, `dep` now says the review is void and names `review --evidence`, so a record that drops out of the ready set explains why (`basicly-s4ia3qh`).

## v0.31.1 - 2026-10-29

Delta: v0.31.0..v0.31.1

This release publishes the v0.31.0 changes, because the v0.31.0 tag failed its
release checks and was never published. It also makes a push check what it sends:
the pre-push hook now runs on the pushed commits, so an unfinished edit in the working
tree no longer refuses a push. A small task can now start without a review, and five
more skills load less text.

- Pushes check the pushed commits, not the working tree (basicly-330wf7i).
- Small tasks: a task, bug or chore with `--field size=small` and one acceptance
  criterion starts without a review and closes on one confirmed check (basicly-pt3ofzo).
- Smaller skills: `interface-facts`, `find-skills`, `harness-client`, `tier-injection`
  and `root-cause` move tables and examples into references (basicly-qryvmrj).
- For the v0.31.0 changes, read the v0.31.0 section below.

### Added

- A task, bug or chore marked `--field size=small` with exactly one acceptance criterion now starts without a review; close still needs one confirmed check, and a record that breaks a rule is refused by name (`basicly-pt3ofzo`).

### Changed

- Five more skills load less text: `interface-facts`, `find-skills`, `harness-client`, `tier-injection` and `root-cause` keep their steps in `SKILL.md` and move tables and examples into `references/` (`basicly-qryvmrj`).

### Fixed

- The pre-push hook now checks the commits you push, not your working tree, so an unfinished edit no longer refuses a push of finished commits (`basicly-330wf7i`).

## v0.31.0 - 2026-10-28

Delta: v0.30.1..v0.31.0

This release makes the routine commit and push loop much faster and sizes parallel
verification to the machine it runs on. A local push now checks only the files its
commits change, while continuous integration keeps the full suite. Verification can
run checks at the same time, with the worker count taken from the CPU count. Agents
start with less context: session start and the always-on rules are shorter.

- Faster pushes and checks: a local push runs the fast checks for the pushed files
  (basicly-gtb19bg.12), and `[verify] jobs` with a `{workers}` placeholder runs checks
  in parallel, sized to the CPU (basicly-gtb19bg.12).
- Less context at session start and in the always-on rules (basicly-gtb19bg.6,
  basicly-gtb19bg.3).
- Fixes: landings on a system Python with linked library files, such as Ubuntu
  26.04, and worker execution for resumed parked lanes (basicly-gtb19bg.12,
  basicly-gtb19bg.7).

### Added

- Set `jobs = <n>` or `jobs = "auto"` under `[verify]` to let `basicly verify` and the installed Git hooks run checks at the same time; `auto` sizes it from the CPU count. A `{workers}` argument in a check command receives each job's share of the cores, for example for `pytest -n`. (basicly-gtb19bg.12)

### Changed

- A local `git push` now runs only the `fast` checks whose inputs match a file that the pushed commits change, instead of the whole `full` suite; with the `CI` environment variable set, pre-push still runs the `full` checks. (basicly-gtb19bg.12)

- `basicly release` no longer refuses a tag because a declared check has no recorded run on this machine, rewrites a tutorial line that names the current version, and stops asking a record closed as cancelled for a release note; the release skill drops the scratch-clone proof where the tag workflow runs the full checks. (basicly-gtb19bg.15)

- The always-on rules no longer restate general engineering practice, and the Quality Gate is three lines; its per-situation verification rules moved into the `harness-loop` skill as `references/verification.md`. (basicly-gtb19bg.3)

- `basicly session start` now prints the historical grants and the open decision records as one summary line each, which cuts the session-start context by more than half; `--full` prints the old tables. (basicly-gtb19bg.6)

### Fixed

- A landing on a system Python whose standard library links a file outside its folder, such as Ubuntu 26.04 `sitecustomize.py`, no longer fails with "Cannot capture landing identity"; the linked file is fingerprinted by its target. (basicly-gtb19bg.12)

- Preserve worker execution when the headless supervisor resumes a parked lane, while ordinary owner work and required ship checks keep their existing behavior. (basicly-gtb19bg.7)

## v0.30.1 - 2026-10-27

Delta: v0.30.0..v0.30.1

This release keeps ordinary agent work with one responsible owner and makes headless
orchestration an explicit choice. It reduces repeated guidance, gives resumed work a
focused recovery view, and makes tracker activity visible on the default board.

- **One owner:** direct work and observer repair need no phase controller; select
  `--execution worker` when headless orchestration is wanted (basicly-gtb19bg.7).
- **Focused guidance and recovery:** skills load detailed procedures when needed;
  current tracker views preserve task facts and attributed handoffs, with snapshot-bound
  history and explicit source-loss warnings (basicly-gtb19bg.4, basicly-gtb19bg.6,
  basicly-gtb19bg.11).
- **Readable progress:** plain Context, observable acceptance and optional distinct
  Requirements support shorter cards. The board shows tracker activity and marks missing
  runtime evidence explicitly (basicly-gtb19bg.13, basicly-gtb19bg.14).
- **Safer continuity:** compatible native sessions resume by explicit identity;
  oversized new notes are refused before losing content (basicly-gtb19bg.8,
  basicly-gtb19bg.13).

- **Claude permissions:** backstops cover destructive Git commands with global options
  and remote deletion. Narrow GitHub reads and tracker writes have native permission
  tests; release guidance explains user-level auto-mode settings
  (basicly-fxlubyr, basicly-u78gv5c, basicly-ed9b9iw, basicly-yvxd3r7,
  basicly-zn0y5yv).

The broader harness redesign remains in progress. These changes do not establish a
whole-task speedup; repeated matched and held-out trials remain outstanding.

### Added

- Allow narrow GitHub CI, release and workflow reads plus fixed origin remote-ref reads. Arbitrary ls-remote options still require permission because upload-pack can run a program. (basicly-ed9b9iw)

- Read current task facts, clarifications and latest attributed handoffs with `tracker show --view current`; retrieve omitted detail at its snapshot. Routine handoffs preserve new recovery facts without forced reports or duplicate commits. Source note loss stays explicit. (basicly-gtb19bg.11)

- Add isolated harness trial tools with independent acceptance results and recorded runtime, permission and session evidence. (basicly-gtb19bg.2)

### Changed

- Bind landing to captured candidate and destination identities, add a command-local publication guard that preserves existing hooks, and explain verification-cache misses with input component hashes. (basicly-bl1y0ii)

- Lefthook now comes only from the official upstream release. The repository holds no binary, archive or Windows source patch, and preparation downloads every pinned archive over HTTPS and verifies its SHA-256 hash. On Windows a consumer job expanding a filename with an apostrophe now gets upstream's behaviour and fails the hook; basicly's own jobs pass no filename on the command line. (basicly-g5ic8mo)

- Record the harness source audit and keep one evidence-backed disposition per source, with regression checks for duplicate and missing targets. (basicly-gtb19bg.1)

- Accept plain Context and optional distinct Requirements, validate the whole task, preserve compatible historical evidence, and add compact lists, history search and collapsed detail. Active children now mark open parents in progress without requiring a new parent review. (basicly-gtb19bg.13)

- Show tracker activity on the default board with in-place updates, conditional reads, scoped tasks, owners, reported actions and bounded history. Keep runtime gaps explicit and stop inferring running or queued agents from worktree files. (basicly-gtb19bg.14)

- Default agent guidance keeps one task owner, makes orchestration optional, supports user-requested observer repairs, and shortens repeated policies while preserving permission, verification and consumer contracts. Observer reporting remains compatible with advisory review. (basicly-gtb19bg.3)

- Load detailed catalog, commit, loop, tracker and skill-authoring procedures from selective references. Keep routing descriptions unchanged and retain one owner, direct repair, whole-task validation and user-requested live services. (basicly-gtb19bg.4)

- Worker dispatch lists declared skills as deferred references instead of pasting their bodies. Read projected entries with `basicly skill-read` and the manifest digest; changed or unavailable guidance fails explicitly. Recorded task facts remain delivered, with source note truncation disclosed. (basicly-gtb19bg.6)

- Keep interactive task work with the current session owner by default; require `--execution worker` for headless dispatch and retain repair instructions across interrupted sessions. (basicly-gtb19bg.7)

- Continue compatible Codex and Claude build/repair sessions by explicit native id, refresh changed context, refuse concurrent work in the same worktree, and record resumed Claude cost without counting prior turns again. (basicly-gtb19bg.8)

- Allow supported basicly tracker write commands with narrow Claude permission rules. Prefer the engine when installed; standalone Python consumers keep their existing permission checks. (basicly-yvxd3r7)

- Explain repository-scoped public release pushes in Claude auto mode, user settings, preserving classifier defaults and the difference between classifier guidance and shell permissions. (basicly-zn0y5yv)

### Removed

- Stop packaging the redundant Lefthook asset README and keep the Windows compatibility regression aligned with the official runner's fail-closed argument behavior. (basicly-pxpysk6)

### Fixed

- Refuse unstable self-host engine handoffs before verification, show a command that supplies the candidate environment, and retain tool-launch errors without charging source rework. (basicly-gtb19bg.12)

- Refuse oversized new tracker notes after redaction before appending any events, with a remedy to shorten the note or link an artifact. Preserve older clipped notes and their source-loss warnings. (basicly-gtb19bg.13)

- Restore hidden-tooling type coverage with Pyright 1.1.414, keep tracker reads behind the storage seam, preserve full historical prose during import, and start worker stall timers only after process admission. Keep archived trial copies out of production wiring checks. (basicly-gtb19bg)

- Use valid Markdown links in the projected release guidance so Markdown lint and release publication pass. (basicly-zn0y5yv)

### Security

- Deny force pushes, hard resets and force cleans with Git global options in Claude Code permissions. (basicly-fxlubyr)

- Deny remote ref deletion and GitHub release, repository and run deletion. Native checks cover colon refspecs, global Git options and read controls. (basicly-u78gv5c)

## v0.30.0 - 2026-10-27

Delta: v0.29.0..v0.30.0

Unpublished cut. These changes first ship in v0.30.1.

This release keeps ordinary agent work with one responsible owner and makes headless
orchestration an explicit choice. It reduces repeated guidance, gives resumed work a
focused recovery view, and makes tracker activity visible on the default board.

- **One owner:** direct work and observer repair need no phase controller; select
  `--execution worker` when headless orchestration is wanted (basicly-gtb19bg.7).
- **Focused guidance and recovery:** skills load detailed procedures when needed;
  current tracker views preserve task facts and attributed handoffs, with snapshot-bound
  history and explicit source-loss warnings (basicly-gtb19bg.4, basicly-gtb19bg.6,
  basicly-gtb19bg.11).
- **Readable progress:** plain Context, observable acceptance and optional distinct
  Requirements support shorter cards. The board shows tracker activity and marks missing
  runtime evidence explicitly (basicly-gtb19bg.13, basicly-gtb19bg.14).
- **Safer continuity:** compatible native sessions resume by explicit identity;
  oversized new notes are refused before losing content (basicly-gtb19bg.8,
  basicly-gtb19bg.13).

- **Claude permissions:** backstops cover destructive Git commands with global options
  and remote deletion. Narrow GitHub reads and tracker writes have native permission
  tests; release guidance explains user-level auto-mode settings
  (basicly-fxlubyr, basicly-u78gv5c, basicly-ed9b9iw, basicly-yvxd3r7,
  basicly-zn0y5yv).

The broader harness redesign remains in progress. These changes do not establish a
whole-task speedup; repeated matched and held-out trials remain outstanding.

### Added

- Allow narrow GitHub CI, release and workflow reads plus fixed origin remote-ref reads. Arbitrary ls-remote options still require permission because upload-pack can run a program. (basicly-ed9b9iw)

- Read current task facts, clarifications and latest attributed handoffs with `tracker show --view current`; retrieve omitted detail at its snapshot. Routine handoffs preserve new recovery facts without forced reports or duplicate commits. Source note loss stays explicit. (basicly-gtb19bg.11)

- Add isolated harness trial tools with independent acceptance results and recorded runtime, permission and session evidence. (basicly-gtb19bg.2)

### Changed

- Bind landing to captured candidate and destination identities, add a command-local publication guard that preserves existing hooks, and explain verification-cache misses with input component hashes. (basicly-bl1y0ii)

- Lefthook now comes only from the official upstream release. The repository holds no binary, archive or Windows source patch, and preparation downloads every pinned archive over HTTPS and verifies its SHA-256 hash. On Windows a consumer job expanding a filename with an apostrophe now gets upstream's behaviour and fails the hook; basicly's own jobs pass no filename on the command line. (basicly-g5ic8mo)

- Record the harness source audit and keep one evidence-backed disposition per source, with regression checks for duplicate and missing targets. (basicly-gtb19bg.1)

- Accept plain Context and optional distinct Requirements, validate the whole task, preserve compatible historical evidence, and add compact lists, history search and collapsed detail. Active children now mark open parents in progress without requiring a new parent review. (basicly-gtb19bg.13)

- Show tracker activity on the default board with in-place updates, conditional reads, scoped tasks, owners, reported actions and bounded history. Keep runtime gaps explicit and stop inferring running or queued agents from worktree files. (basicly-gtb19bg.14)

- Default agent guidance keeps one task owner, makes orchestration optional, supports user-requested observer repairs, and shortens repeated policies while preserving permission, verification and consumer contracts. Observer reporting remains compatible with advisory review. (basicly-gtb19bg.3)

- Load detailed catalog, commit, loop, tracker and skill-authoring procedures from selective references. Keep routing descriptions unchanged and retain one owner, direct repair, whole-task validation and user-requested live services. (basicly-gtb19bg.4)

- Worker dispatch lists declared skills as deferred references instead of pasting their bodies. Read projected entries with `basicly skill-read` and the manifest digest; changed or unavailable guidance fails explicitly. Recorded task facts remain delivered, with source note truncation disclosed. (basicly-gtb19bg.6)

- Keep interactive task work with the current session owner by default; require `--execution worker` for headless dispatch and retain repair instructions across interrupted sessions. (basicly-gtb19bg.7)

- Continue compatible Codex and Claude build/repair sessions by explicit native id, refresh changed context, refuse concurrent work in the same worktree, and record resumed Claude cost without counting prior turns again. (basicly-gtb19bg.8)

- Allow supported basicly tracker write commands with narrow Claude permission rules. Prefer the engine when installed; standalone Python consumers keep their existing permission checks. (basicly-yvxd3r7)

- Explain repository-scoped public release pushes in Claude auto mode, user settings, preserving classifier defaults and the difference between classifier guidance and shell permissions. (basicly-zn0y5yv)

### Removed

- Stop packaging the redundant Lefthook asset README and keep the Windows compatibility regression aligned with the official runner's fail-closed argument behavior. (basicly-pxpysk6)

### Fixed

- Refuse unstable self-host engine handoffs before verification, show a command that supplies the candidate environment, and retain tool-launch errors without charging source rework. (basicly-gtb19bg.12)

- Refuse oversized new tracker notes after redaction before appending any events, with a remedy to shorten the note or link an artifact. Preserve older clipped notes and their source-loss warnings. (basicly-gtb19bg.13)

- Restore hidden-tooling type coverage with Pyright 1.1.414, keep tracker reads behind the storage seam, preserve full historical prose during import, and start worker stall timers only after process admission. Keep archived trial copies out of production wiring checks. (basicly-gtb19bg)

### Security

- Deny force pushes, hard resets and force cleans with Git global options in Claude Code permissions. (basicly-fxlubyr)

- Deny remote ref deletion and GitHub release, repository and run deletion. Native checks cover colon refspecs, global Git options and read controls. (basicly-u78gv5c)

## v0.29.0 - 2026-10-25

Delta: v0.28.0..v0.29.0

This release reorders the always-on instruction files so the rules a model must not lose
come first, and it leaves an installing repository room for its own rules. It also makes
ordinary pytest verification select and fingerprint the checkout's own runtime, and it
bounds the task context a dispatched lane receives.

- **Always-on files:** Never do and Ask first lead, then Commands, then Always do in
  workflow order. The shipped core renders at most 150 lines, so a repository keeps 50
  lines for its own fragments (basicly-tgenbu5).
- **Verification evidence:** pytest runs use the checkout runtime, hook defaults match the
  CLI so equal checks reuse evidence, and uv setup refreshes stale basicly metadata
  (basicly-rxxtx9k, basicly-ejg4jyk, basicly-0o8pefl, basicly-alcj6vu).
- **Dispatch:** task envelopes stay within 16 KiB, with digests and explicit full and
  history views (basicly-mwf2o75).

### Changed

- Recorded why a loop landing cannot yet reuse ordinary pytest evidence across checkouts. External editable imports, the execution environment and prepared artifacts remain material inputs. Verification safeguards are unchanged. (basicly-alcj6vu)

- Bound current task envelopes to 16 KiB with snapshot and contract digests, explicit full and history views, and complete contract delivery before dispatch when the current view cannot hold it. (basicly-mwf2o75)

- **Always-on files:** Never do and Ask first now come first, then Commands, then Always do in workflow order. A new optional fragment `phase` (start, plan, build, verify, ship, finish) sets that order. The shipped core is shorter, and a test keeps it at or under 150 lines so a repository keeps 50 lines for its own rules (basicly-tgenbu5).

### Fixed

- Refresh installed basicly metadata when its source version changes during uv setup, and document how to align older environment bootstrap files without changing dependency versions. (basicly-0o8pefl)

- Apply absent hook runtime defaults to the reviewed pytest environment so equivalent CLI and Git-hook checks reuse evidence. Explicit environment overrides and changed interpreter or dependency inputs still invalidate reuse. (basicly-ejg4jyk)

- Ordinary pytest verification now selects the checkout runtime for tests and child processes. Fingerprints inspect that runtime's interpreter and packages. Missing local launchers fail instead of falling back to another checkout, and external imports still refuse reuse. (basicly-rxxtx9k)

## v0.28.0 - 2026-10-25

Delta: v0.27.0..v0.28.0

Windows repositories can use the verified hook fixes while strict no-comments remains the default. This release adds an optional transition ratchet and permanent installers for the latest published wheel (basicly-idzqhax, basicly-md9jkg5).

- **Portable hooks:** preserve UTF-8 diagnostics and failure status, resolve check and fixer paths correctly, select Python 3.14 or later, and share Windows snapshots through safe junctions (basicly-idzqhax).
- **Windows arguments:** pin a reproducible Windows-only Lefthook patch that preserves literals and expanded filenames. Official Linux and macOS archives stay unchanged (basicly-idzqhax).
- **Comment migration:** opt into `no-comment-ratchet` to retain unchanged legacy prose while refusing new, rewritten or duplicated comments and docstrings. The default stays strict (basicly-idzqhax).
- **Installation:** use permanent latest-release shell and PowerShell URLs. Keep pinned and offline wheel options, explicit prerequisites and unattended failure handling (basicly-idzqhax, basicly-md9jkg5).
- **Consumer evidence:** native platform checks cover real commits, deliberate refusals, fresh wheel installs and upgrades from v0.27.0. The source distribution rebuilds offline (basicly-idzqhax).

### Added

- Add the explicit no-comment-ratchet transition policy while keeping strict no-comments as the default and goal (basicly-idzqhax).

### Changed

- Install or upgrade through permanent shell and PowerShell URLs that select the latest released wheel and Python 3.14 or later. Retain pinned and offline wheel commands; propagate failures and keep project prerequisites explicit. (basicly-idzqhax)

- Document permanent latest-release commands for attended and unattended installation, retain explicit version pins, and record the tested v0.28.0 release journey. (basicly-md9jkg5)

### Fixed

- Fix hook encoding, interpreter selection, paths and snapshots. Pin a reproducible Windows Lefthook quoting patch with native consumer checks. Credit PR #1 by @markustuma-netizen (basicly-idzqhax).

## v0.27.0 - 2026-10-25

Delta: v0.26.12..v0.27.0

Task requests now authorize normal workflow steps without separate permission levels or required budgets. Shared instructions clarify approval reuse, frozen scope and verification. Specialist assignments carry task-specific context, and completed work enters integration before optional work (basicly-a3ab.14).

- **Task authorization:** use the user request as approval for normal phases while preserving verification, destructive-action checks and explicit user limits (basicly-bhrls77).
- **Focused verification:** run affected checks while editing and reuse passing results only when the engine establishes equivalent inputs (basicly-hp06epo).
- **Approval and scope:** reuse approval for the same action and scope, resolve facts with safe reads, and record unrelated findings without expanding frozen work (basicly-l5pvyjj).
- **Specialist work:** carry current task facts and durable artifacts, scope saved context to one task, and prioritize committed work for integration (basicly-42pn387).
- **Shared instructions:** put Commands first, group constraints into Always do, Ask first and Never do, and link specialist procedures explicitly. Routine observed counts name a checked source; high-risk quantities and absence claims retain independent controls (basicly-a3ab.4).

### Changed

- Specialist briefs carry current task facts and durable artifacts. Build contexts are scoped to one task. Committed lanes enter integration before optional work, and append-only tracker facts record completion, queue admission, integration start and completion or a concrete wait reason. (basicly-42pn387)

- Group shared instructions into Always do, Ask first and Never do, put project commands first, and route specialist procedures through explicit skill links. Routine observed counts now require a checked source; high-risk quantities and absence claims retain independent controls. (basicly-a3ab.4)

- Authorize normal task workflows from the task request without level grants, checkpoint reconfirmation or required budgets. Keep verification and destructive-action checks, optional explicit token limits, and readable historical grants. Count repair attempts and explicit retries independently so rework limits remain effective. (basicly-bhrls77)

- Agent instructions reuse explicit approval for the same action and scope, resolve facts with safe read-only checks, and keep frozen work within scope. Nonblocking adjacent findings are recorded without implementation. Confirmation categories and verification gates remain unchanged. (basicly-l5pvyjj)

### Fixed

- Align agent instructions on focused checks before full verification, affected checks after changes, and engine-validated reuse after landing. (basicly-hp06epo)

## v0.26.12 - 2026-10-24

Delta: v0.26.11..v0.26.12

This release protects recorded history, comment fixes and exported files. Install checks now require their tools, and release ownership history matches published tags across checkouts (basicly-wyp2tln).

- **Ledger integrity:** preserve event identifiers during scrub and field withdrawal. Refuse corrupt copies before writes, and keep historical loss explicit (basicly-jho04rg, basicly-npk7lw8, basicly-x5q5t56, basicly-0j2ubwq).
- **Comment fixes:** preserve JSX and TSX text and tool directives when removing comments (basicly-gcs3bu1, basicly-5rx5pn9).
- **Safe output:** refuse linked board destinations and create projection temporary files exclusively (basicly-k6tpep.3, basicly-gc08fbk).
- **Installation and checks:** preserve tracker prefixes and require markdown tools unless the repository explicitly opts out (basicly-49vecmn, basicly-6ip8ao9).
- **Release history:** derive packaged ownership hashes from canonical published tags across checkouts (basicly-1ys9rth).
- **Repository defaults:** preserve the approved Codex defaults during cleanup and worktree setup (basicly-17b2q31).

### Changed

- Commit the approved repository Codex defaults and verify that cleanup, installation and fresh worktrees preserve them while clean-tree gates still reject uncommitted changes. (basicly-17b2q31)

### Fixed

- Allow audited withdrawal of prose field values while preserving structural fields. Refuse invalid audit reasons and duplicate target copies before changing the ledger. (basicly-0j2ubwq)

- Build shipped-file ownership hashes from committed published releases, so private local tags cannot overwrite consumer edits. Release preparation audits origin before refreshing the history and inventory. (basicly-1ys9rth)

- Refuse tracker prefix migration when Git ignores its destination, preserve the original configuration, and name the matching rule and negations needed before retrying installation. (basicly-49vecmn)

- Keep marker-prefixed tool directives after prose when removing comments, including noqa, nosec, type ignores, coverage pragmas and formatter controls. Remove the prose prefix while preserving directive text and reasons. (basicly-5rx5pn9)

- Refuse missing markdownlint or Node tools instead of passing an unchecked markdown gate, check prerequisites before install writes, and support an explicit reported configuration opt-out. (basicly-6ip8ao9)

- Keep board asset output writing outside the renderer dependency graph while preserving linked-destination refusals and independent exports. (basicly-7f96zs4)

- Preserve JSX and TSX element text during comment checks and fixes, including URLs, apostrophes and generic components. Keep TypeScript generic arrows as code, remove actual comments inside expressions, and refuse uncertain JSX without changing the file. (basicly-gcs3bu1)

- Preserve conflicting ledger copies during compaction, report identical duplicates, validate every shard before scrubbing, and support an explicit history-bound acknowledgment of unrecoverable sequence loss. (basicly-jho04rg)

- Preserve surviving event identifiers after withdrawal and scrubbing, keep withdrawal audits valid, and prevent later writes from reusing retired identifiers. (basicly-npk7lw8)

- Document repository-owned Markdown inputs before the first commit, with a strict-rule scratch setup and a real-hook regression proving valid commits pass and invalid consumer Markdown is refused. (basicly-rj8kogk)

- Exercise the documented loss acknowledgment against a real fixture gap and verify that healthy history refuses without changes. (basicly-ws0h4m5)

- Validate every stored event copy before ledger scrubbing, so malformed sequence values and conflicting JSON types refuse without rewriting any file. (basicly-x5q5t56)

### Security

- Publish projected files through unpredictable temporary files created exclusively. Planted temporary links and collisions cannot overwrite their targets, and failed publication removes only the temporary file created by that write. (basicly-gc08fbk)

- Refuse linked board destinations and existing linked parent components before writing pages or assets. Report each refusal, continue independent outputs, and publish accepted files through the shared atomic writer. This does not protect against concurrent parent-directory replacement. (basicly-k6tpep.3)

## v0.26.11 - 2026-10-20

Delta: v0.26.10..v0.26.11

Fresh clones can recover their Codex hooks without turning them off. Shell tools remain available for runtime setup, and the agent receives the repair steps.

- **Hook recovery:** scope the generated-file hook to patches, print runtime repair commands, and include recovery instructions in agent guidance (basicly-w90ye2j).

### Fixed

- Keep Codex shell tools available to repair a fresh clone's missing Lefthook runtime, print the repair steps, and teach agents to restore and verify it without disabling hooks; generated-file edits stay protected. (basicly-w90ye2j)

## v0.26.10 - 2026-10-19

Delta: v0.26.9..v0.26.10

basicly no longer installs custom Codex permission profiles or command rules. Upgrading a repository removes the policies from earlier versions and preserves consumer settings.

- **Codex defaults:** remove the generated workspace, read-only and legacy GUID profiles during installation and upgrades (basicly-wojvoi0).
- **Consumer cleanup:** preserve existing settings and custom rules. `--codex-user` also removes registered basicly profiles from user configuration (basicly-wojvoi0).

### Removed

- `basicly install` and `permissions-build` now remove the generated Codex policy instead of writing it: the `basicly-workspace` and `basicly-read-only` profiles, any old GUID profile, the `default_permissions` that named one, and the managed `consent-floor.rules` lines. Consumer settings and rules stay. Codex runs on its own defaults. (basicly-wojvoi0)

## v0.26.9 - 2026-10-19

This candidate was withheld by the publication gate. Its changes ship in v0.26.10.

Delta: v0.26.8..v0.26.9

basicly no longer installs custom Codex permission profiles or command rules. Upgrading a repository removes the policies from earlier versions and preserves consumer settings.

- **Codex defaults:** remove the generated workspace, read-only and legacy GUID profiles during installation and upgrades (basicly-wojvoi0).
- **Consumer cleanup:** preserve existing settings and custom rules. `--codex-user` also removes registered basicly profiles from user configuration (basicly-wojvoi0).

### Removed

- `basicly install` and `permissions-build` now remove the generated Codex policy instead of writing it: the `basicly-workspace` and `basicly-read-only` profiles, any old GUID profile, the `default_permissions` that named one, and the managed `consent-floor.rules` lines. Consumer settings and rules stay. Codex runs on its own defaults. (basicly-wojvoi0)

## v0.26.8 - 2026-10-19

Delta: v0.26.6..v0.26.8

This release makes the cached pytest group independent of rotating agent transport while keeping package builds and live-ledger checks fresh. It includes the fixes from the withheld v0.26.7 candidate; no checks are removed.

- **Less repeated work:** reuse trusted offline code-suite results across tracker-only native pushes and separate agent tool calls (basicly-isc0ko7).
- **A tested boundary:** all 80 packaging cases run freshly with inherited proxy settings; the cached group disables uv network access. Ordinary checks keep their environment (basicly-isc0ko7).

### Fixed

- Keep all package-building tests fresh with inherited proxy settings, alongside live-ledger checks. The cached pytest group explicitly disables uv network access and excludes external-runtime tests, so rotating agent transport cannot invalidate trusted code results or break build dependency resolution. (basicly-isc0ko7)

## v0.26.7 - 2026-10-19

This candidate was withheld by the publication gate. Its changes ship in v0.26.8.

Delta: v0.26.6..v0.26.7

This patch prevents the opted-in offline pytest suite from rerunning just because an agent tool call rotates its transport context. It also preserves inherited settings for checks that have not opted into this recipe.

- **Verification reuse:** remove changing proxy URLs and tool-call identifiers from the actual opted-in test environment and its proof, so equivalent tracker-only pushes can reuse the passing code suite (basicly-isc0ko7).
- **Compatibility and safety:** ordinary checks retain their environment; source, runtime and retained environment changes still run fresh, while live-ledger checks always execute (basicly-isc0ko7).

### Fixed

- Reuse passing pytest results across agent tool calls and tracker-only native pushes by controlling rotating proxy and call metadata in the opted-in offline suite. Ordinary checks retain their inherited environment; changed source and runtime inputs still execute fresh. (basicly-isc0ko7)

## v0.26.6 - 2026-10-19

Delta: v0.26.5..v0.26.6

basicly 0.26.6 reuses passing code-suite results across tracker-only commits and pushes. Tests that read the live ledger still execute. Source, fixture, configuration and runtime changes require fresh evidence.

- **Less repeated testing** — `basicly-bms86yx` adds a reviewed pytest input recipe to the existing local cache. The installed-wheel probe executes the code suite once across verification, a tracker-only commit and a native Git push.
- **Preserved checks** — `basicly-bms86yx` keeps live-ledger tests mandatory, refuses unexpected ledger reads from independent tests, and preserves changed-source failures. The controlled test environment removes dispatch bookkeeping before hashing and execution.

### Changed

- Reuse passing code-suite results across tracker-only updates when reviewed inputs match; keep live-ledger assertions fresh and rerun on changed or unsupported inputs (basicly-bms86yx).

## v0.26.5 - 2026-10-19

Delta: v0.26.4..v0.26.5

basicly 0.26.5 preserves compiler receipts when equivalent landing environments differ only in the caller's virtual-environment marker. The supported compiler recipe removes that marker from its actual execution environment, allowing a landing to reuse evidence with the same compiler runtime and equivalent analysis inputs. Full test suites still execute freshly.

- **Less duplicate compiler work** — `basicly-0vp15zd` reduced the repository-sized Linux compiler follow-up from 12.23s to 1.05s median across three warm samples, with total CPU falling from 17.81s to 1.02s. A separate control still executes, and changed source errors force fresh compiler failures.
- **Compatibility controls** — `basicly-0vp15zd` preserves the original environment for missing, malformed or unsupported configurations. Five new regression cases cover the marker boundary and fresh fallback; persistent caches remain local to each checkout.

### Fixed

- Preserve compiler receipts across equivalent landing environments by removing the ambient virtual-environment marker from controlled compiler execution. Actual source, analysis environment and compiler runtime changes still force fresh checks. (basicly-0vp15zd)

## v0.26.4 - 2026-10-19

Delta: v0.26.3..v0.26.4

basicly 0.26.4 avoids redundant compiler work between verification and pre-push when a compatible project engine and profitable passing evidence are available. The opted-in Pyright recipe fingerprints the controlled environment it actually executes, so changing hook metadata and host proxy settings no longer invalidate equivalent work. Cheap checks keep fresh execution. General test-suite and cross-checkout verification reuse remain open.

- **Verification cost** — `basicly-89tsbqu` connects cache-enabled native pre-push hooks to trusted engine evidence, retains changed-input failures and engine-free operation, and avoids resolving unrelated PATH directories.

### Changed

- Cache-enabled pre-push hooks reuse the existing engine's verified Pyright evidence when available and compatible, while engine-free consumers retain fresh checks and failed verification still blocks the push. (basicly-89tsbqu)

## v0.26.3 - 2026-10-19

Delta: v0.26.2..v0.26.3

basicly 0.26.3 reduces redundant ledger reads in this repository's development tests and makes mechanical pre-commit fixes reach the actual validated commit. Local full-test instructions now select the existing four-worker gate. General reuse of passing full verification remains follow-up work.

- Development checks: reuse unchanged supported ledger observations while retaining write audits and conservative fallbacks; align local test instructions with the canonical worker count (basicly-h79lott.24).
- Commit correctness: include clean tracked generated files changed by auto-fixers, preserve unstaged working edits, and publish no fixes after failed checks (basicly-h79lott.25).

### Changed

- Reduce this repository’s test guard CPU and ledger reads through bounded process-local reuse of unchanged POSIX file observations, retaining write audits and conservative fallbacks; align local full-test instructions with the existing four-worker gate. (basicly-h79lott.24)

### Fixed

- Include clean tracked generated files changed by mechanical pre-commit fixes in the validated commit, preserving unstaged user edits and refusing to publish auto-fixes after a failed check. (basicly-h79lott.25)

## v0.26.2 - 2026-10-19

Delta: v0.26.1..v0.26.2

basicly 0.26.2 avoids Pyright input hashing when verification fails before reaching reusable checks. Consumer installs retain Codex command safeguards and a read-only reviewer profile, while preserving existing consumer network policy. General reuse of full verification remains follow-up work.

- Verification cost: skip unused failure-path fingerprints without changing successful-run or borrowed-evidence validation (basicly-h79lott.22).
- Consumer safeguards: retain managed command rules, read-only dotenv denials and portable settings; verify migration preserves consumer policy (basicly-h79lott.23).

### Changed

- Supersede the deferred Codex consent prototype with the current permission projector, retaining read-only dotenv protections and consumer command rules. (basicly-02nml8h.1)

### Fixed

- Avoid Pyright input fingerprinting before eligible checks are reached and after fresh failures; retain input-change protection for reused results. (basicly-h79lott.22)

### Security

- Preserve dotenv denials for read-only Codex judgments and project managed command rules into consumer repositories while retaining custom rules. (basicly-h79lott.23)

## v0.26.1 - 2026-10-18

Delta: v0.26.0..v0.26.1

basicly 0.26.1 keeps the original failed verification result for landing and repair briefs, avoiding automatic repeat executions just to collect diagnostics. Ordinary failures still block merges, while streamed progress and failure logs remain available. Broader reuse of passing verification remains follow-up work.

- Failure evidence: use the first executed command, status and output for landing and repair, including when configuration later changes (basicly-h79lott.21).
- Tutorial: refresh the recorded first-loop walkthrough and its confirmation guidance (basicly-9d8i3b9.3).

### Changed

- Re-record the first-loop tutorial against basicly 0.26.0, showing compact reviews and confirmation before merge. (basicly-9d8i3b9.3)

### Fixed

- Keep the first failed check output and executed command for landing and repair briefs instead of rerunning the check automatically; ordinary failures still block merging. (basicly-h79lott.21)

## v0.26.0 - 2026-10-17

Delta: v0.25.1..v0.26.0

basicly 0.26.0 reduces compulsory context loading and tracker paperwork, preserves trusted Pyright evidence across cached verification and landing, and fixes consumer workflow interruptions. It keeps actual confirmation and safety checks in place. Broader reuse of full verification remains follow-up work.

- Context and scope: use a short task contract and relevant design sections; keep repairs inside the approved outcome (basicly-h79lott.9, basicly-h79lott.1).
- Tracker evidence: tasks, bugs and chores can use compact check plans without compulsory INVEST writeups or discussion comments; meaningful redacted results remain usable (basicly-h79lott.2).
- Verification: reuse proven Pyright results with strict input invalidation, transfer their receipts into landing, stream progress and support fail-fast checks (basicly-c25o52c.6, basicly-h79lott.5, basicly-8vy4, basicly-nnimv3r).
- Landing and cleanup: require confirmation before merge, preserve valid approval codes across retries, and preserve recognized generated artifacts automatically during teardown (basicly-swycwsh, basicly-9d8i3b9.2, basicly-ewepxov).
- Consumer compatibility: use available command capabilities, ship portable role instructions, and exclude runtime telemetry from distributions (basicly-h79lott.4, basicly-h79lott.10, basicly-c25o52c.8).
- Measurement: provide reproducible install/upgrade, small-fix, documentation and two-lane workflow measurements, with unavailable model-token and CPU metrics stated explicitly (basicly-h79lott.3).

### Added

- Opt into repository-local reuse of unchanged, proven Pyright results across CLI and loop verification, with original-run evidence, full input invalidation and a `--no-cache` fresh-run control. (basicly-c25o52c.6)

- Add a repeatable source-checkout measurement of four native consumer workflows, preserving actual commands, timings, blocked outcomes and explicit measurement limits. (basicly-h79lott.3)

### Changed

- Keep repairs within the approved outcome, allow a reproducible first defect to proceed, and track adjacent improvements separately instead of requiring extra catalog work. (basicly-h79lott.1)

- Select review lenses conservatively by scope, report actual validation status, supply delivered role instructions to Codex, and distinguish issue closure from release publication. (basicly-h79lott.10)

- Small tasks, bugs and chores can record a check plan and actual results without compulsory INVEST writeups or discussion comments; meaningful redacted results remain valid. (basicly-h79lott.2)

- Transfer trusted Pyright receipts from cached runs to landing, run base checks before pytest, and guide agents to reuse valid evidence and existing approvals. (basicly-h79lott.5)

- Prime small tasks from a short architecture contract and task-relevant sections, with relevant source as the fallback when no guide exists, instead of requiring the whole architecture. (basicly-h79lott.9)

- Add opt-in `verify.fail_fast` to stop verification after a failed check, report remaining checks as not run and preserve retry coverage; enable it for basicly itself. (basicly-nnimv3r)

### Fixed

- Stream named verification progress through the CLI and managed Lefthook Git hooks while checks run, preserving existing failures, foreign hooks and agent protocol output. (basicly-8vy4)

- Keep an outstanding checkpoint confirmation code valid across ordinary loop retries without extending its expiry; approved ship retries now preserve single-use consent. (basicly-9d8i3b9.2)

- Exclude runtime telemetry and local tool artifacts from built distributions; retain the complete harness catalog, verified offline Lefthook assets and consumer-owned runtime files. (basicly-c25o52c.8)

- Preserve recognized verification and build artifacts with a recovery inventory, keep failed cleanup open and retryable, and record task closure only after teardown succeeds. (basicly-ewepxov)

- Consumer dispatches follow the configured release-note capability and avoid loading an absent authoring-only headroom tool. (basicly-h79lott.4)

- Require actual confirmation before merge; configured checks can supply it, and checks outside the gate get an early refusal with the command needed to record evidence. (basicly-swycwsh)

## v0.25.1 - 2026-10-15

Delta: v0.25.0..v0.25.1

basicly 0.25.1 detects protected harness destinations before an upgrade or landing changes the repository. It reports the ordinary command for a task-scoped reviewed retry and preserves consumer-owned configuration.

- Upgrades and landings: check planned protected writes before catalog updates, tracker commits and rebases (basicly-c25o52c.7).
- Git hooks: leave unchanged launchers and foreign hook backups in place during repeat installation (basicly-c25o52c.7).

### Fixed

- Preflight planned harness install and landing destinations before changing repository state, report protected paths with a task-scoped reviewed retry, and preserve unchanged Git launchers and foreign hook backups during repeat installs. (basicly-c25o52c.7)

## v0.25.0 - 2026-10-15

Delta: v0.24.1..v0.25.0

basicly can use a consumer-owned dependency graph to select checks against staged contents.
This release also fixes validation retries and tracker hooks, and adds guarded reuse of unchanged Pyright checks.
Existing verification stays broad unless a consumer enables the optional provider.

- Affected checks: share snapshot execution between Git pre-commit and `basicly verify --affected`, with broad fallback and selection evidence (basicly-c25o52c.5).
- Validation: preserve the latest consumer verdict and recurring gate outcomes across retries (basicly-c25o52c.2, basicly-c25o52c.4).
- Tracker hooks: keep post-merge reads free of automatic commits (basicly-c25o52c.3).
- Verification: reuse unchanged Pyright platform results only when input receipts match (basicly-2tfuwv).

Multi-tech discovery, persistent caching and repository-size performance improvements remain future work.

### Added

- Add optional consumer-owned affected-check providers for Git pre-commit and `basicly verify --affected`, with shared index-snapshot execution, rename-aware inputs, broad fallback and recorded selection evidence. Existing verification and upgrades retain their defaults. (basicly-c25o52c.5)

### Changed

- Landing can reuse unchanged Pyright platform checks through explicit input receipts; other checks still run fresh. Verification evidence now records reuse, input identity and post-merge timings. (basicly-2tfuwv)

- Make tracker post-merge hooks read-only reminders. Existing opt-ins stop folding or creating commits inside Git hooks; the loop retains explicit compaction, and standalone consumers run the reported command outside hooks. Upgrades preserve foreign hooks and consumer settings. (basicly-c25o52c.3)

### Fixed

- Preserve every consumer validation attempt and its newest verdict across retries, including repeated passes and failures. (basicly-c25o52c.2)

- Preserve recurring verification failures after a successful retry while keeping identical current gate reports idempotent across independent records, gates and providers. (basicly-c25o52c.4)

## v0.24.1 - 2026-10-15

Delta: v0.24.0..v0.24.1

basicly now uses release wheels when the catalog hook needs an engine, so it receives the bundled Lefthook artifacts. Manual handoffs can commit without claiming a model that never ran.

- Hooks and installation: use pinned release wheels for catalog fallback and release-page commands; refuse invalid install state and fetch failures (basicly-cdd1iob).
- Agent workflow: distinguish manual handoffs from executed model dispatches while retaining provenance refusals for unresolved tiers (basicly-cdd1iob).

### Fixed

- Use release wheels for release-page commands and the catalog hook fallback. Refuse invalid install versions and propagate fallback fetch failures. Let manual handoffs commit without claiming an unexecuted model, while retaining provenance refusals for real dispatches. (basicly-cdd1iob)

## v0.24.0 - 2026-10-14

Delta: v0.23.1..v0.24.0

basicly now runs its Git and coding-agent hooks through pinned, repository-local
Lefthook. Fresh installs and upgrades from v0.23.1 receive the executable offline
from the release wheel, without a global Lefthook installation.

- Hooks: preserve staged contents, foreign hooks and agent blocking behavior while
  removing the Python pre-commit tool. CI restores the bundled runtime before
  checking configuration drift (basicly-cdd1iob).
- Codex: use one workspace profile with repository-scoped sibling worktree and Git
  access, preserving consumer choices and secret denials (basicly-yuz0eom).

### Added

- Add portable Codex basicly-workspace profiles and opt-in local sibling-worktree registration during install; isolate grants by repository and let default Codex dispatch inherit project permissions and review settings. (basicly-yuz0eom)

### Changed

- Replace pre-commit with repo-local Lefthook for Git, Claude, Codex and Copilot. Release wheels bundle verified binaries offline without storing them in Git. Preserve staged contents, foreign hooks and scoped Codex worktrees; upgrade generated Git pins to wheel URLs. Keep tracker reads working with read-only caches, reject empty Git markers and clean up managed binaries safely. (basicly-cdd1iob)

### Fixed

- Use one basicly-workspace permission profile with project-scoped relative sibling grants; migrate generated GUID profiles and preserve consumer choices. (basicly-yuz0eom)

## v0.23.1 - 2026-10-13

Delta: v0.23.0..v0.23.1

A patch release with two fixes that consumer sessions reported. A commit can no longer name a record whose ledger shard is not staged, which left the terminal session with a ledger that `show` refused until a cherry-pick. The pipe-status-guard advice now works in bash and zsh.

- **The commit gate reads the staged ledger** (`basicly-xy5b2j4`): an id that lives only in an unstaged or untracked shard is refused, and the refusal names the shard and the `git add` command.
- **Pipe-status advice for bash and zsh** (`basicly-g81t6eb`): the shell-specific `PIPESTATUS` line is gone, and the advice names the `;` join for a chain whose status does not matter.

### Fixed

- **The pipe-status-guard advice works in bash and zsh.** It no longer suggests `${PIPESTATUS[1]}`, which reads the wrong stage in bash and is unset in zsh, and it names the cheapest fix: join with `;` instead of `&&` when the chain status does not matter (basicly-g81t6eb).

- **A commit cannot name a record whose ledger shard is not staged.** tracker-commit-msg now reads record ids from the staged ledger, so an id that lives only in an unstaged or untracked shard is refused, and the refusal names the shard and the `git add` command (basicly-xy5b2j4).

## v0.23.0 - 2026-10-13

Delta: v0.22.2..v0.23.0

A minor release with a design specialist, one design system for the tracker and the board, and record types that the tracker enforces. The tracker page and the board now read every colour, spacing and type value from one token file and follow the system light or dark setting, with every text and control colour at WCAG AA contrast. The tracker refuses a record type outside the six it knows, and a parent that may not hold its child. Records of another type still load, and one `update` moves each.

- **A designer agent** (`basicly-nu6dtql`, `basicly-ck1pqum`): a read-only agent that draws mocks of every state for terminal, web, desktop and mobile surfaces, counts mock widths with a script, and returns commands, keyboard access, migration, open questions and failure modes.
- **One design system** (`basicly-c309uki`, `basicly-0p8sdzo`, `basicly-lc2bd3v.11`): `kit/board/web/tokens.css` holds the light and dark themes, the spacing scale and the type scale, and a gate refuses a colour outside it.
- **Six record types and a parent rule** (`basicly-0vw307h`): task, bug, feature, chore, epic and research; an epic holds features, tasks, bugs, chores and research, and a feature holds tasks, bugs and chores.
- **Clearer failures** (`basicly-bynlqpk`, `basicly-khv2kc1`): a failed check names a Python upgrade that happened during the run, and `basicly build` names each stale projection.

### Added

- **The tracker knows six record types and which may be whose parent.** It refuses a type other than task, bug, feature, chore, epic and research, and a parent that may not hold the child. Records of another type still load; move one with `update <id> --field issue_type=<type>` (basicly-0vw307h).

- **A `designer` agent draws mocks and judges UI and UX.** It covers terminal, web, desktop and mobile surfaces, keeps to the repository mock conventions, draws every state, and returns the commands, keyboard access, migration, open questions and failure modes as text. It is read-only at tier `high` (basicly-nu6dtql).

### Changed

- **The tracker page reads its spacing and type from the design tokens.** Every margin, padding, gap, font size, weight, line height, radius and shadow on the tracker page now comes from `kit/board/web/tokens.css`, so one edit there changes the whole page (basicly-0p8sdzo).

- **The tracker and the board share one design system.** Both read colour, spacing, type, radius and motion from `kit/board/web/tokens.css` and follow the system light or dark setting. Text and controls pass WCAG AA in both themes. The tracker accent is indigo, held is violet, and the board gains a light theme (basicly-c309uki).

- **The `designer` agent can count mock widths.** It now has Bash, and it counts the display width of each terminal mock line with a script before it returns. It stays read-only, with no write tool (basicly-ck1pqum).

- **Every board page takes its spacing from the design tokens.** Padding, margins and gaps on the wall, loop, backlog and record pages, and the board button padding, now come from the shared spacing scale in `kit/board/web/tokens.css`, so a nested box always keeps an inset (basicly-lc2bd3v.11).

### Fixed

- **A failed check run names a Python swap.** When the interpreter behind the repository venv changes during a pre-commit or pre-push run, for example through `uv python upgrade`, the failure now says so, names both directories and asks for a rerun (basicly-bynlqpk).

- **`basicly build` names a stale projection.** It projects the instruction files only, and it said "No files changed" while a style, skill, agent, hook or permissions projection was stale. Now it names each stale one and the command that syncs it, for example `basicly styles-build` (basicly-khv2kc1).

## v0.22.2 - 2026-10-09

Delta: v0.22.1..v0.22.2

A patch release that makes the tired-engineer output style shorter, semantic and valid in every language. The style now says what to write, and the terminal decides how to draw it. It loads into the system prompt of every request, and it is 42% shorter than in v0.22.1. In the handily A/B test, no table cell went over 40 characters, and the runs used fewer output tokens than the first semantic wording.

- **Tables compare, lists explain** (`basicly-lqdz7nd`): one rule replaces the 4 screen rules of v0.22.1. A table compares at most 2 attributes of an item, and a reason goes in a list under it.
- **A shorter style** (`basicly-g40imbc`, `basicly-waa1827`): 419 words instead of 723 in v0.22.1, and a test holds the body at 375 words or fewer. The rules that the system prompt already carries are gone.
- **Rules for every language** (`basicly-izaw97f`): the language rules state what the reader gets, and ASD-STE100 is their English form. The sections follow the order of a reply, and each rule has one meaning in a comprehension test by a second model.

### Changed

- **The tired-engineer style is 36% shorter.** It loads into the system prompt of every request. The rules keep their behaviour in 465 words instead of 723 in v0.22.1, and a test holds the body at 430 words or fewer (basicly-g40imbc).

- **The tired-engineer style holds in every language.** The language rules state what the reader gets, not an English mechanism, and ASD-STE100 is their English form. The sections follow the order of a reply, and 8 unclear rules have one meaning now (basicly-izaw97f).

- **The tired-engineer style says what to write, not how a screen draws it.** One rule, "Tables compare, lists explain", replaces the four table and terminal rules of v0.22.1. A code block may now hold one command to run. The terminal draws the table (basicly-lqdz7nd).

- **The tired-engineer style drops what the system prompt already says.** The picker rule, 2 examples and most of the status rule are gone. The file is 425 words, and a test holds the body at 390 words or fewer (basicly-waa1827).

## v0.22.1 - 2026-10-09

Delta: v0.22.0..v0.22.1

A patch release that changes how the tired-engineer output style shapes a reply. A terminal view that folds a long reply now shows the answer, and a table copies clean into an email or a chat.

- **Narrow tables and the answer on top** (`basicly-0gt5hxz`): at most 3 columns and about 40 characters a cell, the answer in the first 30 lines, one command per fenced block, and no emoji or box-drawing characters.

### Changed

- **The tired-engineer style keeps tables narrow and the answer on top.** Four new rules: at most 3 columns and about 40 characters a cell, the answer in the first 30 lines, one command per fenced block, and no emoji or box-drawing characters (basicly-0gt5hxz).

## v0.22.0 - 2026-10-09

Delta: v0.21.5..v0.22.0

A minor release that fixes the tracker defects found in a beads migration and in consumer sessions. Three changes refuse input that 0.21.5 accepted: a duplicate `external_ref`, a bare `basicly-tracker update`, and an unknown status in `tracker list`.

- **Migration keeps more of the source** (`basicly-qfmdbbz`, `basicly-afly2hy`, `basicly-eursxqh`): the redaction no longer damages text that only looks like a Windows path, slug ids import unchanged, and an unmapped type is kept.
- **One shape and one rule per field** (`basicly-vm8tlue`, `basicly-75m6jnd`, `basicly-fl27qhx`): labels always read as a list, `external_ref` is unique, and numbered criteria match the review.
- **Refusals name the real cause** (`basicly-ui7uain`, `basicly-s65zzcq`, `basicly-jzve5c1`): claim says whether a review is missing or void, `tracker list` refuses an unknown status, and a bare `update` refuses instead of reinstalling.
- **Faster and portable output** (`basicly-yeuj2lg`, `basicly-77s80o9`): `--version` and the tracker reads skip the full CLI, and JSON is UTF-8 on a Windows pipe.

### Fixed

- **`external_ref` is unique, as in beads.** `create`, `update` and `import` refuse a write that sets an `external_ref` another live record holds, and name that record; an import refuses the whole batch. A duplicate already in a ledger blocks only a write that sets `external_ref` (basicly-75m6jnd).

- **`basicly-tracker` and `basicly tracker` write UTF-8 JSON on every host.** On Windows a piped stdout used cp1252, so the kit crashed with `UnicodeEncodeError` and the engine replaced a character with `?`; both now reconfigure stdout to UTF-8 before they print (basicly-77s80o9).

- **The beads import keeps slug ids.** A record id may now carry hyphen segments after the prefix, as `br create --slug` mints them (`dev-memory-audit-multi-target-2zx`); commit messages and the commit check resolve such an id, and `dev-abc-related` still names `dev-abc` (basicly-afly2hy).

- **The beads and beans imports keep a type their tables do not map.** `issue_type: handoff` now imports as `handoff`, as `create --field issue_type=handoff` already allowed; known types map as before and an unknown status is still refused (basicly-eursxqh).

- **Numbered acceptance criteria now match the review.** The criteria parser strips `1.` and `1)` markers as well as `-` and `*` bullets, on both the criteria and each check, so a review saved with the numbers still confirms (basicly-fl27qhx).

- **`basicly-tracker update` with no record refuses instead of reinstalling.** It names `basicly-tracker init` and `update <ledger> <record>`. In the default mode the installer now writes only the user skill and drops its repository copy, so agents no longer see the tracker skill twice; the sandbox mode keeps the repository skill (basicly-jzve5c1).

- **The beads import no longer damages text that only looks like a Windows path.** The `windows-drive-path` rule now needs a drive letter at a word boundary and a path after the backslash, so `provision_lefthook.py:\n1.` and a bare `C:\` stay unchanged; `C:\Users\name` is still redacted (basicly-qfmdbbz).

- **`tracker list` takes several statuses and refuses an unknown one.** Repeat `--status` (`--status open --status in_progress`) in `basicly tracker list` and in the kit `list`; an unknown status now refuses by name instead of returning an empty list (basicly-s65zzcq).

- **`claim` and `review` name the real cause of a missing review.** `claim` now says whether no review is recorded or a change voided the recorded one; a criterion mismatch lists the criteria the record holds; the key-shape hint appears only for a key fault; and `--acceptance` help says one criterion per line (basicly-ui7uain).

- **`labels` always reads as a list.** The fold now settles a `labels` value into a list for created and field events and for snapshot records, so `show`, `list` and every reader return `["a", "b"]` after `--add-label`, `--remove-label` or `--labels a,b` too (basicly-vm8tlue).

- **`basicly --version` and the `basicly tracker` read commands start without loading the whole CLI.** A light entry module answers them, so `--version` drops from about 0.21 s to 0.02 s and `tracker list` from about 0.25 s to 0.12 s on a warm WSL machine (basicly-yeuj2lg).

## v0.21.5 - 2026-10-09

Delta: v0.21.4..v0.21.5

A patch release for a defect that a consumer reported. A repository can now commit generated files that its top-level pre-commit `exclude:` names. `secret-scan` skips only its generic assignment rule in those paths and still refuses a real token or key.

- **`secret-scan` honours the pre-commit exclude for its generic rule** (`basicly-uokg8gd`).
- **The comments kit README names the exclude, and a test pins that install keeps it** (`basicly-juw9oz7`).

### Added

- **The comments kit README names how to skip generated files.** A top-level `exclude:` regex in `.pre-commit-config.yaml` keeps generated files out of the `no-comments` hook, and `basicly install` keeps that key; a test now pins it (basicly-juw9oz7).

### Fixed

- **`secret-scan` no longer refuses generic false positives in files that pre-commit excludes.** In a path that the top-level `exclude:` of `.pre-commit-config.yaml` matches, it skips only the `generic-secret-assignment` rule; a token or a private key is still refused, and an invalid exclude regex refuses by name (basicly-uokg8gd).

## v0.21.4 - 2026-10-09

Delta: v0.21.3..v0.21.4

A patch release for a defect that a consumer reported. When a global `basicly` is older or newer than the kit a repository installed, `session start` now prints the version refusal and its fix, not `handover: none`.

- **A version refusal no longer hides the handover** (`basicly-gusepif`).

### Fixed

- **`session start` no longer hides a handover behind a version refusal.** When the engine refuses the tracker kit of another version, the handover line now prints that refusal and the command that fixes it, not `handover: none` (basicly-gusepif).

## v0.21.3 - 2026-10-09

Delta: v0.21.2..v0.21.3

A patch release for a defect that a consumer reported. When the tracker refuses `review --evidence` or `confirm --evidence`, the message now names the key or value that is wrong.

- **Evidence refusals name the real key** (`basicly-ywt4snr`). The old message said `argv`, but the tracker reads `command`.

### Fixed

- **Evidence refusals name the wrong key.** `review --evidence` and `confirm --evidence` now name the first missing or unknown key, or the bad value, and print the exact key set of a check. The old message said `argv` where the tracker reads `command` (basicly-ywt4snr).

## v0.21.2 - 2026-10-08

Delta: v0.21.1..v0.21.2

This patch release removes the warning that every fresh install printed, and makes the board wall name the next record to start while a lane is claimed.

- **Install:** the Codex skill listing fits its budget again, and the budget warning names only remedies that the host honours (basicly-mx5pay9, basicly-zr83l2c).
- **Board:** the NEXT UP region draws at least one ready record at every reserved height (basicly-lc2bd3v.10).

### Fixed

- **The board wall always draws a ready record under NEXT UP.** With a claimed lane or a parked strip on a 1440x900 wall, the region drew an empty box under "+3 more ready"; it now draws at least one row while anything is ready, and the count agrees with the rows drawn (basicly-lc2bd3v.10).

- **A fresh install no longer warns that the Codex skill listing is over budget.** Six skill descriptions lost filler words, so the listing fits the 5168-character budget again, and the routing rate stays at 93.3% (basicly-mx5pay9).

- **The Codex listing budget warning names only remedies that work.** It no longer offers `disable-model-invocation`, which Codex ignores, and says to retire a skill or shorten a description; the Claude Code warning still offers it (basicly-zr83l2c).

## v0.21.1 - 2026-10-08

Delta: v0.21.0..v0.21.1

This patch release makes the tracker safer to read and faster to open, and makes an upgrade from an old core work without `--force`. **Upgrade note:** a tracker kit of another basicly version now refuses a write by name; run `basicly install` to align it.

- **Safety:** read-only tracker commands run no repository code, and a fold no longer rewrites committed events with the local username (basicly-c5vxpvf, basicly-r2zfnsz).
- **Upgrade:** install updates core files that an earlier release shipped, refuses a mixed kit before it writes, and refuses a kit of another version by name (basicly-nuwqlve, basicly-neoh1tj).
- **Tracker:** a card opens in about 0.5 s and shows its story first, the kit follows the worktree ledger redirect, and `items --json` and `describe --json` serve the handily adapter (basicly-cmv2jgq.8, basicly-cmv2jgq.9, basicly-iotyxpo, basicly-wqkdwny).
- **Fixes:** the tracker README installs the current release, and the comments kit reads a JSX closing tag (basicly-ruzpmdn, basicly-x5orgwc).

### Added

- **`basicly tracker items --json` and `basicly tracker describe --json`.** They serve the handily adapter contract v1: one slim item per record, filtered by a repeatable `--status`, and the adapter description. On this repository the items are about 0.4 MB, against 8.5 MB for `tracker list` (basicly-wqkdwny).

### Changed

- The tracker card shows its story first: one line says what a card still needs, the agent handoff is one copy button with its text folded, and the review detail is folded below the story; list rows say "needs an agent review" instead of naming eight review items. (basicly-cmv2jgq.9)

### Fixed

- **A tracker card on the board opens in under 1 s.** The tracker kit parses each ledger file and folds the events once per file version, and reuses that work until the size, time or content of a file changes. On a ledger of 1610 records, a card that opened in 4.3 s while the page loaded now opens in 0.5 s (basicly-cmv2jgq.8).

- **The tracker kit follows the worktree ledger redirect.** In a lane worktree, every kit CLI read and write now uses the shared ledger that `.basicly/ledger/redirect` names. A redirect that names no ledger is refused by name, in the kit and in the engine, which now reuse one rule (basicly-iotyxpo).

- **A tracker kit of another basicly version is refused by name.** A write now stops before the first kit call, names the kit version from `.basicly/state/install.json` and the engine version, and says to run `basicly install`, in place of a Python signature error (basicly-neoh1tj).

- **Install upgrades a core that an old release wrote without install state.** A file byte-identical to an earlier shipped version is updated, or removed when this release dropped it; a real hand-edit still needs `--force`. Install refuses before it writes when kept files would leave kit modules that cannot load together, and names them (basicly-nuwqlve).

- **The tracker README installs the current release.** It pinned v0.20.1 and told its coding agent to build a wheel in `/tmp`. `basicly release` now refuses while a pin file names an install pin older than the current version, because the pin rewrite moves only the current one (basicly-ruzpmdn).

- **The comments kit reads a JSX closing tag.** A `/` after `<`, or a `/>` after `}`, no longer opens a regex literal in `.js`, `.jsx`, `.ts` and `.tsx` files, so a `.tsx` file with `</Text>` is read instead of refused, and a trailing `// note` on a JSX line is reported (basicly-x5orgwc).

### Security

- **Read-only tracker commands run no repository code.** `basicly tracker list`, `show`, `ready`, `blocked`, `stats`, `items` and `describe` load the tracker kit inside the installed basicly, not `.basicly/core/kit/tracker/` of the clone. The help names the commands that still run the repository kit (basicly-c5vxpvf).

- A tracker fold or commit no longer rewrites committed events with the local username and new event ids, so every clone folds the same input to the same trunk; the post-merge hook folds and commits only when the branch has work to push, so a plain pull creates no commit. (basicly-r2zfnsz)

## v0.21.0 - 2026-10-07

Delta: v0.20.2..v0.21.0

This release makes the work tracker enforce INVEST and Card, Conversation, Confirmation evidence, and makes its page behave more like an app. **Upgrade note:** a record is now ready only with a recorded review, so an existing backlog shows 0 ready records until each record is reviewed with `cli.py review <ledger> <record> --evidence <json>`. `create` reports what a new record still owes.

- **Process gates:** a claim needs a current INVEST review, a same-card conversation and a check plan, and a completed close needs matching command results (basicly-hxagpn8, basicly-nr815mq, basicly-jspelr5).
- **Tracker app:** the URL keeps the view and the open card, and the server restarts itself when its kit changes (basicly-cmv2jgq.1, basicly-cmv2jgq.7, basicly-02nml8h.5).
- **Routing:** shipped skills route 93.3% of the eval prompts at rank 1, so a consumer with a 0.891 floor can install (basicly-vgbylo5).
- **Distribution and safety:** a standalone tracker UI and portable plugins, safer worktrees and bounded tracker HTTP (basicly-u2hl.24, basicly-02nml8h.2, basicly-02nml8h.3).

### Added

- Bundle the human tracker UI with the standalone CLI and export portable agent plugins with shared guidance, repository gates and a self-contained Python archive, preserving Python 3.9 server interfaces. (basicly-u2hl.24)

### Changed

- Improve tracker capture with cancellable forms, retained drafts and saving feedback; display authoritative readiness, recorded INVEST/C3 review and criterion results, with explicit completed or cancelled closure. Keep lists refreshing when a read-only agent handoff is shown. (basicly-02nml8h.5)

- The tracker page keeps its place in the URL: each view and open card has a route, a reload restores both, and back and forward move between views and cards without a page load. (basicly-cmv2jgq.1)

- Require recorded INVEST rationales, same-card conversation and criterion checks before claims; confirm matching command results before completed closes, with explicit reasoned cancellation and shared kit, CLI and API refusals. (basicly-hxagpn8)

- Engine claims reviewed work before implementation, records actual successful command evidence against the current confirmation plan, and refuses closure before worktree cleanup when proof is missing. (basicly-jspelr5)

- Share complete trigger readiness between the tracker kit and engine, refuse incomplete intent and criteria, and teach INVEST with Card, Conversation, Confirmation evidence. Preserve ordinary todo words in a filled trigger. (basicly-nr815mq)

### Fixed

- Deliver standalone tracker guidance to all agent skill roots, preserve unmanaged skills, route record updates correctly, enforce staged claims, and install hooks in the effective directory for linked worktrees. (basicly-02nml8h.4)

- The tracker server restarts itself on the new kit when its kit files change and the new kit loads; a kit that fails to load keeps the old server refusing with the named file, and the page shows that refusal in a banner instead of looking dead. (basicly-cmv2jgq.7)

- Block a held in-progress resume whose review is stale; keep a review when classify repeats the same type; refuse a check command with a machine path the ledger would redact; name the `review` command when a refine draft owes only its review. (basicly-hxagpn8)

- Shipped skill descriptions route 56 of 60 eval prompts to the right skill (93.3%, was 86.7%), so a consumer with a 0.891 rank-1 floor can install; a below-floor refusal now says the descriptions live in the managed core and to upgrade or report upstream, never lower the floor. (basicly-vgbylo5)

### Security

- Worktree creation rejects unsafe names and stops copying dotenv files; failed provisioning retains recoverable metadata, and cleanup validates session identity and protects locked checkouts, ignored user files and tracked dependency changes while recognizing owned caches containing only regular Python bytecode. (basicly-02nml8h.2)

- Keep ledger ownership until the writer closes its OS lock, and reject malformed or oversized tracker and harness HTTP request framing before reading a body. (basicly-02nml8h.3)

## v0.20.2 - 2026-10-05

Delta: v0.20.1..v0.20.2

This patch release corrects the yq reference of the `cli-tools` skill. It said that `-P` prints YAML from any input, but with yq v4.54.1 `yq -P file.json` prints JSON. Run `basicly install` after the upgrade to get the corrected reference.

- **The yq reference names `-o yaml` for a JSON to YAML conversion, and `-P` for pretty-print only** (basicly-buk7gs0).

### Fixed

- **The cli-tools yq reference names the flag that converts JSON to YAML.** It now
  shows `yq -o yaml file.json`, says that the output format follows the input format,
  and says that `-P` only pretty-prints. With yq v4.54.1, `yq -P file.json` prints
  JSON (basicly-buk7gs0).

## v0.20.1 - 2026-10-02

Delta: v0.20.0..v0.20.1

This patch release fixes a consumer lint failure that v0.20.0 brought. The `skill-creator` scripts carried `# noqa: S603`, so a consumer whose ruff selects RUF but not S failed RUF100 on the projected skills. Run `basicly install` after the upgrade, and drop any ruff exclusion of `.claude/skills` or `.agents/skills` that you added for this.

- **No shipped skill script carries a `noqa` directive, and a test refuses one** (basicly-du41wub).

### Fixed

- **Projected skill scripts carry no `noqa` directive.** A consumer whose ruff selects RUF but not S failed RUF100 on the two `# noqa: S603` in the `skill-creator` scripts. A test now refuses a `noqa` in any script that a skill ships (basicly-du41wub).

## v0.20.0 - 2026-10-02

Delta: v0.19.2..v0.20.0

This minor release aligns the skills with the current Claude Code, Claude API and Codex guidance, and it makes the skill listing fit both hosts. The 25 `tool-*` skills become reference files of `cli-tools`, so a script that names a `tool-*` skill must now name `cli-tools`. `basicly install` removes the old generated `tool-*` folders, and `basicly skills-user cli-tools` does the same in the user home. Three new skills audit the harness against the newest vendor docs, create and measure skills, and find existing ones.

- **Breaking: the `tool-*` skills are references of `cli-tools`, and `python-guidelines` is a reference of `python`.** Run `basicly skills-user cli-tools`; a `tool-` name is refused with that command (basicly-gdn5ndf, basicly-rfpukau).
- **The skill listing fits Claude Code and a default Codex install.** The lint measures each host in its own unit and window, and 27 descriptions are about half as long (basicly-9k9xbvy, basicly-rfpukau).
- **New skills: `best-practices-audit`, `skill-creator` and `find-skills`** (basicly-rieesd8, basicly-hlbh6b9).
- **Every skill description is in the third person, and the lint refuses a regression** (basicly-wzf3u0g).
- **The board shows the cache read share, the session-start report fits the hook output cap, and the codex ceiling sits under the real window** (basicly-xmmvf7p, basicly-ap7lyr6, basicly-oquwm8g).

### Added

- **Two adapted skills: `skill-creator` and `find-skills`.** `skill-creator` (Apache-2.0, from anthropics/skills) drives the eval loop and writes `skill.yaml` sources. `find-skills` (MIT, from vercel-labs/skills) searches the installed catalog, then skills.sh, and installs only after consent (basicly-hlbh6b9).

- **New `best-practices-audit` skill.** It downloads the current Claude Code and Claude API pages when the network is up, falls back to a sourced checklist offline, and audits skills, instruction files, hooks, subagents and permission rules. Its script needs only Python 3 and fetches HTTPS only (basicly-rieesd8).

- **The board spend line shows the cache read share and the cache TTL split.** Each claude run records the cache writes billed at the 5-minute and the 1-hour rate when the host reports them. The board snapshot adds `cache_write_5m_tokens`, `cache_write_1h_tokens` and `cache_read_share`, and the footer draws the share as a percentage (basicly-xmmvf7p).

### Changed

- **`basicly catalog lint` measures the skill listing for Claude Code and for Codex separately.** Claude Code: name and description against `skillListingBudgetFraction` of the 1M window, without skills that set `disable-model-invocation`. Codex: each entry plus its skill path against 2 percent of the 258400-token window. Each overflow names its host and numbers (basicly-9k9xbvy).

- **The 25 `tool-*` skills are now reference files of `cli-tools`.** The skill listing carries one entry instead of 26. `basicly install` removes the old generated `tool-*` folders and keeps a hand-written skill. Run `basicly skills-user cli-tools` for the user home; a `tool-` name is refused (basicly-gdn5ndf).

- **Skill descriptions are about half as long, and `python-guidelines` is now a reference of `python`.** 27 descriptions say what the skill does, then when to use it, in at most 190 characters. The Python design rules moved to `python/references/design.md`. The full catalog now fits Codex (5112 of 5168 characters) and Claude Code (4119 of 20000) (basicly-rfpukau).

### Fixed

- **The tool-git skill names the fallback commit address as `<user>@<hostname>.local`.** The old `...@hostname.local` example tripped a downstream privacy gate that read the dots as a real local part (basicly-6e4dix4).

- **The session-start hook keeps its report inside the Claude Code hook output cap.** A report over 10000 characters is cut to the cap with a pointer to `basicly session start`. Claude Code otherwise replaces an over-cap hook output with a 2000-character preview (basicly-ap7lyr6).

- **The skill listing budget is measured in characters, as Claude Code measures it.** `basicly catalog lint` compared a token estimate with a character budget, so a listing up to about four times the host budget passed. The per-host measure in basicly-9k9xbvy builds on this (basicly-dnb8b3t).

- **A skill can bundle Python scripts and stay checked clean.** `basicly skills-build` no longer copies `__pycache__` or `.pyc` files into a projected skill, and `basicly skills-check` no longer reports the cache that a consumer run writes as drift (basicly-g9pb92y).

- **The codex context ceiling sits under the window that Codex applies.** The codex runner fallback window drops from 400000 to 258400 tokens, the window that Codex 0.160.0 applied to `gpt-6-luna` on a ChatGPT account. The 0.6 ceiling was 93 percent of the real window and is now 60 percent (basicly-oquwm8g).

- **Skill descriptions follow the vendor skill authoring rules.** 23 descriptions now use the third person, and `cli-tools` no longer carries an XML-like tag. The board, comments and tracker kit guidance follow the same rule. `basicly catalog lint` refuses a description that says you, carries a tag or exceeds 1024 characters (basicly-wzf3u0g).

## v0.19.2 - 2026-09-30

Delta: v0.19.1..v0.19.2

This patch release closes a gap in the projected Claude deny-list that a consumer found. A commit or a push that puts `git -c` before the subcommand now meets a deny rule, so `git -c core.hooksPath=/dev/null commit` no longer skips the gates unseen. Run `basicly permissions-build` after the upgrade.

- **The deny-list refuses a gate bypass with `git -c` before the subcommand** (basicly-bu4ascp).
- **A tracker import dry run no longer gives prefix advice that the import makes unnecessary** (basicly-fxa9md2).
- **The Quality Gate rules and the release-process skill state the costs of a check and the tutorial order** (basicly-oefprp3, basicly-ilhduby).

### Changed

- **The release-process skill states the tutorial order.** Run `verify` first, walk the page, leave the recorded-version edit uncommitted, and in the scratch clone run `verify` before the edit and set no local `user.name` (basicly-ilhduby).

- **The Quality Gate rules name the two costs a person pays, time and tokens.** Choose the cheapest check that proves the step, run the whole suite once before the commit, and report elapsed time, tokens and items left in a long run (basicly-oefprp3).

### Fixed

- **The projected Claude deny-list now refuses a commit or a push that skips the gates with `git -c` before the subcommand**, such as `git -c core.hooksPath=/dev/null commit` or `git -c user.name=x commit --no-verify`. Run `basicly permissions-build` to add the rules (basicly-bu4ascp).

- **The `basicly tracker import --dry-run` preview no longer advises setting the prefix by hand when it would set it from `.beads/config.yaml`** (basicly-fxa9md2).

## v0.19.1 - 2026-09-30

Delta: v0.19.0..v0.19.1

This patch release completes two tracker fixes from v0.19.0 that a consumer found on the engine path. `basicly tracker import --from beads` now adopts the br id prefix as the kit import does, and the claim gate names an id that the staged ledger does not hold.

- **The br prefix on every import path.** The rule moved into the kit settings module, which the engine import and the kit import both call (basicly-63otkpk).
- **The claim gate names the unknown id.** It prints `git add .basicly/ledger` where it used to say that the commit named no record id (basicly-kgzen43).

### Fixed

- **`basicly tracker import --from beads` now adopts the br id prefix too.** v0.19.0 did it only on the kit import path. The rule moved into the kit settings module, which both paths call (basicly-63otkpk).

- **The tracker claim gate names an id that the staged ledger does not hold, and prints `git add .basicly/ledger`.** Before, it said the commit named no record id (basicly-kgzen43).

## v0.19.0 - 2026-09-30

Delta: v0.18.15..v0.19.0

This release makes the standalone tracker and its board a product that you install once per machine, and lets you trial it beside br. `basicly-tracker init` and `basicly-board init` now run the code from a user install and write only the ledger, the pin, the git rules and the hook into a repository. `--sandbox` keeps one `.pyz` file per repository instead. `init --mirror beads` imports a br backlog and keeps br the source of truth until you end the trial.

- **One install per machine, one file per repository as the fallback.** The default and sandbox modes, the user-level skills, the migration off the vendored folder, and one rule that finds the tracker for the commit hook (basicly-afz0sbp.2, basicly-afz0sbp.3, basicly-afz0sbp.4, basicly-afz0sbp.5).
- **Trial the tracker beside br.** The mirror mode and `sync`, the br id prefix read from `.beads/config.yaml`, and a kit board that names br as the source of truth and keeps br dates (basicly-60468gt, basicly-6a5dkgu, basicly-9pyaygb).
- **Fixes reported by a consumer.** The commit gate names an unstaged ledger first, two new evidence rules, and a Claude skill listing budget of 2% so that every shipped description stays visible (basicly-es4m3cf, basicly-94pv91u, basicly-4lnihzs, basicly-pbwegwo).

### Added

- **`basicly-tracker init --mirror beads` runs the tracker beside br.** It imports `.beads/issues.jsonl`, writes `mirror.json` and installs no claim gate. `sync` re-imports br, reports status changes, diverged fields and records br no longer holds, and warns when `beads.db` is newer than the export. `init --end-mirror` ends it (basicly-60468gt).

- **`basicly-tracker init --user` and `basicly-board init --user` write one skill per user.** The skills go to `~/.claude/skills/basicly-tracker/` and `basicly-board/`. They apply only where `.basicly/ledger/` exists, and they tell the agent which tracker the repository holds. `uninstall --user` removes them (basicly-afz0sbp.3).

### Changed

- **The Quality Gate rules ask you to account for each file of a source system before you retire it.** A check of what an import carried cannot see a file the import never read (basicly-4lnihzs).

- **The External Facts rules add two checks.** A positive control must also move the count of examined items, or the search never read it. A capability is absent only when its action is absent, not its name (basicly-94pv91u).

- **The kit board shows a mirror of br and keeps br dates.** A banner names br as the source of truth, the page opens on All open when nothing is ready, an imported status change keeps the br `updated_at`, and the page carries the basicly icon, so the browser logs no favicon error (basicly-9pyaygb).

- **The standalone tracker commit hook finds the tracker in one order and refuses when none is found.** It looks for `.basicly/tracker.pyz`, then the vendored `.basicly/kit/tracker/`, then `basicly-tracker` on PATH. Before, it skipped the claim check when the vendored folder was missing. Now it refuses the commit and prints the `uv tool install` command for the pinned version (basicly-afz0sbp.2).

- **`basicly-tracker init` and `basicly-board init` now run the kit from a user install and write no kit code into the repository.** `init` refuses, with the `uv tool install` command, when no user install exists. `init --sandbox` writes one `.basicly/tracker.pyz` or `board.pyz` file and a repository skill instead (basicly-afz0sbp.4).

- **`update` and `update --sandbox` move a repository off the vendored `.basicly/kit/tracker/` folder.** The ledger stays byte-identical. The default mode removes the folder only when the user install accepts the pinned version. Otherwise it keeps the folder and prints the reason (basicly-afz0sbp.5).

- **basicly now sets `skillListingBudgetFraction` to 0.02 in `.claude/settings.json` when the key is absent, and catalog lint measures against it.** Claude Code keeps every description of the 49 skills basicly ships (2651 tokens) instead of dropping the least-used ones at the 1% default (basicly-pbwegwo).

### Fixed

- **A beads import now adopts the id prefix from `.beads/config.yaml`.** It reads br `issue_prefix` and bd `issue-prefix`. It sets the ledger prefix when none is set, reports both when they differ and changes neither, and names the reason when the ledger refuses the prefix. Before, the next root `create` failed (basicly-6a5dkgu).

- **The `tracker-commit-msg` refusal for an unknown id now names the likely local cause first.** pre-commit hides an unstaged ledger from the hook, so a record created in this checkout reads as unknown. The message says so and prints `git add .basicly/ledger` before it names a record from another checkout (basicly-es4m3cf).

## v0.18.15 - 2026-09-25

Delta: v0.18.14..v0.18.15

This release gives the repository copies of the tool skills the same routing description as the user-level copies. A contributor, a Codex or Copilot session or CI without the user-level skills now sees when to load each tool skill.

- **Repository skill folders get the routing description of each tool skill.** `.claude/skills` and `.agents/skills` carry the first body paragraph, and the "A human runs it by name" filler is gone (basicly-tvu17lj).

### Changed

- **Repository skill folders get the routing description of each tool skill.** `.claude/skills` and `.agents/skills` now carry the first paragraph of a tool skill, the line `basicly skills-user` writes. The old "A human runs it by name" filler is gone. The 25 tool skills add about 700 listing tokens. (basicly-tvu17lj)

## v0.18.14 - 2026-09-25

Delta: v0.18.13..v0.18.14

This release closes three defects found while the tracker was used today. A stale tracker server now says so, a claim can no longer reopen finished work, and the auto mode trust fix no longer suggests trusting private and public repositories alike.

- **A stale tracker server says so.** A server whose kit files changed on disk answers every API route with a refusal that names the restart command, and the page shows it (basicly-9pyaygb.10).
- **A claim never reopens a closed record.** It is refused by name with the reopen command, and nothing is written (basicly-h18rvov).
- **A safer trust fix.** `permissions-check` suggests `"$defaults"`, repositories named one by one and a visibility entry, never a whole account (basicly-o9wuws5).

### Fixed

- **A tracker server refuses data once its kit changes on disk.** `basicly tracker serve` and the board kit server compare the kit files they loaded with the files on disk. After a change, each `/api/v1` route answers 503 with the restart command, and the page shows that refusal in a banner that stays. (basicly-9pyaygb.10)

- **The tracker kit `claim` refuses a closed record.** It appends nothing and names the reopen command, `update <ledger> <id> --status open`. Before, a claim moved finished work back to `in_progress` (basicly-h18rvov).

- **The auto mode trust fix keeps private and public repositories apart.** `permissions-check` now says to add `"$defaults"`, to name each extra repository, and to add a `Repository visibility` entry. It no longer suggests one entry for every repository of an account (basicly-o9wuws5).

## v0.18.13 - 2026-09-25

Delta: v0.18.12..v0.18.13

This release fits the shipped Claude Code permissions to auto mode. `basicly install` now ships narrow allow rules for read and check commands, beside the deny list, and keeps every rule a repository wrote itself. `basicly permissions-check` warns when your user settings trust only one repository in auto mode.

- **Narrow allow rules.** Install adds `Read`, `Glob`, `Grep` and narrow rules for read-only git and basicly read and check commands. It never ships a blanket `Bash`, `Edit`, `Write` or web rule, and never removes one a repository has (basicly-zem45s8.1).
- **Auto mode trust check.** `permissions-check` reports an `autoMode.environment` with no `"$defaults"` whose trusted repo names one repository, and prints the fix. It writes nothing (basicly-zem45s8.2).

### Added

- **`permissions-check` reports an auto mode trust list that names one repository.** It reads `~/.claude/settings.json`, warns when `autoMode.environment` has no `"$defaults"` and trusts one named repository, and prints the fix. It writes nothing (basicly-zem45s8.2).

### Changed

- **`basicly install` ships narrow allow rules for read and check commands.** The rules stay in effect in Claude Code auto mode. Install ships no blanket `Bash`, `Edit`, `Write`, `WebSearch` or `WebFetch` allow, and it never removes a rule that your repository wrote itself (basicly-zem45s8.1).

## v0.18.12 - 2026-09-25

Delta: v0.18.11..v0.18.12

This release makes the board start at once on macOS. Both board servers used to look up the host name when they bound, which took about 30 seconds on macOS and failed the consumer journey test there.

- **The board starts at once on macOS.** Every serve command binds with no host name lookup (basicly-9pyaygb.11).

### Fixed

- **The board starts at once on macOS.** `basicly-board serve`, `basicly tracker serve` and `basicly board serve` no longer look up the host name when they bind, which took about 30 seconds on macOS (basicly-9pyaygb.11).

## v0.18.11 - 2026-09-25

Delta: v0.18.10..v0.18.11

This release finishes the path from a prompt to a running tracker. A person can give a coding agent one link, and the agent installs the tracker and its board, asks before it imports an old backlog, and gives back the board URL. The id prefix now has one home, and a busy port is refused by name.

- **Install through an agent.** The tracker README carries a copyable prompt, walked with a real headless agent session (basicly-9pyaygb.5).
- **One prefix home.** Engine and kit read the prefix from `.basicly/ledger/template.json`, and `basicly install` moves an old `basicly.toml` value there once (basicly-9pyaygb.7).
- **A busy port is refused by name.** Every serve command names the port and the command to start on another one (basicly-9pyaygb.8).

### Added

- **The tracker README carries a prompt that installs the tracker and its board through a coding agent.** The agent installs both tools, asks before it imports a beads or beans backlog, sets the id prefix and gives you the board URL. `basicly release` now rewrites its version pin. (basicly-9pyaygb.5)

### Changed

- **The tracker id prefix has one home, `.basicly/ledger/template.json`.** The engine now reads it through the kit, so engine and kit creates mint under one prefix. `basicly install` moves an old `[tracker] prefix` out of `basicly.toml`, and two differing values are refused by name (basicly-9pyaygb.7).

### Fixed

- **The board refuses a busy port by name.** `basicly-board serve`, `basicly tracker serve` and `basicly board serve` name the port and print the command to start on another port, or `--port 0`, in place of a traceback. (basicly-9pyaygb.8)

## v0.18.10 - 2026-09-25

Delta: v0.18.9..v0.18.10

This release makes the standalone tracker ready to hand to another team. A customer can install it, import the backlog of the tracker they used before, configure it with one command and see it on the tracker page. Tool skills installed for a user now say when to load them.

- **Bring the old backlog across.** `basicly-tracker init` finds a beads or beans backlog and offers to import it. At a terminal it asks once. With no terminal, for example an agent, it imports only with `--import beads` or `--import beans` (basicly-9pyaygb.1). beans Markdown files import directly (basicly-9pyaygb.2), and bd and br exports import with their comments and edges and without machine paths (basicly-9pyaygb.3).
- **Configure and pin.** `config` shows every setting with its source and sets the id prefix once (basicly-9pyaygb.4). A standalone ledger pins its tracker version and refuses a reader of another version (basicly-afz0sbp.1).
- **Tool skills say when to load them.** `basicly skills-user` writes each tool skill's first paragraph as its description (basicly-v2cyocb).
- **Fix:** the landing scrub no longer refuses a status that a record returns to across two ledger files (basicly-q1ng9ne).

### Added

- **Tracker init offers to import a beads or beans backlog.** `basicly-tracker init` names a `.beads/issues.jsonl` or `.beans` backlog with its count, says to run `bd export` first for a bd Dolt store, asks once at a terminal, and with no terminal imports only on `--import beads` or `--import beans`. (basicly-9pyaygb.1)

- **The tracker imports a beans backlog.** `import --from beans` (and `basicly tracker import --from beans`) reads the `.beans` Markdown files of a repository: each bean becomes one record with its status, type, priority, tags, parent and blocking links and body, an archived bean is closed, and a file in a form the reader does not know refuses the whole batch by name. (basicly-9pyaygb.2)

- **One command shows and sets the tracker settings.** `config <ledger>` lists each setting with its value and where the value comes from, `config <ledger> set prefix acme` writes it to the ledger's `template.json`, and `create` then needs no `--prefix`. (basicly-9pyaygb.4)

- **A standalone tracker pins its ledger to one version.** `basicly-tracker init` and `update` write `.basicly/ledger/.kit-version`, and every kit command refuses to run at another version, naming the exact `uv tool install` command, so an older reader never drops event kinds it does not know. (basicly-afz0sbp.1)

### Changed

- **`basicly skills-user` writes a description on each tool skill.** The description is the first paragraph of the skill body. The user budget counts every written description and is now 900 tokens. Catalog lint refuses a route from a model-invoked skill to a user-invoked skill with no first paragraph. Repository skill folders are unchanged. (basicly-v2cyocb)

### Fixed

- **The tracker import reads bd and br exports and keeps machine paths out of the ledger.** Both import with comments and edges. One table per source maps statuses and types, such as bd `hooked` to `in_progress`, and refuses any other value by name. The import drops `source_repo_path` and redacts home and drive paths. (basicly-9pyaygb.3)

- `basicly tracker scrub` and the landing scrub no longer refuse a status that a record returns to when its first event is in an older ledger file (basicly-q1ng9ne).

## v0.18.9 - 2026-09-25

Delta: v0.18.8..v0.18.9

This release catches two silent mistakes at the moment you make them. A create tells you when
the new record is not ready, and `skills-user` refuses a skill name it does not know.

- **Create warns about a record that is not ready.** It names each section the record owes
  and the accepted trigger form (`basicly-3kscbe4`).
- **skills-user refuses an unknown skill name.** A typo beside good names no longer exits 0;
  the command names it and suggests close names (`basicly-w8ky9h1`).

### Fixed

- **A create says when the new record is not ready.** `basicly tracker write -- create` now prints each section the record owes and the accepted trigger form, and still creates it, so an author fixes the record before `claim` refuses it. (basicly-3kscbe4)

- **skills-user refuses a name that matches no catalog skill.** An unknown name beside known ones used to exit 0 and be skipped; now the command names it, suggests close catalog names, exits non-zero and writes nothing. (basicly-w8ky9h1)

## v0.18.8 - 2026-09-25

Delta: v0.18.7..v0.18.8

This release lets a repository that upgraded to v0.18.7 fold its ledger again. The name
gate now judges only new text, so older ledger lines that a fold moves no longer block the
commit, and scrub can remove your git name from old prose.

- **A fold passes the name gate.** Moved lines and a snapshot holder no longer count as new
  text, and `basicly tracker scrub` redacts the git name outside the holder field
  (`basicly-mxtckru`).
- **A quoted placeholder counts as filled.** A command such as `` `show <id>` `` in a
  criterion no longer voids the section (`basicly-invzvxs`).

### Fixed

- A record section that quotes a command with an angle-bracket argument inside backticks, such as `` `tracker show <id>` ``, now counts as filled for the definition of ready. An unquoted `<...>` or `TODO` still marks the section as an unfilled template, and the kit and the engine apply the same rule. (basicly-invzvxs)

- **A tracker fold no longer trips identity-guard on old ledger lines.** The guard now counts only lines a commit adds new, so a fold that moves lines naming the git user passes; a snapshot record whose only mention is its holder passes; `basicly tracker scrub` now redacts the git user.name everywhere except the holder field. (basicly-mxtckru)

## v0.18.7 - 2026-09-24

Delta: v0.18.6..v0.18.7

This release makes readiness strict and identity deliberate. Every record now needs
requirements before it is ready, and the tracker records the holder name you choose, with a
gate that keeps your git name out of everything else.

- **DoR for every record.** Older records without requirements leave the ready list until an
  agent adds them (`basicly-kkmlzo2`).
- **Choose your holder name** with `git config basicly.holder`; `identity-guard` refuses your
  git name anywhere else (`basicly-fs7bkwu`).
- **Faster releases.** The release workflow keeps the fast checks and leaves the test suite to
  CI (`basicly-8xwfe5a`).

### Changed

- The tracker holder is a name you choose: `BASICLY_HOLDER` or `git config basicly.holder` wins over your git user name, so a pseudonym keeps your name out of the ledger. `identity-guard` now refuses a commit that adds your git user name anywhere except the holder field, and the shipped rule names that one exception. (basicly-fs7bkwu)

- The Definition of Ready now requires requirements for every record, not only for records created under the dor.v2 rule, so an older record without requirements leaves the ready list until an agent adds them. (basicly-kkmlzo2)

## v0.18.6 - 2026-09-24

Delta: v0.18.5..v0.18.6

This release lets the command-line tool skills reach every repo on a machine. One listed
`cli-tools` skill names the tools and when to use each, and `basicly skills-user` installs
the chosen skills into the user home without touching skills you own.

- **`basicly skills-user`** projects catalog skills into `~/.claude/skills`, prunes only
  what it wrote, and refuses a listing over its budget (`basicly-3n4rze0`).
- **`cli-tools` index skill** routes shell tasks to the right tool (`basicly-mh58it6`).

### Added

- `basicly skills-user <names>` projects catalog skills into `~/.claude/skills` so every repo sees them: it marks what it writes, prunes only marked skills, keeps unmarked ones such as `img-zoom`, and refuses a model-invoked selection over 200 listing tokens. `skills-check` reports a personal skill that shadows a project skill. (basicly-3n4rze0)

- A model-invoked `cli-tools` skill names the installed command-line tools and when to use each, and points to the user-invoked `tool-*` skills; the listing stays at 1900 of 2000 tokens. (basicly-mh58it6)

## v0.18.5 - 2026-09-24

Delta: v0.18.4..v0.18.5

This release fixes the claim hook for a new standalone install: the first commit, which adds
the kit and a first record, passes again. CI no longer tests on Windows.

- **Install commit passes.** The files a kit install manages do not count as code
  (`basicly-vh8jvxj`).

### Fixed

- The claim hook no longer refuses the first commit of a standalone tracker install: the files a kit install manages (the kit folders, their skills, `.gitignore`, `.gitattributes`) do not count as code. (basicly-vh8jvxj)

## v0.18.4 - 2026-09-24

Delta: v0.18.3..v0.18.4

This release makes the tracker hold work to its rules. A story a person writes waits for an
agent review before anyone can start it, and a code commit must name a record its author
holds. The tracker page shows a change from the CLI or an agent within about two seconds
and names readiness as the Definition of Ready and the Definition of Done.

- **Agent review before work starts.** Only an agent removes the `refine` label, and only
  when nothing is owed; `claim` and a move to `in_progress` are refused until then
  (`basicly-h8j8a4c`).
- **Claim before you commit code.** A commit that changes files outside the ledger must name
  a record you hold in progress; the kit installs this as a `commit-msg` hook, and basicly
  runs it as `tracker-claim-script` (`basicly-ybpki2j`).
- **A live, readable page.** A two-second change stamp, `DoR` and `Definition of Done`
  blocks, plain words for what a story needs, and amber only for P1 (`basicly-9allu2j`,
  `basicly-64739zj`, `basicly-3h8v48o`).
- **Install warns about ruff D rules** that require the docstrings no-comments refuses
  (`basicly-oadrtiv`).

### Added

- The tracker page shows a change from the CLI, an agent or another browser within about two seconds: it polls the new `GET /api/v1/version` stamp and reloads only when the ledger changed. (basicly-9allu2j)

- The tracker page story form lists the sections the chosen type needs and ticks each off as you write; the Claim button explains why it is disabled. (basicly-h8j8a4c)

- `basicly install` and `basicly check` warn when your ruff config selects the pydocstyle D rules, which require the docstrings the no-comments hook refuses, and name the file, the codes and the fix. (basicly-oadrtiv)

- A commit that changes files outside the ledger is refused unless the committer holds a record it names in progress (or closed): the tracker kit installs this as a `commit-msg` hook in a standalone repository, and basicly runs it as `tracker-claim-script`. A ledger with no record yet passes, so the first commit works. (basicly-ybpki2j)

### Changed

- The tracker page names readiness as the Definition of Ready (`DoR: trigger, acceptance criteria`) and shows a Definition of Done block: acceptance criteria that verify checks, requirements that validation judges against, and a close reason. (basicly-64739zj)

- A story a person writes or edits waits for an agent review: only an agent removes its `refine` label, and only when nothing is owed, and `claim` or a move to `in_progress` is refused until then, standalone and in basicly. The page server writes as a person even when an agent starts it. (basicly-h8j8a4c)

### Fixed

- The tracker page says what a story still needs in plain words (why, done-check, rules) with an explanation, in grey instead of amber; a waiting story uses the blocked colour, so amber marks only P1. (basicly-3h8v48o)

- The `work-tracker` skill no longer claims a record with your email address as the holder; `update --status in_progress` records your git user name. (basicly-ybpki2j)

## v0.18.3 - 2026-09-24

Delta: v0.18.2..v0.18.3

This release makes the tracker page safe to use beside the CLI and agents, and easier to
scan. A save in the page no longer replaces a change someone else made while you edited.
The page refreshes itself, and every row shows the story's state, its links and its labels.
A claim now records who made it.

- **No lost edits.** `update --if-seq` refuses a field that changed after you read it. The
  page sends it and keeps your text when it is refused (`basicly-jyhk9ek`).
- **Claims name a holder.** Moving a story that nobody holds to `in_progress` records you as
  its holder, through the kit and through `basicly tracker write update`
  (`basicly-jyhk9ek`).
- **A page you can scan.** A status symbol in front of every row, neutral type pills, links
  and labels on each row, suggestions in every search, labels and assignee in the page,
  a Details section, and `undep` to retract a dependency (`basicly-mu54qye`,
  `basicly-xpjqoif`, `basicly-jyhk9ek`).
- **Four tool skills:** `tool-just`, `tool-direnv`, `tool-git-lfs` and `tool-lazygit`
  (`basicly-dcb1igh`).

### Added

- Four new user-invoked tool skills for the tools terminal-setup installs: `tool-just`, `tool-direnv`, `tool-git-lfs` and `tool-lazygit`. Each is checked against the installed version and tells an agent what it must not run on its own. (basicly-dcb1igh)

- The tracker page suggests stories in its search, labels in the edit form and people in the new Assign to someone action. (basicly-jyhk9ek)

- Each tracker page row names what the story waits on, what it blocks, its parent, its children and its labels. The story pane removes a link with a confirmation and shows a Details section with dates, the worktree link and imported text. `undep` retracts a dependency; `list` rows carry `dependencies`. (basicly-xpjqoif)

### Changed

- Moving a story nobody holds to `in_progress` now names you as its holder, through the kit and through `basicly tracker write update`, so an agent claim shows who works on it. (basicly-jyhk9ek)

- The tracker page shows each story state as a symbol in front of the row: open, in progress, blocked (also a story waiting on an open one), deferred and closed. Type pills are neutral, so colour means state or urgency only, and row properties follow scan order. (basicly-mu54qye)

### Fixed

- The tracker page server reads the rest of a refused request before it answers, so on Windows the client gets the refusal instead of an aborted connection. (basicly-4g7iwbb)

- The tracker page no longer overwrites a change another writer made while you edited: `update --if-seq` refuses a field changed after you read it, and the page keeps your text. It refreshes itself, names a missing story, and a readiness read answers 200 with its verdict. (basicly-jyhk9ek)

## v0.18.2 - 2026-09-24

Delta: v0.18.1..v0.18.2

This release redesigns the tracker page. A person now picks a story from one ranked list
with tabs, search and filters, reads it in a pane beside the list, and takes the one action
that fits its state. The page also names blocked stories by their title.

- **A tracker page for choosing work.** One list with tabs, search and sort; priority, type,
  age and holder on each row; a story pane that renders the text and edits one section at a
  time; a link for each story; close and dependency actions. `show` gives each comment with
  its writer and time (`basicly-hl6f72r`).
- **Blocked stories by title.** The `blocked` rows in the tracker kit and the board API carry
  `title`, and the page says what each story waits on, or `parent of N`
  (`basicly-uf79vt6`).

### Added

- The tracker page is redesigned: one list with Ready, Refine, Blocked, Mine, All open and Closed tabs, search, sort, priority and holder on each row, a story pane that reads before it edits, a link for each story, and close and dependency actions. `show` now returns `comment_log` with each comment's writer and time. (basicly-hl6f72r)

### Changed

- `dep` now refuses a dependency the story already has, an edge type the tracker does not know (it lists the known ones), and a `blocks` edge on a closed story; the tracker page checks the same rules before Add and suggests stories as you type. (basicly-hl6f72r)

### Fixed

- The tracker page no longer fails to load now and then: parallel reads on the page server wrote the same temporary snapshot file, and on Windows a read or a replace of the snapshot could be refused while another thread replaced it. Each write now uses its own temporary name, and a refused replace or read is retried briefly. (basicly-0da9krz)

- The tracker page names each blocked story by its title, says what it waits on (a parent card says `parent of N`), and names a missing field without the `##` heading marks. The `blocked` rows in the tracker kit and the board API now carry `title`. (basicly-uf79vt6)

## v0.18.1 - 2026-09-24

Delta: v0.18.0..v0.18.1

This release publishes v0.18.0. The v0.18.0 tag was never published, because two release
tests failed on every CI runner. Those tests read the git identity of the developer machine,
and a runner has none. The product is unchanged from v0.18.0. Read the v0.18.0 section below
for what it adds.

- **Shared tracker.** `assign`, `claim` and `unassign` reserve a story for a person, and
  `resolve` settles a conflicting fork. See v0.18.0 (`basicly-fdrwlvs`, `basicly-ioj3c0o`).
- **A local test run sees what CI sees.** The test suite now runs with an empty home
  directory, so a test that depends on the developer's git identity fails before the tag
  (`basicly-1medk0r`, `basicly-sizoa9t`).

## v0.18.0 - 2026-09-24

Delta: v0.17.0..v0.18.0

This release makes the tracker safe for many people working on one repository. A person can
reserve a story before starting it, everyone else sees who holds it, and a second person is
refused by name. When two people write the same story on different branches, the tracker
now tells a harmless overlap from a real conflict, and one command settles a conflict.

- **Story reservations.** `assign` reserves a story without starting it, `claim` also sets
  it to `in_progress`, and `unassign` gives it back. `ready`, `show` and the board name each
  holder, mark a reservation stale after `stale_days` without an event, and mark a story
  contested when two people reserved it on different branches. `basicly loop` and the
  supervisor respect reservations (`basicly-fdrwlvs`).
- **Forks by what they conflict on.** Two writers on one record that set nothing in common
  are a warning; two branches that set one value differently fail as `conflicting-fork` and
  name both values; `resolve` keeps the current value (`basicly-ioj3c0o`).
- **Faster Windows tests.** The repository copy that many tests build no longer includes
  the test suite, which cuts that setup time by about a third on Windows.

### Added

- Many people can now share one tracker: `assign` reserves a story without starting it, `claim` reserves and starts it, and `unassign` gives it back. A story someone else holds is refused by name unless `--take` is given. `ready`, `show` and the board name each holder and mark stale and contested reservations, and the engine loop and supervisor respect them. (basicly-fdrwlvs)

### Fixed

- `fsck` no longer calls every concurrent write to one record broken. Two writers that set nothing in common are a warning; two branches that set one value differently fail as `conflicting-fork` and name both values, and `resolve` keeps the current value with one appended event. (basicly-ioj3c0o)

## v0.17.0 - 2026-09-24

Delta: v0.16.0..v0.17.0

This release gives the engine and the tracker kit one readiness rule. **Breaking:** on an
open record, acceptance criteria and requirements are now typed fields only. A description
that holds an `## Acceptance Criteria` or `## Requirements` heading is refused, and the
refusal names `--acceptance` and `--requirements`. Run `migrate-fields` once to move the
sections of older open records into the fields.

- **One readiness rule.** The engine's definition of ready calls the kit's `dor` and adds
  only its per-type sections, so a record the engine calls ready is ready for the kit too.
  `ready` also holds back a new record that fails `dor` (`basicly-u07bfuw`).
- **Requirements are checked where they matter.** The validate phase refuses to dispatch
  the validator for a record that states no requirements (`basicly-li8aifz`).
- **Vendored documents match the code.** The tracker kit specification and the tier and
  comments kit READMEs are rewritten; ten statements in the specification that disagreed
  with the code are corrected.

### Changed

- The validate phase now refuses to dispatch the validator for a record that states no `requirements`, and names the command that adds them, because the validator judges the change against that intended use. (basicly-li8aifz)

- The engine and the tracker kit now share one readiness rule: acceptance criteria and requirements are typed fields (`--acceptance`, `--requirements`), a description that holds either heading is refused, and `ready` also holds back a new record that fails `dor`. `migrate-fields` moves older section-only criteria into the fields. (basicly-u07bfuw)

## v0.16.0 - 2026-09-24

Delta: v0.15.1..v0.16.0

This release makes the work tracker complete on its own, adds a browser board with an HTTP
API, and rewrites every skill and agent role that basicly ships. A repository with no basicly
can now write, refine, see and serve its backlog from the tracker kit alone, and a team can
build its own page or tool on the same JSON the commands print.

- **Board and API.** The optional board kit (`basicly-board`, or `basicly tracker serve`)
  serves a page and an HTTP API on localhost. A person writes a story, and an agent
  refinement pass shapes it before it is ready (`basicly-k1pxru4.9`, `basicly-mil3z4a`).
- **One field table.** A write of a field that no code reads is refused with the fix, and
  `show` carries dates derived from the event times (`basicly-k1pxru4.15`).
- **Standalone tracker kit.** Versioned JSON output, a single-file `tracker.pyz`, record
  templates, and value refusals on both routes (`basicly-k1pxru4.5`, `basicly-k1pxru4.6`,
  `basicly-k1pxru4.14`).
- **Skills and roles rewritten.** Every vendored skill and agent role is rules first, in
  plain technical English, with no internal paths, and with false claims corrected
  (`basicly-wb3alfn`, `basicly-dde1ck3`).
- **Fresh install.** A new install passes its own catalog lint on the first commit
  (`basicly-xkvevbo`).

### Added

- The standalone tracker kit has a `scaffold` command that prints the description and flags a record of one type must carry, and its guidance now shows how to split and word a record. `basicly policy scaffold` and decompose now emit the sections a ledger template adds. The refusal text no longer points an open record at description sections, which only a closed record reads. (basicly-k1pxru4.4)

- `basicly-tracker bundle` writes `tracker.pyz`, one file that installs and runs the standalone tracker on any platform with Python 3.9 or later, with no `uvx` and no network. `python tracker.pyz init` writes the same git rules as the package. Each GitHub release attaches the file. (basicly-k1pxru4.5)

- Every standalone tracker kit command now prints a `schema` field, `basicly.tracker.<command>.v1`, so a script or a frontend can detect a breaking change in the output. `ready` keeps `basicly.scheduler.v1`. (basicly-k1pxru4.6)

- The standalone tracker kit ships `REFERENCE.md`, one example for every command, and every command its documents show is now run by a test on a fresh install. (basicly-k1pxru4.7)

- A `template.json` in the tracker ledger now sets what a record must carry before `dor` passes. `extend` adds sections to the default, `override` replaces it, and `types` adds sections per record type. The standalone kit and `basicly policy dor` read the same file, and a malformed template is refused by name. (basicly-k1pxru4.8)

- A new optional board kit (`basicly-board`, or `basicly tracker serve`) serves the backlog as a web page and an HTTP API on localhost. A person writes and edits stories, and an agent refinement pass (`refine`) shapes them before they are ready. Each endpoint returns the same versioned JSON as the tracker command, so a team can build its own page on it. (basicly-k1pxru4.9)

- A new always-on rule, Mistake Proofing, tells agents to make a wrong use of an interface impossible, or to stop it at once with the fix, instead of documenting the pitfall. (basicly-p2m9zk5)

- `basicly install` now sets `subagentPromptCacheTtl` to `1h` in `.claude/settings.json` when the key is absent, so a subagent keeps its prompt cache through a pause longer than five minutes. A value you set yourself is kept. (basicly-qyvl68z)

### Changed

- The always-on instruction files basicly installs are rewritten in short, plain sentences with the design principles first, and path-scoped rules now follow every always-on rule. Four rules that only apply inside basicly no longer reach a consumer, so a fresh AGENTS.md is 47% smaller. (basicly-aidasmn)

- The agent roles are rewritten in the same style, and each role now states its hard limits right after its role, before the procedure. (basicly-dde1ck3)

- The commits basicly writes for tracker state now use the `chore(tracker):` subject instead of `chore(beads):`, which named a tracker basicly no longer uses. (basicly-k1pxru4.10)

- The standalone tracker kit now reports the sections that stop a record under `blocking`, so `refused` always means an error. `create`, `child`, `update`, `close`, `comment`, `dep`, `delete` and `dor` move to schema `v2`. (basicly-k1pxru4.12)

- Every tracker event now records `agent:<name>` or `operator` as its actor, on the standalone kit and through basicly alike. Before, a person was stored as a redacted placeholder that named nobody, and every standalone write was unattributed. The person who wrote an event is the git author of the commit that carries it. (basicly-k1pxru4.13)

- The tracker has one field table that the kit and the engine both apply. A write of a field that no code reads, or of an import-history field, is refused with the fix. `fields` prints the table. `show` now carries `dates` (created, updated, closed) derived from the event times, and the engine create keeps `--assignee`. (basicly-k1pxru4.15)

- The tracker post-merge fold is now off by default, because a fold on a branch that becomes a pull request made that pull request conflict on GitHub. Enable it with `basicly-tracker init --fold-on-merge` or `[tracker] fold_on_merge = true` where one writer lands on the default branch. It then folds only there. (basicly-k1pxru4.3)

- `ready` now leaves out a record labelled `refine`, so a story saved for refinement is not dispatched before the refinement pass. `decompose` writes each child's acceptance criteria as the typed field and copies the parent's requirements. (basicly-mil3z4a)

- Every shipped skill is rewritten in simplified technical English: rules first, then commands, with no dates, record ids, incident stories or basicly-internal paths, and with no rule repeated from the always-on files. The rewrite corrects claims that were false, such as `rg --exit-status` and the node hook call. (basicly-wb3alfn)

### Fixed

- `basicly install` no longer tells you to exclude the managed core from the `.pre-commit-config.yaml` it wrote. That file holds basicly's own hooks, several of which lint `.basicly/core` on purpose, so following the advice disabled the gates the install had just installed. It now stays silent until the config carries a hook basicly did not write, and the advice says so. (basicly-ap693b0)

- The `python` skill description now separates its triggers, so an agent reads each trigger as its own case. (basicly-g7os)

- The standalone tracker kit no longer answers the wrong directory in silence. Its guidance showed `cli.py create .`, which wrote the event into the repository root, and `list .` answered an empty backlog. The guidance now names `.basicly/ledger`, `init` creates it, and the kit refuses a repository root or a directory that holds no ledger. (basicly-k1pxru4.1)

- `basicly policy dor` and the standalone kit now give the same answer for a section a ledger template adds: a bare heading or a placeholder does not meet it on either route. (basicly-k1pxru4.11)

- The tracker now refuses, by name and on both routes, a status outside the five it knows (suggesting the nearest), a priority outside 0 to 4, and a close without a reason. A record returning to a status it held before is recorded instead of dropped in silence, and an engine newer than the vendored kit says to run `basicly install`. (basicly-k1pxru4.14)

- The standalone tracker's post-merge hook now falls back to `python3` or `python` when `uv` is not on PATH, and prints the command to run when it cannot fold the shards. Before, it failed in silence and the shards grew. (basicly-k1pxru4.2)

- A fresh `basicly install` now passes its own `catalog lint`. The rank-1 routing floor is required only where a repository declared a high-water mark, so a consumer that cannot edit the vendored skills is not refused. (basicly-xkvevbo)

## v0.15.1 - 2026-09-18

Delta: v0.15.0..v0.15.1

**The exclusion advice v0.15.0 fixed was fixed into silence, and a canary caught it within
hours of the tag.** The check asked whether a linter config contained the string
`.basicly/core` anywhere. A `per-file-ignores` entry, an `include` list or a comment naming
the path all answer yes, so a repository with no exclusion at all was told nothing. That is
worse than the over-eager message it replaced: an unactionable line is noise, a missing one
is a repository whose linter rewrites the managed core. The check now reads the exclusion
directive itself — ruff's `exclude` and `extend-exclude`, a pre-commit `exclude:` line, an
uncommented line in an ignore file.

`basicly install --dry-run` also named this release's own headline feature as broken. The
dry run writes nothing, so it never syncs the catalog, so it ran the `install_hook.py`
already on disk against the new engine's flags and reported *the post-merge hook was not
installed*. A real install syncs first and wires it. The hook step is now previewed with
the kit the sync would install. A false negative here is the expensive kind: the dry run
exists so a consumer can decide before anything writes, and this one argued against a
release that was fine.

Both were reported with controlled fixtures and a positive control on the previous version,
which is what separated *suppressed* from *unreachable*.

### Fixed

- The managed-core exclusion advice is back for a repo that needs it. v0.15.0 asked whether a linter config mentioned `.basicly/core` anywhere, so a `per-file-ignores` entry, an `include` list or a comment naming the path silenced it. It now reads the exclusion directive itself — ruff's `exclude`/`extend-exclude`, a pre-commit `exclude:` line, an ignore file's uncommented line. (basicly-ajqk150)

- `basicly install --dry-run` no longer reports the `post-merge` hook step as broken on an upgrade. The dry run writes nothing, so it never syncs the catalog, and it was running the kit already on disk against the new engine's flags. It now previews that step with the kit the sync would install. (basicly-v92kmjv)

## v0.15.0 - 2026-09-18

Delta: v0.14.2..v0.15.0

**A merge now folds the writer shard it brought in, and it did not.** A writer appends to
`pending-<branch>.jsonl` so two branches never edit one file, but every reader reads the
trunk log. Merging a branch therefore landed events that were invisible until the next
tracker write or loop landing folded them, and a quiet repository accumulated them. The
kit's own `post-merge` hook could not fix this for a repository with basicly installed:
its commit carries no record id, and `tracker-commit-msg`, written by the same install,
refuses it. So `basicly install` now wires the hook to `basicly tracker fold`, which is
the engine's existing fold, and that commit carries a record id taken from the shard's
own events. A tree carrying work in progress is left alone.

`basicly install --dry-run` answers the question an upgrade used to answer only by
happening: which of my paths does this write, and which of my own edits does it keep. It
names every path the run would create, overwrite or delete, and on a repository that
already has a core catalog it runs each projection's check verb, so it also names which
build steps would rewrite a projected file.

A patch release no longer costs a full tutorial re-record. Two transcript lines in the
first-loop tutorial named a version; they now name the tool, and `basicly release` re-pins
the tutorial with the rest of the docs. One sentence is left for a human to edit, and
`basicly release` now refuses that sentence in its preflight rather than rewriting the
version, the pins, the projections and the changelog and meeting the refusal at the
commit gate.

Walking the tutorial against this build, rather than editing the number to match it,
found three things the number would have hidden. `basicly install` now writes
`__pycache__/` to `.gitignore`, so the step that told you to add it yourself is gone.
The `catalog-lint` refusal gained a warning and a sentence, and its lines reordered.
And the page claimed the first commit in a fresh repo is refused for naming no bead id;
it is not — the gate passes while the ledger holds no records, and refuses from the
first record onward.

### Added

- `basicly install --dry-run` names every path the run would create, overwrite or delete, and every hand-edited core file it would keep, then writes nothing and exits 0. On a repository that already has a core catalog it runs each projection's check verb, so it also names which build steps would rewrite a projected file. (basicly-jgim0r0)

- `basicly install` wires a `post-merge` hook that folds the writer shard a merge brought in and commits it with a record id the commit-msg gate accepts. It resolves the engine at run time — a `basicly` on `PATH`, else the pinned `uvx` form — so a cache prune cannot break it. It folds only when the ledger is the sole uncommitted change. (basicly-z9s4iin)

### Changed

- The always-on rule on positive controls now says what a control must be built from — a failure you have seen, not an assumed one — and to check the denominator moved. A consumer followed the previous wording exactly and still got a false zero, because their control was valid input and never a violation. (basicly-3rl0qmi)

- A patch release no longer costs a tutorial re-record. The two transcript lines that named a version now name the tool alone, and `basicly release` re-pins `docs/tutorial/*.md` with the rest of the docs, so only the one sentence that makes a claim about the released version is left for a human to edit. (basicly-8y8rxv4)

### Fixed

- `basicly install` no longer advises excluding the managed core from a linter whose config already excludes it. It tested only whether the config file existed, never what it contained, so a repository that had taken the advice was told to take it again — in the same tail of the output where a re-pin of a tracked CI workflow is announced. (basicly-7407m52)

- `basicly release` now refuses a stale tutorial transcript in its preflight, where `--dry-run` shows it, instead of rewriting the version, the pins, the projections and the changelog and then meeting the refusal at the commit gate. (basicly-oror9os)

## v0.14.2 - 2026-09-18

Delta: v0.14.1..v0.14.2

**The markdown basicly generates now passes markdownlint's default rules, and it did not.**
A canary repository upgrading to v0.14.1 could not commit: 62 lint errors, every one of them
in markdown this project had written into it. The cause is that we had disabled the rule
here and never shipped the decision, so the failures were invisible on this side and
blocking on theirs.

Two defects sat under it. Three catalog sources wrote a padded table header and padded
cells over an unpadded delimiter row, which makes the rule read the whole table as
inconsistent. Two generators rendered an empty cell as two spaces where one is what the
rule accepts. Turning the rule back on found a third instance immediately, in a second
generator, which is the projected-output check doing what it was put there for.

`basicly install` also said it left nothing else to run while not wiring the tracker's
shard hook. The page now says which folding a bundled repository gets and when: the engine
folds at the seam that commits tracker state, with a record id the commit-message gate
accepts, which the hook cannot supply.

### Fixed

- The markdown basicly generates now passes markdownlint's default rules. Three catalog sources left a table's delimiter row unpadded under padded cells, and two generators wrote an empty cell as two spaces; both make MD060 read the table as inconsistent. This repository had disabled that rule for itself and never shipped the decision. (basicly-f0s5j7o)

- `docs/reference/kits.md` said `basicly install` brings all three kits with nothing else to run. It does not wire the tracker's `post-merge` shard hook, and does not need to — the engine folds shards itself at the seam that commits tracker state. The page now says which folding a bundled repository gets and when. (basicly-jmp6561)

## v0.14.1 - 2026-09-18

Delta: v0.14.0..v0.14.1

**Two install defects a canary repository found in v0.14.0, both on the bundled path.** A
repository that upgrades with `basicly install` now gets the `pending-*.jsonl -text
merge=union` rule as well as the trunk one. It got only the trunk rule, so the writer
shards v0.14.0 introduced had no union driver — and because a shard is named from
`.git/HEAD`, two clones sitting on the same branch mint the same shard path and their
appends meet in one file. The standalone kit installer already wrote both rules, so the two
install paths had diverged and the documentation described the one a bundled consumer does
not use. The measurement behind v0.14.0 used two *branches* and never covered the
same-branch case; the specification now states that bound rather than leaving the reader to
notice it.

**And `install` no longer rewrites a scaffolded CI workflow without leaving a copy.** The
default path re-pinned it in place with no backup while `--overwrite-scaffolds` wrote one
first, so the flag that sounds destructive was the safer of the two. Both paths now leave a
`.basicly-bak` sibling, and a run that re-pins nothing still writes nothing.

Neither defect was reachable from this repository's own gates: it carried the shard rule
only because it had been hand-edited in during development, so the rule looked present
everywhere and was absent for every consumer.

### Fixed

- `basicly install` writes the `pending-*.jsonl -text merge=union` rule as well as the trunk one. It wrote only the trunk rule, so a repository upgraded through the engine had no union driver on its writer shards — and two clones on the same branch mint the same shard path, which is the case that rule exists for. The standalone kit installer already wrote both. (basicly-cb61y44)

- `basicly install` now leaves a `.basicly-bak` copy before it re-pins a scaffolded CI workflow or `tasks.json`. The default path rewrote them in place with no backup while `--overwrite-scaffolds` kept one, so the flag that sounds destructive was the safer of the two. A run that re-pins nothing still writes no backup. (basicly-kfj94k8)

- Four test fixtures that replace the ledger to pin a known corpus cleared `events-*.jsonl` and not `pending-*.jsonl`, so a stray writer shard inflated a frozen board count. They now clear both. (basicly-opjh45z)

## v0.14.0 - 2026-09-18

Delta: v0.13.1..v0.14.0

**A work tracker a repository can install on its own, and a measured reason to.** The
ledger now shards per writer: each branch appends to its own file, so two branches touch no
shared path. That matters because of something we measured rather than assumed — GitHub
computes a pull request's mergeability **without reading the repository's
`.gitattributes`**, so the `merge=union` rule every append-only tracker leans on does not
stop a pull request being flagged. Two arms on a throwaway repository, identical attribute
on both: the shared log reported `CONFLICTING` while the *same history merged clean under a
local git*; one file per writer reported `MERGEABLE`. Same commits, same declared attribute,
opposite verdicts. Shards are folded back into the trunk automatically — by the engine at
the seam that commits tracker state, and by a `post-merge` hook for a repository that has
only the kit.

**A record now carries what an agent verifies and validates against.** Acceptance criteria
and requirements are typed fields rather than prose headings, and `dor` refuses a record
that cannot be checked. 170 records that had written their criteria as prose were migrated
verbatim. The requirements field was unwritable until this release — it was in neither flag
table — so the rule refuses only records minted under it, and older ones report the debt
without being blocked by it.

**A repository leaving another tracker can bring its backlog**, keeping ids, comments and
dependency edges, with a dry run that reports the same plan by the same code path. And a
human can see the work: one self-contained HTML page with the counts, the ready set, what is
blocked and what holds it, and a bounded dependency drawing — no server, no network.

**What this release does not claim.** Every validation of the standalone kit was run by its
author, from a built wheel into repositories with no engine present. That is the right
shape and it is not a consumer. Only Linux was exercised, against a stated matrix of three
platforms. `basicly-lddx5vr` holds that open.

### Added

- `basicly-tracker board DIR --out page.html` writes one self-contained HTML page a human can open offline: the counts, the ranked ready set, what is blocked and what holds it, a bounded dependency drawing, and every record with what it still owes. No script, no linked stylesheet, no network. (basicly-0tfqasd)

- The tracker kit carries the structure an agent verifies against: `create`, `child` and `update` take `--description`, `--acceptance` and `--requirements` and report what a record still owes, and `basicly-tracker dor DIR RECORD` exits non-zero on one that cannot be verified against. A `## Acceptance Criteria` or `## Requirements` section still counts. (basicly-b84ql8z)

- `basicly-tracker import DIR EXPORT` brings an existing backlog across, keeping ids, comments and dependency edges. `--dry-run` reports the same plan by the same code path and writes nothing, a re-run appends nothing, and a record the importer cannot name is refused and reported rather than dropped. The README previously claimed `init` did this; it never did. (basicly-i98ooyo)

- `basicly-tracker fsck DIR [--rebuild]` is a subcommand, so checking that the log is still the truth no longer requires knowing which file inside the vendored kit to run. (basicly-m30xqo2)

- `basicly-tracker init` now wires a `post-merge` hook that folds pending writer shards into the trunk log and commits them, so a consumer with no engine never has to remember `compact`. It runs only when the ledger is the sole uncommitted change, honours `core.hooksPath`, merges into an existing hook, and `uninstall` removes only its own block. (basicly-od132vs)

- The tracker ledger shards per writer: each branch appends to its own `pending-<writer>.jsonl` derived from `.git/HEAD`, so two branches touch no shared path and a forge has nothing to flag as conflicting. `basicly-tracker compact` folds a shard into the trunk log and unlinks it, `shards` reports what is outstanding, and `fsck` warns above 1000 shards and refuses above 10000. (basicly-v5zvsh1)

### Changed

- `dor` refuses a record for missing `requirements` only when the kit minted it under the rule; a record that predates the rule still reports the debt but is not blocked for it. All 341 open records here owed it and none could have carried it, because the write seam could not store that field until now. Trigger and acceptance criteria bind every open record either way. (basicly-5ytyenk)

- The tracker kit's definition-of-ready gate reads `acceptance_criteria` and `requirements` from the typed fields alone on an open record, as D-50 decided; a heading still reads on a closed record. The engine's write seam gained both flags on `create` and `--requirements` on `update`, which it could not write at all before. (basicly-77tjvmk)

- D-51 records that this repository is the distribution channel: `basicly` and every kit install from it with `uvx`, and nothing is published to a package index. (basicly-nulqucg)

- Two always-on rules from a session retro: a change under `.basicly/core/kit/` must name where a consumer with no engine gets the capability, and a design-document sentence naming a call the code does not make is a claim rather than a plan. (basicly-zsq6xkz)

### Fixed

- `kit-boundary` now enforces the half of the kit's contract that was prose: a kit module importing `subprocess`, `socket`, `urllib`, `http` or any other reaching module is refused, naming what it does instead. The rule lands green on the kit as it stands, with a planted import proving the refusal fires and an ordinary stdlib module proving it does not over-refuse. (basicly-26sup5m)

- The engine now folds every pending writer shard into the trunk log at the seam that commits tracker state, so a landing leaves no shard behind and nobody runs `compact` by hand. `SPEC.md` §4.0 claimed this in the commit that shipped sharding without wiring it. (basicly-62gd7je)

- Three readers of the ledger were blind to a writer's pending shard: the `tracker-commit-msg` gate refused a commit citing an id minted since the last compaction, `scrub_ledger` skipped a shard when rewriting machine paths out, and `basicly install` reported no tracker present. The hook's glob is now bound to both kit constants by a test. (basicly-zsq6xkz)

## v0.13.1 - 2026-09-12

Delta: v0.13.0..v0.13.1

A follow-up to v0.13.0. One skill that repositories asked for, and four corrections to
things that release got wrong.

**Prose written for a reader who does not share the writer's language.** The landing page
carried the construction "X, not Y" in five of its nine section titles, where the claim
leans on the thing it is not rather than on evidence. The new `plain-english` skill names
those constructions and asks for simplified technical English. It also separates the honest
use of that construction from the decorative one: "a lane claim is a lease, not an
assignment" removes a real misreading and stays. The skill ships with the catalog, so a
consumer receives it the way it receives every other skill.

**The readmes described a project that no longer exists.** The catalog readme called
fragments Markdown files, named `SKILL.md` as the skill source, and documented three
commands that exit 2. The root readme gave an install line for one kit out of three. Both
are rewritten, and every command they now claim was executed before it was written down.

**Two size measurements were reported in the wrong unit.** Codex enforces
`project_doc_max_bytes` in bytes, and the published table counted characters, so it
under-reported `AGENTS.md`. The table now states each target's own unit and carries the
line count beside it, which is the cap that actually binds.

**A fix inside a wheel needs a version to travel on.** The tier kit goes to 0.2.2, because
`uvx` caches by name and version and a corrected file at an unchanged version reaches
nobody.

### Added

- **A `plain-english` skill, and the landing page rewritten to obey it.** Five of nine section titles used the "X, not Y" construction, which props a claim on the thing it is not. The skill names the constructions to delete, and asks for ASD-STE100 simplified technical English so a reader does not need English as a first language. It ships to consumers with the catalog. (basicly-t6s4whq)

### Fixed

- The published page lists what the catalog projects, and now names output styles among them. The enumeration went out one short in v0.13.0, the release that added the type. (basicly-6zjswc1)

- **The always-on size table states each target's own unit.** It measured every surface in characters while the codex cap is in bytes, so it under-reported `AGENTS.md` against `project_doc_max_bytes`. It now carries the line count and the line cap too, which is the instrument that binds. (basicly-bychsfc)

- **The readmes match the code again.** The root readme now gives a copy-pasteable `uvx` line for each of the three kits, not just the tracker. `.basicly/README.md` had described an earlier project throughout — markdown fragment sources, `SKILL.md` catalog sources, three CLI verbs that no longer exist — and is rewritten against commands that were executed. (basicly-iy7hjvk)

- The tier kit goes to 0.2.2 so the corrected README in its wheel actually reaches a consumer. `uvx` caches by name and version, so a fix that ships inside a wheel without a version bump is undeliverable. (basicly-qzrw1o2)

## v0.13.0 - 2026-09-12

Delta: v0.12.2..v0.13.0

Two themes. Every kit now installs without basicly at all, and the guidance layer stopped
asserting things about itself and started measuring them.

**Three kits ship standalone over `uvx`, and each one now teaches an agent to use it.** A
standalone install used to leave working code that no agent knew to call: `init` writes the
kit's skill into `.claude/skills/` and `.agents/skills/`, and `--with-instructions`
places a short always-on block in a marked region that `uninstall`
removes byte for byte. The tracker install also writes the `merge=union` git attribute its
whole parallel-append promise rests on — and refuses if it cannot — which the integrated
`basicly install` had never done, making the bundled path the weaker of the two. The kits
also stopped writing a third copy of their skill into `.github/skills`: Copilot discovers
all three skill roots with no documented dedup, so the copy the catalog had already dropped
for that reason was still being written by every standalone install.

**Comments are gone from code, and a gate keeps them gone.** A new comments kit names every
prose comment and exits 1, or removes them while keeping the directives a tool actually
reads: `noqa`, `nosec`, `type: ignore`, shebangs, licence banners. It covers Python, JS/TS,
the C-like languages, C#, CSS, HTML, shell and SQL, and declines config and Markdown. Every
strip is proved by re-parse, idempotence and literal preservation.

**The always-on size caps were guesses, and now they are measurements.** Two of the three
had no vendor basis at all and all three counted the wrong unit — Codex enforces
`project_doc_max_bytes` in bytes, not characters. A new harness dispatches a throwaway
session holding one instruction file and scores how much of it comes back: 95% at 152
lines, 92% at 266, 82% at 700, 79% at 1667, against 5% with no file at all. The first half
of a file survives at roughly 90% whatever its length; only the tail is lost. The caps are
now set inside that flat zone, they refuse instead of warning, and `basicly retention` will
tell a session whether its instruction file is in context at all.

**Guidance is held to the standard it asks for.** Every prohibition in the always-on files
now carries the reason it exists, paid for by compression rather than by growth — the
projection is three characters smaller than before. `catalog lint` enforces the
one-emphasis-marker budget the authoring skill has always stated. Output styles became a
catalog content type instead of a hand-edited file. Two `PreToolUse` guards landed with
their false-positive rates measured over the recorded corpus: 4 true positives in 17358
calls for an unquoted command head, 92 traps in 2977 for a ripgrep flag cluster that
swallows `-r`'s value.

**Model anchors moved where the vendors moved.** `claude-fable-5` is legacy, `kimi-k2.5` is
gone, and OpenAI publishes a genuine fourth class, so maximum resolves to `gpt-6-astra` and
OpenAI's tier collapse is removed. The tier kit ships the new map.

### Added

- **`rg-replace-guard` refuses a ripgrep flag cluster that swallows `-r`'s value.** `-r` is `--replace`, so `rg -rn <pat>` searches with replacement `n`: the pattern is substituted in every printed line, the line numbers vanish, and the output still reads as a real finding. Measured over 2977 recorded `rg` calls: 92 traps, 6 deliberate `-r`, all six as their own token. (basicly-0m5hn5w)

- `basicly catalog lint` now counts emphasis markers per composed projection and per skill, and refuses a second one by name. A marker inside a code span or a fenced block does not count. (basicly-1zo13gk)

- **`bare-var-guard` refuses a command prefix held in an unquoted variable.** zsh does not word-split an expansion, so `W="uv run x --"; $W a b` seeks one command named `uv run x --` and exits 127 while the chain runs on. Measured over 17358 recorded calls: 4 true positives, 0 false ones. A quoted `"$VAR"` head is deliberate and never fires. (basicly-gmdvdwo)

- `.scripts/retention_eval.py` measures how much of an always-on instruction file a model actually retains, reporting the rate, the curve by position in the file, and each unretained rule beside the closest line in the response. It derives the rules from the file, so there is no anchor inventory to drift. (basicly-j17pqa9)

- **A comments kit that refuses prose in code.** `check` names every prose comment and exits 1; `fix` removes them and keeps the directives a tool reads (`noqa`, `nosec`, `type: ignore`, shebangs, licence banners). Covers Python, JS/TS, C-like, C#, CSS, HTML, shell and SQL; declines config and Markdown. Every strip is proved by re-parse, idempotence and literal preservation. (basicly-phglc2x)

- **Each kit installs on its own, with no basicly.** `uvx --from git+…#subdirectory=packages/basicly-tracker basicly-tracker init` vendors the kit into `.basicly/kit/<name>`, so plain `python3` runs it afterwards; `uninstall` removes exactly what it wrote. The tracker install also writes the `merge=union` attribute its parallel-append promise rests on, and refuses if it cannot. (basicly-ssbkq5c)

- `basicly retention` scores a recall answer against an always-on instruction file and reports whether that file is in the session's context, with bands set from a measured 95%-with-file against 5%-without separation. The `retention-probe` skill is the runbook. It answers presence, never adherence. (basicly-wdg7hia)

- **Each kit now ships the skill and the instruction that make an agent use it.** A standalone install used to leave working code no agent knew to call. `init` now writes the kit's skill into `.claude/skills/` and `.agents/skills/`, and `--with-instructions` places a short always-on block in a marked region that `uninstall` removes byte for byte. (basicly-witw3qh)

- Output styles are now a catalog content type: author `.basicly/core/output-styles/<slug>/style.yaml`, project it with `basicly styles-build`, and the new `projection-styles` gate refuses a hand edit. `basicly install` delivers it, so a consumer gets the style the way it gets skills. (basicly-yhhmoqq)

### Changed

- Dropped the always-on line telling the agent to re-read the instruction file after a context reset. The host already re-injects it after compaction, so the instruction asked for something that had already happened. (basicly-1t1d7dr)

- The `core-rules`, `quality-gate`, `self-improvement-retro` and `decision-protocol` always-on fragments now give a reason for each rule they state, at three characters less than before. (basicly-dxefpz1)

- **The prose ratchets are named as a two-second local check.** `python-guidelines` now gives `.scripts/check_comment_density.py` and `.scripts/check_module_size.py` as the way to measure while writing, instead of waiting about four minutes for the same refusal to arrive from a full `pytest` run. Neither reads an argument; both sweep the tree. (basicly-eocuw9y)

- Every prohibition in the `secure-coding` always-on fragment now states the reason it exists, so the rule generalises past the case it names. (basicly-fpbb211)

- The always-on size caps are now blocking (`always-on-size`), the codex cap counts bytes because that is what `project_doc_max_bytes` enforces, and every cap is set from a measured retention curve rather than a guess. (basicly-mzrku76)

- The `tired-engineer` output style asks for a status report on an observable condition instead of after every third tool call, which a model cannot count. (basicly-pj8fbyn)

- **A coverage claim must name the list the code iterates.** The `quality-gate` guidance now says that the generality of a mechanism is no evidence about membership — a path-agnostic guard says nothing about which paths it is handed. Filed after a guarantee was claimed for a file that was never in the projected output at all. (basicly-s8ao2fj)

### Fixed

- **The security scan now reads the four Python files the kits ship.** `kit_installer.py` and the three shims are force-included into every wheel and run file operations in a consumer's repo, and bandit had never scanned `packages/`. The coverage sweep could not notice, because it derived its population from a list that named only two roots. (basicly-49jp9r3)

- Documented the output-style content type in the architecture reference and added `styles-check` to both how-to guides, which had shipped listing five projection checks where there are now six. (basicly-4cy3b8t)

- **`basicly install` now writes the ledger's union-merge attribute.** Without it two branches that each append an event conflict, which is the failure the append-only tracker exists to remove — and only the standalone installer wrote it, so the integrated path was the weaker one. The glob is read off the kit's own `events.LOG_GLOB`, and an install that cannot write it refuses. (basicly-55iggkk)

- **Three model anchors named models the vendors have moved past.** `claude-fable-5` is legacy, `kimi-k2.5` is gone, and OpenAI now publishes a genuine fourth class, so maximum resolves to `gpt-6-astra` and OpenAI's collapse is removed. Google's Pro tier is recorded as unavailable on Copilot, which now serves only the flash line. The tier kit ships the new map. (basicly-b63vxdk)

- **A board-serve test no longer fails on the clock.** It compared two record pages fetched a moment apart byte for byte, so one clock-derived digit made the two spellings of the route look like different pages. It now asserts the routing property directly and compares the pages with digit runs normalised. Cost a round on 2026-09-11 and a refused push on 2026-09-12. (basicly-gssz1qa)

- **A standalone kit install no longer writes a third skill copy.** Copilot discovers `.github/skills`, `.claude/skills` and `.agents/skills` with no documented dedup, so the third was found a third time — the defect the catalog dropped and the kit installer kept. `init` writes two roots and removes a stale third when it is byte-for-byte ours. Kits at 0.2.1. (basicly-hzkl3am)

- **An upgrade moves the version pin in the files it scaffolded.** Those are written once and then yours, so an upgrade left the five `@vX.Y.Z` pins in `basicly-gates.yml` at the old tag: CI ran the old engine against the new catalog and the skew guard refused four of five steps. Only the pin moves. (basicly-jdpzlwj)

- **A standalone kit install refuses where basicly already manages that kit.** Two copies at `.basicly/core/kit/<name>` and `.basicly/kit/<name>` could drift with nothing reconciling them, and a hook wired against one would keep running it after the other was updated. The refusal names both paths; `status` reports the managed copy as the one in use. (basicly-lr9vrj2)

- **A basicly consumer now gets the comment-ban skill, not just the rule.** The catalog ships `no-comments`, generated from the kit's own guidance so the standalone and integrated consumers are told the same thing, with a test that fails if the two drift. (basicly-oujmj4h)

- Retired `recall_eval.py` and its hand-maintained `recall_rules.toml`, which had rotted to 9 anchorless rules and 11 stale text guards and failed on a clean tree. The replacement derives its rule set from the instruction file itself. (basicly-s241kn7)

## v0.12.2 - 2026-09-11

Delta: v0.12.1..v0.12.2

Two repositories finished installing v0.12.1 and one of them completed a 702-record
migration; everything here is what that turned up. The theme is the same as v0.12.1's and
narrower: a consumer's own tooling and ours now stay out of each other's way, and three
refusals that gave a consumer nothing to act on now name the constraint and the fix.

**We stop writing into a consumer's repo without saying so.** Every projected hook entry
ran `uv run python`, and `uv run` treats any directory holding a `pyproject.toml` as a uv
project — so a consumer on pip and `pip-compile` got a 52-byte `uv.lock` at their root that
no install output named, and a hook then failed on the file that had appeared mid-run
(basicly-nu3z2md). Install now also names, without editing anything, what it noticed: the
exclusion line for a detected pre-commit, ruff, prettier or eslint config, the exclusion
for a detected secret scanner — every imported record carries a sha256 provenance digest
and every scanner flags 64-character hex — and a root `CLAUDE.md` now sitting beside the
projected `.claude/CLAUDE.md`, which Claude Code loads as well (basicly-8cd7wo5).

**`check` stops reporting a rewritten catalog as up to date.** A consumer's own formatters
reached into `.basicly/core/**` and rewrote 75 of our files; `check` printed a stderr note,
an "up to date" headline and an exit code of 0, so the rewrite was committed. Core drift
now refuses (basicly-8cd7wo5).

**Three refusals that were dead ends.** A 702-record import refused every record and
answered with 702 quoted ids naming no constraint: it now states the rule once, the source
prefix it found, that a hyphenated prefix is not importable, and five examples — and the
dry run emits the `[tracker] prefix` advice that only the real run did (basicly-iehbmvu).
The rank-1 floor advice printed a percentage the validator refuses, and now says it wants a
fraction (basicly-r0dovjf).

**A gate this repo runs was being deleted by our own build.** Any local hook whose entry
names the catalog hooks directory is claimed as ours and pruned, and `hooks-check` stayed
green on a config `build` would change — so `markdownlint` disappeared on every
`hooks-build` and nothing said so. It is a declared spec now, gated to `node`, and where
node or the linter is absent it skips with one actionable line instead of blocking the
commit (basicly-vdlio8i).

### Fixed

- **`check` refuses a managed core your own formatter rewrote.** It printed a stderr note under an "up to date" headline and exited 0, so a consumer whose formatters rewrote 75 vendored files committed the rewrite. Install now also names the exclusion for a detected linter or secret scanner, and says when a root `CLAUDE.md` sits beside the projected one. (basicly-8cd7wo5)

- **An import refusal names its cause once instead of quoting every id.** A 702-record export refused every record and answered with 702 quoted ids and no constraint. It now states the rule, the source prefix it found, that a hyphenated prefix is not importable, and five examples. The dry run also emits the `[tracker] prefix` advice, which only the real run did. (basicly-iehbmvu)

- **The projected hooks stop writing a `uv.lock` into your repo root.** Every hook entry ran `uv run python`, and `uv run` treats any directory with a `pyproject.toml` as a uv project — so a consumer on pip got a 52-byte lock file no output named, and a hook then failed on the file that appeared mid-run. (basicly-nu3z2md)

- **The rank-1 floor advice says which unit it wants.** It printed "below the measured baseline (currently 89.1%)" and the validator refuses 89.1. It now adds: a fraction between 0 and 1, write 0.87. (basicly-r0dovjf)

- **`hooks-build` no longer deletes the `markdownlint` hook.** Any local hook whose entry names the catalog hooks directory is treated as ours and pruned, and `hooks-check` stayed green on a config `build` would change. It is now a declared spec, gated to `node`, and skips with one actionable line where node or the linter is absent rather than blocking the commit. (basicly-vdlio8i)

## v0.12.1 - 2026-09-11

Delta: v0.12.0..v0.12.1

Everything here came from two repositories installing v0.12.0 and reporting what broke, so
this release is the consumer path and nothing else. The migration from the old tracker now
completes with documented commands only, a first install stops destroying files it has never
seen, and three refusals that used to be dead ends now name the fix. It also carries the two
fixes that missed the v0.12.0 tag, one of which made every commit fail right after install.

**The beads migration completes without a repair step.** The importer carried the export's
`source_repo_path` and `created_by` straight into the ledger, so a real 50-record migration
landed 49 records and then `tracker-path-scan` refused the commit with 93 findings. The
importer now passes the redactor every other engine write already passed
(basicly-npiudkl). For a ledger imported before that fix the repair is
`basicly tracker scrub`, a first-class verb: the hook used to print a `python -c` that
imported a module deleted long ago, and one consumer's sandbox would not run an in-place
rewrite from a raw interpreter at all (basicly-9fagxpm). The import report also names the id
prefix it brought in when the repository declares none — the runbook's last step retires the
source tracker, whose config holds the only other copy of that string (basicly-mticqi7). And
`--dry-run` exits with the code the real run gives, so a scripted preflight stops passing
what the run refuses (basicly-1yychkj).

**A first install stops destroying a file it has never seen.** With no manifest entry, build
could not tell its own stale projection from 273 hand-written lines of
`.github/copilot-instructions.md`, and replaced them with no warning and no way back. The
previous bytes now go to `<path>.basicly-bak` first — for `AGENTS.md`, `CLAUDE.md` and
`copilot-instructions.md` alike — and a repeat run writes no second copy (basicly-nv5qfl6).
Those copies, and the ledger's two derived folds, are now covered by the `.gitignore` entries
install scaffolds; before this an upgrade left untracked files behind, and
`git add .basicly/ledger` after an import committed a fold the event log exists to replace
(basicly-lpis2cb).

**Two refusals stop being dead ends.** The shipped JSON schema accepts any string in
`applies_to`, so a consumer authored six routing words, passed validation, committed, and met
the refusal only inside `build`. The schema now states the constraint and the error names the
registered targets and points at `tags` (basicly-a7g9sre). The `release-process` skill, which
projects into every repo that installs the catalog and opens with "never hand-run the steps
it performs", now opens instead with the check that says whether this repo uses
`basicly release` at all (basicly-v9xc1zm).

**Two fixes that missed the v0.12.0 tag.** Upgrading from 0.5.1 left a retired managed hook
wired to a deleted script, so every commit failed right after install printed "repo
converged" (basicly-qdxxy0i). And the board build-time cap was calibrated on a developer
machine at 103.8ms while `ubuntu-latest` measures 0.578s, which is what stopped the v0.12.0
release workflow reaching its publish step (basicly-p6iltkx).

### Added

- **`basicly tracker scrub` is a first-class verb.** The repair for a ledger carrying machine paths or a username had no reachable surface: the gate printed a `python -c` importing `basicly.br`, deleted long ago, and one consumer's sandbox refused a raw in-place rewrite. The verb rewrites the ledger and prints the count. (basicly-9fagxpm)

- **An import names the id prefix it brings in when the repo declares none.** The source ids survive the import, but the declaration that mints the next root record does not — and the migration runbook's last step retires the source tracker, whose config holds the only other copy of the string. The import report now states the prefix and the line to add. (basicly-mticqi7)

### Changed

- **The `release-process` skill states the precondition it assumes.** It projects into every repo that installs the catalog, including one that releases its own way, and opened with "never hand-run the steps it performs". It now opens with the check. (basicly-v9xc1zm)

### Fixed

- **`tracker import --dry-run` exits with the code the real run gives.** It reported a refusal and still exited 0, so a scripted preflight passed and the run behind it failed. (basicly-1yychkj)

- **A refused `applies_to` value now names the registered targets and the field that wanted it.** The shipped schema accepts any string there, so a consumer authored six routing words, passed validation, and met the refusal only inside `build`. The error now points at `tags`. (basicly-a7g9sre)

- **`install` ignores every file basicly generates, not just the config overlay.** Nothing covered the `*.basicly-bak` copies an overwrite keeps or the ledger's derived folds, so an upgrade left untracked files behind and `git add .basicly/ledger` committed a fold. (basicly-lpis2cb)

- **A beads import no longer writes ledger state its own commit gate refuses.** The importer carried the export's `source_repo_path` and `created_by` in verbatim, so a 50-record migration landed 49 and then `tracker-path-scan` blocked the commit with 93 findings. (basicly-npiudkl)

- **`basicly install` no longer destroys a hand-authored instructions file.** With no manifest entry a first build could not tell its own output from 273 hand-written lines, and replaced them silently. The previous bytes now go to `<path>.basicly-bak` first. (basicly-nv5qfl6)

- **The board build's time cap is sized to a CI runner rather than a developer machine.** It asserted a 0.5s median taken from 103.8ms measured locally, while `ubuntu-latest` measures 0.578s and had never been sampled — so the bound sat below a runner's floor and failed a release cut with no regression behind it. One bound now covers both sampled runners. (basicly-p6iltkx)

- **install now removes a managed hook the catalog retired.** Upgrading from 0.5.1 left `beads-commit-msg-script` wired to a script this release deleted, so every commit failed with `No such file or directory` right after install printed "repo converged". The strip matched only current ids, and a stale hook was no rewrite reason at all. Your own local hooks are untouched. (basicly-qdxxy0i)

## v0.12.0 - 2026-09-10

Delta: v0.11.0..v0.12.0

The board stops being a wall of counts and becomes the surface an operator works from: every
id links to the record it names, three new pages answer what the wall could not, and the
controls that were only reachable as typed commands are drawn where the work is. The token
grant stops refusing work and only measures it. And a repository vendored at v0.5.1 - whose
every commit was blocked and whose CI was red with no commit of its own - reported nine
defects in the consumer path; every one is answered here, so a vendored catalog is gated by
the version that produced it and never by whatever `main` holds that morning.

**A consumer repository is gated by the version it vendored.** `basicly install` wrote ten
`uvx --from ...@main` call sites - five CI steps in `basicly-gates.yml`, five VS Code tasks -
and the `catalog-lint` hook resolved the same way, so whatever `main` held that morning
decided whether a pinned consumer's commits passed. Every scaffolded line now carries the
version that wrote it, and the hook reads `basicly_version` from
`.basicly/state/install.json` (basicly-mbxnddm). `catalog lint` also stops hiding its own
migration message: its advisory pass loads every skill and raised on a source the schema
refuses before the violation list was computed, so a catalog authored before the `invocation`
axis failed with one bare `missing required field` naming a single file. On a real v0.5.1
catalog the per-file migration goes from 0 messages to 31 (basicly-mwbekc7). A pin to a
version whose tag was never pushed is advisory rather than a hard refusal, because that is
no engine to lint with rather than a catalog defect (basicly-h49abre).

**`basicly check` stops reporting another version's output as your drift.** It named the
version skew in a `Note:`, then compared this engine's templates against the installed
version's files and printed `Run basicly build` - which fixes it under neither version, while
the hash list underneath read as the consumer's own drift. It now refuses at once, names both
versions and says `basicly install`; the manifest row carries two real digests instead of the
same literal twice (basicly-q2ohrhv).

**A commit that touches no catalog file no longer runs the catalog gate.** `catalog-lint` was
`always_run`, so one validation bug in it blocked a commit changing a template, two docs and a
test. A managed hook can now declare a `files` scope, and this one covers the core catalog, the
overlay and `basicly.toml` (basicly-f73ba05).

**`basicly tracker import` migrates another tracker's export into the ledger.** The kit has
carried a tested importer with no command, so the only supported path was writing Python
against a kit module - which is why two consumers read the migration path as gone and planned
to re-file live work by hand. Source ids are preserved, so a commit message naming an old id
still resolves. It is an upsert and never a sync, absence is never a deletion, a refused id is
named rather than renumbered, and a re-run is a replay (basicly-fva0cvm). `basicly install
--overwrite-scaffolds` replaces scaffolded files on a deliberate reinstall, keeping each
previous copy as a `.basicly-bak` sibling (basicly-qhjmtqu).

**`basicly release` can cut a release again.** The `tutorial-versions` assertion compares the
tutorial against the newest changelog heading, which only the release commit moves, so a
re-recorded page was refused before the cut and missing during it - unsatisfiable in both
directions since the gate landed after v0.11.0. The cut now carries the re-recording
(basicly-o13lxly).

**The board opens a record, a backlog, and the loop.** Every id links to a page carrying that
record's status, phase, worktree, checkpoints, rework, parents, children, blockers and
dependents (basicly-62h3x9), description rendered as markdown (basicly-lc2bd3v.2). `/backlog`
lists every open record grouped under the feature that owns it rather than a capped sample
(basicly-lc2bd3v.4); `/loop` draws one column per phase naming the records inside it
(basicly-lc2bd3v.6). A record is named by its title with the id as the address, and a gate
keeps it that way (basicly-lc2bd3v.8).

**Its controls do the work.** A ready record owing nothing to the Definition of Ready carries a
`start it` button that dispatches the lane (basicly-fiow1sr, basicly-lc2bd3v.9); a row can be
parked and a deferred record resumed (basicly-arxhshr); a running lane stopped with only the
reason left to type (basicly-x1h1dl5); a pending checkpoint draws a form already filled with
the id and the checkpoint name (basicly-ua9o5g, basicly-3qstvw).

**Its largest region is a drawn diagram of the factory loop** - six stations between an intake
hopper and a done sink, the artifact each transition produces, the three human checkpoints and
a dot per running lane, as inline SVG that fetches nothing (basicly-6c97zx, basicly-ubwp49).
Bootstrap 5.3.8 and seven icons are vendored with their licences, so a page still opens from
disk with no network (basicly-lywzp71, basicly-e1c4pct).

**Every board count now says which population it covers.** Fourteen fixes, each a figure that
was true of a set the reader was not looking at - the whole backlog binned by phase and called
the running pass, three counts of one for three populations, a 46-minute-old gate verdict drawn
as current, a `done` sink painted over by its own station box (basicly-a68ggd, basicly-5jkxqk, basicly-2no50w,
basicly-tyobdb, basicly-tfelrt, basicly-ncday7, basicly-kqh9dj8, basicly-1bsfx3,
basicly-k6tpep.4, basicly-k6tpep.6, basicly-qwqd35, basicly-w6vbw61, basicly-u6eeag,
basicly-lc2bd3v.4). Three lines nobody could act on are gone (basicly-m8cdnv1,
basicly-a8jy77), and the footer answers whether the next work is parallel or a queue
(basicly-pck9fx).

**A token grant measures spend and no longer stops work.** Passing the budget once refused
checkpoint approval, proposal origination, interactive and repair dispatch, delegated
decisions, releases, and any pass whose forecast exceeded the remainder; each now reports the
figure and continues (basicly-vrgi1jk, basicly-igqm86l). `[runner] lane_token_ceiling` bounds
one dispatch on its own reported tokens instead, off unless set. Spend moves into the committed
ledger as a typed `dispatch` event, so a clone reports the same figure as the machine that ran
it rather than `unknown` (basicly-0eexh5, basicly-7hebuh).

**A long round survives a closing terminal.** `loop supervise --detach` and `loop run <id>
--detach` start in their own session, print the pid and a log path and return at once
(basicly-uhrji9, basicly-zq9i2m.6).

**The loop reports failure honestly.** A provider usage limit holds a lane for a human instead
of burning its rework budget on 70 re-dispatches (basicly-jr0l.10); a failing check's output is
captured rather than only streamed (basicly-zlqn7e); a refused engine commit is named by the
check that failed (basicly-85cadb); the spend-accuracy gate stops scoring an unfinished lane
(basicly-m4hrqr); `loop preflight` forecasts from the candidates' own scopes (basicly-apox1y).
`runner_timeout` rises to 7200s on 50 measured dispatches (basicly-hnnmk9), and each landing
records a per-stage wall clock (basicly-tjhjmk).

**The ledger is the only store of planned work.** The plan and requirements folders
(basicly-jebd22), the architecture backlog (basicly-48mzx2) and five research documents
(basicly-e2mz.46) are deleted, their open entries filed as records. A record needs a stated
trigger in the job-story voice before it can be built (basicly-q1ve1fn), and every unshipped
status row and architecture target names its record or the decision not to build it
(basicly-r8civ7, basicly-yiijq0).

**Also.** A `sessionstart` hook puts the ledger's orientation in the agent's context before the
first turn, for Claude Code and Copilot (basicly-yru8eu); a `headroom-guard` hook reports a
module's remaining size room before an edit (basicly-zq9i2m.4); `skills-build` and
`skills-check` cover every default skills root with no flag (basicly-jt0dgi); the tracker kit's
event log declares `merge=union` (basicly-aabirfj); two edge events for one relation fold to one
row (basicly-vkh0.52); and the install docs name all three ways to reach the verb
(basicly-rv7q88, basicly-7owkkz).

**Upgrading a catalog vendored before v0.9.0.** `invocation` has been required on every skill
source since v0.9.0 and stays required. Add `invocation: model` to each `skill.yaml` to
preserve the behaviour of an entry that already carries a description, or `invocation: user`
for one only a human types, which must then carry no description. `catalog lint` names every
file that needs it in one run. The engine also requires `markdown-it-py`, `jsonschema`, `rich`
and `ruamel.yaml` beyond `jinja2` and `pyyaml`, and `beads-commit-msg.py` is now
`tracker-commit-msg.py` - scaffolded files are never overwritten, so a consumer calling the old
name from `.pre-commit-config.yaml` or `basicly-gates.yml` repairs those two by hand.

### Added

- **A completed dispatch now records its spend in the committed ledger**, as a typed
  `dispatch` event whose `spend_micros` the fold sums into the record's totals. Spend used
  to live only in the self-ignored `.basicly/usage/run-records.json`, so a clone read every
  grant as `spend unknown`. Measured tokens only, deduplicated by content digest
  (basicly-0eexh5).

- **The board opens one record.** Every id the wall prints links to a page for it: status,
  priority, phase, worktree, branch, checkpoints, rework, its parent and children, open blockers
  and dependents, the running lane, and the next command when no lane holds it. `board --out`
  writes a page per record; `board serve` answers `/record/<id>` (basicly-62h3x9).

- A record can be parked and brought back from the board. Every ready row carries a `park it` control that runs `basicly tracker write -- update <id> --status deferred`, and a new `parked` strip names the deferred records the page previously reported only as a count, each with a `resume it` control beside it. The board still cannot create or reopen a record. (basicly-arxhshr)

- **A ready record can be started from the board.** Every ready row nothing holds carries a
  `start it` button that runs `basicly loop run <id> --detach` with the record's work type and
  grant root, so the lane starts instead of stopping at intake. The button's argv and the line
  the record page prints come from one builder (basicly-fiow1sr).

- **`basicly tracker import` migrates another tracker's export into the ledger.** The kit has carried a tested importer with no command, so the only path was writing Python against a kit module. **Source ids are preserved**, so a commit message naming an old id still resolves. It is an upsert never a sync, absence is never a deletion, and a re-run is a replay. (basicly-fva0cvm)

- **A record page shows what the record says.** Its description renders as markdown, so the
  headings, tables and lists a Definition of Ready requires read as themselves, and the tree,
  blocked-by and blocking sections name each record by title with the id as the link. A body is
  fetched beside the snapshot, never inside it - 304 of them is a document nobody can serve
  (basicly-lc2bd3v.2).

- **A backlog page listing every record, not a capped sample.** `/backlog` beside the wall, and
  `backlog.html` beside a `--out` board, groups all 304 open records under the feature that owns
  them, names the unparented ones, prints what each waits on, and reports "not ready" and "waits
  on a named blocker" as two figures because they are two populations (basicly-lc2bd3v.4).

- **The loop is a page of phase columns naming their records.** `/loop` beside the wall, and
  `loop.html` beside a `--out` board, draws one column per phase in the loop's own order. Each
  card leads with the record's title, carries its id, priority and type, says when a worktree
  is inside it, and is the link to that record's page (basicly-lc2bd3v.6).

- **The board says whether the next work is parallel or a queue.** It carried `DEP EDGES 846`
  beside `BLOCKED 56` and settled nothing. The footer now reads the blocking edges it already
  had: how many records need nothing against how many wait, which record unblocks the most,
  and the longest chain (basicly-pck9fx).

- **A record now needs a stated trigger before it can be built**, in the job story voice
  (`When <situation>, I want to <motivation>, so I can <outcome>.`) or the user story
  voice. A persona is never required, and every work type owes a trigger. Acceptance
  criteria are read for content, so a bare heading no longer passes (basicly-q1ve1fn).

- **`basicly install --overwrite-scaffolds` replaces scaffolded files on a deliberate reinstall.** Written-once-then-yours is right for an upgrade and wrong from scratch: a consumer who wiped `.basicly/` kept scaffolds calling a renamed hook. Each previous copy is kept as a `.basicly-bak` sibling. (basicly-qhjmtqu)

- Each landing now records a per-stage wall clock — preflight, tracker-commit, rebase, regenerate, verify, probe, merge — to `.basicly/usage/landing-timings.json`, with the residual against the landing's own clock named rather than assumed, the verify stage's slowest checks beside it, and the totals on a merged landing's report line. (basicly-tjhjmk)

- **`basicly loop supervise --detach` starts the supervisor in its own session.** It prints the
  pid and a log path and returns at once, so a closing terminal - or an agent tool killing its
  background job's process group at its ceiling - no longer takes a 20-to-40-minute round and
  its lanes with it. Replaces a per-platform shell incantation (basicly-uhrji9).

- A running lane can be stopped from the board. Each lane card carries a `stop this lane` control that runs `basicly loop kill <id> --reason=<why>`, prefilled with that lane's own id and asking only for the reason. The verb was already in the action table and had no surface: it was reachable only when an unrelated ask happened to prefill it. (basicly-x1h1dl5)

- **A session-start hook puts the ledger's orientation in the agent's context.** A new
  `sessionstart` stage projects to Claude Code's `SessionStart` and Copilot's `sessionStart`,
  running `basicly session start` before the first turn - plain text for Claude, an
  `additionalContext` object for Copilot. Bounded at 10s, silent with no tracker, never a
  gate (basicly-yru8eu).

- A `headroom-guard` PreToolUse hook reports a Python module's remaining `module-size` and `comment-density` room before an agent edits it, so a change is sized before it is written rather than after a gate refuses. Silent on modules with room; never blocks. (basicly-zq9i2m.4)

- `basicly loop run <id> --detach` starts the phase boundary in its own session, prints the child pid and its log path, and returns at once, so a closing terminal or an agent tool's background-job ceiling cannot take the run with it. `--confirm` is refused beside `--detach`, because a one-time code answers a challenge only an operator who is watching can answer. (basicly-zq9i2m.6)

### Changed

- **The board's largest region is a drawn diagram of the factory loop, not a histogram.**
  Six stations between an `intake` hopper and a `done` sink, the artifact each transition
  produces, the three human checkpoints, the merge carrying the landing verdict, and a dot
  per running lane. Inline SVG, so the page still fetches nothing (basicly-6c97zx).

- **A grant's spend is now read from the committed ledger as well as the local run-record
  file**, so a clone reports the same `spent` as the machine that ran the dispatches instead
  of `unknown`. Each store's own figure is printed where the two differ. The D3 ceiling is
  unchanged and still meters the local file (basicly-7hebuh).

- **The board's freshness corner states two facts, not four.** The age leads with a mark and the
  figure; the absolute stamp sits beneath it; the staleness bound appears only once crossed, and
  the producer and its version moved to the cell's title (basicly-a8jy77).

- The board's marks are now inline bootstrap-icons paths: a person on each human checkpoint, an hourglass where a person blocks a station, an arrow between chained records, and a state mark on the watch band. Seven icons are vendored under the board templates with their licence, so the page still opens from disk with no network and references no font, stylesheet or sprite URL. (basicly-e1c4pct)

- **`runner.runner_timeout` is raised from 3600s to 7200s.** `basicly usage tuning` advises
  7202s over 50 measured dispatches, and one lane streamed events for the whole 3600s before
  the clock killed it with an empty worktree - the failure that took the bound 1800 to 3600
  once already. `quiet_after` and the spend ceiling still bind first (basicly-hnnmk9).

- The spend ceiling no longer stops work anywhere. Five refusals survived the first sweep, including the one that killed a running dispatch when the grant ran out. In its place `[runner] lane_token_ceiling` bounds one dispatch on its own reported tokens, read off its own event stream, off unless set. (basicly-igqm86l)

- **`basicly skills-build` and `skills-check` now cover every default skills root with no
  flag.** A bare run writes and checks both `.claude/skills` and `.agents/skills`, and the
  check names the roots it inspected. `--root` still narrows to one; `--all-default-roots` is
  accepted as a no-op with a deprecation note (basicly-jt0dgi).

- **A record the board names is named by its title, and a gate keeps it that way.** The parked
  strip, the queue's unblocks-most list and the events ticker printed bare ids; all three now
  draw the title with the id as the address. `tests/test_board_titles.py` renders the wall and
  fails naming the region, so a sixth site cannot be added silently (basicly-lc2bd3v.8).

- The board vendors bootstrap 5.3.8 from npm, with licence and provenance beside it, and every page links it by a relative path: no CDN, nothing fetched at runtime. Buttons are bootstrap `.btn` in one board variant with a focus ring and a disabled state; framed regions, lane cards and loop columns are bootstrap cards; tables are bootstrap tables. The palette stays basicly's, in one shared theme. (basicly-lywzp71)

- The board's header and footer drop three lines nobody could act on: the lifetime token totals, whose `in` figure was 98% cache reads and read as fresh input; the bare dependency-edge count, which `the queue` already draws as a shape; and the producer's own process age, which is now a fault detail rather than a permanent line. The two spend figures that remain say which window they cover. (basicly-m8cdnv1)

- **Every unshipped status row names an open ledger record, and the view shows it.** A row
  that promises work without a record, or names a closed one, fails `docs-claims`; a deferred
  row must say why. Four rows the tree already held (the board's snapshot, page and live modes,
  the code-citations check) now read shipped with the command that proves each (basicly-r8civ7).

- **The install docs name all three ways to reach the verb.** README, both install how-tos,
  the tutorial and the site now say `uvx --from ...` is one of three ways to run the same
  `basicly install` — alongside `uv run basicly install` and a bare `basicly install` once
  the executable is on `PATH`, which install itself never puts there (basicly-rv7q88).

- **A checkpoint waiting on a person is now actionable from the board.** The pending ask draws
  in its own region with the exact `basicly` command and a form already filled with the id
  and the checkpoint name — only the one-time code is left to type. The three blank forms it
  replaces were appended past a fold that never scrolls (basicly-ua9o5g).

- The board's loop diagram is one row of eight nodes rather than two folded rows, so it fills the width it is given instead of letterboxing inside it. A station label now renders at 17.8px at 1440 and 23.8px at 1920, at or above the `next up` rows below it. The backlog census strip is gone: it drew the diagram's own seven counts verbatim, and its magnitude bar is now inside each station box. (basicly-ubwp49)

- A grant's token budget measures spend and no longer blocks work. Passing it once refused checkpoint approval, proposal origination, interactive and repair dispatch, delegated decisions, releases, and any pass whose forecast exceeded the remainder; each now reports the figure and continues. The autonomy level still governs checkpoints, and every spend figure is still produced. (basicly-vrgi1jk)

- **Every architecture target names its record or the decision not to build it.** Five
  targets that named nothing are filed; the code-citations check and the typed artifact event
  read as built; D-34 reads accepted with ten of eighteen kinds built; the event-kind migration
  is stated as a rule with no open work (basicly-yiijq0).

### Removed

- **The architecture backlog file is deleted.** Its six open entries are ledger records
  (basicly-3iaw0x, basicly-rv7q88, basicly-jt0dgi, basicly-mfavrh, basicly-vkh0.30,
  basicly-vkh0.39), the sentences that pointed at it name the record instead, and two entries
  it still called open had landed as the `code-citations` and `mermaid` checks (basicly-48mzx2).

- **The five research documents are absorbed and deleted.** The DeepSeek plugin-paradigm
  dispositions are architecture D-43 and the 2026-07-26 field review is D-44, each citing the
  last commit that held its source; the board design, the archify verdict and the documentation
  routes moved to the records and the skill that consume them (basicly-e2mz.46).

- **The plan and requirements folders are deleted.** `docs/plan/implementation-plan.md` and
  `docs/requirements/harness-board.md` were the last two documents holding planned work
  beside the ledger; the order now comes from `basicly session start`, the status view
  keeps the capability rows, and every gate and citation that read them is repointed
  (basicly-jebd22).

### Fixed

- The board snapshot now carries a running lane's `agent`, `model`, `started_at` and `elapsed_s`, taken from the dispatch the supervisor issued rather than from a run record that is only written once the lane stops - so a lane's first dispatch names its runner instead of drawing a card with just a title, a phase and a token count. (basicly-1bsfx3)

- **The board no longer reads `NOTHING IS WAITING` while a record sits one step from closed.**
  A unit whose next advance is allowed, with no lane and no supervisor, is now an ask of kind
  `advance` naming its phase, its age and `basicly loop advance <id>`. One had sat eleven days
  past an approved ship checkpoint under a calm alarm (basicly-2no50w).

- **The board now draws a form for a real pending checkpoint.** It read `asks[].actions[]` to
  know which verb answers an ask, and this producer never wrote that key — so the region
  worked only against hand-authored fixtures. `checkpoint` now offers `checkpoint-approve` and
  `decision` offers `loop-answer`; any other kind carries none (basicly-3qstvw).

- **The board names the record somebody is working on, and stops implying work where there
  is none.** It printed three counts of one — `build 1`, `BUILD 1`, `IN PROGRESS 1` — for
  three different populations, named none, and one of them was a *parked* record. A parked
  record is no longer drawn at a phase, and a claim no lane holds is named (basicly-5jkxqk).

- **The contributor setup block now activates every git gate.** It named
  `pre-commit install`, which rewrites the pre-push hook without the ledger guard, so a
  fresh clone that followed it verbatim still had `basicly hooks-check` reporting
  pre-push as not installed. It now names `basicly hooks-build` (basicly-7owkkz).

- A hook that refuses an engine-run `git commit` is now reported by the check that failed and the `checks failed: N/M` summary, never by warning lines alone; the loop's own tracker-sync commit is retried once and says so, and a landing that fails on it leaves the lane ready to land instead of re-dispatching it and pausing the rest of the pass. (basicly-85cadb)

- **The board region headed `the loop` now shows the running pass, not the whole backlog.**
  It binned every active record by phase, so its total equalled `backlog.active` by
  construction - 291 against 291 live. It now bins `lanes[]`, says `no pass is running`
  when there is none, marks a lane that moved this beat, and keeps the backlog census
  under its own label (basicly-a68ggd).

- The tracker kit's event log now declares `merge=union` beside `-text`, so two branches that each append an event merge clean and keep both instead of conflicting - the kit's readers were already written for a union merge git was never told to perform. The `kit-deployment` gate fails a host without the attribute, and one whose union rule reaches a derived `snapshot.jsonl` or checkpoint. (basicly-aabirfj)

- **`basicly loop preflight` now forecasts a cold pass from the candidates' own scopes**
  rather than pricing every lane at the unsizeable-lane bound. On one epic that line
  printed 93153836 tokens where the admission gate's own figure was 87214845, and named
  four sizeable lanes as assumptions (basicly-apox1y).

- **`catalog-lint` runs only when a catalog source changed.** It was `always_run`, so a validation bug in it blocked commits touching no catalog file at all. A managed hook can now declare a `files` scope, and this one covers `.basicly/core/`, the overlay and `basicly.toml`. A custom overlay root falls outside it; the scaffolded CI step stays the unconditional backstop. (basicly-f73ba05)

- **An unpublished pin no longer blocks every commit.** With `catalog-lint` resolving the version in `.basicly/state/install.json`, a consumer whose version has no pushed tag got `couldn't find remote ref` as a hard failure. That is no engine to lint with, so it takes the hook's advisory path; a lint that ran and refused still refuses. (basicly-h49abre)

- **A provider usage limit no longer burns a lane's rework budget.** A dispatch the account's
  own allowance refused exits 1 in about 3 seconds having spent nothing, and the supervisor
  read that as a failed run: 70 re-dispatches across 7 lanes in 20 minutes. It now holds the
  lane for a human, starts no further lane that pass, and prints what each dispatch spent
  (basicly-jr0l.10).

- **A merged lane no longer reads as an empty worktree.** `landed` joins the lane states: a
  branch whose commits base already holds now says the work merged and the worktree awaits
  teardown, instead of sharing `queued` with a worktree that has done nothing
  (basicly-k6tpep.4).

- **A parked worktree no longer reads as a pass waiting.** `RUNNING NOW` said "waits for the
  next pass" for lanes that are deferred, abandoned or already merged, contradicting the banner
  above it; it now falls through to what a reader can start (basicly-k6tpep.6).

- **The board names work no supervisor holds.** A lane started with `basicly loop run` now draws
  a card with its record, branch, phase and state, instead of the board saying `no pass is
  running` with worktrees on disk. State is observed from git, so a worktree nobody has touched
  reads `parked`, not as a live agent (basicly-kqh9dj8).

- **The backlog page counts the population the wall links to it with.** The wall printed
  `BLOCKED 57` and the page it links to answered `61 not ready`; both were true of different
  sets. The page now reports `blocked` and `parked` apart, so `ready + blocked + parked` equals
  the record count, and a test pins the producer's rule (basicly-lc2bd3v.4).

- **Drawing titles no longer costs the wall its bottom rows.** The parked strip's reserved
  height was measured for a one-line strip of bare ids; with titles it reaches two lines at
  1440x900, so the reserve is now the measured worst case and the title is bounded at 14ch. The
  events line takes the row's remaining width instead of its content's (basicly-lc2bd3v.8).

- **The board no longer offers a start on a record the dispatch gate will refuse.** A unit row
  now carries what it owes the Definition of Ready, by section name, and the start control is
  drawn only where nothing is owed. The ready region reports both counts, so the dependency
  walk's figure is never presented as the dispatchable one (basicly-lc2bd3v.9).

- **The spend-accuracy gate no longer scores a lane that has not finished.** A bead the
  ledger still holds open is held back by name and counted on the pass line, instead of
  being compared to the forecast for its whole lane. One live pass refused a commit at
  0.088x on a lane still in build (basicly-m4hrqr).

- **Scaffolded tooling now pins the engine version instead of a branch.** `basicly install` writes every `uvx --from` line in `basicly-gates.yml` and `.vscode/tasks.json` pinned to the version that scaffolded it, and the `catalog-lint` hook reads the version in `.basicly/state/install.json`. A vendored catalog is gated by its own engine. (basicly-mbxnddm)

- **`catalog lint` no longer hides its own migration message.** Its advisory pass loads every skill and used to abort the command, so a catalog authored before the `invocation` axis failed with one raw `missing required field` naming a single file. The per-file migration now prints for every source, and an unavailable advisory says so instead of ending the run. (basicly-mwbekc7)

- The board now names where each lane stands in the pass. A snapshot lane carries `state` (`queued`, `running`, `waits-to-land`, `landing`, `refused`, `parked`) with the reason and since-when, so a finished lane waiting for the merge queue, a lane being landed and a lane the WIP bound refused no longer all read as an idle `build`. With nothing running the page says what the pass waits for. (basicly-ncday7)

- **`basicly release` can cut a release again.** The `tutorial-versions` assertion compares `docs/tutorial` against the newest changelog heading, which only the release commit moves, so a re-recorded page was refused before the cut and missing during it. The cut now tolerates a modified `docs/tutorial` and commits it; a page never re-recorded still goes red. (basicly-o13lxly)

- **`basicly check` no longer reports another version's output as your drift.** It named the skew in a `Note:`, then compared this engine's templates against the installed version's files and printed `Run basicly build`, which fixes it under neither version. It now refuses at once, names both versions and says `basicly install`. The manifest row carries two real digests. (basicly-q2ohrhv)

- `basicly board serve` now draws its own notes inside the page grid instead of after it. The producer age and the two self-fault notes were appended past the grid on a body that is `100vh` and never scrolls, so they rendered 9px below the fold and no reader ever saw them. A fault now takes the line above the events row in its state colour. (basicly-qwqd35)

- **The board's `done` sink is visible.** It was placed at the last *station* rather than the
  last node of the chain, so it was drawn at `ship`'s centre and the station box painted over
  it - the closed count and the head were on the page and invisible (basicly-tfelrt).

- **The board says how old its gate verdict is, in the same units as everything else.** It
  drew `1 FAILING: pytest` beside `as of 5s ago` with the verdict's time as a bare stamp — 46
  minutes old, on a green tree. The caption now reads `taken 46m 40s before this snapshot`,
  and a verdict past the window leaves the failing vocabulary (basicly-tyobdb).

- **The board's `running now` section now says when no pass is running.** A checkout with no
  live supervisor emitted no `lanes` section at all, so the panel read `not emitted by this
  producer` and could never say anything else. It now emits an empty section, which the page
  renders as `no lane is dispatched` (basicly-u6eeag).

- **A relation stated by two edge events is one row, not two.** `tracker show` counted an
  imported duplicate twice - nine such parent-child relations sit in this repo's log. The
  fold has answered one row since v0.10.0, as a side effect of edge retraction rather than
  by design; the guarantee is now stated where the fold lives and tested over the committed
  ledger (basicly-vkh0.52).

- The board's `closed today` figure now reads the count the producer folds (`backlog.closed_today`) instead of an event row no basicly snapshot could ever carry, so the cell reports a day's throughput rather than `not measured`. It is dated against the document's own `generated_at`, and a day that closed nothing reads a measured zero. (basicly-w6vbw61)

- **A failing check's own words now survive the terminal.** The gate streamed output and
  captured none, so a `pytest` flake left only *"output streamed rather than captured"* and
  its identity was gone. `run_check` now tees — it forwards each line exactly as before and
  keeps it — and writes the redacted tail to `.basicly/usage/` (basicly-zlqn7e).

## v0.11.0 - 2026-08-29

Delta: v0.10.0..v0.11.0

The ledger is the one store a session reads and writes. `basicly session start` derives the
whole orientation - the newest handover note, the ranked ready set, what is blocked and by
what, each live grant with what is left of it, and the architecture decisions the tree does
not hold yet - so the hand-written `HANDOVER.md` is deleted, and every projected agent
surface opens a session with that command and closes it with a handover note on the root
record. The tracker's write path is made honest along the way, and this release page is the
first one built from its own summary.

**The tracker tells the truth about a write.** `basicly tracker write` names the facts that
landed and fails naming what did not (basicly-vkh0.50, basicly-wu4w8v); a value can return
to one it once held, deliberately with `--again` (basicly-bj8kks, basicly-z9bggw); a
concurrent append survives the identity scrub (basicly-cqu7i3); a leaked disclosure can be
withdrawn, and `fsck` reports any other in-place edit, a rebuild that would lose records, and
a label split into characters (basicly-vkh0.34, basicly-dx2ngn, basicly-0cpn51).

**A session starts from the ledger.** `basicly session start` (basicly-askx4j) prints the
newest `[session handover]` note first (basicly-mwccxi); the always-on layer and
`CONTRIBUTING.md` name it as the entry (basicly-1ciu6w); four operating traps move from one
agent's memory into the skills (basicly-scmpfp); the projected loop guidance matches the
engine again (basicly-seu7rx).

**Release and factory.** The release page is the summary and a cut without one is refused
(basicly-xsdvp6); a spend forecast that missed can be banked as history instead of turning
`main` red (basicly-helmej); a dispatch starts on Windows when the agent is an npm `.cmd`
shim (basicly-dufmjm); the tracker kit ships its own specification (basicly-vkh0.42.13).

### Added

- **`ledger-fsck` now reports a label written one character at a time.** A record's `labels`
  field is stored as a list or as a comma-joined string, and reading the second with a `for`
  turns `phase-2` into seven labels no `--label` selection matches. The kit's split now lives
  in one place and `fsck` reports a log carrying the class as `broken` (basicly-0cpn51).

- **`basicly session start` prepares a session from the ledger.** A read-only report whose
  every line is derived: the ranked ready set with the policy that ranked it, what is blocked
  and by what, each live grant with what is left of its budget, and the architecture decisions
  the tree does not yet hold. An empty ledger says so (basicly-askx4j).

- **A spend forecast that missed by an order of magnitude can be banked as history.** The
  live test over the whole ledger turned `main` red for every landing whenever one lane's
  recorded forecast missed, three times. `spend-accuracy` is now a verify check with a
  `[tool.spend_accuracy.frozen]` table that tracks, like release-notes (basicly-helmej).

- **A leaked disclosure can be withdrawn from the tracker ledger, and only that path may rewrite
  it.** `events.withdraw` takes one event's free text out, keeps every value the fold reads by
  name, re-mints the id and appends a `withdrawn` event whose time and reason the fold reports.
  `fsck` now reports any line edited in place by anything else (basicly-vkh0.34).

- **The tracker kit ships its own specification.** `.basicly/core/kit/tracker/SPEC.md` states
  what the store guarantees - ordering, the lock, forward compatibility, provenance,
  portability - so a kit-only install no longer holds 126 section pointers into a document it
  never received, and the `kit-boundary` refusal names a path the consumer has
  (basicly-vkh0.42.13).

- **The release page is the summary, and a cut without one is refused.** The workflow
  publishes the prose above `[Unreleased]`'s first `###`, the entry counts, a link to the
  section, every `BREAKING` entry and the install line (`.scripts/generate_release_notes.py`);
  `basicly release` refuses a changelog with no summary (basicly-xsdvp6).

### Changed

- **The always-on layer names the session entry and exit.** Every projected agent file opens
  a session with `basicly session start` and ends it with a `[session handover <date>]` note
  on the root record, so a fresh agent on a fresh machine reads the ledger first.
  `CONTRIBUTING.md` says the same to a human (basicly-1ciu6w).

- **`basicly session start` prints the newest session handover first.** The note tagged
  `[session handover <date>]` on whichever record carries it, newest by the event stamp, so
  where the last session stopped is read from the ledger. The hand-written `HANDOVER.md` is
  deleted and no longer ignored, and the `session-finish` skill writes the handover as that
  note (basicly-mwccxi).

- **Every catalog source declares its always-on token cost.** 64 sources (23 fragments, 41
  skills) carry `token_cost:` with the figures `basicly catalog lint` measured, so the
  declaration the schema requires from 0.11.0 is present before the window closes and drift
  past tolerance now fails the lint (basicly-puohe0).

- **Four operating traps move from one agent's memory into the skills.** The detached
  supervisor launch and parallel-by-default (`harness-loop`), the scratch-clone release proof
  (`release-process`), the 2x wall-clock rule (`test-discipline`), and ratchet headroom before
  placement (`python`) (basicly-scmpfp).

### Fixed

- **A status or a field can be written back to a value it once held.** Event ids are content
  digests, so `update <id> --status open` after `deferred` re-minted the id of the `open` event
  every record is created with: the command reported success and the record still read
  `deferred`. A write whose fact the record has moved off now records, and a skipped one exits
  non-zero (basicly-bj8kks).

- **A concurrent tracker write is no longer lost to the identity scrub.** `scrub_ledger`
  rewrote an event log whole - read, temp file, rename - holding no lock, so an event appended
  in that window vanished silently: the rename succeeded and the log still parsed. It now takes
  the same `LedgerLock` an append takes (basicly-cqu7i3).

- **A dispatch starts on Windows when the agent is a `.cmd` shim.** `runner.run` handed a
  bare command name to `Popen`, and Windows resolves that only to `.exe`, so `claude.cmd` as
  npm installs it raised `WinError 2`. The runner now resolves the command through
  `shutil.which` against the dispatch environment's `PATH` before it spawns (basicly-dufmjm, basicly-xyx556).

- **A tracker `fsck --rebuild` that would lose records is refused, not reported clean.** The
  shrink guard could not fire through `fsck.rebuild`, which unlinks every derived file before
  writing, so a ledger whose logs had vanished rebuilt to a 0-record snapshot over a 2-record
  one and exited 0. It now compares before it deletes, and a refusal removes nothing. (basicly-dx2ngn)

- **The projected loop guidance now matches the engine.** The always-on phase list called
  `teardown` and `retro` phases and omitted `validate`; eleven claims across five loop skills
  were corrected against the code - the board's default POST route, `--all-default-roots`,
  `chore(beads)`, and the one preflight `VERDICT` line that joins every blocker (basicly-seu7rx).

- **The catalog lint tests no longer depend on the version in the tree.** Nine tests built a
  catalog with no `token_cost:` and expected a clean lint, which held only while the 0.11.0
  window was open; every clean-lint fixture now declares a cost and the window test reads its
  channel from the rule (basicly-ve1h0l).

- **`basicly tracker write` no longer says `recorded:` for a write the ledger did not keep.**
  The seam now answers which facts landed, the command names those instead of echoing the argv,
  and a write the log does not hold on a re-read - or one that could not take the lock - fails
  saying what was not recorded (basicly-vkh0.50).

- **A tracker write the ledger already held is reported, not crashed or claimed as recorded.**
  The kit CLI subscripted an empty append list and raised `IndexError`; it now reports
  `"appended": false` with the record it named. `basicly verify --issue` and the rubric gate
  discarded the seam's return and printed `recorded` either way; both now say the held result
  stands (basicly-wu4w8v).

- **`basicly tracker write` can now say a re-record is deliberate.** A field driven to A, to B
  and back to A folded to B: the third write digested to the first write's event id and was
  skipped. `--again` records it a second time - not idempotent, so every run appends. Four
  verbs that silently dropped an unreadable flag now refuse it (basicly-z9bggw).

## v0.10.0 - 2026-08-28

Delta: v0.9.0..v0.10.0

### Added

- **The board snapshot can now carry the `lanes` section, and only when a caller supplies
  the lane facts.** `lanes[].phase` is required by the contract and its authority is
  `loop_state.read_node_state`, which reads the policy config's required-gate set - a
  source the file-only producer does not open. So the facts arrive as
  `board_fields.LaneFacts` from a caller that drives the loop, exactly as the supervisor
  lock facts already do, and with none supplied the section is omitted rather than filled
  with a derived phase that would diverge from the engine's for any unit owing validation.
  An empty sequence still emits `[]`, which is the different claim that the caller can see
  lanes and there are none (`basicly-06pvsc`).

- **`basicly status` names the agent-hook tier this machine actually delivers, instead of letting a
  projected file imply it.** The `Hooks` table's `activation` column was `-` for the `claude` and
  `copilot` managers: git activation was reported, and the two agent surfaces were reported as
  projected and nothing more. A projected hook only fires where its host runs, so on a machine
  without that host the file is present and enforces nothing — the built-and-never-connected shape
  this repo keeps rediscovering. Each agent manager now reads `active` or
  `unavailable (<host> absent)`, with a line under the table naming which surfaces are active, which
  are not, and that the git hooks remain the commit-time floor either way. `basicly status --json`
  carries the same two facts per agent manager as `host` and `surface_present`; the payload is
  additive, so `schema_version` is unchanged.

  The probe behind it is `hooks.agent_hook_surface_present`, which resolves the host binary through
  an injected `which` like `runner.is_available` does — the suite hides the ambient agent CLIs on
  purpose, so an injected resolver is the only way a test can assert either answer.

  **The enforcement itself is now tested by running it, not by reading it.**
  `test_projected_agent_hook_fires_and_its_refusal_reaches_the_agent` plays the host against the
  projected `.claude/settings.json`: it selects a group by its `matcher`, substitutes
  `${CLAUDE_PROJECT_DIR}`, runs the command verbatim on an `Edit` payload, and asserts the block
  code *and* the refusal text — the exit code alone does not discriminate, because
  `python <missing>.py` also exits 2 (`basicly-0p8n`).

  **Both hosts have a hook surface, re-probed 2026-08-15 against the installed binaries**: claude
  2.1.233 and Copilot CLI 1.0.79, whose `copilot help config` documents a `hooks` key and
  `disableAllHooks`. The 2026-08-08 "copilot has no hook surface at all" finding was an artifact of
  its probe and is already retracted in `.basicly/core/kit/tier/README.md`. What copilot still does
  not receive is the `protect-generated` guard — it gets only the telemetry hook — and that gap is
  `basicly-66ix`, not this change.

- **`tree-growth` is a `[[verify.checks]]` entry: the whole tree's growth is now a number, because
  every other structural gate is blind to it.** `module-size`, `comment-density`, `noqa-debt`,
  `vulture`, `wired-or-deleted`, `lint-imports` and `pyright` are each a per-file or per-symbol
  predicate, so a tree can add fifty individually compliant modules and every one of them stays
  green. That is what happened: `src/basicly/` went from 50 modules holding 408,954 tokens on
  2026-08-07 to 91 holding 476,002 on 2026-08-14, with all seven passing throughout.

  `.scripts/check_tree_growth.py` reports **net tokens over a seven-day window**, in the same unit
  `module-size` counts in, decomposed into what sits in modules that did not exist when the window
  opened, what modules present at both ends did, and what deletion removed. Net tokens rather than
  module count, and the decomposition rather than a mean, because those are the only readings that
  separate growth from redistribution — a module extracted out of another takes from one term what
  it adds to the other, leaving the net flat, while a compliant *addition* moves it by its whole
  size. Chosen against this repository's own history, and the two commits that fixed the choice are
  asserted in `tests/test_check_tree_growth.py`.

  **It reports and never blocks, including when it cannot reach a number.** D23
  (`docs/requirements/factory-loop.md` §15.7) makes a sizing control with no recorded correct firing
  observability; this one has no firing history at all. Its window is anchored on HEAD's own
  committer date rather than the wall clock, so one checkout always answers the same thing, and a
  checkout that does not reach back a week — CI clones the quality-gates matrix at depth 1 — says
  the window is uncovered instead of inventing a baseline.

  Like `module-size` and `noqa-debt`, this is basicly's own gate rather than something `basicly
  install` projects: a consumer's tree is its own decision, and the growth of this one is what the
  number is about (`basicly-5p49`).

- **The wall ranks by urgency instead of by uniform weight.** A green state costs one token and
  an exception expands: 36 named gate checks collapse to `GATES ● GREEN`, or to the failing
  names and only those. The ask band leads with `6 DAYS` rather than `149h 37m`. `RUNNING NOW`
  collapses to one line when nothing is dispatched, and the ready list takes the reclaimed
  width with fifteen untruncated titles where eight were truncated. Each loop phase carries a
  bar proportional to its share, and the status bar carries units closed today or says it
  cannot measure them (`basicly-7ogfbq`).

- **A closed record that produced no release note now refuses the cut.** `changelog.d`
  could only ever check a fragment that *exists*, so nothing bound on a record that
  produced none — and 19 of the 54 records closed for v0.9.0 shipped with no note,
  including the seven specialist agents and five loop skills `basicly install` vendors to
  every consumer. The release workflow reads `CHANGELOG.md` from the **tagged** commit, so
  a note written afterwards can never reach the published release. The new `release-notes`
  check ratchets it: a closed record whose declared `## Scope` reaches a shipped surface
  (`src/basicly/`, `.basicly/core/`, `README.md`, `site/`) with no fragment named for it
  and no parenthetical citation in a fragment body or in `CHANGELOG.md` is named and
  refused, at the commit that closes the record and again in `basicly release`'s own
  refusals. It judges only a record that declares a machine-readable scope, so a record
  that closed before that convention is not reported; the 145 already unaccounted for are
  frozen in `[tool.release_notes.frozen]` so the backlog does not block a cut while a new
  omission does; and a change genuinely invisible to a consumer is declared in
  `[tool.release_notes.invisible]` with its reason, validated against the population it
  exempts from (basicly-7phc).

- **`basicly catalog dump` prints the composed fragment selection with each item's origin.**
  Every planned output lists the axes it declares and every item it selected, each with the
  core or `.basicly-local` file it was read from, and an overlay override is named beside the
  core source it shadows - so debugging a projection no longer means reading the sources by
  hand. (basicly-8kqkxy)

- **A gate reconciles a record's declared `depends on` against the `blocks` edges it has.**
  Two sources held one fact and nothing compared them, so an inverted edge read as correct
  from either side and held a ready lane unreachable. The check names the record, the
  declared id and the edges it does have, and refuses an empty population rather than
  reporting a vacuous pass (`basicly-9yyj6i`).

- `basicly board serve --bind <ipv4>` binds a chosen interface address for a touch wall
  or a team display; the default stays the loopback, a wildcard or a hostname is refused
  before binding, and actions stay gated by typed confirm codes on any address. (basicly-bxk5g8)

- **`.scripts/headroom.py` reports both size ratchets in one command.** Measuring headroom
  took two commands, so an agent measured one and paid for the other — three times in one
  session. The report names every module's token headroom and its prose-share headroom side
  by side and ends with how many of the tree's modules sit close to a bound. Measured on this
  tree at the time it landed: 163 of 433 modules within 615 tokens or 1.0 point of a bound,
  20 at zero token headroom and 46 at zero prose headroom (`basicly-co64`).

- **The loop dispatches the `curator` at ship, so a shipped unit's release claims arrive bound
  to their evidence.** `curator` was the last loop role no code path could reach: the
  phase-to-role table named `ship` while `loop._on_ship` never called an agent, so the persona
  was authored, projected, vendored and inert. It is dispatched now, priced and bounded exactly
  as the validator's judges are — outside the write phases, past the grant halt, and skipped
  under the supervisor's landing pass, which has no watchdog or stream meter of its own.

  The reply is read into a `release-record` artifact, and the schema **refuses** it unless every
  claim carries a test, a command or a gate a second reader can re-run, and unless the claims it
  could not evidence are named rather than dropped. Three outcomes stay distinguishable on the
  ship's detail line — bounded, refused, and not attempted — because silence reads as the first.
  **It never fails a ship**: the package has already merged by the time it runs, so a refused or
  bounded curation costs the landing nothing (basicly-e2mz.23).

- **`interface-facts` now names the machine-readable documentation route for every dependency
  this repo declares, so rung 3 stops costing an open-ended search.** Twelve rows, each fetched
  rather than recalled on 2026-08-19: `llms.txt` plus per-page markdown for uv, ruff, Claude
  Code, the Anthropic API, Codex and GitHub Docs; Sphinx `_sources/*.rst.txt` and `objects.inv`
  for Python, pytest and the library dependencies; and git and pre-commit stated as rung 2,
  answered by the installed binary. Absence is controlled for — every host that 404'd on
  `llms.txt` was re-probed on a page it must serve.

  The table sits **below** the binary-first rule, with the incident that forces the ordering:
  a `uv` installed at 0.11.28 against 0.12.5 released, where the current documentation described
  a `uv init` default the installed binary did not have and `--help` could not reveal. It also
  states what to refuse — never cache or commit fetched documentation, never cite an aggregator,
  never record a fact without its version and date — and tells the reader to probe a row rather
  than trust it, because three of the twelve routes redirected on the day they were written.
  GitHub Docs' Search API is documented with the **undocumented `client_name` parameter** it
  requires: the example GitHub prints in its own `llms.txt` answers 400 without it. The probe
  behind the table, including the two claims it refuted, is
  `docs/research/2026-08-19-documentation-routes.md` (`basicly-e2mz.48.1`).

- Catalog sources may declare `token_cost:`, the always-on tokens they add per surface (a target name for a fragment, `listing` for a skill). `basicly catalog lint` measures the real cost and fails a declaration that has rotted past its tolerance; an absent declaration is reported without failing until 0.11.0, since the schema is a contract other repos author against. (basicly-e2mz.48.3)

- **`code-citations` is a `[[verify.checks]]` entry: a section mark written in code, pointing at a
  document, is now checked against the headings that document defines.** `docs-citations` only ever
  ran the other direction — a `file.py:line` written in a document — so a `§N` in a comment or a
  docstring was checked by nothing at all, and a mark that resolves to the *wrong* section is worse
  than none because it reads as correct (`basicly-e2mz.49`).

  Measured over tracked Python in `src/`, `tests/`, `.scripts/` and `.basicly/core/`: **370 marks in
  94 modules**, of which **220 reached no heading**. Two of them cite
  `gates-and-rework-design.md`, absorbed and deleted 2026-08-08; four in the shipped tracker kit read
  as the kit's own source document while meaning the architecture. Those are the citations the two
  document absorptions blocked on this check would otherwise have orphaned with every gate green.

  **A citable target is a document and a number, both nameable.** The document is a `.md` path on the
  citing line, or a path-prefix binding in `[tool.code_citations.bindings]`; the number must match a
  numbered heading — `## 4. Title`, `### 4.6 Title` — the document defines today, which is the surface
  the architecture's section 3 promises a citation may rely on. A mark missing either half is
  **unresolved** and is a finding, not a silent pass: `docs-citations` counts 32 citations it cannot
  verify and exits zero, and that is exactly the shape this gate refuses.

  A **binding** is one reviewable line that made the kit's 113 bare marks checkable, and it is
  ratcheted against `binding_count` in both directions — added quietly, one binding could make a whole
  directory's marks resolve against a document nobody chose. A binding whose prefix stopped matching
  anything is reported rather than silently satisfied.

  **A ratchet, not a ban.** The 220 already-unresolved marks are recorded per module in
  `[tool.code_citations.frozen]` and may only fall; a module absent from that closed list may carry
  none. **No `fix_command`, and the omission is the point**: a mark whose section was absorbed into
  another document has no derivable target, and repointing a number whose sentence also went stale
  repairs the pointer and leaves the false claim.

  Like `docs-citations` and `module-size`, this is basicly's own gate rather than something `basicly
  install` projects: a consumer's document set is its own decision with its own frozen list and its
  own bindings.

- A `retired-vocabulary` verify gate now refuses prose growth of the removed tracker's name in comments and docstrings, with git HEAD as the per-module baseline (`basicly-e90rue`).

- **VALIDATE now dispatches the `reviewer` agent, once per lens, beside the validator.**
  The agent was authored, projected to both agent roots and vendored to consumers, but
  `roles.ROLE_BY_PHASE` mapped a phase to exactly one role, so nothing could reach it.
  A phase now resolves through two tables: `ROLE_BY_PHASE` for the role that drives it,
  and `LENS_ROLE_BY_PHASE` for the role it fans out over `roles.REVIEW_LENSES`. Each
  review is dispatched with its own lens in the brief and records its findings under its
  own `[harness-review] lens=<lens>` marker on the unit; nothing merges two lenses into
  one ranking. The vocabulary ships as two axes — `correctness` and `security` — so an
  L3 unit pays two extra read-priced dispatches per VALIDATE advance, and L1 and L2 units
  pay nothing because they never derive the phase (`basicly-feje`).

- **A dependency edge can be retracted, so a decision that inverts one can be enacted.** The
  work tracker could add an edge and never remove one, which left an owner decision that
  *reverses* which of two records goes first with no safe route: adding the reverse edge without
  withdrawing the original closes a two-record cycle, and the cycle report cannot be relied on to
  refuse it. `basicly tracker write -- dep remove <record> <target> -t <type>` now records a
  retraction. It is a retraction and not a deletion — the ledger stays append-only, the fold
  answers with the edge gone, and the history still reads as asserted then withdrawn, which is
  the shape a tombstoned record already had. Two decisions are made explicitly: retracting an
  edge the ledger does not hold is **refused**, naming both records, because a typo in a record
  id would otherwise record a withdrawal of nothing while reading as success; and a
  `parent-child` edge is **not retractable**, because removing one re-parents a record and
  `basicly loop supervise` fans out over `parent-child` dependents, so it would silently change
  which records a supervised run touches (basicly-he6200).

- **A `[[verify.checks]]` check can declare `inputs`, and the pre-commit hook skips one no staged file matches.** A lane's commit runs the gates whose declared inputs intersect its diff plus every gate that declares none, and names each skip. `--mode full` (the landing, the push) ignores `inputs` and runs all of them, so nothing green rests on a skip (`basicly-j7spdb`).

- **`docs-citations` is a `[[verify.checks]]` entry: a `file.py:line` written in a document is now
  checked against the code it points at.** Nothing read one before. `docs-claims` gates generated
  blocks and `corpus-drift` gates an epic's problem statement, so a claim recorded in a requirements
  document on one day and refuted by the next day's commit kept asserting itself — measured on this
  repo's own plan, where four such claims sent a session at a P0 against a remedy the tree had
  already replaced (`basicly-miqr`).

  `.scripts/check_docs_citations.py` applies two exact rules and refuses to guess past them. A cited
  line must be **live code** — past end-of-file or blank is a citation that has certainly drifted. And
  when the citing sentence also names a **module-level** `def`, `class` or assignment of the cited
  file, in backticks or bare inside a fenced block, the cited line must fall inside that symbol; the
  failure prints the line the symbol moved to. A citation whose sentence names no symbol of the cited
  file is reported as *uncheckable* rather than as a pass, so the summary's coverage share can never
  be mistaken for the population. Module level only, and the module's own stem excluded, because a
  local named `total` or a word matching the filename matches half this repo's prose and would turn
  an exact rule into a coin toss.

  **A ratchet, not a hard gate.** Four citations were already stale in documents no single lane
  should rewrite, so the go-live debt is recorded per document in `[tool.docs_citations.frozen]` and
  may only fall — a document absent from that list may not carry one stale citation. **No
  `fix_command`, and the omission is the point**: renumbering a pointer whose surrounding sentence
  has also gone stale repairs the citation and leaves the false claim.

  Like `module-size` and `tree-growth`, this is basicly's own gate rather than something `basicly
  install` projects: a consumer's document set is its own decision with its own frozen list.

- **A supervisor can be stopped without killing the lanes it has in flight.**
  `basicly loop supervise` ran `while True` and returned only when every child of the
  root had closed, so the only lever short of the session finishing was a signal — and
  the lanes are `claude -p` subprocesses of that process, which a signal leaves killed
  mid-write or orphaned against a grant nothing is metering. Lock takeover was not the
  control it looked like either: a lock is stolen only from a holder whose heartbeat has
  gone stale, so a *working* supervisor could not be asked to finish. Two bounds now end
  a session between rounds, where nothing it started is still running.
  `basicly loop stop <root> --reason "<why>" [--by NAME]` writes a marker naming the
  requester and the reason, prints the lanes it is waiting to land, and returns once the
  session does: the round in flight completes, every dispatched lane lands, and no
  further lane is seeded. It refuses when nothing is supervising that root, because an
  unread marker would stop the next session started there before it ran a round.
  `basicly loop supervise --max-passes N` is the cheaper half — it returns after N
  rounds even with open children left, so a launch can commit to a bounded spend up
  front. Both exits are non-zero and name themselves on the pass narrative
  (`stopped:  …`), which is where the requester and reason are recoverable afterwards
  (`basicly-o40x`).

- **A run can now choose the model tier it dispatches at, without editing committed
  config.** `basicly loop supervise` took `--runner` and `--autonomy` and no way to name a
  capability tier, so dispatching at `maximum` — `claude-fable-5` on Anthropic — meant
  editing `[runner] default_tier`. The session-override module's own reasoning rules that
  out: editing the committed file changes behaviour for every consumer, while the whole
  point of the registry is that configuring one run should be one command rather than a
  config edit plus a revert the operator has to remember.

  `--tier {low,medium,high,maximum}` joins the other two on the same mechanism and in the
  same shared helper, so it reaches every subcommand that can dispatch an agent. It is
  validated against the known tiers **before** anything is applied, on the all-or-nothing
  rule the existing pair already follows, and it lands in every run record for free
  because the record builder stamps the active overrides centrally — an unrecorded
  override would leave two genuinely different dispatches behind indistinguishable
  records.

  It selects the tier for the **whole pass**, not per lane: runner selection resolves one
  spec per round. Two models can still appear on one board at the same time, because a
  lane card reads its model from that lane's own last run record rather than from the
  current pass — so a lane whose previous dispatch ran on one model renders it beside a
  lane dispatched now on another. Per-lane selection is a separate, unbuilt piece of work. (basicly-pmhmsp)

- **The harness board is a wall layout that answers four questions, not a dump of the
  schema.** The previous render gave every schema key a fixed-height box its content
  overflowed and repeated the same freshness sentence on all ten, so the page did not
  say what is being built, where the loop is, what is waiting, or what is in the
  backlog. It now draws eight fixed rows at 1920x1080 with no scrollbar: a watch band
  in the page's only alarm colour, a loop row counting each of the seven phases and
  marking where the lanes are, fixed-size in-flight cards beside the ranked ready set,
  a footer carrying the backlog with a closed bar and a per-priority histogram plus
  gates, spend and health, an event ticker, and the verdict's whole section roster. A
  region that cannot draw everything says `+N more` naming what it dropped, the
  freshness reading is taken once for the page rather than once per panel, an absent
  section still reads `not emitted by this producer`, a bar is still refused unless
  both of its terms were measured, and the layout reflows to one column below 1280px
  (`basicly-rbnz49`).

- **A published snapshot contract, `harness-board/v1`, and `basicly board validate` to check
  a snapshot against it.** The schema ships as a catalog source at
  `.basicly/core/schemas/board-snapshot.schema.json`, and a `board-schema` entry in the
  verify pipeline checks it on every run. A snapshot carries only `meta` as required; every
  other section is optional, so a producer declares what it can supply rather than filling
  fields it cannot know. Closed value sets are deliberately few — `phase`, `status`, `type`
  and edge kind are open strings that name this project's values as examples rather than as
  the enum, so a producer with its own vocabulary is not refused. **What this means for a
  consumer:** the contract is the interface, so a repository can emit a conforming snapshot
  from whatever work tracker it already uses and have it checked, without adopting this
  project's store (basicly-rn0o.1).

- **The snapshot contract is checked against a producer that is not basicly.** A
  fixture emits a `harness-board/v1` document without importing the engine, and the
  validator admits it, so the published contract is exercised as a foreign consumer
  would exercise it rather than only against our own producer (`basicly-rn0o.13`).

- **A `harness-board/v1` snapshot producer that reads files and spawns nothing.**
  `board_snapshot.build_document(repo_root)` folds a conformant snapshot out of three sources —
  the owned event log, `.basicly/usage/run-records.json` and `.basicly/usage/verify-run.json` —
  in **zero subprocesses** and **one** fold of the log, measured by a spy in
  `tests/test_board_snapshot.py` rather than asserted. The producer exists because
  `supervise.observe()` folds the same log **93 times** to answer one question, at 6.1 s; a whole
  snapshot on this repository's committed corpus is **81 ms** (median of 7) against a 500 ms cap.
  Nothing consumes it yet — `basicly board --out` is a later unit — so this adds a library surface
  and no command (`basicly-rn0o.2`).

  **The live-lock facts are an argument, never a read.** Reading the supervisor lock here would
  mean calling `supervise.read_holder`, and the supervisor emits a snapshot itself, so the import
  would close the cycle `supervise → board_snapshot → supervise`. Callers pass a `SessionFacts`
  carrying `supervise.LockInfo`'s own field names, and with none supplied the `session` section is
  **omitted** rather than filled with nulls or a guessed root.

  **Omit, never estimate**, because the schema has no field marking a value as estimated. A
  transcript-estimated dispatch is left out of `spend`, and where every dispatch is an estimate the
  section is absent rather than indistinguishable from a billed one. In a lane worktree
  `.basicly/usage/` does not exist, so `spend`, `health` and `gates` are all absent and the tracker
  half of the board still draws. `lanes`, `units` and `graph` are not emitted by this producer:
  `lanes[].phase`'s authority is `loop_state.read_node_state`, which needs a source outside this
  producer's three files.

  **The marker roster is bound by a gate, not by a hand-kept list.** `board_fields.MARKER_FAMILIES`
  must equal `.scripts/check_marker_families.FROZEN` — 11 declared plus 1 retired — and
  `tests/test_board_fields.py` asserts that by loading the gate **by file path**, since `.scripts/`
  is not an importable package and its gates import into `basicly`. All 12 are parsed, the retired
  `[harness-overrun]` included, and a malformed marker is skipped rather than raised.

  **A pending ask is a pairing, not a tally.** Reading every `[harness-wait]` request as open
  reports **140** on this repository's log against **1** genuinely pending; the test pins both
  against a frozen corpus under `tests/fixtures/board/ledger/`, with the answered side at **203**
  distinct ids so a parser that silently matched nothing cannot pass. Every string in the document
  passes `redact.redact_committed`, so no absolute path and no username reaches a board.

- **The board snapshot schema's field-selection figures now name the store this repo has.** Two
  `description` strings quoted `3336549 B` against `33745 B` — `98.9×` — which are the deleted
  external tracker's bytes. Against the owned ledger it is **5890340 B** against **44454 B** for
  the 236 active records at six selected fields, **132.5×**. The rule is unchanged; only the
  measurement behind it was stale (`basicly-rn0o.2`).

- **`basicly board --out <path>` writes the board as one self-contained HTML file.**
  The producer that folded the snapshot had no caller outside tests, so no snapshot
  could be produced and nothing rendered. The command now emits the page and the
  `harness-board/v1` snapshot beside it, and prints a per-source inventory naming
  each source it read. Every panel renders its own `generated_at` and a computed
  age, and a section the producer did not emit renders as `not emitted by this
  producer` rather than as a zero (`basicly-rn0o.3`).

- **`basicly board serve` puts the board on a wall display, read only.** It binds
  `127.0.0.1` and nothing else, answers `GET /` with the page and
  `GET /snapshot.json` with the `harness-board/v1` contract, and returns 405 to any
  POST — the action surface is a separate unit and a screen anyone in the room can
  touch cannot kill a lane. While a supervisor lock is fresh it serves that
  producer's snapshot bytes and folds nothing; otherwise it folds for itself every
  `--refresh` seconds (default 15, the supervisor's own heartbeat) and keeps the
  result in memory. The process takes no lock and writes no file, so a board can
  never be the reason a gate or a landing failed, and Ctrl-C reports how many
  refreshes it managed (`basicly-rn0o.5`).

- **A human can now act on a lane from the board, and the board still holds no authority of its
  own.** Every action the page offers is run by spawning the `basicly` CLI, which writes what
  that command has always written; the board decides nothing and may be removed without
  changing what any write means. `basicly board serve --no-actions` removes the route entirely.

  The anti-autopilot boundary is kept rather than worked around. The board never reads
  `.basicly/usage/checkpoint-confirms.json`, because a page that read it and offered a
  one-click approve would be relaying the confirm code to itself. It presents an empty box a
  human fills - deliberately more friction than a button.

  Three mitigations on the one `subprocess.run` behind it, each asserted in
  `tests/test_board_actions.py` rather than left to trust: the executable is resolved with
  `shutil.which` and is never a string, every field is matched against an id pattern that
  admits no leading `-` so a POST cannot smuggle a flag past argparse, and `shell` is never
  set on any path. (basicly-rn0o.6)

- **The supervisor tick writes a board snapshot.** A supervised pass now publishes
  `.basicly/usage/board/snapshot.json` on its own tick, temp-then-rename, so a
  reader sees the previous document or the new one and never a partial. A failure
  logs one line and never fails the pass (`basicly-rn0o.7`).

- **A rendered surface is not exercised until its rendering has been looked at.** The new
  path-scoped `rendered-surfaces` rule says so on the board modules, the templates and the
  site, and `.scripts/check_render_overflow.py` measures it: every element whose scroll size
  exceeds its client size *and* whose box hides the difference. A declared ellipsis and a
  scrollable box are not clips, and the script measures the viewport asked for rather than a
  window of that size. It fails rather than skips with no browser, and is deliberately not a
  verify check because continuous integration has none (`basicly-skg052`).
- **`release-notes` names the fragment the base branch already holds.** A lane branched
  before a record closed on base was refused every commit over a note that existed one tree
  away, and answered by declaring the record invisible with a control that was true at its
  branch point and false on arrival. The refusal now says which file and says rebase
  (`basicly-skg052`).

- **Each agent role now declares the skills its purpose names.** Fourteen of the
  twenty model-invoked skills reached no role, and five roles declared none at all,
  so guidance the engine inlines into a dispatch prompt never arrived. `catalog
  lint` now reports any model-invoked skill no agent declares, against an exemption
  list that names the operator and environment skills a lane role must not carry
  and says why (`basicly-sromom`).

- **The waiver count is ratcheted across the gates that grant it.** Each ratchet counted its
  own waivers and nothing counted them together, so pressure moved to whichever gate was
  cheapest to waive and no total ever rose. A waiver is now counted once, across every gate,
  against a frozen total that may only fall (`basicly-twfj`).

- **`basicly loop improve` runs the second loop shape: a control loop over a property of the
  codebase, rather than over a requirement.** The delivery loop takes a requirement and ships a
  change; this one holds module size against the 4,000-token agent working-set cap and chips at the
  standing debt on a schedule. Set point, sensor and dampener already existed and are used rather
  than restated — `read_cost.SCOPE_FILE_READ_CAP`, `.scripts/check_module_size.py`, and the frozen
  ratchet in `[tool.module_size]` that stops the property getting worse meanwhile. What was missing
  was the controller and the actuator, and `.scripts/improvement_controller.py` is both.

  **The engine disposes.** Selection is arithmetic over the sensor's measurements: the unwaived
  module furthest above the cap, ties broken by path, so two runs over one tree pick the same
  target and no model chooses it. It reads the sensor's *measurements* and never its findings — a
  frozen module sitting at 60,089 tokens is exactly what the ratchet permits and exactly what this
  loop exists to reduce, so a loop driven by the gate's failures would have nothing to do on a
  green tree. A waived module is never a target: the waiver is a recorded decision, and
  re-targeting it would re-open it every run.

  **One unlanded lane at a time**, and the bound is basicly-u2hl.23's `wip.WipAdmission` rather
  than a second record beside it. Its occupancy set is deliberately wider than BUILD's
  `wip.DOWNSTREAM_PHASES`: a lane this loop filed still counts while it is being built, because a
  second target selected over the same tree is the duplicate work the bound exists to prevent. A
  run with a lane open files nothing and names what to land; a run with none files exactly one.

  **The drop is reported.** One run selects one of sixty-nine candidates and prints the count it
  did not select — a silent top-1 reads as "nothing else is over the cap" (`basicly-u2hl.27`).

- **A handoff artifact kind with no producer is now reported as unwired instead of counting as a
  live contract.** Eight kinds are named and seven have a schema, which read as seven contracts;
  three run. The four schemas nothing records — `classification`, `change-shape`,
  `verification-evidence` and `validation-transcript` — resolved through the same seam the wired
  three do, so `handoff.adopted` answered yes for a kind no state produces and no state reads, and
  `handoff.record` would refuse a payload for an artifact that never travels.

  `handoff.PRODUCERS` declares, per kind, the `module:function` that records it or `None`, and
  `handoff.wired` is the predicate `_validator` consults before it resolves a schema file. So an
  unwired kind is inert at both ends, the way an uninstalled schema already was.

  **Declared, not derived from absence.** Searching for a caller cannot tell "unwired" from
  "probed wrongly": a search for a kind's own name returns the English word, six files for
  `classification` and five of them prose. A missing declaration is not ambiguous. Two states and
  no third — *why* an unwired kind has no producer is a backlog fact, and a copy of it here would
  go stale the day a record lands.

  The declaration is kept honest by its own test: each declared producer is read out of the
  package's source and shown to define the named function, to name that kind's own constant, and to
  be called. A renamed or dead producer therefore fails as a defect rather than demoting its kind
  to unwired, which would hand the fail-open answer straight back to absence. (basicly-u2hl.59)

- **The board snapshot now carries the `units` and `graph` sections, so a board can draw
  the work rather than only count it.** `units` is one field-selected row per drawn record
  at five fields, `title` the only prose admitted and bounded so a description cannot
  arrive by being called one; `graph` is the dependency edges among those records as
  triples. Both are the active cut rather than everything the log holds, which is the
  population C6 priced the payload on. Neither costs a second read: they come out of the
  one fold and the one event list the producer already had, and the edge reader is bound by
  test to the kit's own reader so a retraction cannot drift between them. `units` carries
  no `ready` and no `phase`, and `backlog` still carries no `ready` or `blocked` - each is
  the tracker's own derivation, and a second spelling is how two derivations come to
  disagree (`basicly-vhixrn`).

- **`basicly tracker write -- <subcommand> ...` makes one hand-authored tracker write through
  the engine seam.** Editing the append-only event log by hand appends events nothing
  validated, to a store with no undo; spawning a tracker binary beside the engine has the same
  effect, and three records on this repository's own tracker arrived that way and were the whole
  of what its store comparison could not reconcile. The verb routes the argv down the path the
  engine's own writes take, so the read-only guard, the argv classification and the event
  translation all apply to a human's write, and the seam's refusals land **before** anything is
  recorded: an unresolvable tracker mode and an argv the translator cannot represent are both
  refused ahead of the write rather than after half of it. The `work-tracker` skill names the
  verb, which is what makes it reachable to a dispatched agent rather than merely present
  (basicly-vkh0.24).

- A `pipe-status-guard` PreToolUse hook refuses reading a pipeline's exit status when a
  pass-through filter ends it (`cmd | tail` reports tail's status over a failed gate);
  it fires only where the status is actually read and names the redirect-to-a-file repair.
- `falsify-first` gains the rule that a probe must exclude the file defining its own
  vocabulary: the instrument is not a member of its own population. (basicly-xkqxp9)

- **A `mermaid` verify check draws every committed diagram with the renderer the reader's
  browser runs.** The architecture document carries 16 mermaid blocks and the README one, and
  nothing looked at any of them: a block with an error renders as a red box on the hosting site
  while every gate here stayed green. One revision named a `sequenceDiagram` participant `Loop`,
  which collides with mermaid's `loop` keyword — a parser caught that one, review did not.

  **The criterion is renders, not parses, and that distinction is measured rather than assumed.**
  `mermaid.parse` stops at the grammar and never runs the diagram's own `draw`. Three blocks
  parse clean and refuse to render on this version: a subgraph whose id repeats a node id, a
  `gantt` task with an unparseable date, and a `stateDiagram-v2` note on a state that does not
  exist. A check written to `parse` would have passed all three, and the tests run those three
  through both instruments so the claim stays a measurement.

  **The renderer is pinned to what the hosting surface actually serves.** GitHub Pages publishes
  `site/`, which holds no markdown, so it renders none of these blocks; the surface a reader sees
  is github.com's own markdown view, which draws mermaid from
  `viewscreen.githubusercontent.com/markdown/mermaid`. That bundle runs mermaid 11.16.1, so
  `package.json` pins 11.16.1, the check prints both numbers on every run, and a drift between
  them fails rather than being logged — a check pinned to the wrong renderer is a gate that
  agrees with itself. Nothing skips: a missing node, a missing `npm install`, a renderer that
  writes no usable report and a tree holding zero blocks all exit non-zero, because a skip and a
  pass are the same line in a log and an empty population is the collector breaking.

  The cost is a dependency addition an owner approved: `mermaid` and `jsdom`, 147 packages, no
  browser download — `@mermaid-js/mermaid-cli` was rejected for its `puppeteer` peer dependency
  (basicly-yy82zy).

- **The supervisor pass line now states each runner's own health and drift.** `basicly health`
  scored every agent off the run-record log and nothing in the engine read it, so a runner whose
  failure rate had moved was visible only to whoever ran the command — never to whoever reads a
  pass, where the band and spend numbers already are. `supervise.health_coverage` adds two lines
  beside them before anything dispatches:

  ```text
  health:   claude 0.78 over 163 runs (fail 18%, rework 17% — 18 bead(s) re-dispatched); manual
            0.99 over 194 runs (fail 0%, rework 2% — 3 bead(s) re-dispatched)
  drift:    REGRESSED claude: fail 80% over the recent 5 vs 16% over 158 baseline runs (+0.64)
  ```

  That is this repository's own log on 2026-08-14, not an illustration.

  It is **observability, not a gate**: a pure in-process read over
  `.basicly/usage/run-records.json`, so it spawns nothing, meters nothing and refuses no lane.
  D23 (`docs/requirements/factory-loop.md` §15.7) makes a signal with no recorded correct firing
  reportable rather than blocking, and this one has never fired in anger. The drift half prints
  both window sizes, because the flag only means anything with enough runs on each side of it.

  A repo with no log says so — `no run-records yet` — rather than printing a zero (`basicly-zdtx`).

- **`basicly tracker show <id>` answers what a record blocks, what blocks it, and what its
  children are.** Neither the engine's command nor the kit's own `show` rendered a single edge:
  both returned the folded record's seven keys with no `dependencies` and no `dependents`, while
  the engine's internal reader answered both directions off the same edge events in the same
  store. So no command-line surface answered the dependency question one record at a time —
  which is the question an agent orienting through the CLI asks first, and the reason a snapshot
  producer built over this surface would have emitted a graph with no edges.

  Both surfaces now carry both keys. Each edge names its type and the other record's status; a
  dependent also carries its title, because a caller listing children has no second read to
  reach for. **Both keys are always present and empty when the record has no edges**, so absence
  is distinguishable from a surface that never rendered them — the failure that prevents is a
  reader taking a missing key for "no blockers". A test holds the two producers to one shape over
  three records including a dangling edge, because they are two producers and not one: the kit
  cannot import the engine, so no single implementation is available from that side. The
  `work-tracker` skill, which listed six keys of a folded record, names both (basicly-ztik9a).

### Changed

- **The reader that reports a truncated handoff artifact now lives with the recorded form,
  and `handoff.py` is back inside the module size cap with no frozen baseline.** The
  cut-violation lookup moved from `basicly.handoff._cut_violation` to
  `basicly.artifact_record.cut_violation`: reading the retired `[harness-artifact]` marker off
  a stored row is the recorded form's job, and the ruling only needs the reason it hands back.
  Behaviour is unchanged — a body the per-event text cap cut is still refused naming the
  truncation and both byte counts, rather than reported as a schema violation. `handoff.py`
  falls 4504 -> 3946 tokens under the 4000-token cap, so the baseline `basicly-u2hl.59` froze
  it at is deleted rather than left licensing regrowth, and its prose share is unchanged at
  65.4% because the extracted unit was within a tenth of a point of the module's own share
  (`basicly-09lc5o`).

- **A supervised implementer now forks the session its predecessor seeded** instead of
  re-reading the repo from zero. Implementer and repair inherit; reviewer, validator,
  decider, retrospector, curator and decomposer stay cold, because independence is what
  those roles are for. Claude only, and a pruned seed re-seeds rather than losing the round. (basicly-2kh170)

- **A generated path now declares its own rebuild command, and a partly generated file
  is safe to declare.** `[worktree] generated_paths` and `[worktree] regenerate_command`
  are replaced by one keyed table, `[worktree.regenerate_commands]`, mapping each
  generated path to the argv that rebuilds it. The old keys are refused by name, because
  one repo-wide command was silently a no-op for any artifact it could not write — this
  repo declared `basicly build` and the implementation plan's `docs-claims` block was
  rebuilt by nothing. A landing rebase now runs each conflicted path's own command, and
  bounces to the lane rather than staging a path whose rebuild left a conflict marker
  behind, so a file that is generated in one marked block and hand-authored around it can
  be declared without risking the hand-written half (`basicly-3w51`).

- The context-occupancy meter moved to its own module below `loop` and `supervise`, so
  the engine's declared `loop -> supervise` import cycle is gone and the layering
  contract no longer carries its exemption. (basicly-bom07a)

- The decompose-plan skill tells a plan to name a child's own fragment file instead of a directory glob, and the work-tracker skill records that a status a record once held cannot be rewritten (reactivate with in_progress). (basicly-d7rxd4)

- `basicly brief <id>` now names the ground the lane may not touch: the paths each still-open sibling of its root declares, the paths this landing admits from the lane itself, and `.basicly/usage/needs-input.json` with fact `scope` as the route when the work genuinely needs a sibling's path. A brief for a lane whose root has no open scoped sibling is unchanged. (basicly-dy4f94)

- **BREAKING: the `architect` agent can write, and the one file it may write is the
  architecture document.** `tools` is a vendored consumer surface — `basicly install` projects
  it into `.claude/agents/` and `.github/agents/` — so a consumer who upgrades gets an
  architect whose tool list is `[Read, Grep, Glob, Bash, Write, Edit]` where it was
  `[Read, Grep, Glob, Bash]`. The role named for architecture could previously only ever
  return a backlog about a document somebody else had to write.

  **The narrower constraint is now in the role's instructions rather than in its tool list**,
  and that is the part to read before upgrading: the agent is told it writes exactly one file,
  the architecture document, and is read-only everywhere else, but nothing in the projected
  `tools` allowlist enforces the *which file* half. If your repository depended on this being
  one of the agents that mechanically cannot edit, that is what changed. The trade-off is
  recorded rather than hidden: a document author differs from a tree surveyor in both tools and
  artifact, so it could have been an eighth role, and widening this one was the choice taken
  (basicly-e2mz.23).

- **The always-on instruction layer now says what counts as *authority* when checking whether
  a capability already exists.** Its reuse rule said *"grep for the helper, skill or gate
  before proposing one; absence needs a probe"* — and an agent followed it, grepped the
  config file, read `--help`, and concluded a feature was missing that had shipped long ago.
  The key it needed is read by the config loader and appears nowhere in the config file, so
  every honest reading of the documented surface said "absent".

  The rule now reads: **prove a capability absent before building it; the authority is the
  code that reads it, not the docs or `--help`.** A live key can be undocumented, and a
  missing flag is not a missing feature.

  It was added by **removing**, not appending — the layer had eight characters of headroom on
  its tightest surface, and the tightest surface binds for anything always-on. The retired
  fragment was a generic retrieval ladder: *"find files by name, localize with focused
  search, read only the ranges you need."* That is agent hygiene rather than repo knowledge,
  and reading the narrow range and stopping is precisely the habit that hid the key. Retired
  rather than deleted, so the reason stays on the record.

  Net effect on every projected surface is smaller, not larger: headroom rose from 107 to
  224, 209 to 326, and 8 to 125 characters. (basicly-grpzkw)

- **A `change-summary` artifact carries a changed-path count and digest instead of the
  path list.** The list was the only field that grew with the diff — 4096 of the largest
  recorded summary's 18555 bytes were sorted paths — and it is the only field a reader can
  recover from the `commit` the same payload carries: `git show --name-only <commit>` for a
  build that committed once, `git log --name-only <base>..<commit>` otherwise, checked
  against `changed_digest`. A 400-file landing now stores a body under 1 KB. Summaries
  recorded before this are still accepted, so nothing already handed on is refused
  (`basicly-gvlpxm`).

- **The event log's durability bound is measured rather than asserted, and the defect it was
  filed for does not exist.** `events.py` states the choice - no `fsync`, the push is the
  durability boundary - and nothing exercised it, so the bound behind that sentence was a
  claim. It is now five tests. What they establish:

  The append path asks the platform for no sync at all: a spy over a whole `append()` of five
  drafts counts zero `fsync` and zero `fdatasync`, against a control that counts one on a
  deliberate sync, and a tokenized scan excluding comments and strings finds no sync call on
  the write path - so the module docstring's own sentence cannot satisfy the probe. An
  interrupted batch is a **whole-line prefix**, never a hole and never a tear: a batch under
  one buffer chunk is all-or-nothing, and a larger one loses a suffix of complete lines that
  folds with no fork and no quarantine.

  **That refutes the record this was filed under.** `basicly-vkh0.30` holds sequences 1-8 and
  10-34, and the two survivors around the gap are **one file line and 525 microseconds apart**,
  while one append over that ledger measures 54-61 ms - so they were minted in one batch and
  written by one call. A partial batch truncates a suffix, so an interior line whose successor
  survives cannot be lost that way, and **an `fsync` would not have prevented it**. The loss
  happened after the bytes were in the file. The class moves from an unflushed write to a
  post-write mutation; the cause stays unidentified, as the record said.

  The useful half is that the next one is already detectable and is now pinned. The event above
  a hole carries totals a fold of the survivors cannot reach, and the next append restates from
  the fold, so exactly one event disagrees - measured live as one disagreement across 6,263
  events, one sequence hole, nothing quarantined. `BUFFER_CHUNK_BYTES` is asserted against
  `io.DEFAULT_BUFFER_SIZE`, having had exactly one occurrence in the tree before this: its own
  definition (basicly-mbkqxi).

- Worktree provisioning now copies `node_modules` from the base checkout or a sibling worktree whose `package-lock.json` is byte-identical, instead of running `npm install` in every lane; a differing lockfile still installs in full. Measured on this repo: a second worktree provisions in 1.4s against 6.2s. (basicly-oqspon)

- **Every agent source must declare a model tier, and `catalog lint` now refuses one that does not.**
  The tier vocabulary is `low`, `medium`, `high`, `maximum`. The rule it enforces is that a dispatch
  with no resolved tier is a defect rather than a default: an omitted tier inherits the spawning
  session's model, which is usually the most expensive one, so the routing rule defeats itself in
  silence.

  **A consumer inherits this.** An overlay agent under `.basicly-local/agents/` that declares no
  tier now fails `basicly catalog lint` with a message naming the file and the allowed values. The
  check walks every agent root, so core and overlay get the identical diagnostic — the asymmetry
  where a rule bound on core sources and not on overlay ones is the same one already closed for the
  tier vocabulary.

  Two shipped roles had no tier and now do. `code-reviewer` and `security-auditor` are both `high`,
  each argued against the tiers the other roles already declare rather than assigned: the
  hand-invoked review path must not be weaker than the engine path on the same diff, and a role with
  read-only tools has no external oracle to check its own inference, so its failure mode is a silent
  false negative.

  **What this does not do, stated because the gap is easy to misread.** The declaration is now
  mandatory and checkable. It is not yet effective: no spawn in this repository reads the tier, and
  `basicly-a3yi` is the open work that injects it into a projected surface. A declared tier reaches
  no model today (`basicly-plhx`).

- **The set of handoff artifact kinds is written down once.** `handoff.PRODUCERS` is now the
  only enumeration of it: the schema suite derives the kinds it exercises from that declaration
  instead of keeping a second hand-maintained tuple beside it, and the one declared kind with
  no schema authored for it is named against what the schema directory actually lacks. A ninth
  kind added to the declaration is exercised by construction, or named — it can no longer enter
  one list, miss the other, and read as a live contract because it appears in a list
  (`basicly-qnt8ng`).

- **The harness board's design now makes the `harness-board/v1` snapshot the only interface, and
  the contract readable without basicly.** `docs/requirements/harness-board.md` is revised so every
  consumer reads a snapshot document and nothing else, basicly's producer is one implementation
  rather than the definition, and a foreign producer gets a stated six-clause adapter contract plus
  a conformance kit that proves it. Two success claims were measured false and are fixed with a
  named remedy: `basicly board validate` answers `not-installed` and exits 1 in a directory with no
  catalog, so the check that was supposed to prove independence *was* the runtime, and the contract
  was distributed only to repositories that had already installed it. The remedy is a standalone
  single-file conformance script under `.basicly/core/kit/board/`, and the snapshot schema freezes
  under its own `harness-board/vN` version rather than folding into basicly's semver. Wall mode and
  the action surface are back in scope with the superseded four-unit decision recorded rather than
  deleted, the conformance kit moves from last to second in the build order, and the marker-family
  set and the wall's idle state are settled by measurement. **What this means for a consumer:** a
  repository that never runs `basicly install` can emit a conforming snapshot from whatever work
  tracker it already has, check it under a bare `python3`, and get a working board
  (`basicly-rn0o.10`).

- **A record may no longer be closed against a demonstration command that selects no test.**
  The plan gate checked the `demonstration` field's *form* — present, one line, something
  backticked — and never ran it, so a `uv run pytest <file> -k <expr>` whose expression matches
  zero tests passed. Measured over one session, five records were closed or worked naming
  exactly that, against positive controls collecting 210, 142, 87 and 23 tests in the very files
  they named: every real regression existed under another name and passed. So the field was
  refused for being absent and accepted for being wrong, and a third form rule could not tell a
  command that selects nothing from one that selects everything.

  `demonstration_proof` runs the criterion as `pytest --collect-only` with an allow-listed argv
  and refuses only on pytest's exit code 5, *no tests collected*; a missing instrument fails
  open rather than refusing an honest plan.

  **Where it refuses is the load-bearing part.** The first cut refused at plan time and was
  wrong: probed against three records filed that morning, two honest plans were refused, because
  at decomposition the test does not exist yet. Plan time now *reports*, in one line naming the
  children whose demonstration collects nothing and saying that this is fine for a test the plan
  will write and a typo otherwise. The **closing** advance refuses, ahead of every side effect,
  on the ground that a record claiming to be done was supposed to have written the test it
  names by now — and the refusal says so, with the two repairs. Measured over this repository's
  backlog when it landed: 17 records carried a demonstration, 1 collected nothing and was open,
  and 0 closed records would have been refused (basicly-u2hl.58).

- **The owned tracker's event vocabulary splits: `note` carries prose, `checkpoint` and `artifact`
  are typed machine state the fold reads by name.** One kind carried both before — 2,667 of this
  repository's 5,752 ledger events are `comment` [measured 2026-08-18], holding the prose a human
  wrote *and* every marker the loop derives state from — so a reader could not select machine state
  without grepping a free-text body, and the fold could not refuse a malformed marker.

  A folded record now answers two more questions directly: `checkpoints` maps an approved
  checkpoint to the approver the event named, and `artifacts` maps a handoff artifact kind to the
  last body recorded under it. Both are carried in the derived `snapshot.jsonl` and in a rotation
  checkpoint, because the resumed fold reads a checkpoint rather than the archive: one that dropped
  `checkpoints` would read an approved item as never approved. An artifact body sits outside the
  free-text cap, so it is stored whole rather than cut at 4,096 bytes.

  **`comment` is aliased, never retired, and no line on disk changes.** The log is append-only, so
  every `comment` event stays exactly as it is and folds to the same work log a `note` folds to —
  asserted as state equality between two ledgers written in the two spellings, because the
  unknown-kind skip path would have silently dropped the prose history and the checkpoint markers of
  every item older than this change. The kit's own writer records `note` from now on; the `comment`
  subcommand keeps its name, which is a consumer surface and moves under its own window.

  **What this does not do.** The `br` mirror seam still writes `comment`, deliberately: the reader
  must accept both spellings before any writer switches. The remaining kinds of the specified
  vocabulary — `decision`, `scope`, `wait`, `grant`, `rework`, `sizing`, `classification` — and the
  reader that resolves an existing marker body to its typed kind are not here; nothing yet reads a
  checkpoint or an artifact off its kind rather than out of prose (`basicly-vkh0.30`).

### Removed

- `docs/requirements/factory-loop.md` is deleted. Its five undocumented decisions live in
  the architecture as D-37 to D-41; D33's branch-home clause is superseded inside D-26.
  Every live code, gate and config citation now points at the architecture section that
  carries the rule; dated history keeps its original wording. (basicly-1hp91f)

- **BREAKING: the `code-reviewer` agent is removed; `reviewer` supersedes it.** `code-reviewer` was
  projected into `.claude/agents/` and `.github/agents/` and vendored to consumers by `basicly
  install`, so this deletes an agent you may be invoking by name today. `reviewer` does the same job
  with the stronger contract: it reviews **one named lens** and reports on that axis alone, with a
  severity on every finding and no ranking merged across lenses — a change can pass one axis and
  fail another, and reranking lets the strong axis mask the weak one (`basicly-e2mz.5`).

  **What to do.** Ask for `reviewer` instead, and name the lens you want: `correctness` or
  `security`. Those two are the whole vocabulary. If you name none, it takes one, says which, and
  answers for that axis alone rather than covering both in one reply. It fetches its own diff
  (`git diff HEAD`, or the range or component you name), so the ad-hoc path that `code-reviewer`
  served still works without a VALIDATE dispatch behind it.

  **The old name still resolves.** `roles.resolve_named_role` redirects `code-reviewer` to
  `reviewer` before it checks whether the file is there, so a caller holding the retired name gets
  the replacement rather than a silent fall back to an unspecialised runner. The supersession is
  also stated in `reviewer`'s projected `description`, which is the surface your host matches for
  delegation and lists to you.

  **One thing `basicly install` will not do for you.** Agent projection prunes a projected file only
  when a technology selection excludes its source, so an existing install keeps an orphaned
  `.claude/agents/code-reviewer.md` and `.github/agents/code-reviewer.agent.md` after the upgrade.
  Delete those two files by hand. A fresh install never writes them.

- **The external tracker binary and its store are gone from the runtime path entirely.**
  The cutover ladder collapsed to its last rung: `[tracker] mode` now accepts exactly one
  value, `owned`, and the `external` and `dual` modes are gone with the store they named.
  The engine reads and writes the owned append-only event ledger under `.basicly/ledger/`
  and nothing else. The `.beads/` directory, its ignore rules, the binary's installer, its
  tool skill and the five skills that named it are all removed, and the commit gate reads
  the owned ledger instead. **What this means for a consumer:** installing basicly no
  longer installs, pins or upgrades a third-party tracker binary, and no command shells out
  to one. The `mode` key itself is kept rather than deleted from the schema, so a repository
  that already committed `mode = "owned"` is not refused as declaring an unknown name
  (basicly-vkh0.42.7).

### Fixed

- **The Python guidance no longer tells an agent to write a waiver the gate refuses.**
  `python-guidelines` is path-scoped on `**/*.py`, so every agent touching Python loads it,
  and its waiver recipe was three weeks stale in three ways at once. It omitted the kind, so
  its literal example parsed as unclassified and `waivers.py` rejected it - *states no kind,
  so nothing says whether this is permanent or owed back*. It named `waiver_count` under
  `[tool.module_size]` in `pyproject.toml`, the shared anchor that bounced three of five
  lanes on one day and that a per-record `count_delta` in `basicly.d` replaced. And it never
  mentioned rebaselining, which is the ordinary permitted route - already used 50 times
  across 26 entries, requiring a reason and a base commit, counted and printed on the pass
  line rather than silent.

  The cost was measured, not supposed. Three of four agents in one parallel pass
  independently reported the two size ratchets as a systemic blocker and spent budget on
  them rather than on their task. One earlier unit was a total loss to it: it enumerated all
  8.4 million subsets of a file's 26 natural blocks against the gates' own measurement
  functions, found 225,756 that satisfy both ratchets and not one that is a nameable
  responsibility, and reverted - on a margin of 28 prose tokens.

  The guidance now gives the economics before the remedy. **Extracting is not free and two
  in three natural cuts make it worse**: removing a unit raises the parent's prose share
  whenever the unit is prose-lighter than the parent, so a cut that satisfies `module-size`
  breaks `comment-density`. Measured over 3,588 real top-level definitions in the 68 frozen
  oversized modules, only 34.4% are prose-heavier than their parent and so satisfy both at
  once. Then rebaselining, with its two required inputs. Then the waiver, in both accepted
  spellings - `cohesion:` for permanent and `cost(<record-id>):` for debt that expires when
  that record closes. And the trap that makes the obvious move wrong: **a waiver on a frozen
  module replaces its frozen entry outright**, so waiving a module far above the cap deletes
  its ceiling to buy a few hundred tokens.

  Checked by feeding every waiver example in every surface to the gate's own parser rather
  than by reading them - three examples, zero unclassified, on the catalog source and both
  projections. Sweeping the whole file instead of only the edited passage is what found a
  third stale kindless example that the original finding had not named. (basicly-03ykuf)

- **A supervised pass now dispatches every ready lane while the review queue has room.** The
  downstream-WIP bound charged a pass for its own admissions, so six ready lanes under a limit
  of 5 started 5 and refused one against a limit nothing stood at. `wip.admit` gates on work
  already downstream: below the limit all start, at it none does. (basicly-08rnmd)

- **A lane that is running no longer renders as one that has done nothing.** The board's
  in-flight card carried five of the sixteen properties the snapshot contract declares, so
  five of its six cells read `not measured` while the supervisor's own terminal printed
  those very figures for that very lane in the same second. The cause was the tier it read
  from: the card was built from the tracker binding alone, and that binding holds only the
  **last finished run** — which a lane on its first dispatch does not have.

  Three tiers now supply it, each asked for what it actually holds. The live event stream
  holds what a running lane has spent and the last thing it said; it is process-local to
  the supervisor, so it answers where the producer is the supervisor's own tick and is
  empty elsewhere rather than zero. The last run record holds a finished dispatch's cost,
  occupancy and duration exactly. The tracker binding holds the branch, the status and the
  agent.

  **A live lane does not inherit the previous dispatch's figures**, and that is the whole
  care in the change. Cost and occupancy are per-dispatch, so carrying them forward prints
  last run's spend under a heading that says the lane is running now. The agent and the
  model do carry, because a lane keeps its runner between dispatches.

  The activity line is the field with no substitute. Elapsed time and spend say a lane is
  alive and expensive without saying whether it is stuck.

  One rule was almost broken by its own implementation. Tokens has two sources and the
  live one wins while a lane runs, and preferring it on *truth* rather than on *presence*
  handed one window straight back to the previous dispatch: a lane's stream is published
  the instant the dispatch starts, so it reports a real `0` until the first turn is
  metered, and a falsy test resolved that to the last run's total — a card reading ten
  million tokens in a lane's first second. Tokens now obeys the same rule as cost and
  occupancy, and two tests pin it, one of them the window with a previous run to fall back
  to. The falsy form kills two of the three, so they discriminate on the rule and not on a
  value.

  Live elapsed time is deliberately still absent: no start time exists on the lane's
  stream, on its tracker view, or anywhere on disk, because the run record is written after
  the process ends. That is recorded as a follow-on rather than left as a silent gap. (basicly-0hxck3)

- The board action band no longer alarms on a checkpoint a live grant already delegates, or one whose record has closed; a queued decision still renders regardless of any grant. (basicly-0i86tl)

- **The wall board no longer cuts a region off the screen when a producer emits one more of
  anything.** The layout stated six pixel row heights, each measured against the tallest content
  that row could hold *on the day it was written*. The fixture behind it carried 12 gate checks;
  this repository's own snapshot carries 36, so the gate strip grew four rows, pushed `HEALTH`
  past the bottom of the footer, and cut the caption under the loop strip to a partial line.
  Measured against the pre-change template, the repository's own snapshot clipped **five** of the
  eight regions - `head`, `loop`, `foot`, `tick` and `inv` - and four of them were already one
  line short on the 12-check fixture the layout shipped green against.

  Every row is now the height of what it holds, and what it holds is bounded by a capacity the
  model states. `GATES` draws a reserved grid of `GATE_COLUMNS` x `GATE_ROWS` cells whether or not
  the checks fill it, so the strips below it cannot move when the count above them changes, and it
  says `+N more checks` for the rest. `HEALTH` and the priority histogram gained the same
  treatment - one is a line per agent and the other is keyed by the producer's own label
  vocabulary, which the schema deliberately does not close, so neither had a length the page could
  assume. The gate strip's mode and stamp moved from two cells to the strip's caption, because a
  two-line cell among one-line ones takes a row the grid had allotted to a check. A lane card now
  puts its id and its phase on one line and its six figures on three, because the in-flight row is
  the one region that absorbs the wall's slack.

  **A pixel tuned against today's count is the same defect one number along**, so the row test
  asserts that no wall row states a length at all, and a new `dense-v1` fixture puts every capped
  population over its cap at once - 40 gate checks against the tree's 36, six agents, ten priority
  labels, seven lanes, all seven phases counted - and asserts each one names what it dropped. Both
  assertions fail on the pre-change template and model. What a test cannot show is that the result
  fits 1080px: that was measured by rendering headless at 1920x1080 and 1200x900 and reporting
  every element whose scroll size exceeded its client size, across five fixtures and the
  repository's own snapshot. Zero, against five clipped regions before. (basicly-0jzq6g)

- **A running lane's card now shows the unit title, its phase and how long it has run, and its full activity note.** The card led with the tracker's own status and a bare id even while an agent worked, and a parked lane's stale tokens still drew the pulse of a live one; it now names the unit, states liveness plainly, and expands to the note in full. (basicly-0xtzf1)

- A landing now asks `release-notes` about the lane's own still-open record and refuses before the merge when it owes a note, instead of admitting the lane and failing the commit that closes it once the worktree is gone. (basicly-18iz59)

- `basicly loop advance` no longer blocks for input when a repair brief is stale against the branch head. The read that judges it stale has already consumed it, so there is no gate left to re-run: the advance now discards the brief, records why on the lane, and continues to the landing in the same invocation. (basicly-1djm17)

- **A repair that re-lands from validate records the `change-summary` for the landing it just
  performed.** The landing path has two merge call sites and only one recorded.
  `loop._verify_and_land` merges and calls `_record_change_summary`, which after
  `basicly-gvlpxm` correctly records the head the merge took; `loop._repair_from_validate`
  called `merge.merge_worktree` directly and recorded nothing. So after any repair re-land the
  artifact still described the first landing - `gvlpxm`'s own defect statement word for word,
  reached by the other route. `gvlpxm`'s own repair demonstrated it: its summary still names
  `d3422f81`, the pre-rebase head, while the fix reached main as `7381a145`.

  The changed paths are read **before** the merge, which is the ordering `_changed_paths`'
  docstring requires - afterwards the changed set is whatever else landed alongside - and a
  failed merge records nothing, leaving a true summary of the first landing rather than
  replacing it with a summary of nothing.

  **The record posed a design question and declined to answer it; its acceptance criteria
  answer it.** The two readings were that a re-land should re-record, or that the phase model
  is wrong to let a merge happen outside the state owning the artifact. The criteria choose the
  first, and it holds on its own terms: `handoff.record` is content addressed rather than write
  once, so the corrected payload is a second event and nothing is overwritten.

  **Nothing exercised this path at all.** A search of `tests/` for `_repair_from_validate`'s
  own block message returns nothing, against a positive control finding the string in
  `loop.py` - which is why the missing call went unnoticed through two records about the same
  artifact. The first test pair written for it did not discriminate either: reading the paths
  *after* the merge still passed, because the fixture pinned `branch_changed_paths` to a
  constant. The changed set now differs across the merge by injection, so *when* it is read is
  observable, and that mutation fails.

  `tests/test_handoff_states.py` crossed the 4,000-token cap under the new pair, carrying a
  third responsibility by then. The entry-refusal tests moved to `tests/test_handoff_entry.py`,
  their second move for the same five tests - which is `basicly-e2r08j`'s mechanism exactly:
  every split raises both halves' prose share, so the module that receives a section is the
  next one to overflow (basicly-3katht).

- A landing that fails its verify gate now briefs the repair with each failing check's own command and captured output instead of the whole-suite command and an empty string, and `verify-run.json` no longer records a blank `detail` for a failed check — it names the argv that reproduces it. (basicly-3oxf0d)

- **The two vocabularies sharing the provenance key are reconciled, so every folded edge is
  accounted for.** `migrate.PROVENANCE_KEY` and `provenance.KEY_LABEL` are literally the same
  string: the engine's write seam stamps *who wrote the event* into the field the fold reads as
  *how strong the evidence is*. Two axes, one name, and never reconciled. Measured on this
  repository's log: 142 edge events carried `engine` or `dual-write`, folding to 133 edges
  disposed `decide` for want of a vocabulary rather than for want of a fact, which is why
  `gating_edges` read 932 of 1065. It now reads **1065 of 1065**, and `unknown_labels` is
  empty.

  The two writer identities gate because of what they mean, not as a convenience: an event the
  engine's own seam appended is one a command asked for, which is the claim `EXTRACTED` makes.
  This widens the gating set by **two exact strings** and keeps the rule that only an exact
  known string gates - a near miss - `engine` with a trailing space, `dual-writer` - still routes a decision, and
  a test asserts that, because a prefix match here would be a fail-open on the one gate that
  decides whether an edge may hold up a landing. The blast radius was measured before the
  change: `gating_edges` has no production consumer, so resolving the 133 could not start
  gating anything today.

  They are counted in a new `EdgeFold.writer_labels` rather than folded into `unknown_labels`,
  because an edge that carried a writer identity never carried an evidence label and one count
  for both would say it did. The agreements the kit cannot enforce for itself - it may not
  import `basicly` - are pinned from the test side, which is the only place that can see both:
  `WRITER_LABELS == {owned_write.OWNED_PROVENANCE, mirror.MIRROR_PROVENANCE}`, and
  `KEY_LABEL == migrate.PROVENANCE_KEY`, so a later split of the key fails there first.

  This needed `provenance.py` split: it sat at 7,890 tokens, exactly its frozen baseline, so
  the vocabulary could not gain an entry. It is now 6,686 with the vocabulary and the payload
  key names in `labels.py` at 2,979. **A real gain beyond the size:** `provenance` and
  `differential` read one `DIALECT_KEYS` table instead of two copies, which is
  `basicly-oii83r`'s root cause removed rather than patched on both sides. Two standalone-kit
  fixtures enumerate the files a consumer copies, and both refused the new module until it was
  named - the control working, on the one constraint the kit cannot check from inside
  (basicly-493g5f).

- `--allow-retry` no longer degrades an L3 session to L2: the session-wide escalation
  scan now counts charged rework (attempts minus granted allowances), matching every
  other consumer of the cap. (basicly-54t8w5)

- **A repair brief the branch has moved past is refused as stale, and a repair that committed
  nothing is named rather than charged.** Observed on `basicly-gvlpxm`: its worktree still held
  a brief asking for the *post-regeneration branch head*, which had been fixed and landed hours
  earlier as `merge.MergeResult.landed_head`. Advancing would have dispatched a full metered
  repair for finished work. Nothing invalidated a brief when its defect closed by another
  route - not the landing that carried the fix, not the gate, and not the brief's own reader.

  **The wedge, which is why this was not merely wasteful.** A repair that finds nothing to do
  commits nothing, so the branch carries nothing its base does not hold, so the next advance
  takes the same branch and the same brief again. The brief is consumed on read, so the
  following advance falls through to `_rework` and charges the last slot for a round with
  nothing in it.

  The signal needed no clock. A brief now records the branch head it was written against, and
  a head that has moved means that work landed by some other route - the only fact that changes
  when work lands. Both halves fail **quiet** on anything short of proof: a brief written before
  the field existed carries no head, and a ref that will not resolve answers None, and neither
  is evidence of staleness. Refusing a repair on the reader's own uncertainty would strand work
  a red gate really does owe, which is the opposite failure and the more expensive one.

  **Where the code went was decided by a linter, and it was right.** `_repair_in_place` sits at
  exactly the six-return budget `ruff` PLR0911 allows - the same budget that forced
  `_repair_outcome` out of it under `basicly-dbbh` - so the staleness refusal widens the
  existing early-out rather than adding a branch, and the committed-nothing check went into
  `_repair_outcome`, whose stated job is what a finished repair leaves the loop blocked on. Both
  refusal messages live in `repair_brief.py` beside the predicate that raises them rather than
  at the call site, and a `landed=(branch, head)` tuple collapsed to a branch name once it was
  clear the brief already records the head to compare against (basicly-59fkfu).

- **A close carries its reason onto the record, and a create naming no title is refused.** Two
  defects on one surface, both found by using it: `basicly tracker write -- close <id> --reason
  "..."` printed `recorded:` and the reason went nowhere, and `basicly tracker write -- create
  --help` **minted a record** carrying nothing but its provenance.

  The reason was dropped by `mirror._close_drafts`, whose docstring justified not mirroring it
  *as a comment* - correct, since br records it as a field, and a comment row would be a
  difference the mirror invented rather than found - and was silent on the field. The kit
  already models it (`commands.CLOSE_REASON_FIELD`) and `commands.close` writes it, so the
  route existed and nothing used it. **Measured on this ledger: 119 closed records carry no
  reason and not one of them predates the field**, so every one is this defect rather than a
  record closed before the rule existed. The record said 109; the delta of 10 is this session's
  own closes going through the same seam and losing their reason each time.

  The create refusal reuses the pattern its sibling twelve lines away already had:
  `_close_drafts` raised on an argv naming no record, so the shape was in the same function
  group and was not being reused. A titleless record is a `created` event that states nothing,
  and `ledger_bodies` reads that event's *presence* rather than its content - so nothing
  downstream reports it, which is why the empty record survived.

  One agreement is pinned from the test side because nothing else can see both halves: the kit
  module the mirror is handed is `differential`, which exposes `events` and `migrate` and not
  `commands`, so the engine cannot read the kit's field name at runtime. A test loads
  `commands.py` by path and asserts the two are equal, the same route
  `labels.WRITER_LABELS` takes.

  `mirror.py` had 24 tokens of headroom and neither refusal was smaller, so the nine
  translations moved to `write_verbs.py` - 3976 to 845 and 3721. The seam was checked both ways
  before cutting. **The density waiver taken here is inverted from the six before it:**
  `mirror.py` did not get denser by gaining prose, it got denser by losing 3000 tokens of code,
  so the contract stayed and the denominator fell (basicly-5m2xfd, basicly-1qi0sz).

- A push no longer stashes the tracker ledger when it is the only unstaged change: `basicly hooks-build` now writes a ledger guard into the installed pre-push hook, so a hook killed mid-run can no longer drop ledger events appended while it ran. Unstaged files outside the ledger keep the previous behaviour. (basicly-6ajmrc)

- **A tracker write naming a record the ledger does not hold is refused, naming the id, instead
  of reported as recorded.** `basicly tracker write -- update <typo>` printed
  `recorded: update <typo>` and exited zero, on the one surface an operator uses to check their
  own work. Measured 2026-08-20 against a seeded ledger, the cost was worse than the report
  said. Only the flagless form wrote nothing at all; `update <typo> -t bug` **landed**, and the
  fold turned the mistyped id into a record no `create` ever minted, carrying whichever
  half-fact the argv stated. All five write verbs that reach the owned append — `close`, `comments add`,
  `dep add`, `gate report` and `update` — accepted an absent id and appended an event for it;
  `dep remove` was the only one that refused, because `basicly-he6200` had made it check the
  edge it was withdrawing. The append now reads the record set under the lock it is about to
  write through and refuses the whole batch, quoting the argv and the id it could not find.
  `create` is untouched and stays the exception: it mints its id in the same critical section
  and never comes through the append at all.

  Idempotence is unaffected, which is what makes this refusable at the seam rather than at each
  caller: a record's existence only ever moves one way, since a delete leaves a tombstone and
  the record stays in the fold, so no engine path that re-enters a state on every advance can
  meet the refusal on a later pass having got past it on the first. An edge's *target* is still
  unchecked — a dangling target is a different claim, and `merge` and `supervise` both add edges
  best-effort. One fixture relied on the old tolerance: `tests/test_gate_source.py` reported
  gates through the real seam against a record nothing had opened, and now opens it
  (basicly-6oypkd).

- **A lane a bound killed no longer reads as unmeterable.** A claude stream cut off before its result event is now metered off the per-turn usage it did report, as codex's always was, so one killed lane stops taking a granted session human-only. A halt that genuinely cannot be metered now names the dispatch and its model. (basicly-6y0tg5)

- A lane waiting for a process-budget slot is no longer flagged "may be stuck": the slot
  is granted before the stall watchdog starts, so the wait it measures is real work time. (basicly-7cdeyd)

- **The `work-tracker` skill no longer tells its reader that labelling a record is
  impossible.** The skill is projected into `.claude/skills/` and `.agents/skills/` and
  vendored by `basicly install`, so its prose is the instruction a dispatched agent follows,
  and three of its claims were false against the code in the same tree. Its refusals section
  said *there is no owned label write* and that *any instruction to label a record, a lane or
  a cut is therefore false*, while its own writes section showed the call working — and the
  call does work: the seam resolves `--add-label`/`--remove-label` against the record's own
  set under the ledger lock before translating, and the raise the bullet described is an inner
  guard on the un-resolved entry point that a user never reaches. An agent obeying the false
  half refuses `basicly loop supervise --label`, which is the multi-lane selection mechanism.
  The corrected bullet states the constraint that is real instead: a label write names exactly
  one record, so an `update` carrying a label flag and two ids is refused while every other
  `update` flag still applies to as many ids as the argv names.

  The second: the ready set was described as the records that are *open*, unblocked and not
  deferred. It is every record that is neither closed nor deferred, has no unclosed blocking
  dependency and has no children — **`in_progress` is in it**, because a claimed record is
  still the work, and a reader who believed otherwise would skip exactly the record a lane is
  holding. The third, that `create` without `--json` is refused, is gone. Nothing tests skill
  prose, so no gate saw any of the three (basicly-7wlhlp).

- `basicly install` validates `--technologies` before it writes anything, so a refused
  value can no longer leave a half-installed target behind. (basicly-859cqk)

- **The context window a dispatch is metered against is read off the adapter's own stream, so
  a consumer stops inheriting a stale constant.** `runner.py` shipped `claude: 200_000` while
  this repository's own `basicly.toml` raised it to 1_000_000, so a repo that installed the
  harness and did not hand-write `[runner.context_windows]` metered against the very figure
  whose staleness had put the finalize trigger at a fifth of its intended point here — lanes
  recorded occupancies up to 223_221 against a declared 200_000, and the override hid that
  from anyone measuring locally.

  **The remedy is not a bigger number.** Probed against claude 2.1.233 on 2026-08-15, a single
  dispatch reported *two* windows on its own stream — `claude-haiku-4-5` at 200_000 and
  `claude-opus-5[1m]` at 1_000_000 — so the window is a property of the model, not of the
  adapter, and no per-adapter constant can be right for both. `context_window.resolve` is now
  an order of preference: a window you declared wins, because the record has to explain the
  threshold the engine acted on; then the window the adapter reported for this dispatch,
  resolved by the model of the final turn rather than the first or the largest; then a dated
  shipped default; then a refusal. **`unmetered` is a real recorded answer**, not a fallback:
  codex and copilot report no window at all — established against positive controls, codex's
  `turn.completed` usage block is present and carries none, copilot's `modelMetrics` is
  present on 6 of 6 local stores and carries none — so neither ships a figure, and a dispatch
  on either records that it could not meter rather than assuming one.

  Every shipped default now carries the probe that read it and the day it was read, and
  `stale_declarations` fails a default that has neither, that disagrees with its own recorded
  probe, or that is past a 180-day re-read bound. That is a calendar falsifier: the existing
  one needed a lane to record a contradiction first, which means paying for it
  (basicly-89hm).

- **`basicly worktree cleanup` decides on content instead of ancestry, so it stops reporting
  every correctly landed worktree as unmerged.** The check was `git branch -d`, which answers
  ancestry, and ancestry is not what makes a branch safe to discard: a lane that queued behind
  another is replayed onto the base it finds, so its commits arrive under new shas and the
  original ref is not an ancestor even though base holds every line. Cleanup relayed git's
  `not fully merged` as *unmerged — re-run with force to reclaim*, and **a check that is wrong
  on every correct case teaches an operator to pass `--force` without reading it.** On
  2026-08-20 that habit came within one command of discarding a commit base genuinely did not
  hold. Worse, `git branch -d` also fails for reasons that have nothing to do with merging —
  a branch still checked out in a worktree gives `cannot delete branch … used by worktree`,
  and `-D` refuses that too, so the offered remedy could not have worked.

  Cleanup now compares content: the paths the branch changed since the fork point, against
  what base holds at those paths. Base holding all of them reclaims the session with no
  `--force`. **Anything else refuses and says which**, in four distinct sentences rather than
  one — base is missing named paths and force would discard them; the comparison could not be
  made; no session record names the base; git refused the delete outright. Only the paths the
  branch touched are compared, so a sibling lane's landings are not mistaken for missing work,
  which would be the same wrong-every-time answer pointing the other way. `git branch -d`
  stays as the fast path, so an ordinary merged branch still costs one git call, and
  `--force` keeps its old meaning: delete regardless, no question asked (basicly-8g719r).

- **The validator's verdict is read through the markdown an agent actually writes.**
  `validate_gate.verdict_from_reply` stripped whitespace and a pair of enclosing backticks
  and nothing else, so a reply reading `**VALIDATION: PASS**` parsed to no verdict at all —
  and an unreadable verdict costs the whole dispatch, not just the line. Markdown decoration
  is now removed anywhere on the line before the `VALIDATION:` prefix is matched, which
  covers emphasis around the whole line, emphasis around the label alone
  (`**VALIDATION:** PASS`, the shape that puts the markers *between* the prefix and the
  answer, where stripping the ends cannot reach), a heading prefix and a list marker. The
  forms come from agent-written text in this repo's own ledger; single `*` and `__` runs
  around a label line are extrapolated from the same convention and are marked as such at
  `validate_gate._MARKUP`.

  **The refusal is unchanged, and is now pinned.** Only `PASS` or `FAIL` after the prefix is
  a verdict, and only a line that says the prefix is a candidate, so a reply carrying no
  verdict still returns `None` and still queues the decision `basicly-xd79u3` added instead
  of the parse finding a verdict in anything. Two permissive mutations were run against the
  suite to prove that guard is still reachable: dropping the prefix anchor, and accepting any
  non-empty answer, each turn `tests/test_validate_gate.py` red. (basicly-8utmy8)

- The rework-divergence signature no longer reads a finding set that grew past the
  truncation limit as progress; a strict superset now compares as diverging. (basicly-95mp1k)

- **The validate decision queue kind has one spelling.** `loop._hold_for_validate_decision`
  passed the kind as a bare `"validate"` literal while `validate_gate.queue_unreadable_verdict`
  — the other site that queues one — named `validate_gate.VALIDATE_DECISION_KIND`. Both now
  name the symbol. No behaviour changes: the literal and the constant were the same string,
  which is exactly why nothing a call could observe would have caught them diverging.
  `decisions.enqueue` raises on a kind `decision_marker.KINDS` does not reserve, so a
  divergence would have failed the advance outright rather than mis-filing the item — the cost
  of a second spelling is that it is the one a later reader copies.
  `test_the_two_queue_sites_give_the_decision_kind_one_spelling` reads both function bodies
  and refuses one. (basicly-abv7v9)

- **A landed unit's cost record carries the forecast it was priced against, and counts the
  curator's dispatch.** Two defects in the `[harness-cost]` marker, measured over all 202 cost
  records in this repository's ledger on 2026-08-17. `forecast.tokens` was null in 185 of them
  and `scope_tokens` was null with it, so forecast against actual could not be computed for
  that population at all: the rollup looked the frozen estimate up by the record's *ownership
  scope* while the estimate had been priced over its *working set*, and a different glob set is
  a different key, so the lookup missed and returned a null rather than a forecast. The rollup
  now resolves through the same dispatch sizing the lane was priced by and falls back to the
  frozen forecast; when neither answers it records **the reason the forecast is absent** in a
  new `source` field instead of a bare null, and labels a forecast it computed itself `rollup`
  rather than borrowing the dispatch label, because an unfrozen resolution prices with today's
  factors and this runs after the merge.

  Second, the curator's dispatch was never in the total for the units that had one:
  `loop._on_ship` wrote the rollup and *then* dispatched curation, so the rollup preceded the
  spend it was meant to count. 8 of 202 units disagreed with the run records they hold and
  none over-counted — the worst reported one dispatch against three runs, 10.1% below two
  independent instruments that agreed on the real figure. The two calls are swapped. The
  rollup still precedes the tracker-state commit, because a marker written after it sits in
  the local store only, and that is the constraint the ordering had to keep (basicly-agzx.4).

- **A landing now states what it took: the branch tip and how many commits came with it.**
  `basicly worktree merge` and every landing behind it reported only the merge commit it
  produced — `merged harness/feat into main @ d605fb4` — which says nothing about the commits
  that were merged. On 2026-08-20 an agent finished, reported its commit, was resumed by a
  follow-up message, committed another 92 lines, and the landing took the moved tip; nothing
  in the output said the tip had moved, and the commit was recovered only because a
  `git diff <branch> main` was run by hand before cleanup. The report now reads
  `merged harness/feat @ 1a2b3c4d5e6f (3 commit(s)) into main @ d605fb4`, so the one
  irreversible step in the loop names the thing it consumed rather than only the thing it
  produced.

  The count is read **before** the merge, because afterwards it is zero for every branch, and
  a count git cannot answer is reported as `an uncounted number of commits` rather than as
  `0`: this exists so a landing can state what it took, and a number nothing measured is the
  same false report the change closes (basicly-aim1qi).

- **Every ledger write is attributed.** The event record carried an `actor` field and the
  live writer never populated it: empty on all 1,078 events written since the flip, against
  a positive control of 3,775 truthy actors across the whole log — every one of them from the
  import. A write now records the dispatched agent, or the operator masked, so "every state
  change is attributable" is a fact rather than a declared field (`basicly-at5tph`).

- **The board no longer goes backwards the moment a supervisor starts, and `IN FLIGHT` finally
  has a producer.** A live supervisor lock hands board production from `basicly board serve` to
  the supervisor's own heartbeat - the server stops folding and serves the supervisor's file
  instead - and the tick folded on the lock alone. Measured on this repository: with no
  supervisor the board carried a phase on 234 of 234 units, a ready set and `backlog.ready` /
  `backlog.blocked`; a supervised pass reverted every one of those to *not emitted by this
  producer*, and `IN FLIGHT` had never had a producer on that path at all.

  The tick now folds the same document `basicly board --out` folds, plus the in-flight lanes.
  The phase per record comes from `loop_state.phase_map` - one fold of the log for the whole
  population, measured at 84 ms over 1041 records, against the per-record read that priced the
  section out when the old reasoning was written - and each lane card reuses the view
  `loop session` already builds, so there is one answer to what a lane last ran rather than two.
  The lane selector the pass was started with rides along, so a `--label` pass draws its own
  lanes and not the root's children.

  A fact the tick genuinely cannot gather still leaves its section **absent** rather than
  zeroed: with no lock the `session` and `lanes` sections are omitted, and a session this
  checkout cannot derive publishes no lane list at all. A failed emission still costs one
  narrative line and never the pass.

  One emission measures 1.50 s on this repository, and 7.11 s - 47% of the 15 s beat - once
  run records exist, because the grant-spend walk behind `session.spent_tokens` costs 5.9 s of
  that. It runs after the heartbeat write, so it delays the next beat and never a landing, and
  clears the 60 s staleness horizon by 8x (`basicly-bd4epr`).

- **A release commit no longer arrives at its own hook stale.** The version bump adds a
  character to every projected header, and the `always-on-sizes` block states those sizes, so
  the pre-commit fixer rewrote `architecture.md` mid-commit and the framework refused the
  release. `basicly release` now applies the fast fixers after it rebuilds (basicly-cmc998).

- **The board snapshot schema no longer warns readers off an edit that is safe.** Its
  first line claimed `wired-or-deleted` indexes the file's prose as field references;
  `basicly-r343` had already narrowed that scan to object keys plus the string values
  under `required`, `enum`, `const` and `$ref`, so a `description` is never read. The
  line now states what the gate does read, which makes the real hazard — a new key or
  permitted value repeating a declared name — the one a reader is warned about
  (`basicly-desr1v`).

- **`basicly health` no longer scores a lane our own spend ceiling stopped as an agent
  failure.** A run carrying `stopped_bound` leaves the failure rate and is counted under
  its bound instead, on the whole-history score and inside each drift window — the same
  population rule `decompose.unsized_lane_tokens` and `spend_accuracy` already apply. On
  this repo's ledger that moves claude from 29 failures over 163 dispatches (18%) to 20
  over 154 (13%), with the other 9 reported as `stopped by a bound (spend 9)`, and it
  retires the `REGRESSED claude` flag the supervisor pass line raised over four lanes the
  grant ceiling halted 96ms apart on 2026-08-13. The health payload is `schema_version`
  2: `failed` now names a narrower population. The ceiling is unchanged, and the report
  is still observability — it never refuses a lane (`basicly-e2mz.3`).

- **A tracker `update` through the engine seam writes every field the store holds under its own
  key, instead of refusing all but three.** The translator was three flags wide — `-t`,
  `--type` and `--external-ref` — so a write of a description or of acceptance criteria was
  refused outright, and a record filed through the seam could carry a type and an external ref
  and nothing else. The refusal itself was right, because dropping the field silently is the
  divergence that layer exists to prevent; the flag table was the defect. Fifteen flags now
  translate, naming ten fields — title, description, design, acceptance criteria, notes, type,
  priority, assignee, owner and external ref — with `--body`, `--acceptance` and `-d` taken as
  the aliases the store itself accepts. The field *names* matter because the folded record
  renders them straight back, and the plan gate reads `acceptance_criteria` off that record.

  Priority goes through a converter rather than `int`, so `-p P1`, `-p p1` and `-p 1` are one
  priority and the ledger holds the integer; the same table serves `create`, which used to
  crash on `-p P1` with a bare `ValueError`. Four flag families stay refused, each for a
  measured reason, and the message now states the precondition **before** naming the repair so
  that following it cannot turn an append into a replace: the label flags accumulate against
  the set a record already holds rather than replacing it, `--claim` carries no value, `--due`
  and `--defer` are re-based against the host clock, and `--estimate` lands under a field no
  record here holds (basicly-e2mz.30).

- **A lane is no longer refused at landing for a generated file it is fenced out of repairing.**
  A lane whose diff only *adds* a file leaves a declared-regenerable block counting a tree that
  no longer exists, and the documents those blocks live in are outside every lane's scope by
  design — so the landing verify failed the lane for a defect it may not touch, and the lane
  spent its whole rework budget discovering that. Two lanes escalated on it in one day while a
  third, which modified files and added none, landed cleanly on the same base at the same
  moment.

  `rebase.refresh_generated` now runs every command declared in
  `[worktree.regenerate_commands]` against the rebased worktree before the landing verify and
  commits what changed. Committed rather than left in the tree, because the landing merges the
  branch and an uncommitted rebuild would pass verify and never reach the base. The existing
  rebuild fired only on a merge *conflict* confined to those paths; staleness needs no
  conflict, because the rebase changed the tree the artifact is derived from, and the two are
  the same class.

  When regeneration does not make the file current, the landing **names the path and the
  command that rebuilds it** instead of reporting a plain verify failure. It reads that out of
  the failing check's own captured output rather than rebuilding a second time to find out,
  because probing by rebuild would dirty the lane's worktree on the way to refusing it, and it
  reads the same declared map that `loop preflight` prints, not a second list beside it
  (basicly-e2mz.35).

- **The prose-share instrument refuses source it cannot parse, instead of reporting it as
  0% prose.** `check_comment_density.prose_tokens` returned 0 on any fragment that did not
  `ast.parse`, and documented the 0 in its own docstring. That is the most dangerous answer
  the function had available, because the two size ratchets pull opposite ways: an extraction
  is safe only when the extracted unit is prose-**heavier** than the module it leaves, so a
  lane measuring a docstring section or a method lifted out of its class was told the exact
  opposite of the truth, every time. Measured 2026-08-20, a lane derived 66% by a second path
  sharing no step with the first, against this 0, and only then knew its first measurement was
  an instrument fault rather than a result. It now raises `RatchetError` naming the reason and
  the remedy - parse an extracted unit as the module it will become, not as a raw slice.

  The whole-tree path keeps the tolerance it had, and keeps it for the reason the old test
  gave: a tracked module with a syntax error is ruff's finding to report, and comment-density
  adding a second failure for one cause helps nobody. `verify --mode full` runs every check
  rather than stopping at the first, and ruff runs before this gate, so the tolerance is about
  the report and not about the gate's ability to run. The refusal is for the other caller, a
  lane measuring a fragment, which has no ruff run standing behind it. Both halves are pinned
  by a test that was shown to fail when its half is reverted.

  One test module had to move for this to land: `tests/test_check_comment_density.py` had
  reached the 4000-token cap, and the waiver the gate offers as a remedy would have failed the
  module's own `test_neither_the_gate_nor_this_test_carries_a_waiver`. The `basicly.d` fragment
  delta route is now `tests/test_check_comment_density_fragments.py` - five helpers and five
  tests, all of the subprocess half - and the boundary is the fragment route against
  measurement and ratchet decisions. The split carries the sibling's no-waiver assertion into
  the new file, which the original could no longer make on its behalf (basicly-e7rtjn).

- **A wall row now names the feature it implements.** The operator's report was that
  `P1  basicly-a4q3.10  Carry a ranked kill list and its discriminator on a change summary`
  carries a priority, an id and a title, and nothing saying which feature it serves. The
  fact was already on the wire, so the ready set is now grouped under the epic or feature
  each row resolves to and no producer field was added: the parent edges are the `graph`
  section and the titles are the `units` section, both folded from the document the tick
  already carries.

  Rows group under the **root** ancestor rather than the immediate parent, because the epic
  is the name a reader recognises. Verified against the live document and not only against
  the fixture, whose graph carries `blocks` edges and no `parent-child` edge at all: every
  heading on the page is the title of that row's root in `graph.edges`, with
  `basicly-0hxck3` resolving two levels up to `basicly-k6tpep`.

  A heading counts the **whole ready set**, not the rows drawn beneath it. The unattached
  heading reads 41 while six of its rows are drawn, and 41 is the orphan count derived
  independently over the same snapshot — a quarter of the ready set attached to no feature
  at all, which is the second finding the grouping makes visible and which a slice-derived
  count would have hidden.

  Two defects were found by exercising the change rather than by reading it. A unit that
  merely *feeds* a cycle took the title of whichever member the walk halted on, filing it
  under a feature the graph never claimed; the regression test was run against the pre-fix
  walk to confirm that only that case discriminates, the two obvious cycle shapes passing
  either way. And a heading is a drawn line, so it now spends a slot: six headings over
  fourteen rows ran the ready region 137px past its box at 1440x900, which the same document
  rendered through the previous template does not do. (basicly-eaw1dy)

- **The harness board design no longer states a snapshot build time its own table refutes.**
  Constraint C5 claimed 19.1 ms for a whole build and a 26x margin against the 500 ms
  acceptance cap, while the per-source table directly above it listed 16.5 ms for the fold
  alone - the figure had excluded the log read, which is the largest single cost in the
  producer. Re-measured on the tree that ships `units` and `graph`: **103.8 ms**, median of
  21, decomposed step by step so the whole can be checked against its parts. The reduction
  against `observe()` is 59x rather than 320x, and the real headroom against the cap is
  4.8x, which is recorded as a band rather than a loose bound (`basicly-ef953m`).

- **The board snapshot now carries the fields a wall board is read for: a loop phase and a
  readiness flag per unit, `ready`/`blocked` on `backlog`, the branch, head and dirty state of
  the checkout, the age of every pending ask and the question behind it, and the run's grant
  level, token budget and spend.** Measured on this repository before the fix, `phase` was null
  on 233 of 233 units, `ready` was 0 on 233 of 233, `lanes` and `session` were absent, an ask
  carried neither a question nor a waiting time, and `repo` was a name. Every panel a person
  reads was therefore empty or a count.

  **The fix is the caller, not the section.** `board_sections.units` was right to omit `phase`
  and `ready`: the first is `loop_state.derive_phase` reading a required-gate set the file-only
  producer does not open, and the second is the tracker's own walk over a status vocabulary and
  the whole edge population. A second spelling of either inside a display producer is how two
  derivations come to disagree, and the schema has no field marking a value as derived, so a
  guess would render identically to a read. So they join the lane facts and the lock facts on
  `board_snapshot.Facts`, and whatever a caller withholds stays **absent** - `basicly board`
  supplies them, and `tests/test_board_snapshot.py` pins both directions.

  `repo.branch`/`head`/`dirty` travel the same way for a different reason: `dirty` is
  `git status` and the producer spawns no subprocess, which a spy in
  `tests/test_board_snapshot.py` pins. `asks[].waiting_s` is the one value derived in the
  producer, and it is arithmetic on the injected `now` the document is already dated with
  rather than a clock reading - the shape `board_render`'s freshness age was already exempted
  for. `asks[].question` cannot be derived at all: `policy.record_wait_request` writes an id, a
  kind and the word `requested`, so the wording exists only on the decision queue and is paired
  back to its wait on the checkpoint name appearing in the question, which is
  `decisions.settle_checkpoint`'s own rule.

  **Two facts are bounded by cost, and the bound is published rather than hidden.**
  `loop_state.read_node_state` is the only route to `derive_phase` and it reads the whole event
  log seven times per record - 591 ms over 20 records on this repo's log - so a phase for all
  234 active records is 138 s against a 171 ms build. `basicly board` derived phases for the
  ranked ready front only, and every unit outside it kept `phase` absent; `basicly-s1vqq2`
  removed that cap. `session.spent_tokens` sits behind `policy.session_issue_ids` at 13.1 s and
  behind a run-record file this checkout may not have, so it is emitted only where both hold:
  the figure
  is spend *under the active grant*, never the lifetime one, because publishing the lifetime
  figure beside a ceiling is how a display comes to draw 177970761/4000000 with nothing spent
  under that grant (`basicly-f3tked`).

- **The board's reclaimed ready list now fits the actual wall.** `basicly board --out` drew a
  fixed 14 rows even on a screen 26 fit, because the cap ignored the viewport. `--height` and
  `--width` let an operator state the wall's own size; the row count is measured from it and
  stays at the old safe default when neither is given. (basicly-ffm2yp)

- **A gate that refuses a harness git command now names the check and the reason that check
  printed, instead of the argv and the exit code.** Three code paths reported a hook refusal on
  2026-08-21 and none of them named a check. `commit.salvage` reported the *last line of the hook
  chain*, which belongs to whichever hook ran last - in this repository
  `protect-generated-commit`, which had passed - so the one message a reader got pointed at a
  check that did not fail. Two lane closes printed `command failed (1): git commit -m ...` because
  `checkout.run` read `stderr or stdout`: pre-commit writes the whole chain to stdout while `uv`
  writes a `VIRTUAL_ENV` warning to stderr on every run in this tree, so the report was discarded
  and the warning was the entire diagnosis.

  Both streams are now joined and read by structure. A failing hook is located by its verdict
  line, and its reason is taken from *its own* block, so a passing hook's line can no longer be
  quoted as a rejection. Within that block the reason is chosen by what a line claims rather than
  by where it sits: the first design took the block's tail, and real output refuted it, because
  this repository's `pre-commit-script` hook wraps the whole verify suite and its block ends on a
  list of the checks it ran while the answer - `checks failed: 28/32 passed ... (failed: ...)` -
  sits six lines earlier. A failure with no hook chain in it keeps the old wording, since
  `git rev-parse` has no check to name.

  A landing that fails `release-notes` now carries the remedy that gate already printed - the
  exact `changelog.d/<id>.<category>.md` to write - which was being captured and thrown away. When
  a chain did run but names no failing check, the message says so and names
  `.basicly/usage/gate-output.txt`, where the full output is written, rather than implying a cause
  it cannot support. (basicly-fi1i7z)

- **Two live code citations now point at documents that exist and sections that define what
  the citing line claims.** Both were inside the `code-citations` gate's frozen debt on the
  day it landed, so they were recorded rather than blocking, and both were real stale
  pointers. `tests/test_policy.py` cited `gates-and-rework-design.md` sections 1 and 2 — the
  gate taxonomy and the rule that a pre-flight gate is read-only — and **that document was
  absorbed and deleted on 2026-08-08**, which no reader would notice without trying to open
  it. Its content went to `factory-loop.md` §5.1, which says so in its own first line, and
  `policy.preflight_gate` already cited that section for the same rule; the test now cites it
  too. The second citation named §1.1 and §4.1, whose mappings landed in the same section —
  and the rubric split that §4.1 argued has no document of its own, which the docstring now
  states rather than implying a section number for it.

  The shipped tracker kit's `events.py` cited sections 32.10, 32.3 and 32.3.2 while its module
  header binds the kit to `work-tracker.md`, whose highest section is 16: it named one document
  and meant another, which is exactly the ambiguity the gate exists to expose. Those three are
  **architecture** sections — the per-event size cap, the event vocabulary, and the reader's
  alias table — and each citing line now names `architecture.md`. Naming the document per line
  is the repair rather than a path binding, which would have re-attributed every one of that
  module's bare marks to the architecture when most of them really do mean `work-tracker.md`.

  Neither reference was deleted to pass: an unresolved mark is a pointer whose target moved,
  and the pointer is the evidence of what the code was reasoning about. Both modules reached
  zero unresolved marks and **both frozen entries were deleted in the same diff**, so the
  closed list now refuses a single new one in either file (basicly-fsuhg3).

- **The board snapshot schema no longer publishes a spend figure nothing here can re-derive.**
  The `spend` description stated 953.82 USD over 357 dispatches, measured 2026-08-14. Not the
  deleted store's number, so it fell outside the record that repaired those - and not
  re-derivable at all: `.basicly/usage/` is git-ignored and **nothing under it is tracked by
  git**, so no gate could ever notice the figure drifting. Proved rather than asserted, and the
  proof produced a third number: the design document says 431 dispatches, the schema said 357,
  and this checkout holds 321 records. One quantity, three figures, none checkable, changing
  per machine and per moment. The description now says what the field is and why it carries no
  figure, and points at `docs/requirements/harness-board.md` where the motivating measurement
  is dated and attributed.

  **The record's first criterion sent me looking for the others, and they were stale too.** A
  scan of every description in the schema found five more measurement-shaped spans. Those are a
  different case - the ledger *is* tracked, so they are checkable - and they had drifted: the
  event log read 5,890,340 B against an actual 6,396,125 B, **+8.6% in six days**. Re-derived
  and re-dated rather than removed, because a derivable figure satisfies the criterion's first
  branch. The field-selection ratio moved 132.5x to **156.2x**, so the claim was stale in the
  direction that made the argument weaker than the truth, and both figures now carry the date
  they were derived on plus the previous reading, so the next drift is visible as a delta
  rather than as a surprise.

  One correction along the way, and it is the same shape as the defect: my first count of the
  active rows said 237 against the schema's 236, because I counted `snapshot.jsonl`'s header
  line as a record. The schema was right and my instrument was wrong (basicly-fxdrcf).

- **The pipe-status guard pairs a `$?` with the pipeline it actually terminates, instead of
  with any pipe anywhere in the same invocation.** `$?` holds the status of the command
  immediately before it, so a command running in between claims it - but the guard scanned
  every segment after a filter and fired if a `$?` appeared in any of them. The refused shape
  was therefore the ordinary multi-step block: run a filter, then run a redirected gate, then
  read *that* gate's status. Worse, the guard's own advice text recommends the redirect half of
  exactly that block, so the check refused the habit it was installed to teach.

  Two commands were refused verbatim while this fix was being written, and both are now
  fixtures rather than paraphrases: `... | head -5; <gate> > out.txt 2>&1; echo "exit=$?"` and
  `sed ... | head -20; npx markdownlint ...; echo $?`. The earlier session's commands stay
  unreconstructed for the reason the test module already gives - a guard written against a
  paraphrase is a guard against the paraphrase.

  **One refusal recorded as a false positive was not one, and the record now says so.** A
  `jq ... | sed ... | sort > out.tsv && echo done` was refused for `sort`, and that is correct:
  `&&` branches on the pipeline's status, which is `sort`'s, so a failing `jq` upstream leaves
  the chain proceeding on a lie. It is pinned as a true positive with the redirect sitting
  between the filter and the operator, because that is where a parser would plausibly lose it.
  The measured tally on the record was corrected from 5 false against 1 true down to the cases
  a verbatim command can be re-run for.

  The five fire conditions are otherwise unchanged, each shown to fail its own test when
  reverted: `$?` immediately after, `&&`/`||` after, an `if`/`while`/`until` condition, and
  `run_in_background`. Both directions were also exercised against the live hook rather than
  only in tests: the false-positive shape now runs, and `<gate> | tail -2; echo $?` is still
  refused (basicly-g8jxj3).

- **The board's lane card no longer clips the model id, and the page no longer leaves most of
  its height black.** Both were one CSS decision. `board_page.html.j2` declared a grid whose
  right column was a fixed `470px` while the running row was `minmax(0, 1fr)`, so at 1920x2400
  roughly 70% of the page was black and `claude · claude-opu…` clipped at *every* width - a
  lane card was about 390px inside that column, and `_lane_cells` puts the agent and the model
  in one cell, so the model id had no room to have.

  The fixed column is gone and the page flows. A full-width identity line at 1280 is about
  590px of text in a 1248px box, so the model id reads with roughly two times headroom, and at
  1600 two cards per row still leave about 760px each.

  The card also gains the field with no substitute - the line saying what a lane is doing,
  which is the only thing that tells a working lane from a wedged one - and drops the rows it
  had nothing to put in. The fixed-height slot arithmetic retires with the fixed layout:
  `READY_SLOTS`, `READY_SLOTS_WIDE` and `BAND_ASKS` existed to promise a rendered height
  against a fixed viewport, which a page that flows does not need, and that is what lets the
  alarm band show more than one waiting ask. (basicly-gnpgf8)

- **The worktree concurrency cap counts checkouts instead of records, so a session whose
  directory is gone stops holding a slot.** Both routes to a record outliving its checkout
  were hit on 2026-08-20: `basicly worktree cleanup` without `--force` keeps the record when
  the branch survives, and a plain `git worktree remove` tells the engine nothing at all. The
  refusal then read `worktree concurrency cap reached (5/5)` with **three** worktrees on disk,
  and `basicly worktree list` marked the other two `(stale: dir missing)` while they went on
  blocking every provision. A stale record occupies no checkout and contends for no gate, so
  it now counts for nothing.

  **The refusal also names what to reclaim.** The old message named only the cap, which makes
  raising the cap the cheapest reading — and that is what an operator did instead of freeing a
  slot. It now reads `cap reached (1/1 live)` followed by the records whose checkout is
  already gone and the `basicly worktree cleanup <name> --force` that clears them. That
  message had been hand-written separately at both places the cap is evaluated, `basicly
  worktree create` and the loop's build advance; both now compose it from one place, so the
  two cannot drift again and neither can disagree with the count (basicly-gtoqu9).

- **A `change-summary` artifact records the commit the landing actually took.** The head
  was read before the merge, which rebases the branch and can add a regeneration commit on
  top of it, so the recorded `commit` named a sha that no longer existed: `basicly-gvlpxm`'s
  own summary carried `d3422f81` while its branch stood two commits later at `634c125a`,
  and the changed-path count and digest beside it described that stale tree. The head now
  comes back from the landing itself, so it resolves in the base branch and the paths a
  reader derives from it are the ones that landed. The changed-path set is still read
  before the merge, where it is still the build's own (`basicly-gvlpxm`).

- **The architecture layering section's tier and band counts are generated from the import
  contract.** Section 34 stated how many tiers the engine has and how many modules they hold,
  and **nothing read any of it** — no script, no test; `docs-claims` asserted CLI coverage
  only, and `code-citations` checks that a citation reaches a heading, not that a number
  inside a document matches a config file. Measured against `.importlinter` on 2026-08-20 the
  document said 36 tiers where the contract had 37, and its band labels summed to 98 modules
  where the contract had 102. A previous lane corrected the three numbers its own change
  moved and deliberately left two band figures, because band boundaries are read off a
  diagram nothing binds — so correcting them could itself be wrong.

  Correcting a number is the repair that is wrong again on the next tier, so the whole block
  is now a `docs-claims` generated block over `.importlinter`: the tier count, the module
  count, every band's module count and the diagram's declared-exemption edges are all derived,
  and a tier added to the contract fails the gate until the block is regenerated. **The band
  boundaries are the declared half and the block says so where a reader meets the counts.**
  Nine bands over 38 tiers is an editorial reading the contract does not carry, so each
  boundary and each band's example modules are declared in `.scripts/docs_claim_layers.py` and
  the counts are derived against them — a boundary the contract no longer declares, an example
  module that moved band, or a tier below the bottom band all raise rather than render, because
  a band count nobody can derive printed as though it were derived is worse than a wrong one.

  The two figures the previous lane left are now derived rather than guessed: band 7 holds 13
  modules and band 9 holds 26, and the labels sum to the contract's 104 — cross-derived
  against the package's 103 top-level modules plus the `renderers` package (basicly-h7bknm).

- The release-notes gate no longer refuses a commit in a checkout that merely predates a record's note. A fragment the base branch holds and the branch point did not is now reported as a rebase to make, not as debt to pay, so a lane seeded before a record closed can still commit. (basicly-h8dxhy)

- **A tracker write that translates to no event at all is refused, instead of reported as
  `recorded:`.** `cmd_write` printed its confirmation from the fact that no exception had been
  raised rather than from what landed, and `mirror._update_drafts` returns an empty draft list
  when an `update` carries no field flag. So `basicly tracker write -- update <id>` printed
  `recorded: update <id>`, exited zero, and appended nothing - identically whether or not the
  record existed, so the message did not discriminate either. Verified both ways.

  **The refusal went one level up from the verb, and that is the point.** The record scoped it to
  `mirror._update_drafts`; it lives in `owned_write.append`, which sees the drafts every one of
  the seven translated verbs produces. The defect is the shape rather than the verb - any
  translation yielding nothing is a confirmation about nothing - and `basicly-vkh0.50` already
  owns that general claim. `init` and `sync` are exempt by construction: `mirror.UNMIRRORED_WRITES`
  is the set of writes that legitimately state nothing about a record, and it is the same set the
  untranslatable-write refusal already names, so it went from private to public rather than being
  respelled.

  The order of the two refusals is forced rather than chosen. `refuse_a_write_to_an_absent_record`
  returns early on an empty draft list, by design, so it cannot speak for a flagless write at all;
  the records-nothing check has to run first. A flagless update naming an id nothing holds
  therefore reports what it would have changed rather than that the id is unknown. A flagged
  update naming that id still gets the absent-record message, which is the case where the id is
  the thing to fix.

  This also corrects `basicly-6oypkd`'s premise, which that record already states: its
  "nothing reaches the ledger for an absent record" was verified with a flagless probe, so the
  zero came from this defect and not from the one being reported. Both halves are pinned by a
  test shown to fail when its half is reverted, and the record's four-step reproduction was run
  against the live CLI: flagless refuses, flagless on an unknown id refuses, and `update <id> -p 1`
  still prints `recorded:` (basicly-holhk4).

- **`basicly worktree create` records the binding it just earned.** The verb provisioned the
  tree, the branch, the dependencies and the hooks and wrote no worktree binding, so
  `loop_state.derive_phase` read the record as `intake` and no advance could land a merge that
  had already happened. Three records in one session were closed by hand for it, each carrying
  a prose close reason where a `release-record` artifact should be (`basicly-i8urje`).

- The board's own footer cells (spend, gates, agents, dep edges, events, and the "not
  drawn" roster) no longer spell an absent section as `not emitted by this producer` or a
  withheld one as the bare word `withheld`; a withheld section now shows the schema's own
  reason instead. (basicly-jbd80w)

- The dispatch brief now names the skills a unit's own work declares (`covers:` on a
  skill source, refused by `basicly catalog lint` when the engine cannot dispatch it),
  and `basicly usage report` splits never-used skills into *delivered by a dispatch,
  never self-invoked* and *unreachable* instead of calling them culling candidates. (basicly-jcl4rm)

- **Planning guidance now says how to find the files a fix touches, not only how to declare
  them honestly.** A scope is a claim about where a wrong value is *produced*, and the
  tempting answer is where it is *displayed*. Those are usually different modules, and the
  gap tends to be discovered only after an agent has spent a budget reaching it.

  Four scopes were written wrong in a single session, all the same way: one named the loop
  and the gate runner when the producers were the three modules that actually run `git`; two
  named a renderer when the rows are built one call below it; one named two projected skill
  surfaces when skills project to three. Three of the four were caught downstream - one at
  the landing gate, which routed a correct and verified change to rework for touching eleven
  files outside its declared four, and one by the projection check refusing the commit. Only
  the two caught by probing before dispatch were cheap.

  `decompose-plan` gains **Locate the producer, never the surface**, carrying those four
  instances, the probe as a runnable command rather than an instruction to think harder, and
  the follow-up question that catches the projection case: does this value reach more than
  one surface? A projected artifact usually has several, and a renderer almost always sits
  one call above the builder that owns the fact.

  The existing honest-sizing section is untouched. The two answer different questions: that
  one is about not shrinking a scope you already know, this one is about naming a confidently
  wrong one. (basicly-k87ec4)

- **The release commit no longer refuses itself over the notes it publishes.** Assembly deleted
  the fragment filename that accounted for a record, so 43 of 149 records lost their note in the
  commit publishing it. The assembler now writes `(<record-id>)` onto a fragment whose body lacks
  it (basicly-k8b75o).

- Concurrent confirm-code mints and consumes no longer lose each other's writes: the store's read-modify-write is serialised across processes, so two checkpoint approvals racing each other keep both codes. (basicly-kas8q7)

- **`basicly loop supervise` seeds lanes from a root whose decompose checkpoint a live grant
  delegates, instead of refusing and sending the operator back to `loop run` per child.**
  A root with children derives `decompose` (`loop_state.derive_phase`), and its decompose
  checkpoint gates the fan-out — so `loop supervise <epic>` answered `seed-blocked - no lane
  could be provisioned from 12 open child(ren) - decompose checkpoint awaiting human approval`
  and exited non-zero, under a live L3 grant that `policy.GRANT_COVERAGE` delegates exactly
  that checkpoint to. The cause was the driver: seeding used `loop.run_until_blocked`, which
  stops dead at a checkpoint and never reaches `policy.approve_checkpoint_guarded`, so no
  grant was consulted at any point on the seeding path. The operator then hand-drove
  `loop run` once per child, on the same root and the same grant, and every one delegated.

  Seeding now drives `loop.run_ceremony`, the same command `basicly loop run` is built on,
  naming the session's own root as the grant root. **Nothing is widened by the swap**: the
  ceremony's only route to an approval is that same guarded predicate, so a checkpoint no
  grant covers still stops the pass — and it now says which of the three things happened.
  A refusal names the level that *would* delegate the checkpoint and the command to issue
  one; a covering grant that declined repeats its own reason; a rejected confirm code reads
  as a refusal. "Awaiting human approval" said none of those, which is why an operator
  holding a covering grant could not tell it had never been asked.

  `basicly loop preflight` stops calling that checkpoint a blocker when the live grant
  delegates it, and prints the delegate-it remedy beside the approve-it one when nothing
  does. Preflight refusing a pass that now runs would be the same defect inverted
  (basicly-kjc5.62).

- **Concurrent lane dispatch no longer loses three lanes out of four to the base-checkout
  commit, and a lane that queues for it is told so in those words.** Every `basicly loop run`
  publishes its claim by committing tracker state in the *base* checkout before it provisions
  a worktree — one index and one HEAD, shared by every dispatch, and nothing guarded it.
  Observed 2026-08-19: four dispatches started in the same second, one committed and three
  exited non-zero having done nothing, two on `git commit`'s exit 1 (a peer had already
  committed the same dirt, so nothing was staged) and one on exit 128 (a peer held
  `.git/index.lock`). So the factory's fan-out width was bounded by an unguarded serial step
  rather than by the isolation model it advertises. Reproduced against the pre-fix code path
  with the interleaving injected rather than raced: three of four dispatches failed, with
  exactly the message the incident recorded.

  `merge.commit_tracker_state` is the single funnel every one of those dispatches goes through,
  and it now holds a file lock (`basicly.base_lock`) across the whole read-then-commit window.
  A loser **waits** for the holder instead of racing it, and because the status is read inside
  the lock a loser finds the tree its peer left — its own claim already published — so it
  declines rather than recording the claim twice. A dispatch still queued after the budget
  fails with a message that names *contention*, the holding pid and how long it waited, because
  half of this defect was that `Error: command failed (1): git commit` reads as a rejected
  commit and sent an operator into the hook chain.

  **Stated failure mode:** liveness is the lock file's mtime and nothing refreshes it, since
  the critical section is one gated `git commit` with no thread to beat from. A commit slower
  than the hold budget is declared crashed and its lock taken over — which costs that one lane
  the pre-fix behaviour, loudly, on work it has not started yet (basicly-kjc5.63).

- **The landing scope gate no longer faults a lane for the two files every lane writes.**
  This repo's conventions have each lane record its ratchet delta as `basicly.d/<id>.toml` and
  its release note as `changelog.d/<id>.<category>.md`, so neither appears in any bead's
  `## Scope` and `loop._scope_block` reported both as out-of-scope edits. Observed on
  `basicly-gvlpxm`: the two false entries arrived in the same message as one genuine
  collision, under a closing line that offers `[policy] scope_collision = "warn"` as the way
  to land — so the noise argued for turning the gate off.

  Both are now in scope by construction, derived from the record id the engine already holds
  (`config.lane_scope`). Derived and not a directory whitelist, which is the whole point:
  `basicly.d/<other-id>.toml` is a real collision and this gate is still the only thing that
  sees it, while `README.md` in either directory names no record and stays undeclared
  (`basicly-kjc5.64`).

- **An artifact recorded against a record the ledger does not hold is refused, naming the id,
  instead of appended.** `basicly-6oypkd` landed the absent-record guard in
  `owned_write.append`, which every argv-shaped write reaches. `tracker.add_artifact` does not
  reach it: it hands the ledger an object rather than an argv, precisely so a JSON body is not
  flattened into the free text the per-event cap cuts. So the guard covered six verbs and one
  surface sat outside it, which is the shape where a control reads as complete and is not. The
  guard is now one definition with two callers rather than a copy, and `add_artifact` holds the
  ledger lock across the check and the append for the reason `append` already did: the record
  set a write is refused against has to be the set the append lands on.

  **The consequence was narrower than the record claimed, and the correction is worth having.**
  The record said an artifact against a mistyped id is "evidence attached to nothing". Measured:
  the fold *does* mint the id, as a record with no `created` event, so `ledger-bodies` reports it
  at the next commit. The hole was covered downstream. Refusing at the seam is still the right
  place, because an append-only log has no undelete and the event is already written by the time
  that gate speaks - but a reader should know a gate would have shouted.

  **26 existing tests depended on the tolerance**, across three modules, every one writing an
  artifact against a record its fixture never created. Each is fixed by opening the record, the
  way `basicly-6oypkd` fixed the same shape in `test_gate_source._repo`, rather than by loosening
  an assertion. The two autouse fixtures key off `request.fixturenames` instead of taking
  `work_repo`, so the tracked-tree copy is not built for the tests that only want `tmp_path`.

  **One module had to give up tests for this to land, and the reason is the finding.**
  `tests/test_handoff.py` needed 190 tokens and was frozen at 6302 having already been
  rebaselined three times - 3986 to 4134 to 5124 to 6302, +58% - with all three fragments giving
  the same reason and deferring the same extraction. That extraction has since landed:
  `cut_violation` lives in `artifact_record`. The test-side home they named,
  `test_handoff_schemas.py`, has the room and is the wrong responsibility: it validates schema
  files, takes no repo fixture and never calls `handoff.record`. The corrupted-artifact section
  moved instead to `test_handoff_states.py`, where the entry-refusal tests it joins already live.
  `test_handoff.py` fell to 5784 for the first time across those three concessions
  (basicly-kmqno2).

- **A write the ledger already held no longer reports `recorded:`.** An event id is a digest
  over the fact, so a fact the ledger already holds is skipped as an idempotent replay - but
  `basicly tracker write` printed `recorded:` from no exception having been raised rather than
  from what landed, so the skip read as success. `--add-label live-demo`, then
  `--remove-label live-demo`, then the same add again confirmed a label write three times over
  a field that never moved, and the third confirmation is what bought a wrong diagnosis. The
  seam now says `already recorded, so nothing was appended` and adds that the record still
  reads as it did.

  The swallow itself is deliberately unchanged, so a genuine duplicate replay still appends
  once and states nothing new. **Saying a re-record is meant is still not possible:** driving
  one field to A, to B, and back to A leaves it at B, because the history `A, B` and a
  deliberate re-record of `A` after `B` leave the ledger byte-identical and no rule reading it
  can separate them. The intent has to come from the caller, which is what `Draft.generation`
  is for and what no write verb yet reaches (`basicly-z9bggw`) (basicly-kn4rip).

- `basicly board serve` no longer serves a stale model against a fresh template: a
  long-lived server re-reads its inputs per fold instead of blanking a region in silence. (basicly-mcf2uh)

- The session walk behind `basicly board` and the grant spend meter reads the tracker ledger once per walk instead of once per bead in the session: an 87-bead session cost 8.77 s over 87 folds of the whole log and now costs 0.20 s. Same ids, same figures. (basicly-mdv1qu)

- **A ratchet gate can be rebaselined by the route its own remedy prescribes.** `[ratchet]` in
  `CONFIG_SCHEMA` named three gates while five call `ratchet.compose_ratchet`, so a lane that
  followed `code-citations`' or `release-notes`' printed remedy and wrote
  `[ratchet.code_citations]` into its `basicly.d` fragment got `unknown section
  'code_citations' in [ratchet]` from every command that reads the config — 166 tests the
  moment one did. Both gates shipped green because nothing exercised their rebaseline route:
  the section they compose from and the section the schema accepts were declared in different
  files and agreed only by review.

  The two missing names are registered, and the agreement is now derived rather than reviewed.
  `test_ratchet_sections_register_every_gate_that_composes_one` parses every `.py` under
  `.scripts/` and `src/basicly/` for a `compose_ratchet` call, resolves each call's gate
  argument through the module-level constant the caller spells it as, and fails naming the gate,
  the file that composes it and the declaration `src/basicly/config.py` is missing — so a sixth
  gate cannot land without its section. The walk asserts it has found the three long-registered
  gates before it reports a difference, because a probe that found nothing would pass for free,
  and it excludes `tests/` so a suite's fixture gate name is not demanded of the schema
  (basicly-nlouqg).

- **A ratchet fragment can record the commit its measurements were taken at, and is refused
  where that commit is not in the head's history.** A `basicly.d` delta composes in any order,
  which is what the directory is for; the *headroom* a lane measures before choosing that delta
  does not. Two lanes branched from one commit both measured `src/basicly/merge.py` at exactly
  2 tokens of module-size headroom, each declared a rebaseline that fitted and spent that same
  2, and the composed tree came out 2 over — green on both branches, red only on the merge, and
  the operator saw a two-token overrun with nothing pointing at two independently correct
  measurements.

  `[ratchet] base_commit` is the commit a fragment's numbers were measured on, and
  `dropin.compose` refuses the fragment when `HEAD` does not contain it, naming the fragment,
  the gate and the sha. **Ancestry, not equality:** work landing on top of a measurement does
  not stale it, so a fragment that has been rebased forward still applies. **Absence is not a
  violation:** the field is hand-written, nothing in the tree writes a fragment to derive it
  at, and every fragment that predates it composes exactly as before — the alternative would
  have stopped every lane in flight. Nor is git's third answer a violation: where the head's
  history is not there to read, a tree copied without its `.git` or a shallow clone, the check
  has nothing to say (basicly-nwx4ku).

- **The differential's fold reads an edge in either spelling the log holds, and says which one
  it read.** `provenance.fold_edges` required `target`/`edge_type` while `migrate.py` writes
  `from`/`to`/`type`; `basicly-svct4w` fixed that side and asserted the mirror in a test so it
  could not be forgotten. `differential.views_from_events` had the defect the other way round:
  it read the engine pair only. Measured before the fix, against a positive control - four
  edges in the declared spelling read as **0**, the same four in the engine's as 4. The record
  predicted 1, and 1 was right about the fixture it came from, which holds three declared edges
  and one engine edge; 0 is what an all-declared fixture returns, because a reader matching
  neither key returns nothing rather than something.

  The pair table is read **out of `provenance`** rather than respelled here. A second copy of
  it is exactly how the two folds came to read different populations of one log, so a new
  by-path sibling loader was cheaper than the duplication. `edge_dialects` reports which
  spellings a log carries, for `EdgeFold.dialects`' reason: an empty edge set is otherwise the
  same answer for a log with no edges and a log whose every edge the reader could not parse,
  and those are opposite facts. A payload in neither spelling is still dropped rather than
  guessed into an edge.

  **The test that pinned the defect is now the control that both folds agree.** It asserted the
  1 deliberately and said in its docstring that the asymmetry belonged to the other module;
  that assertion now reads `== len(edge_fold.edges)` and compares the dialect reports directly,
  so a reader that *switched* spellings instead of accepting both still fails.

  This needed the module split first: `differential.py` sat at 11,110 tokens, exactly its
  frozen baseline, so not one line could be added. It is now three modules - the owned fold and
  the audit at 8309, the pure derivation at 3597, and the five records both sides report in at
  1236 - with the one-way direction of both seams checked by a cross-reference scan rather than
  assumed. Every name a consumer reads is re-exported by alias, so `except DifferentialError`
  and `kit.is_ready` are unchanged across fifteen call sites (basicly-oii83r).

- **A lane whose work is already committed now lands instead of being dispatched again.** A
  supervisor pass re-derives the landing-only set from git — commits ahead of base, a clean
  tree, no repair brief — so work that outlived a crashed supervisor reaches the merge queue
  rather than paying for a second implement run. (basicly-pjaudy)

- **A handoff artifact is now a typed `artifact` event, so the transport no longer cuts the
  body its consumer reads.** An artifact travelled as a `[harness-artifact]` comment marker,
  which put the JSON body in a `text` payload key — free text the per-event cap cuts at 4096
  bytes. JSON cut mid-token is not JSON, so the producer validated one payload and the
  consumer was handed a different one: measured over this repository's ledger on 2026-08-18,
  31 of the 54 artifacts ever written are stored cut, 337,353 bytes are gone, and all 23
  surviving truncated record-and-kind pairs are refused by their own entry predicate, against
  a control of intact ones that are admitted. `basicly.tracker.add_artifact` now appends one
  `artifact` event carrying the kind as a typed field and the body under `body`, a key
  `events.FOLD_READ_KEYS` names and the cap may never reach, and the read resolves that event
  first. A 22,621-byte plan that came back as a cut string through the marker now reads back
  byte-identical. **The retired marker stays readable**: its rows are on an append-only log
  and the cut bodies cannot be recovered, so a unit carrying only a marker still resolves to
  the artifact it holds and is refused naming the truncation and both byte counts rather than
  read as carrying nothing (`basicly-pp7q4i`).

- **A board snapshot's lock age is read by the supervisor's own reader.** The
  snapshot reported a holder heartbeat age derived independently of the code that
  decides liveness, so the board could disagree with the supervisor about whether a
  lock was stale (`basicly-rn0o.14`).

- **The curator is told the release-record field set, so a release record validates.** Its
  output contract said only "each unsupported claim named" while the schema sets
  `additionalProperties: false`, so the model invented a shape and two of three ship
  advances refused the record with `'suggested_wording' was unexpected`. The contract now
  names every field the schema requires and states that no other key is admitted
  (`basicly-s07cgc`).

- **`basicly board` now derives a loop phase for every record instead of eight, and the cap is
  removed rather than raised.** Measured on this repository before the fix, the wall's loop
  region read `intake 8 · classify 0 · decompose 0 · build 0 · verify 0 · validate 0 · ship 0`
  over 234 active units - not an idle factory but `board_facts.PHASE_LIMIT`, and a reader could
  not tell the two apart. `loop_state.read_node_state` is the only route to `derive_phase` and
  it reads the whole event log seven times per record, so a phase for the whole population was
  the 138 s the cap existed to avoid.

  **One fold, then the same derivation over it.** `loop_state.phase_map` reads the log once and
  folds it once, through a new `tracker.all_views` seam - one view already carries the status,
  the `external_ref` binding, the markers, the gate rows and the edges that `derive_phase`
  takes - so the population is one read and the phase is arithmetic over it. Measured on this
  repository's own log: **1036 records in 0.125 s**, against **128.1 s** for the 236 active
  ones through the per-record route, and the two paths agree on all 236. `basicly board` now
  builds in **534-555 ms** over four runs, with a phase on **236 of 236 units** where the
  region used to read `intake 8`. `PHASE_LIMIT` is gone, so no reader is left believing a
  bound still applies.

  **It calls the real derivation, and so do its inputs.** `policy.classify_gates` and
  `validate_gate.required_in` are the pure halves of `policy.gate_status` and
  `validate_gate.required_config`, split out so a caller holding folded rows classifies them
  the same way rather than spelling the rule a second time. The kit ships a `derive_phase` of
  its own and it is deliberately not the one used: it folds the ledger alone and cannot see the
  integrity level a unit's validate gate hangs off, so it reads `verify` where the engine reads
  `validate` - and renders identically. `tests/test_board_facts.py` pins the fold count at one
  with a spy rather than a duration, and pins that L3 case against its L2 control
  (`basicly-s1vqq2`).

- The base-checkout lock survives two Windows races: a release retried past a waiter's
  concurrent read (WinError 32), and a create refused by a peer's in-flight delete now
  reads as busy instead of crashing the dispatch. (basicly-s2obqz)

- **`basicly board serve` serves the same document `basicly board --out` writes.** The server
  folded with the supervisor lock facts alone, so a served board carried a phase on **0 of 232**
  units against the emitted board's 232, no `ready` flag at all, and a `repo` section holding
  only a name — every region on a live wall read `not emitted by this producer`. `board_facts`
  sits above the server's tier and cannot be imported there, so the caller now passes a builder
  rather than the server reaching for one, and a test binds the two so a third producer cannot
  diverge in silence (`basicly-sp8lce`).

- **The tracker kit's provenance fold now reads the edge dialect the engine actually writes,
  so `gating_edges` can see the population instead of answering for it with an empty set.**
  `provenance.fold_edges` required an edge payload spelled `target`/`edge_type` while
  `migrate.py` writes `from`/`to`/`type` and `differential.py` reads that spelling. Measured
  on this repo's own ledger: of 1,083 committed `edge` events, the fold read **0** and filed
  all 1,083 under `EdgeFold.malformed`, which nothing reads — so `gating_edges` returned an
  empty tuple, and empty is also the correct answer for a ledger with no edges at all. That
  is the fail-open shape, and it survived only because nothing in `src/` or `.scripts/` had
  wired the fold yet; a reader who wired it later would have inherited a silent zero.

  The engine's pair is now accepted on **read** and still never written, taken off
  `migrate.py`'s own constants rather than respelled, and chosen only when it is complete and
  the declared pair is not — so a payload in neither dialect is still refused, naming the
  documented spelling instead of guessing which writer produced it. `EdgeFold.dialects`
  reports how many events were read in each spelling, which is what makes an empty edge set
  distinguishable from an unreadable one. On the same ledger the fold now reads 1,065 edges
  with 0 malformed against `differential.views_from_events`'s 1,064 — they differ by the one
  retracted edge, which that fold models and this one deliberately does not. Unifying the
  spellings instead was rejected: `provenance.KEY_TARGET` is read by `fsck.EDGE_RECORD_KEYS`,
  so moving it is a writer change reaching two modules this fix does not own (basicly-svct4w).

- **The tracker kit's `fsck` now names a hole in a record's sequence chain, and it runs in the
  verify set instead of only when somebody thinks to run it by hand.** `fsck` over this
  repository's ledger reported one `broken` finding — `carried-totals` on a comment event of
  `basicly-vkh0.30` — and that was the consequence, not the defect. The record holds sequences
  1-8 and 10-34: **no event claims sequence 9**, so 33 events sit under a highest sequence of
  34. The fold is right that 33 events are there; the carried total of 10 on the event at
  sequence 10 is a faithful record of a writer that read a max of 9, so it was already wrong
  when it was written. §4.1 has the writer assign max+1 and the log has one append path, which
  makes the chain contiguous by construction — a hole means a line that was written is gone.

  `fsck` had `forked-sequence` for two events claiming one number and nothing for a number no
  event claims, so it reported the disagreement instead of the cause. §4.6 already voids a
  *forked* item's carried totals so one root defect does not print as a page of findings; a gap
  voids them for the same reason and was not handled. Measured on a seeded ledger: the old
  checker printed **two** `carried-totals` findings for **one** missing event and never
  mentioned the gap. It now prints one `sequence-gap` naming the missing number, and carries no
  event ids — the events either side are sound, and pointing a reader at them is the wrong
  report.

  The event itself was not repaired and cannot be: an append-only log has no undelete, and no
  commit in this repository's history ever contained a sequence 9 line for that record. So the
  new `ledger-fsck` check declares it in `[tool.ledger_fsck.frozen]`, keyed `<record>/<kind>`
  so an allowance for one defect cannot absorb a different one landing on the same record, and
  binds on everything else — a new finding, a recorded one that grew, or a recorded one that
  fell and was not banked. It costs 0.18s over 6,157 events and 1,005 records, so it runs in
  both modes (basicly-t10ipy).

- **A worktree's tracker redirect is resolved in exactly one place, so the read and the write
  cannot reach different checkouts.** A lane's worktree carries a one-line `redirect` naming the
  checkout that owns the tracker, and the rule for reading it was implemented four times inside
  the package under three different rules, with the landing's own id check not resolving it at
  all. Two of the four already disagreed: one honoured a redirect only when the target directory
  carried the expected name, the others honoured any directory, so a redirect naming anything
  else sent the tracker read to one checkout and the event-log write to another — the failure
  that had already silently discarded every tracker call made from inside a lane.

  Measured on a temporary repository whose redirect names a differently-named directory: two
  readers answered `base/tracker` and `wt` before and both answer `base` after, and the
  landing's id set answered the worktree's own ids in every redirected case, control included.
  Two further defects the tests found on the way — an empty redirect file resolved to the
  **process working directory**, because `Path("")` is `Path(".")` and reads as a directory, and
  the one resolver refuses it; and a JSON array line in the tracker export crashed the id read
  with `AttributeError` where another of the four copies had skipped it. The standalone hook
  script keeps its own copy, which cannot import the package, and a parity test holds it to the
  same rule (basicly-tcmy.19).

- **A push that would race a landing is refused naming the contention, instead of dying on a
  stash.** `pre-commit` stashes the unstaged tree before it runs the pre-push stage and
  restores it after. A landing writing the ledger inside that window changes the tree under
  the stash, so the restore conflicts and the push aborts with `Stashed changes conflicted
  with hook auto-fixes`. The commits are intact, and the message names a git mechanism rather
  than the fault, so an operator reads a local mistake instead of two engine operations
  racing - the third surface of one class, after `basicly-kjc5.63` on the base checkout
  commit. On every surface the text named git and never contention, so it was diagnosed
  wrongly every time.

  The refusal runs **before the stash exists**, so there is nothing to conflict, and it says
  the three things the stash message withheld: which pid holds the tree, that the git text the
  operator is about to see is about the stash and not the fault, and that their commits are
  unaffected. The signal is deterministic rather than a guess: the ledger's lock is a file
  whose existence is the lock, carrying its holder's pid, and both the lock's name and the
  liveness rule are read from the kit's own `events.py` rather than respelled - a second
  spelling of either is the drift that module documents as the defect this design keeps paying
  for.

  **It fails quiet in every ambiguous case, and that is deliberate.** No kit installed, no
  lock file, a lock it cannot parse, a pid that is gone, and a pid the platform cannot judge -
  Windows has no stdlib liveness probe, because `os.kill(pid, 0)` there calls
  `TerminateProcess` and would kill the process it was asking about. Refusing on the hook's
  own uncertainty would make it look like contention, and would block every push on that
  platform for as long as a stale lock file sat on disk. Each of the three liveness answers is
  injected as test data rather than raced, so the verdict is a property of the fixture and not
  of whichever machine ran it.

  Two defects in this change were caught only by running the real hook end to end rather than
  by its unit tests: a parenthesised `except` clause the house form forbids where nothing
  binds, and a dynamically loaded module typed as `object`, which broke pyright on every
  attribute it reached (basicly-u3b65o).

- **A gate run in a worktree no longer prints a `VIRTUAL_ENV` warning `uv` was already ignoring.**
  The engine is launched with `uv run` from the base checkout, so every verify check and lane
  dispatch it started in a worktree inherited that checkout's `VIRTUAL_ENV` and warned once per
  `uv run` check. It is now dropped when the cwd is a different checkout, and kept when it is not. (basicly-uq3pki)

- **A long gate name no longer paints over the check below it, and the measurement that missed
  it now exists.** The footer's gate strip reserves a grid of one-line rows, but only the
  *cell* was held to one line - the name inside it was free to wrap, and did:
  `projection-permissions` and `declared-dependencies` each took a second line the row height
  had already allotted to `noqa-debt` and `ledger-bodies` and were drawn across them. Measured
  on this repository's own snapshot at six widths, the collision is present from 1200px to
  1800px and absent at 1920px, which is why the layout passed review. Six columns hold the
  tree's longest check name only at 1920px and no column count holds it at every width the
  layout claims, so the name now declares its truncation the way every other text on the page
  does rather than wrapping.

  **The instrument is the more durable half.** `.scripts/check_render_overflow.py` reported
  zero on the broken wall and was *right* to: an element painted across its neighbour does not
  overflow - its content fits its own box, the box is simply in the same place as another box.
  Overlap and overflow are different faults, so the script now measures both in one browser
  pass and reports them as two independent signals under two prefixes, `render-overflow` and
  `render-overlap`, with the exit code their disjunction and a refusal printed under both. The
  overlap signal is a pairwise bounding-box intersection over the *outermost* elements that
  carry their own text; that qualifier is a false-positive class, not a detail - an inline
  box is its font's em box rather than its line box, so a monospace glyph inside a sans line
  produced six spurious pairs on the live board against one real collision. Elements out of
  normal flow, invisible elements, and an ancestor holding its own descendant are excluded for
  the same reason.

  Two committed fixtures prove the two signals discriminate, each being the positive control
  for one and the negative control for the other: `tests/fixtures/render/clipped-and-not.html`
  reports 1 clip and 0 collisions, and the new
  `tests/fixtures/render/overlapping-and-not.html` reports 0 clips and 1 collision, alongside
  three quiet controls - boxes that merely touch, a parent carrying text around a child
  carrying text, and an absolutely positioned overlay. Both signals now report nothing on the
  live board at 1920x1080 and at 1200x900, where before the fix the overlap signal named both
  reported pairs and the clip signal named neither. A test binds the render fixture's longest
  gate name to this repository's own `[[verify.checks]]`, so a longer check name landing fails
  in the suite rather than on the wall (`basicly-uvpu6b`).

- **`docs-citations` no longer passes over a citation it cannot read.** Two defects in one
  gate, and the second is the one that matters. A citation whose path is backticked and whose
  line number is not — `` `loop.py`:120 `` — matched nothing at all, so it was not counted,
  not checked and not reported: the one outcome a presence-based gate cannot tell apart from
  a document that carries no citations. The cause is not the lookbehind the report named,
  which passes against an opening backtick, but the **closing** one, which sits between the
  path and the colon whenever an author ticks the path and leaves the number outside. The
  pattern now takes that tick as part of the boundary. Loosening it admits no prose: over all
  304 tracked `.md` and `.yaml` files the old pattern and the new one both find 53 citations,
  and a document writing a clock time, a ratio, a count after a backticked command and a bare
  continuation reference yields none of them.

  The second: the gate was **fail-open on every citation it could not verify**. Its symbol
  rule only runs when the citing sentence names a top-level symbol of the module it cites,
  and 32 of the 44 citations in `docs/` name none — so they were counted, reported as a
  coverage share, and passed. Probed on real input, a sentence citing a real module at line 1
  with a false claim about what is there was one of the 32, and the gate exited zero over it.
  Each such citation is now a finding of its own kind, ratcheted per document in
  `[tool.docs_citations.unverifiable]`: the 32 that existed are recorded debt that may only
  fall, and a document absent from the list may carry none. The repair a reader is sent to
  make is to name, in the citing sentence, the symbol the claim is actually about — which is
  what makes the claim checkable, and what the symbol rule then holds it to (basicly-v5c8ob).

- The board's alarm band now colours by how long an ask has waited, not by whether one exists: a wait past one hour turns orange, a shorter one stays amber. The detail line states the wait once, as an absolute since-when plus the offered action, instead of repeating the headline's duration in a second unit. (basicly-v8jwf0)

- **The per-event size cap now bounds by event kind, not by the spelling of a payload key.**
  The cap dispatched on a closed four-member list of key *names*, which was wrong in both
  directions. `value` was on the list and the fold reads `value`, so a tracker field the fold
  derives state from was being cut at 4096 bytes — one record's description is permanently
  truncated in the store of record. And any key the list did not name was not capped at all, so
  the bound a new event kind received was decided by the word its author happened to pick rather
  than by a decision. Two spellings of the same description therefore carried two different
  bounds: whole under `description` on a `created` event, cut under `value` on a `field` event.
  Now `FOLD_READ_KEYS` names every key the fold and its delegates read and the cap may never cut
  one; `KIND_TEXT_BYTES` declares the bound per kind; every other string is cut by default, so a
  new key is bounded without anyone remembering to name it; and **a kind that declares no bound
  is refused rather than stored unbounded**. This is the precondition for carrying a handoff
  artifact as a typed event (basicly-vbl35a).

- **A `create` carrying a bare word where a flag belongs is refused, naming the word and the
  flags that would have carried it, instead of dropping it.** `basicly tracker write -- create
  "<title>" bug 1 --description "..."` minted a record with `issue_type` and `priority` both
  unset and printed `created:` — `--type` and `--priority` are flags, so `bug` and `1` landed as
  extra positionals and `write_verbs._create_drafts` ignored them. It caught the operator twice
  in one session, and the second time the untyped record was what the sizing path then
  misreported.

  **The silence is the defect, not the parsing.** A caller who wrote `bug 1` believed they had
  typed the record; nothing said otherwise, and the next reader sees an untyped record with no
  trace that a type was offered. `_create_drafts` twelve lines above already refused a create
  naming no title, on the argument that a titleless record is a `created` event stating nothing
  (basicly-1qi0sz) — an argument that covers an argument the seam cannot place just as well, and
  was not being reused.

  **Arity is not the discriminator, which is why the refusal is scoped to one verb.** br closes
  `[IDS]...` and `update` takes the same, so a refusal keyed on "more than one positional" would
  refuse every plural close in the log; the two `dep` verbs and `gate report` each check an exact
  arity of their own already. `create` was the one verb with a fixed shape — `create <title>` —
  and no check on it. For `close` and `update` the further words are record ids, which
  `owned_write.refuse_a_write_to_an_absent_record` already speaks for, so nothing is silently
  dropped there.

  The flags the message names are read off `tracker_argv.CREATE_FIELD_FLAGS` rather than
  respelled, long spellings only, so a flag added to that table joins the refusal's advice by
  existing — and a caller who wrote a bare word wrote no flag at all, so the short forms would
  only be noise. Both size ratchets were measured before the prose was written: the refusal is
  in `write_verbs.py`, which had 170 tokens of working-set headroom and 636 of prose, and the
  derived constant is in `tracker_argv.py`, which had 2668 of headroom and 41 of prose — the two
  axes pull opposite ways and the first draft tripped both (basicly-ve0b7d).

- **The suite's live-ledger guard no longer undoes the write it catches.** It read the
  committed event log's bytes around every test and, on any difference, wrote the old
  bytes back and failed the test in flight — a hand edit to an append-only log, racing a
  writer holding the ledger lock the test process never takes. Measured 2026-08-19 in the
  base checkout: twenty `basicly tracker write` calls issued while `pytest` ran produced
  zero events, and the same twenty in a quiet tree landed twenty of twenty. The guard now
  attributes a change through a PEP 578 `open` audit hook, which sees every route
  including a kit loaded by path: a write from the test process fails that test and names
  it, a change from another process is reported once per path as unattributed, and in
  neither case is a byte restored (`basicly-vkh0.51`).

- **The session spend the board shows now advances while a lane runs.** It read `0%` for a
  whole pass because the recorded figure only moves when a run record lands; `spent_tokens_live`
  adds each running lane's live-reported tokens, marked as an over-estimate against the recorded
  spend, which the D3 grant gate still binds on unchanged. (basicly-wctp0g)

- **The rebaseline count reports loosenings, not files, so accumulation on one file is
  visible.** `dropin.compose` keyed `rebaselined` by entry and kept the last fragment that
  declared it, so N fragments each loosening one file were reported as one. On this tree that
  was **41 declarations reported as 19**: `tests/test_loop.py` carried four - 311, 146, 13 and
  109 - reported as one, and `merge.py` three. The gate's summary line now reads
  `41 rebaselined across 19 entries`, and names the two apart only when they differ.

  Every entry always bound individually - a deliberately short delta fails the gate, which is
  the positive control - so nothing was ever wrongly admitted. What was wrong is the number an
  operator reads to judge how much debt a file has taken: **it was the count of files, and the
  whole point of counting is to watch debt accumulate on a file.** Per-entry counting was
  exactly blind to accumulation, which is the property `basicly.d/README.md` claimed it
  guaranteed. That claim now states what the count really prevents - each loosening is
  visible, one file taking several is not stopped - carries the 41-against-19 measurement, and
  says that a file appearing in several fragments is the signal to split it.

  The composed baseline is unchanged and asserted as the control: accumulating the *names* must
  not move the *arithmetic*. `Baseline.rebaselined` is now entry to every declaring fragment
  rather than to the last one, which is the only interface change.

  **This finding explains three earlier ones in the same pass.** `tests/test_handoff.py` had
  been rebaselined three times and `merge.py` three, and both were discovered by reading
  `basicly.d/` by hand while the gate reported one apiece - so the instrument that would have
  shown the accumulation was the one being fixed (basicly-wpqdag).

- **A handoff artifact the event cap cut is reported as truncated, with both byte counts,
  instead of as a malformed artifact.** The entry predicate refused a stored artifact that had
  been cut at 4,096 bytes with a schema type violation on the top-level instance and a
  300-character fragment of the cut JSON, so a transport that destroyed a valid artifact read as
  a producer that wrote a broken one — and a blocked record's own status surface named a
  different, coexisting cause, so nothing anywhere named the real one. The reason now names the
  cut, the stored length, the original length, and re-recording from the producing state as the
  remedy, because the body cannot be recovered from an append-only log.

  Measured across the whole ledger when it landed [2026-08-18]: 23 record-and-kind pairs held
  cut artifacts, 23 of 23 name truncation, 24 of 24 uncut pairs are still admitted, and nothing
  is falsely called truncated — an artifact that is malformed but whole reports its schema
  violations unchanged. The flag had never reached the reader: the row projection reduced every
  payload to text and a stamp, discarding the two truncation keys one seam below the predicate.
  They are now carried both-or-neither, which is a real constraint rather than tidiness, because
  the naive carry emitted a flag with a null length.

  **This does not stop the truncation**, only the misreporting of it (basicly-wug2o2).

- **A unit parked in `validate` is advanced by a supervised pass instead of only counted by
  the WIP bound.** `wip.DOWNSTREAM_PHASES` has counted `verify`, `validate` and `ship` since
  the VALIDATE phase landed, while `supervise.advance_parked` drove `verify` and `ship` only.
  A unit whose derived phase was `validate` was therefore charged against
  `[policy] max_downstream_wip` and advanced by nothing, so five of them refused every further
  dispatch and the queued decision told the operator to land lanes the pass could not land.

  `advance_parked` now drives `wip.DOWNSTREAM_PHASES` itself — one definition, imported rather
  than respelled — and both supervised drives (`advance_parked` and the post-ship drive in
  `_land_green`) name the session as their grant root, so the validator those drives can now
  spawn is refused by D3's spend halt before it starts rather than running unmetered inside a
  landing pass (`basicly-xab3`).

- **A validator whose reply carried no verdict no longer leaves the loop in exactly the
  state it was in.** The `validate` advance dispatches a validator against the merged
  change and reads its `VALIDATION: PASS`/`FAIL` line off the reply; when there is no such
  line there is no verdict to record, and the advance used to return having written nothing
  anywhere — no gate event, no queue item, no rework — so `loop status` reported the same
  gate and `loop decisions` the same empty queue as before the dispatch, and the only
  surface that showed the run at all was the spend. Measured on `basicly-gvlpxm`: one
  advance dispatched a validator and two reviewers, all exiting 0, one of them alone
  charging $1.13, and the ledger's gate-event count for the record did not move. The reply
  is not stored and the run record carries usage rather than text, so nothing after the
  fact could recover what the validator had said. It is now queued as a `validate` decision
  carrying that reply, and the advance blocks on it — an unreadable verdict is a fact an
  operator can dispose of, where silence is not. A verdict that *is* readable still records
  the gate exactly as before, and an advance that dispatched no validator still records
  nothing: a fix that wrote a gate event unconditionally would have turned a fail-silent
  into a fail-open. The refusal a recorded `FAIL` prints also stops claiming that no result
  was recorded, which was the same confusion in a second place (basicly-xd79u3).

- `basicly loop supervise <leaf>` now seeds a childless root as its own single lane
  instead of reading it as an exhausted epic and exiting 1 — the surface `preflight`
  already priced as one lane. (basicly-xkaya9)

- **The board producer is four modules where it was two, so a further board unit fits.**
  `board_fields` had 18 tokens of size headroom and `board_snapshot` 23, and units C, D and E
  of the board all consume them, so none of them could be built. The split line was already
  nameable rather than arbitrary and it is the one the record named: what may cross the wire
  against which rows a section is, and then which sources a section reads against the document
  that assembles them.

  | module | tokens | headroom | holds |
  | --- | --- | --- | --- |
  | `board_fields` | 1607 | 18 → 2393 | the bounds, and a marker as fields |
  | `board_sections` | 2846 | new → 1154 | the six row reducers, and `LaneFacts` |
  | `board_snapshot` | 2845 | 23 → 1155 | the ledger half, and `build_document` |
  | `board_usage` | 1324 | new → 2676 | the `.basicly/usage/` sections |

  Neither seam imports back: a reducer needs the bounds and the bounds need no reducer; the
  assembler needs the usage sections and they need no assembler. Both new modules got their own
  tier in `.importlinter` under the `exhaustive` contract, so a maintainer decided where each
  sits rather than the gate inferring it, and `lint-imports` reports 2 kept and 0 broken. The
  architecture's layering block is **regenerated** rather than edited, as the record required:
  39 tiers to 41, 105 modules to 107. The test modules were split to match, which
  `check_test_naming` then required rather than suggested - it refused `board_usage` for having
  no test file named after it, which is the drift that gate exists to stop.

  **One of this record's acceptance criteria is refuted, with the measurement.** It asked for no
  new density waiver. Splitting a module raises the prose share of *both* halves by
  construction: the code divides and the contract docstring does not. `board_snapshot` lost 630
  tokens of code and 505 of prose in one edit, so it got smaller and denser at once - 3980 to
  2845 tokens, 47% to 51.5%. Every cheaper reduction was taken first and measured at each step,
  reaching 51.5% from 55.7% and 55.1%: prose moved to the module whose code it describes, two
  stale cross-references the split itself created were repointed rather than kept, and two
  restatements of what a test asserts were dropped. What remains is measurements - the 93-fold
  6.1 s cost of `observe()`, the `supervise -> board_snapshot -> supervise` cycle, the 140/203/1
  ask pairing - and a ruff `D`-mandated `Args:` block that is a third of what is left. Two
  stated waivers were taken instead of deleting those, and no rebalancing avoids them: folding
  `board_usage` back gives 4169 tokens against the 4000 cap, and extracting the three
  caller-supplied facts records instead gives a module that is 89% prose (basicly-y754k2).

- **A dispatched lane is told a working directory inside its own worktree, instead of being
  left to pick a session-wide scratchpad two lanes share.** The dispatch brief already said
  the lane sits in a dedicated worktree, and said nothing about where to put a script or a
  measurement, so a lane used the session scratchpad — which is keyed by session and not by
  lane. Measured on 2026-08-20 during a nine-lane pass: a sibling overwrote a lane's
  measurement script between the write and the run, and the run **printed the sibling's files
  and numbers under the first lane's command**, with no error. Six lanes' copies of files sat
  in one shared backup directory, so a restore would have written another lane's content into
  the wrong worktree.

  The failure is silent substitution rather than loss, which is why no positive control on the
  measured corpus catches it: the corpus was never wrong, the script was. The brief now names
  `.basicly/usage/scratch` and the mechanism together, because a rule without its failure mode
  reads as tidiness. The path is relative, which is what carries the isolation — it resolves
  against the lane's own worktree, so two lanes handed the identical brief still write two
  directories, and it sits under the already self-ignored `.basicly/usage/` so nothing a lane
  scribbles can reach a commit. `needs_input.SENTINEL_FILE` was checked as a second site of the
  same shape and is already relative. The close-out guidance names cross-lane substitution
  beside the cleaning hazard, which landed separately (basicly-z9xvwa).

- Board lane cards no longer report a provisioned-but-idle worktree as `live`; the board document's `live` now means an agent is actually running the lane, and the worktree fact travels separately as `provisioned`. (basicly-ze0po3)

### Security

- **A credential-shaped value is masked before it can reach the committed event log.** On
  2026-08-16 a comment body was passed to a shell inside double quotes with backticks in it; the
  shell ran them as command substitution and one expanded the whole environment into the write —
  152 assignments, 40,325 characters, including a live 32-character session token. It went
  through the write seam, so it reached the store, and running the existing redaction afterwards
  changed nothing relevant. The ledger is append-only and ships in every clone, so this is the
  one surface with no undo; nothing had been committed, which is the only reason the repair was
  an edit to two working files rather than a history rewrite.

  The three existing rule sets were blind to it by construction. The value was 32 characters of
  hex with no prefix, so nothing about its *shape* identified it, it was not a path, and the
  variable names were not the running user's. What identifies it is the name beside the equals
  sign: an uppercase identifier ending in `TOKEN`, `SECRET`, `KEY`, `PASSWORD` or `PASSWD`
  followed by a value, and separately a run of `NAME=value` lines, which is a dump whether or
  not any single line looks like a credential. Both are now redacted to a labelled placeholder
  at the write, and `redact_committed` is composed as environment, then secrets, then paths, then
  identity.

  **The larger hole was that second stage.** `redact_secrets` — the high-signal credential
  shapes — had only ever run on surfaced runner output and never on the committed path, so a
  hand-written credential in a recognised format went into permanent history verbatim. It runs
  there now, and across this repository's docs, source, tests and catalog it matches zero lines,
  so closing it cost nothing. Driven end to end through the real write seam into a throwaway
  ledger with the previous redaction as the control, and the stored ledger was probed
  separately, because a write-time guard says nothing about what is already on disk
  (basicly-vkh0.33).

## v0.9.0 - 2026-08-14

Delta: v0.8.0..v0.9.0

### Added

- **`basicly usage tuning` advises every governed factory parameter from the outcomes it
  actually produced.** Almost every number governing the factory was set by judgment and then
  never revisited; this is the readable half of the feedback loop the exceptions already had.
  It reads the dispatch ledger from **both** corpora — the self-ignored local run records and
  the committed `[harness-run]` markers, deduplicated so a dispatch in both is one sample —
  and names which corpus each sample came from. Per parameter it reports the value in force
  for the dispatches it summarises (a session override puts its dispatches in their own
  cohort with their own outcome distribution) and a recommendation with its sample size:
  `measured` at or above `[policy.sizing] calibration_min_samples`, otherwise `seeded`, where
  the declared prior stands and the row names the in-force value it would displace — never a
  number fitted to three samples wearing a "seeded" label. A parameter the ledger records
  nothing about still prints, with a sample size of zero, no recommendation and the reason it
  has none: `stall_after`, `quiet_after`, `max_agent_processes`, `[worktree] concurrency` and
  the two calibration bounds are all in that state, and a bound nothing records is a bound
  nobody can tighten. **It is advisory and writes nothing** — applying a recommendation stays
  a human's or a gate's call (basicly-3ifz.1).

- **Seven specialist roles drive the loop, and the engine now dispatches them by phase.** The
  factory's states have named their specialists in prose since the requirements were written, and
  nothing consumed the names: every dispatch ended at a bare `claude -p`, so one default runner
  served every phase. `basicly.roles` closes that with a table — `classify` → `decider`,
  `decompose` → `decomposer`, `build` and `repair` → `implementer`, `validate` → `validator`,
  `ship` → `curator`, `retrospective` → `retrospector` — and the runner puts `--agent <role>` on
  the argv.

  The map is **data, not judgment**: a phase resolves to exactly one role by lookup, so the choice
  costs no tokens, cannot drift between lanes and is not gameable. Resolution falls to the default
  runner rather than failing in three cases, each deliberate — a phase with no persona (verify is
  deterministic gates by decision), a family that cannot select one (codex ships no subagent root),
  and a role whose *projected* file is absent, checked against the file the host reads rather than
  the catalog source. A consumer on an older install therefore gets an unspecialised loop instead
  of a stopped one.

  Eleven agents are authored as catalog sources under `.basicly/core/agents/`, projected into both
  agent roots by `basicly agents-build` and **vendored to consumers by `basicly install`**: the
  seven loop roles above plus `code-reviewer`, `security-auditor`, `test-runner` and `researcher`.
  The projected `tools:` allowlist was verified to bind on copilot as well as claude, in the
  spellings we already emit, against a positive control (`basicly-4kdm`, `basicly-4xmu`).

- **Five loop skills, each paired to the role that loads it.** `decompose-plan`,
  `validate-as-consumer`, `repair-in-place`, `root-cause` and `python-guidelines` ship as catalog
  sources and are named in their agent's declared skills. `catalog lint` refuses a name that
  resolves to nothing, so the pairing is a checked relation rather than a sentence in a document
  (`basicly-4kdm`, `basicly-u2hl.52`).

- **A dispatched lane's transcript now names the tools each turn called**, so a lane's token
  spend splits into context acquisition and implementation. That split is what `basicly-ejdm`
  reasons about and had no instrument for: the claim that a lane's multi-million-token floor is
  "bought by the instruction" was unfalsifiable without it.

  Claude only — codex emits no per-tool event this stack parses, and the report that consumes
  this must say so rather than implying coverage. A turn that called nothing records an empty
  list; a transcript line written before the field stays absent, so a reader can tell "called no
  tools" from "predates the measurement".

- **`basicly tracker shadow` runs the work-tracker cutover's shadow differential against the
  live tracker.** Step 2 of `docs/design/work-tracker.md` §5 had every piece of machinery and
  no driver: the comparison could only be constructed by a test. The command folds the owned
  event log under `.basicly/ledger/` and holds its answers to phase derivation, the ready set
  and gate status against `br` itself — `br list -a`, one `br show` per hundred ids, and
  `br gate list` for the query no export can answer, since a `gate report` row is absent from
  the JSONL export. The reference is live and never a re-import, which the kit enforces by
  perturbing the ledger and refusing a source whose answers move with it; the reference
  therefore re-reads the tracker rather than caching, because a memoised answer would clear
  that probe without being independent. The run writes to neither store and reports `clean`
  and `conclusive` as two verdicts, so agreement on a query every record answered identically
  cannot be read as evidence. First run against this repo's 643-record ledger: 331 gate
  disagreements (no export carries a gate row, so the import could not have carried one), one
  phase disagreement on a bead whose worktree binding never reached the committed export, and
  three records the tracker holds that the ledger does not (basicly-f6th).

- **A consumer now has a written path from `basicly install` to a first shipped bead.**
  `docs/` carried a reference (the architecture file) and explanation (design and research),
  and nothing else — a repo could install the harness, read the whole architecture, and still
  not know which command comes after `install`. The new layer closes the two missing Diátaxis
  quadrants: a tutorial (`docs/tutorial/first-loop.md`) that walks a scratch repo from install
  through filing a bead, the classify checkpoint, building in the provisioned worktree, the
  landing and the ship approval; and six task-focused how-tos (`docs/how-to/`) for the
  recurring operations — customizing the catalog through the overlay, wiring the verify gate
  (which passes *vacuously* until you declare checks), unblocking a commit a hook refused,
  upgrading and detecting drift, running parallel lanes, and resuming or handing over a track.
  Every command and quoted output in the tutorial was executed against a fresh repo before it
  was written, which is how it came to document the two gates that refuse a fresh install's own
  first commit: `catalog-lint` demanding a `[catalog] rank1_floor`, and the missing beads issue
  id. README and architecture §13.1 point at the layer; §15's roadmap row moves to `shipped`
  (basicly-imnu.2).

- **A `PreToolUse` guard refuses a for-loop over an unsplit scalar.** zsh does not word-split an
  unquoted scalar, so `V="a b c"; for x in $V` runs the body once with the whole string and exits
  0 — writing nothing while reading as success. The guard blocks that shape at tool time and names
  the variable. It matches only an assignment and its loop in the same command, which is complete
  because shell state does not persist between tool calls, and leaves arrays, inline lists, quoted
  expansions and command substitution alone.

- **Catalog routing is gated deterministically, at zero token cost.** `basicly catalog lint`
  now ranks every model-invoked entry's description with a stemmed TF-IDF ranker (pure Python,
  no new dependency, no embeddings) and enforces three assertions: a positive prompt ranks its
  owning entry in the top-k, a negative prompt is outranked by the different entry it declares
  as `owner`, and no two descriptions exceed a pairwise similarity ceiling (error at 75%,
  warning at 50%). The evidence is a per-entry `evals.yaml` colocated with the catalog source
  and never projected into a skill root. The CI metric is the **rank-1 rate**, printed on every
  run and checked against `[catalog] rank1_floor` in `basicly.toml`; a companion
  `rank1_floor_high_water` ratchets that floor so it can be raised but never lowered, because
  lowering a floor to make a regression pass is deleting the test while looking like
  maintenance. A prompt that scores zero fails instead of passing on a tie-break, so an
  assertion cannot report coverage it never had. Authoring the corpus found five descriptions
  missing vocabulary users actually say — `tool-fd`, `tool-ripgrep`, `tool-sd`, `tool-typos`
  and `tool-uv` — and one stemmer defect that stopped "what branch am I on" reaching `tool-git`
  (basicly-m4zv.2).

- **A judged finding must carry a severity, and a reviewer bundle may not pre-judge the review.**
  Two deterministic checks, both free at CI time. A judged rubric check answering `no` is now a
  finding that must classify itself `BLOCKER` / `IMPORTANT` / `MINOR`; one that does not is
  rejected as a schema violation and re-requested once with the violation named, exactly as an
  unparseable reply would be, rather than accepted as a dispute nobody can triage. The invariant
  sits on the verdict record itself, so there is no path — parse, construct, or report — to a
  severity-less judged finding, and the severity rides onto both the `rubric-judged` gate note and
  the queued validate decision. Separately, every reviewer bundle the engine assembles (the
  semantic-review prompt and the rubric judge prompt) is linted for finding-suppressing directives
  — "do not flag", "don't treat X as a defect", "at most Minor", "the plan chose" — and refused
  rather than emitted weakened; the lint covers the material under review as well as the task
  text, because a reviewer reads one prompt and cannot tell instruction from evidence
  (basicly-m4zv.4).

- **Every gate is classified by type, so "what happens when this one fails" is answered by the type
  rather than per call site.** `policy.GATE_TYPE_BY_GATE` types each gate the engine names as
  pre-flight, revision, escalation or abort, and defaults an unnamed one to revision. A pre-flight
  gate is additionally refused the tracker while it runs, so it cannot write state before the work
  it guards exists.

  The two rules that govern adding one are recorded with it: selection starts at pre-flight and
  moves only when a check must run after work is produced, and a cap is sized to the cost of one
  iteration — a landing bounce and a re-review of a three-line fix must not share a budget
  (`basicly-m4zv.6`).

- **Five of the seven unbuilt handoff artifact kinds now have schemas**: `classification`,
  `change-shape`, `verification-evidence`, `validation-transcript` and `release-record`. Their
  absence is why `validator`, `curator`, `retrospector` and `reviewer` were authored and
  unreachable — a role with no schema has nothing a state can validate, so no state dispatches
  it.

  Each is strict in the same way the two existing schemas are: `additionalProperties: false` at
  every object level, a `required` array naming every declared property, and `schema_version`
  pinned. `classification` is asserted against a payload built from `integrity.assign()` rather
  than a hand-written example, because a schema agreeing with an example someone wrote for it
  proves nothing.

  The requirements' artifact table said "Six schemas" while listing seven rows and omitting
  `release-record` entirely — corrected, with the row added. `solution-design` is the one
  remaining kind with no schema, and deliberately: D17 specifies it as markdown sections rather
  than a JSON payload, so that is an open question (`basicly-32qz`) rather than an omission.

- **Every supervised dispatch now leaves a transcript.** A lane's `stream-json` output was read
  into memory, spent entirely on token accounting and dropped when the process exited: measured
  on 2026-08-08, 32 dispatches costing $122.41 left records of what each one cost and nothing of
  what it did, so no claim about lane behaviour could be evidenced after the fact. Each dispatch
  now writes `.basicly/usage/lane-logs/<session>/<bead>.jsonl` as the events arrive, flushed per
  event so a lane stopped by a quiet bound, a spend ceiling or a hard kill keeps what it had
  already said. The supervisor's own narrative — the session header, every dispatch line and
  every routed outcome — is teed to `pass.log` in the same directory, where before it existed
  only in a terminal pane. Both are redacted, both sit under the self-ignored `.basicly/usage/`
  tree, and `[runner] lane_log_sessions` bounds how many sessions are kept before the least
  recently written rotate away.

- **A plan gate on entry to BUILD refuses a unit of work the loop cannot hold to.** Every child
  in a plan must now declare all five of: acceptance criteria, at least one scope glob, a
  dependency list, a token budget (`budget_tokens`) and an integrity level (`integrity`, one of
  `L1`/`L2`/`L3`). A plan missing any of them is refused when it is loaded — by
  `basicly decompose --plan`, by `--children`, and by the loop's own child-plan proposer, which
  blocks for a human rather than recording it — and the refusal names every missing field on
  every child in one message instead of one per round trip. The inspection sits before BUILD,
  which is where nearly all the tokens go, so a plan defect is found while it is still cheap.
- **Decompose emits a dependency graph instead of deriving one from scope overlap alone.** A
  child's `depends_on` names sibling titles (the plan is written before any issue exists), and
  each declared edge is recorded on the tracker as a `blocks` dependency, so `br dep tree`
  carries ordering that no glob comparison can express — B needing A's decision when the two
  touch no common file. Declared edges are unioned with the scope-derived serial chain and
  deduplicated. A cycle in the declared graph is refused **naming its members**, and no issue is
  created: a half-recorded decomposition is worse than none. An empty `depends_on` is a
  declaration; an absent one is not, and is refused.
- **Each created child records its plan fields in a `## Plan` section**, and
  `plan_gate.build_entry_verdict` reads them back to decide whether a lane may be dispatched,
  naming the field a unit is missing. It fails closed on an unreadable record (`basicly-u2hl.1`).

- **`noqa-debt` is a `[[verify.checks]]` entry: lint suppressions are ratcheted per code and cannot
  grow silently.** `.scripts/check_noqa_debt.py` counts `# noqa` by rule code and fails on an
  increase against the counts frozen in `[tool.noqa_debt]`. Counting is by `tokenize` comment and
  ruff's own directive grammar rather than by substring, so a comment that *looks* like a
  suppression and suppresses nothing is not credited as one.

  It also ratchets `unreasoned_count` in both directions, against a house form of
  `# noqa: CODE — reason`. The argument the gate makes is its own history: the figure was stale
  twice while it was prose, and every suppression it now counts arrived through a green gate
  (`basicly-u2hl.12`).

- **The `python-guidelines` skill carries the design calls no linter makes, and it activates on
  Python files rather than waiting to be asked.** Where an oversized module splits, whether a name
  or a docstring carries meaning, whether an abstraction earns its keep, `noqa` legitimacy,
  exception design, 3.14 idiom selection, free-threading safety, and the rule that a comment
  contradicting the code is a defect in which the code is what ships — none of which any rule in
  the stack can read.

  It stays a skill and takes a `paths: ["**/*.py"]` glob, which limits *and triggers* automatic
  activation, so it binds on every Python edit for **zero** always-on characters. The glob sits
  under the skill schema's `claude:` vendor fence because `paths` is outside the portable Agent
  Skills subset, which keeps every projected `SKILL.md` portable while still expressing the
  host-specific capability. Codex has no glob-based instruction scoping and still relies on model
  invocation there — a parity gap declared rather than papered over (`basicly-u2hl.13`,
  `basicly-u2hl.17`).

- **A source module with no test file named after it now fails a gate, by name.** `§9.4` of
  `docs/design/factory-loop-requirements.md` states the convention — `test_<module>.py`, or
  `test_<module>_<aspect>.py` when one module's tests justify a split — and records that it was
  *emergent* when it was measured: 48 modules, 84 test files, every module covered. Nothing made
  it binding, so the first module splits broke it. Measured on this tree before the fix: 73 source
  units and **11 with no test file named after them**, ten of them created on 2026-08-08. Their
  tests were never missing; they stayed in the file named after the module they were extracted
  from, which is exactly the drift the convention existed to stop. `.scripts/check_test_naming.py`
  is now a `[[verify.checks]]` entry (`test-naming`, in `fast`, `full` and `staged`) and the
  eleven are placed: `artifact_record`, `capability_proof`, `catalog_source`, `dispatch_phase`,
  `mirror`, `owned_store`, `repair_brief`, `skill_source`, `spend_calibration`, `surface_report`
  and `ui` each have their own file (basicly-u2hl.14).
- **The gate runs forward only, and says so.** A source unit must have a test file; a test file
  need not have a source unit — `tests/` legitimately covers `.scripts/`, the git hooks, the
  shipped kit and whole-loop integration paths, none of which are modules, and failing on those
  would make the gate unrunnable rather than stricter. The unit is what the package exposes: a
  top-level module is one unit and a subpackage is one unit, so `renderers/claude.py` is covered
  by `tests/test_renderers.py`. A derived name that is already another unit's own test file does
  not count, which closes the hole where splitting a module and deleting its test file would read
  as covered under the very form the split created.
- **`[sizing] working_set_max` raised from 132,000 to 200,000.** The ceiling is derived from the
  dispatch record, not chosen, and `basicly-u2hl.14` itself completed at a re-derived estimate of
  197,646 — a 27-path scope costing 65,882 to read at the feature seed. A second instance of the
  `basicly-tcmy.5` shape by a new route: this lane did not widen its scope, it *wrote into* the
  scope it was admitted on, being a gate whose deliverable is new test files under paths its own
  scope already named. `src/basicly/config.py` carries the derivation and what the number is not
  (basicly-u2hl.14).

- **DECOMPOSE and BUILD now hand on a schema-validated artifact, and the next state refuses
  one that does not validate.** The first two of the six handoff artifacts
  `docs/design/factory-loop-requirements.md` §8 specifies, and deliberately only two: §2.1
  accepted a risk on D4 against a recommendation to prove one schema first, and its mitigation
  is to sequence `decompose->build` and let the other four be built to a shape that has
  survived contact. `implementation-plan` (`.basicly/core/schemas/implementation-plan.schema.json`)
  carries, per planned child, the five fields the plan gate already refuses a unit for —
  acceptance criteria, scope globs, declared dependencies, token budget, integrity level —
  resolved onto the ids the decomposition created, plus the parallel groups those ids were
  placed in; `decompose` records it on the feature and the fan-out into BUILD refuses to start
  when it does not validate, naming the failing field and its JSON path
  (`$.tasks[0].integrity: 'L4' is not one of ['L1', 'L2', 'L3']`). `change-summary`
  (`.basicly/core/schemas/change-summary.schema.json`) carries what changed and why, the commit
  and the landing's own self-check verdict; a finished build records it and VERIFY's entry
  refuses a broken one before it spends a check run. Every field of both is **derived** — the
  bead's title, the branch head and changed paths read before the merge, the landing verdict —
  so neither artifact asks a model to satisfy an output contract, which the research found is
  the least standardised element in this field.
- **Where a handoff artifact is stored, decided.** D13 resolves storage as typed events in the
  owned ledger; this reaches that through `br.add_comment`/`br.read_comments` as a
  `[harness-artifact]` marker rather than by appending to `.basicly/ledger/` directly. A new
  event kind would have no writer while the repo runs `[tracker] mode = "external"`, whereas
  the marker seam writes on every rung and becomes a ledger `comment` event at the flip; and a
  direct ledger append would leave dirt the advance cannot sweep (it commits only `.beads/`),
  wedging the very landing the artifact exists to gate. So `basicly-u4xu` and `basicly-vkh0.23`
  are no longer prerequisites of §8. Measured bound: below `owned` the marker is one argv
  element and Windows caps a command line at 32,767 characters, against 21,890 for this repo's
  largest real decomposition — it fails loudly if a plan ever crosses, and the ceiling
  disappears at `owned`.
- **Both ends of the contract turn on together.** The schemas are catalog sources, so a repo
  that has not installed them writes no artifact and refuses none — the producer and the
  consumer each resolve the schema before anything else, which is what keeps a skipped write
  from becoming a refusal one state later. A unit carrying no artifact is likewise admitted:
  the gate binds on the marker its own producer writes, so a feature decomposed before this
  existed still builds, and only a present-and-invalid artifact is a defect (basicly-u2hl.18).

- **Every unit of work is assigned an integrity level, by a deterministic rule over its declared
  paths.** Three levels, and the level — not a judgement and not a prompt — selects the gate set,
  the model tier and the rework allowance a package earns, read from one record rather than
  re-derived per caller. L3 is the five consumer surfaces the semver freeze names (the CLI,
  `basicly.toml` and its overlay, the catalog source schemas, the generated-file/manifest
  contract, the owned ledger format); L1 is docs and tests; everything else, including a path the
  rule has never been taught, is L2. The rule is total and single-valued: every path a repo can
  hold resolves, and no path is claimed by two clauses. Because a path rule alone over-classifies,
  a change to a consumer surface that is under the configured line threshold and alters no public
  signature is downgraded to L2 with the reason recorded. Classify assigns the level from the
  scope it is given and records it as a `[harness-classification]` comment, so the verdict travels
  with a clone (basicly-u2hl.2).

- **The plan gate refuses a planned child that cannot name its end-to-end demonstration.**
  Every child in a plan now declares a sixth field, `demonstration`: how it is exercised through
  the consumer surface — a command to run, a request to make, or a test — with the runnable part
  in backticks. A child that names none is refused at plan time by `basicly decompose --plan`, by
  `--children`, and by the loop's child-plan proposer, naming the child; so is one whose
  demonstration is prose naming nothing runnable, on the same rule that already refuses a `## Scope`
  entry that is not a backticked glob. A child with no consumer-visible behaviour is a horizontal
  slice, and a horizontal slice leaves verify nothing to derive a check from — the refusal moves
  that discovery to the point where splitting the plan is still cheap. The field is recorded in the
  child's `## Plan` section and reads back with the rest (`basicly-u2hl.20`).
- **`basicly.plan_entry`** now holds the build-entry predicate that decides whether a recorded bead
  may be dispatched (`build_entry_verdict`, `entry_verdict_for`, `EntryVerdict`), split out of
  `basicly.plan_gate` along the boundary that module's docstring already drew: judging a proposed
  plan against reading a recorded one back. It deliberately does **not** require a demonstration —
  every bead recorded before the field existed carries a `## Plan` heading without one, so on that
  population its absence cannot be told from a defect (`basicly-u2hl.20`).

- **BUILD's downstream-WIP entry predicate now exists and binds.** Requirements 3.1 states
  BUILD's entry condition as *plan gate green **and** downstream WIP below limit*, and only
  the first half was implemented: `[worktree] concurrency` bounds how many lanes run at once,
  and nothing bounded how much finished-but-unlanded work piled up behind them. A supervised
  pass that landed five lanes faster than anyone reviewed them produced five lanes' worth of
  unreviewed surface, and neither the spend ceiling nor the concurrency cap could see it —
  the quantity that actually runs out is review capacity, counted in units rather than
  tokens. `[policy] max_downstream_wip` (default 5) is that bound: `basicly.wip` counts the
  session's units parked in `verify` or `ship` — the same population `advance_parked` drains
  each pass, so the bound cannot wedge — and a pass starts only what the remaining headroom
  admits. Lanes past it are returned unstarted and `refused`, so they route to the decision
  queue rather than burning a rework attempt, and each says which limit holds it and which
  units to land to clear it. Reported on every pass, refused or not (`wip: 2/5 unlanded
  downstream of build; …`), because an unbounded pass must never again look like a checked
  one; a pass the bound holds entirely also queues an escalation on the session root, so a
  client reading only the queue does not see it as an idle pass (basicly-u2hl.23).

- **The Hold and Kill gate verbs now do something.** Every escalation the supervisor raises has
  always offered `park` as a route and nothing anywhere carried it out, so an operator who parked
  a lane watched the next pass dispatch it again; `kill` had no surface at all. Answering an
  escalation `park` (or `hold`) now sets the lane `deferred` and records the reason on the bead,
  which is what makes `loop_state.is_dispatchable` refuse it and stops it holding its parent open
  — so it is human-only, like `land anyway`, and a delegated answer says plainly that it parked
  nothing. New `basicly loop kill <id> --reason "<why>"` tears the lane's worktree down and closes
  the bead won't-do-this-way. Run bare it refuses, mints a one-time code and writes nothing: kill
  is the only verb that removes a *requirement*, so a human is required at every integrity level
  and neither an autonomy grant nor an interactive terminal substitutes for the relay. The
  teardown runs before the close, so a refusal can never leave a closed bead bound to a live
  worktree, and committed work is left on the `harness/` branch unless `--discard` is passed.
  The requirements document's §5 blamed this on the status vocabulary — `deferred` was already
  excluded from `DISPATCHABLE_STATUSES` — and now records the correction with the real gap
  (basicly-u2hl.3).

- **A failed lane is repaired in its own worktree, briefed with the findings that rejected it.**
  Rework used to dispatch a fresh agent with the same fixed prompt every attempt — the same tier,
  the same framing, and no knowledge of why the last attempt failed — so a lane spent its rework cap
  without changing a variable. `basicly.repair_brief` assembles the actual gate evidence (the check,
  the command, the result) and `loop` dispatches the implementer in **repair mode** into the
  worktree that already holds the work.

  Repair is a mode of the implementer rather than a new role: it differs in prompt alone, not in
  tier, tools or artifact, so it maps to `implementer` and the mode travels in the brief
  (`basicly-u2hl.4`).

- **Module size is now gated as a token ratchet, and cyclomatic complexity is linted.**
  Nothing in this stack measured module length — ruff has no rule for it — so `cli.py` reached
  53,095 tokens with every gate green. The new `module-size` check (`.scripts/check_module_size.py`,
  wired into the `fast` and `full` verify sets, so it runs at commit time) measures every tracked
  `.py` under `src/`, `tests/`, `.scripts/` and `.basicly/core/` in tokens and refuses one that
  crosses `decompose.SCOPE_FILE_READ_CAP` — imported, never respelled, so the size a lane is
  refused at is the size the sizing governor budgets with. It is a ratchet rather than a hard cap:
  the 78 modules already over the cap are recorded at their go-live counts in
  `[tool.module_size.frozen]` and may only shrink, an entry that reaches the cap is deleted rather
  than lowered, and a deliberately cohesive module may carry a one-line `module-size-waiver:`
  reason whose count is itself ratcheted in both directions. Read it as an agent working-set gate,
  not a defect-density claim — the defect literature argues the other way, and the gate's docstring
  says which studies must not be cited in its support. Separately, ruff now selects `C90` with
  `max-complexity = 15`, measured at 0 violations on the tree it landed on and 14 at 10, so it
  binds the next function that crosses instead of arriving with a backlog and an argument
  (basicly-u2hl.5).

- **`validate` is a real loop phase**, sequential after `verify` and before `ship`, with its
  own handler and an entry in `[policy.evidence]`. Its gate, `validate-as-consumer`, binds
  only where a unit's recorded `[harness-classification]` marker names L3 — L1 and L2 cross
  the state in the advance they always did, and a unit carrying no marker is unaffected, so
  work already in flight neither gains a rung nor is refused. A unit resting in `validate`
  counts against the downstream WIP bound.

  Two supporting fixes this rests on. The `verify` and `ship` rungs are now derived from the
  per-gate fields of `GateStatus` rather than the aggregate `can_advance`, so requiring a
  second gate no longer drops a merged unit back to `build` and re-runs a landing that
  already succeeded. And intake now passes the bead's declared `## Scope` to `classify`,
  which it never did: `integrity.assign(())` hit its `unclassified` fallback, so **every
  unit the loop had ever classified was recorded L2** and no L3-gated behaviour could fire.

  The advance out of `validate` now refuses on a failed or missing consumer gate, and the two
  refusals are different. A `validate-as-consumer` result recorded **failed** by an engine
  provider spends one bounded rework attempt through the existing `_rework` path and escalates
  into the decision queue at `max_rework`. A **missing** result blocks without spending an
  attempt — nobody has looked yet, so there is no finding to repair, and charging it would burn
  the budget that exists for repairing findings and then escalate a unit whose validation had
  never run. A result whose provider is outside `ENGINE_GATE_PROVIDERS` still leaves the gate
  missing, but is now named in the refusal rather than silently ignored. Neither refusal merges,
  tears down a worktree, closes the bead or commits tracker state.

  VALIDATE now dispatches the `validator` role. The dispatch resolves its persona through
  `roles.resolve_role` exactly as the repair dispatch does, falls back to the default runner when
  the family cannot load the role rather than emitting a flag the host would drop, and runs in the
  base checkout because a consumer exercises the merged product rather than the branch that made
  it. It is metered like any other dispatch, so it binds the spend ceiling as a fifth site. When it
  returns, the engine re-reads the gate instead of assuming a verdict was recorded — a dispatch
  that recorded nothing leaves the unit resting in `validate`.

  A validate dispatch is now recorded under `run_record.VALIDATE_PHASE` rather than `BUILD_PHASE`.
  Every dispatch through `loop._run_agent` was previously labelled a build, which would have put a
  read-only judge's cost into the write-dispatch sample the spend calibration prices a lane from.

  Two extractions the size and density ratchets forced, both real seams: `dispatch_brief` now holds
  the prompts the loop dispatches with, and `landing_gate` holds the reading of an answered gate
  escalation and what it authorises. `landing_gate` carries a stated `comment-density-waiver` — its
  four functions are small and their docstrings are the incident history that makes them correct.

  The verdict is recorded by the engine, not by the validator. `br gate report` requires
  `--provider` and authenticates nothing, so an agent told to report its own gate would
  either error and record nothing — leaving the unit in `validate` forever while believing
  it had reported — or self-certify a required gate. The validator now ends its reply with
  `VALIDATION: PASS` or `VALIDATION: FAIL` and the engine writes the result under its own
  provider.

- **The loop originates the work type and the child plan instead of waiting for one.**
  Under a grant whose level permits it (L2+), `loop advance` dispatches a corpus-bounded,
  tool-confined proposer for the input a phase needs, validates what comes back against the
  same plan schema and working-set band `basicly decompose` already enforces, and continues
  through the phase. No grant, an unconfinable runner, or a proposal that fails validation
  falls back to the existing needs-input block, naming which input is missing and why nothing
  was proposed. `basicly policy grant` now reports the two authorities separately —
  `approves checkpoints:` and `originates proposals:` — so a level that approves the decompose
  checkpoint but may not propose the plan says so (basicly-u6jq.2).

### Changed

- **A lane declares a verify check and a ratchet delta in its own file.** `basicly.d/<bead-id>.toml`
  now carries a lane's `[[verify.checks]]` entries and its `[ratchet.<gate>]` contributions, and
  `basicly verify`, the pre-commit hook runner and the two ratchet gates all assemble the
  fragments on top of `basicly.toml` and `pyproject.toml`. Every ratchet number in a fragment is a
  delta rather than a total, so lanes compose by addition in any landing order. Appending to those
  two shared anchors bounced three of five lanes on the 2026-08-08 pass; the collision is now
  impossible by construction rather than detected, as `changelog.d` already made it for
  `CHANGELOG.md` (`basicly-ef7t`).

- **The harness's `[harness-*]` markers are carried as owned-ledger events instead of `br`
  comments.** Step 5 of `docs/design/work-tracker.md` §5, and the step that actually removes
  `br` from the engine rather than merely making it non-authoritative. `comments` was the
  largest remaining dependency — 26 of the engine's 55 `br` call sites and 45% of all recorded
  tracker traffic — and measured over the live tracker, 1646 of its 1834 comments (89%) are
  harness markers using a beads comment purely as transport: checkpoint approvals, gate
  records, grants, rework counters, needs-input, the human-wait clock, dispatch records and
  spend rollups. Three new seams carry them — `br.add_comment`/`br.try_add_comment` to write,
  `br.read_comments`/`br.try_read_comments` to read one bead, `br.all_comment_texts` for the
  whole-tracker evidence read — and with `[tracker] mode = "owned"` each answers out of the
  event log under `.basicly/ledger/` with no `br` spawned at all. The two contracts are
  deliberately split: a counter or a refusal reads the hard function, which raises when the
  store cannot answer rather than reporting "no markers" and letting the loop advance past the
  gate the marker existed to hold, while an idempotency or telemetry read takes the soft one.
  The read-only ban that a pre-flight gate runs under is now enforced at the seam itself, so it
  still refuses a marker write on the rung where there is no `br` call underneath to inherit it
  from. Below `owned` nothing changes: the write still goes to `br` and the dual write still
  mirrors it. The 188 human comments are untouched — a human writing prose runs `br` directly
  and the engine never spawns that. Two `comments list` spawns remain at their own call site
  (`decompose`'s sizing markers, `supervise`'s found-info records), each writing and reading
  the same store; retiring them is `basicly-wpc8` (basicly-s5li).

- **The ruff rule families the stack was leaving off are enabled, and security lint now reaches
  `src/`.** `TRY`, `PERF`, `FURB`, `A`, `RET`, `TC`, `TID`, `DTZ` and `BLE` are adopted; `S` is
  adopted over `src/` and per-file-ignored elsewhere so bandit keeps the trees it already scans.
  `TRY003` and `TC003` are deliberately ignored with the reason recorded in `.ruff.toml` — style at
  scale, not a defect class — and `S101` mirrors the existing bandit `B101` skip rather than
  inventing a second answer.

  **Consumers inherit a stricter gate.** The change is called out here rather than filed as a chore
  because a repo that installs basicly gets these families on its next upgrade. What made `S` over
  `src/` worth the churn is measurable: `src/` carried 21 `# nosec` comments that no scanner read —
  bandit was configured over `.scripts`, `.basicly/core/hooks` and `.basicly/core/kit` and never
  `src/` — including an `autoescape=False,  # nosec B701`. An inert suppression reads as "reviewed"
  and is not; 21 of the 25 findings landed on exactly those sites (`basicly-u2hl.11`,
  `basicly-u2hl.16`).

- **The tier injection kit moves into its own directory.** `.basicly/core/kit/` now holds one
  directory per kit — `tier/` beside `tracker/` — instead of one foldered kit and three loose
  modules. **Breaking for an installed consumer**: a Claude settings hook written by
  `install_hook.py` names the old path and stops resolving until the installer is re-run from
  the new location, `python3 .basicly/core/kit/tier/install_hook.py --user`. The directory is
  not cosmetic — `kit-deployment` and `kit-boundary` scope themselves by it, so the three loose
  modules had no gate looking at them.

### Fixed

- **A dispatched classify, decompose or lane run now carries the persona its phase declares.**
  `resolve_role` had exactly one caller, inside `_run_agent`, whose only call sites are build and
  repair — so the two proposal dispatches and the supervised lane dispatch all ran on the default
  runner unspecialised, and no recorded dispatch had ever reached an argv with `--agent` on it.
  The work-type proposal now resolves classify's persona, the child-plan proposal decompose's, and
  a lane build's. The phase is passed per call site rather than derived from the proposal's label,
  so a third proposal cannot silently inherit no persona; and resolution still answers None for a
  family that cannot select a role, so an un-upgraded consumer gets an unspecialised loop rather
  than a flag its host would drop without a word.

- **A landing no longer silently discards a lane's merge resolution.** `git rebase` skips merge
  commits unless `--rebase-merges` is passed, so a lane that resolved a conflict with
  `git merge` — producing content held in neither parent — had that content deleted while the
  rebase reported success and exited 0. It happened twice in one session here, and on one of
  them the test suite stayed **green** afterwards, because the feature and the tests covering it
  were dropped together: a consistent tree that no longer did the thing it shipped. No gate can
  catch that shape, because nothing is left to fail. The merge queue now refuses such a branch
  before rebasing it, naming the merge commit and telling the lane to linearize; the lane keeps
  every commit it had. A second guard compares the tracked paths either side of the replay and
  restores the branch if anything was lost to a cause nobody enumerated, so the queue can no
  longer both drop work and report success.

- **A lane that adds a config key can now declare it in the same commit.** A repo's
  `basicly.toml` is validated against the `CONFIG_SCHEMA` that repo's *own tree* ships, not
  against the schema of whichever engine happens to be running. This unblocks the landing:
  `basicly loop advance` runs from the base checkout, so the process validating a lane's config
  is the pre-merge engine, and a single commit that taught `CONFIG_SCHEMA` a name and declared
  it was refused for a key introduced by the code one line away — four times in the field
  (`[worktree] append_only_paths`, `[runner] quiet_after`, `[tracker] mode`,
  `[catalog] rank1_floor`), each time dying before verify ran with a message that read as a
  config typo. The tree's schema is read statically, so nothing imports an unmerged engine, and
  it fails closed: a tree whose schema this reader cannot parse falls back to the running
  engine's and the refusal then names the ordering rule (schema first, declaration next) rather
  than leaving the operator to work it out. The strict refusal itself is unchanged — a checkout
  with no schema change is judged by exactly the schema it was before, and a consumer repo,
  which ships no engine source, is unaffected (basicly-69az).

- **The projected skill listing fits the budget a consumer actually gets.** A host caps each skill's
  `description` plus `when_to_use` at 1,536 characters and budgets the whole listing at 1% of the
  context window; on overflow it drops descriptions **starting with the least-invoked skills**,
  which is a feedback loop rather than a cost — the skills nobody invokes are the first to become
  uninvokable. The listing had grown past a 2,000-token consumer budget. `catalog lint` now gates
  both caps and the listing is back under (`basicly-a3ab.12`, `basicly-u2hl.45`).

- **`AGENTS.md` is back under its size cap, and the check runs from `basicly check` rather than only
  from `build`.** The audit behind it found the overrun was not the always-on baseline: the extra
  characters are the path-scoped tier that claude and copilot receive as separate rules files and
  Codex, which has no glob-based instruction scoping, must inline. Evicting baseline lines would
  have charged all three families to fix one and left the cause standing, so the Codex cap moved to
  16,000 characters instead. What that trades away is stated where the cap lives: it also stood
  proxy for a vendor claim that adherence degrades with length, which this repo has not measured
  (`basicly-a3ab.1`, `basicly-a3ab.10`).

- **A claim an epic's own closed children superseded no longer reaches a decider as a current
  fact.** An epic's `## Context` bullets are the whole authority a delegated decision runs on
  (`decider_contract.intake_corpus`), and they are the one part of a bead nothing revisits.
  Measured on `basicly-u2hl` (2026-08-08): four of eight bullets had been superseded by its own
  closed children and one was refuted outright, after which two escalations quoted the refuted
  bullet verbatim, reasoned from it and abstained to a human — while `git merge-tree` reported
  both lanes already mergeable, so both sat in `build` holding live worktrees. The corpus now
  marks every bullet that names no child of its own bead as `UNVERIFIED — possibly superseded`,
  in place at the head of the claim, because a decider reads top to bottom and a correction
  anywhere else is one it never reaches.
- **A bullet is accounted for by naming a child, never by resembling one.** Attribution by text
  similarity was measured against that same case and refused: TF-IDF over the closed children's
  titles ranked the true superseder first for 1 of the 4 known pairs and scored an unsuperseded
  bullet at 0.50 against an unrelated child; term coverage over their full descriptions reached
  2 of 4 with false pairs at 0.78. So nothing guesses which child killed which bullet — a claim
  either names a child of its own bead (the form the hand correction already used, `SHIPPED
  2026-08-08 (basicly-u2hl.4): ...`) or is marked unverified, and anything else is flagged.
- **The `corpus-drift` verify check reports it before a decider ever sees it.** It reads the
  committed tracker export, so it runs in a fresh clone with no tracker binary, and covers open
  parents with at least one closed child. `--strict` names every unaccounted bullet and exits
  non-zero; the wired gate ratchets against `[tool.corpus_drift.frozen]`, which records the one
  bead already unaccounted for when it landed and may only fall (`basicly-b9ef`).

- **A repair dispatch is now refused when the grant cannot pay for it.** D3's halt predicate had
  three enforcing call sites — delegated approval, supervised lane admission and decider delegation — and
  `basicly-1th1` added a fourth for the interactive build dispatch, but the repair path reached
  `runner.run` past all of them. So a landing that failed a gate briefed and spawned a metered agent
  on an exhausted grant, which is exactly when a grant is most likely to be spent. The spend ceiling
  is now checked before the repair spawns, and the brief is written back on refusal rather than
  consumed, so "no budget" does not turn into "the failure is forgotten". D3's halt was split out of
  the composite refusal for this, because a repair is a second attempt at work already planned and
  already sized and must not be re-admitted against the plan gate or the working-set band.

- **Completing a bead's `## Scope` no longer makes its lane look bigger.** One field was serving
  two gates that want opposite things: the merge scope-collision gate wants the declaration
  complete — every path the diff touches — while the sizing band wants it small, because it prices
  what the declaration *reads*. Declaring honestly for the first necessarily inflated the second.
  Measured inside a single landing on `basicly-u2hl.14`: 13 scope entries estimated 78,709 and the
  merge refused 16 undeclared paths; 27 entries estimated 197,646; 35 entries estimated 245,466 —
  and the diff was exactly as wide throughout. Only the declaration moved, and the working-set
  ceiling was raised twice to let it through, which is a ratchet moved by an artifact rather than
  by evidence. A bead may now declare a `## Working Set` section — the subset of globs the lane
  must actually read, written as backticked globs like `## Scope` — and the band, the dispatch
  forecast and the ceiling derivation price that instead. `## Scope` stays the ownership
  declaration the merge gate reads and the collision graph learns from, complete and free. A bead
  that declares no working set is priced from its scope exactly as before, so nothing already
  authored changes; a ceiling refusal now names declaring one as the alternative to splitting a
  lane that has not grown (basicly-efw2).

- **A role's declared `skills:` now reach the agent dispatched for it.** The field is
  documented and typed, but it is honoured only when a definition is spawned as a subagent —
  under `claude --agent <name> -p`, the shape the engine dispatches with, it does nothing
(probed twice on claude 2.1.231 with a positive control). Five of eleven projected roles
  declare skills, so every one of them ran without its specialism.

  The engine now reads the bodies a role declares and carries them in the dispatch prompt,
  ahead of the task. Measured against the alternative before choosing it: the largest role's
  skills are 3,261 tokens where a lane costs 8–11 million, so this is about 0.03% of a lane —
  and unlike the vendor's own mechanism it reaches codex and copilot too, which matters for a
  harness that advertises three families. A role declaring no skills gets a byte-identical
  prompt. A declared skill with no readable body is named in the prompt rather than logged,
  because the agent is what can act on it by loading the skill itself.

  This also gives `catalog_lint`'s skill/role pairing a runtime effect it did not have before,
  so the lint now enforces something real.

  A claude dispatch record now carries its cache split. `claude_json_usage` and
  `claude_turn_usage` summed the four reported token counts into the total and discarded the
  breakdown, so every claude run record read `cache_read_tokens: null` and no cache-hit ratio
  could be derived from the ledger at all. Claude reports its counts disjoint from each other
  where codex reports `input_tokens` inclusive of the cached portion, so the claude extractor
  folds them to the same provider-neutral convention rather than storing the raw field — which
  keeps `input_tokens - cache_read_tokens` a valid uncached figure whoever produced the numbers.
  A usage block that omits a cache key records null rather than 0, because a turn that really
  read no cache reports a genuine 0.

- **The type checker now analyses the scripts and hooks it had been silently skipping.**
  pyright's default `exclude` is `["**/node_modules", "**/__pycache__", "**/.*"]`, and that last
  pattern dropped `.scripts/` and `.basicly/core/` — including the git hooks that ship to consumers
  via `basicly install` and the kit modules that run in the dispatch path, which is the code with
  the widest blast radius — from every mode this repo runs. Nothing failed, because a checker
  cannot report on a file it never opened. `[tool.pyright]` now spells out both `include` and
  `exclude`: an `include` alone would not have been a fix, since `exclude` is applied on top of it
  and wins, and it filters files named explicitly on the command line too (`pyright
  .scripts/check_module_size.py` analysed 0 files). Coverage goes from 204 files to 242 — the 38
  tracked modules under those two trees — and the four errors that were hiding there are fixed: an
  `ast.AST` walked without narrowing to `ast.expr` before reading `.lineno` (`kit-boundary.py`), a
  `__doc__.splitlines()` on the `str | None` module
  docstring in two argparse setups, and a `modalities.get()` narrowed on a second call rather than
  on the value. `tests/test_type_checking.py` sweeps the whole tracked tree against both lists, so
  the next directory of first-party Python fails there instead of inheriting the silence, and runs
  pyright over a bad module under `.scripts/` to prove the coverage is real — with the config minus
  its `exclude` override as the discriminator, which analyses nothing and exits 0 (basicly-u2hl.15).
- **The spend-accuracy gate now measures a bead, not one attempt at a bead.**
  `forecast_spend_tokens` is derived from a bead's `## Scope`, so every dispatch of that bead
  records the identical number — what getting the whole bead done should cost — while
  `decompose.spend_accuracy` compared it against each dispatch separately. A bead dispatched more
  than once therefore had every attempt after the first scored against a forecast that covers work
  an earlier attempt already did, which is a structural under-spend rather than a forecast error:
  `basicly-u2hl.14` ran 30,139,416 then 2,785,270 then 1,512,403 tokens against a 26,320,290
  forecast, and the third attempt alone read as 0.057x and turned `main` red while the lane itself
  came in at 1.31x. The same unit error as basicly-tcmy.34, one level up — a number held against a
  quantity it does not denominate. A bead's comparable dispatches are now summed into one
  `SpendPair`, the forecast taken from the latest of them (a re-dispatch re-reads the bead, so four
  of the eight multiply-dispatched beads in this ledger carry forecasts differing by 2.5-9.7% across
  their attempts; each lands in band under either end, so no verdict turns on the choice), and
  `attempts` is carried on the pair and named in the violation — "spent
  17,000,000 tokens over 4 dispatches" — so an aggregate can never read as one runaway lane. The
  live gate goes from one violation to none across 60 lanes, and an overrun spread across four
  dispatches still fires (basicly-u2hl.15).

- **The `chars/4` token estimator is constrained to prose, and the scope reader stops parsing
  binaries as text.** The estimate is calibrated on English and is wrong by a wide margin on
  anything else, which fed a sizing governor that decides whether a unit of work earns a lane at
  all. It now applies where it is valid and reports rather than guessing where it is not.

  The tokenizer itself deliberately stays `chars/4`: a real one fetches a 3.5 MB vocabulary over
  HTTPS on first use, which a consumer's git hook cannot do. That is a decision with its error band
  recorded rather than an unmeasured default (`basicly-u2hl.32`, `basicly-ca42`).

- **Answering `park` on a stalled lane now parks it.** Five question shapes across
  `policy.rework_escalation_question` and `supervise._capped_dispatch` offer that route, but the
  carrier accepted the answer only from a decision of kind `escalation` — so an operator who parked
  a stalled lane saw `answered <id> by human`, the bead stayed `open` and dispatchable, and the next
  supervised pass ran it again. The carrier now binds on the `or park?` suffix every one of those
  questions ends with, so it cannot accept a route its producer offers and then drop it. Answering
  `park` on a question that offers no routes still holds nothing, and a delegated answer still
  cannot park a lane.

  Corrected the `--resume --fork-session` economics recorded in the requirements and the
  implementation plan, re-measured on claude 2.1.231. The mechanism stands; two figures a lane
  would have been sized against did not. The 19x headline is denominated in the ~21,800-token
  host floor rather than a repo corpus, so corpus reuse is nearer 10x. And the cross-directory
  penalty is one-time **per working directory**, not per fork — a first fork into a fresh
  worktree reads 74–87%, every later fork into that same directory reads 100% — so the earlier
"5.4x degradation" was a first-fork measurement read as a steady state. Whether
  `--exclude-dynamic-system-prompt-sections` composes with `--agent` is now recorded as
  unestablished rather than inferred: that probe was confounded by arm ordering, which a
  position control demonstrated.

## v0.8.0 - 2026-08-07

Delta: v0.7.1..v0.8.0

### Added

- **`basicly loop supervise --label LABEL` fans a pass out over the beads carrying a label,
  instead of the root's parent-child children.** A release cut is assembled from work that
  already exists, and `br` permits exactly one parent, so every bead in a cut already has an
  epic of origin. Parent-child fan-out therefore could not express a release at all: the root
  could gate the work as `blocks` dependencies — enough for the autonomy grant, which walks
  both edge kinds — and still seed none of it, because seeding walks descent only. A cut drawn
  from existing epics could not be one pass.

  With `--label`, membership is a tracker query rather than a graph edge. The root keeps the
  three jobs it is genuinely good for — anchoring the grant, the singleton lock and the
  decision queue — and stops being the thing that decides which beads are in. Nothing is
  re-parented, so a bead's epic of origin survives being included in a cut, and the same bead
  can appear in a later cut under a different label.

  This is the selector `[policy] phase-*` labels and `br list --label` already implied: phase
  membership has been a label since the plan stopped listing bead ids, and this makes the
  supervisor read membership the same way (`basicly-1lpo`).

- **The append-only event log the owned tracker is built on.**
  `.basicly/core/kit/tracker/events.py` is the store the rest of the kit derives from: a
  record's state is a **fold over its events**, so history lives in the data rather than
  depending on git history surviving a squash or a shallow clone, and everything else — the
  snapshot, any index — is derived and disposable.

  The fold is a function of the event **set**, not of file order: a shuffled log, a
  concatenated one, or the same events split across files all fold to the same state, which
  is what makes a union merge safe. Event ids are content-derived, so a duplicate arriving
  from a merge cannot change the result. Sequence numbers from the single writer give total
  order.

  **A wall-clock timestamp is evidence and nothing branches on it.** That is the rule, not a
  preference: the clock defect this kit exists partly to escape cost two tracks of
  workaround, and the log's own ordering must not inherit it.

  An unknown event kind is **counted and reported, never folded and never an error**, so an
  older reader meeting a newer ledger degrades rather than refusing. A *known* kind carrying
  a payload it cannot mean is refused, because silently skipping it would fold a record to a
  state no event ever wrote (`basicly-vkh0.11`).

- **Opaque record ids sized against a declared collision probability, and derived ids for
  evidence.** `.basicly/core/kit/tracker/ids.py` mints a record id from an explicit
  collision budget rather than from a guess at how long is long enough: the length follows
  from the birthday paradox against a stated maximum probability, and it is **adaptive** —
  which is safe precisely because existing ids never change.

  An id is opaque. Nothing in the harness may parse one to recover meaning from its text,
  because an id whose characters carry information is an id that cannot be reissued, and a
  prefix-anchored gate has already truncated a slug-shaped one.

  Evidence ids are **derived from content** instead of minted, so the same fact recorded
  twice is the same id and an idempotent write is idempotent by construction rather than by
  a caller remembering to check (`basicly-vkh0.12`).

- **The owned tracker's record snapshot: a fold you can keep, and prove stale without
  folding.** `.basicly/core/kit/tracker/snapshot.py` derives every record's state from
  the event log and writes it as a local, gitignored artifact anybody may delete. Its
  first line carries the log's tip event id and line count, so a reader dates the
  snapshot by *scanning* — counting newlines and decoding one line — instead of folding.

  Two details are what make that safe rather than merely fast. The recorded id is the
  log's **tip**, the last line of the last file, not the canonical maximum: canonical
  order sorts by record then sequence, so its maximum is the highest *record id*'s last
  event, which no cheap read can find. And the scan is taken **before** the fold, never
  after — scan-first under-reports and reads as stale, while scan-second would claim to
  have folded a line it never saw and read as *fresh*. The invariant is one-directional:
  a cheap check may say stale when it is fresh, and may never say fresh when it is stale.

  Rotation is by period and **archives everything, pruning nothing**, because folding the
  whole history is a requirement. It writes one new empty file whose name sorts last,
  which is all the append target looks at, and publishes a checkpoint carrying every
  item's totals — including an item idle since before the boundary, which is what bounds
  steady state to one checkpoint plus the current file. The period is an argument, never
  a clock read.

  Nothing repairs a derivative: an unparseable snapshot or checkpoint is replaced from the
  log, because a repaired cache is a second source of truth wearing a green tick
  (`basicly-vkh0.14`).

- **`fsck` and `rebuild` make "the log is the truth" a claim you can check.** Without a
  check that folds the whole log and reports what it finds, and a rebuild that regenerates
  every derivative from the log alone, that sentence is untestable. Both now exist in
  `.basicly/core/kit/tracker/fsck.py`, and the report sorts its findings by **what fixes
  them** rather than only saying *bad*:

  - a defect in the **log** — `rebuild` cannot touch it, because repair is by appending a
    corrective event and never by editing a line, or the checker quietly becomes an editor;
  - a **derivative** that disagrees with the log it claims to summarise — fixed by
    replacement;
  - a **warning** for an event kind this version folds no state for, never a failure, so an
    old reader meeting a newer ledger does not report false corruption.

  A *stale* derivative is deliberately not a finding: every reader regenerates on a stale
  read, so lagging is the design working. The case that matters is the one the cheap check
  cannot reach — a derivative whose header agrees with the log and whose **body** does not
  — so that is the one place a fold is spent on a derived file.

  Two findings are suppressed rather than reported, both for one reason: a forked record's
  carried totals are void until a fold restates them, so a totals disagreement there is the
  fork's consequence, not a second defect. Reporting the consequence beside the cause is how
  a report of eleven findings hides its one root (`basicly-vkh0.15`).

- **A `kit-boundary` gate that can actually see the kit tree.** The portable kit under
  `.basicly/core/kit` has one structural rule — the engine imports the kit; the kit imports
  nothing, and never reads basicly's config loader, logging, session state or policy module.
  `docs/requirements/work-tracker.md` §4 named `lint-imports` as the enforcement for it. That was
  unenforceable rather than merely unimplemented: import-linter analyses the `basicly`
  package, and the kit is flat modules with no `__init__.py`, outside it and not on
  `sys.path`, so the tool never opens a kit file. Measured, not argued —
  `test_import_linter_cannot_see_a_kit_violation` seeds `import basicly.config` into a kit
  and records `lint-imports` reporting `2 kept, 0 broken` while the new gate fails on the
  same line.

  `.basicly/core/hooks/kit-boundary.py` parses every kit module and reports four routes back
  into the engine: a static import, a dynamic one (`importlib.import_module`, `find_spec`,
  `__import__`), a path into the engine's source tree, and a read of `basicly.toml` or of a
  `.basicly/` directory outside the kit's own `.basicly/core`. Path expressions are folded
  first, so `Path(".basicly") / "usage"` is seen. It is wired twice on purpose: as a
  `[[verify.checks]]` entry in `--mode full`, which is what CI runs, and as a `pre-commit`
  hook — the wiring that ships with the kit, so a consumer repo gates the boundary at commit
  time without declaring anything (`basicly-vkh0.16`).

- **The existing tracker imports into the owned log, with deletion as a first-class event.**
  `.basicly/core/kit/tracker/migrate.py` reads a `br` JSONL export and writes the events it
  implies, stamping every one with its provenance and the source snapshot's name, and each
  `created` event with the export's sha256 — so a later reader can say which snapshot a
  record arrived from. That digest is what the shadow differential's sharpest refusal checks.

  **An upsert-only export cannot express a deletion**, which is why tombstones are a
  first-class concern rather than a detail. A record the snapshot merely omits is *reported
  as absent*, never deleted; a deletion has to be **stated** by the caller, and it becomes a
  `tombstone` event carrying the same provenance as any other. A tombstone is refused for a
  record the snapshot still asserts, so a deletion arrives as a later import whose text no
  longer carries it.

  A record the log already holds is not created again, and a divergence between what the log
  holds and what the snapshot says is reported rather than overwritten — the import is a
  translation, not an authority (`basicly-vkh0.17`).

- **A shadow differential that refuses to compare the owned tracker against a copy of
  itself.** The owned event log answers the three queries the loop advances on — phase
  derivation, the ready set, gate status — and those answers are compared record by record
  against the tracker still authoritative for them.

  The load-bearing half is the **refusal**. The comparison must run against the live
  tracker and never against a re-import of its own export, because two derivatives of one
  lossy snapshot agree with each other and prove nothing — and the failure mode is a
  *clean report*, so it has to be something the harness declines to run without. The
  reference side is therefore audited rather than trusted, on three routes: the sha256 of
  the bytes it read against the digest the import recorded; any export at all, on the
  measured ground that a `br gate report` row is visible to `br gate list` and **absent
  from the JSONL export entirely**; and a perturbation probe for a source that declares no
  snapshot, which a genuinely live source ignores and so cannot false-fire.

  `clean` and `conclusive` are separate properties, and a caller cannot get the second by
  asking for the first. A comparison over a population where every record gives the same
  answer has discriminated nothing, which is not hypothetical: before the dual write, every
  bead reported zero gate rows, so that query was constant and a report saying only *clean*
  would have been reporting the absence of evidence as agreement.

  Both sides supply the same view type and the verdicts are derived **once** for both, so a
  disagreement is about a fact rather than about two copies of a rule (`basicly-vkh0.18`).

- **`[tracker] mode` puts the br seam on a rung of the work-tracker cutover: `external`,
  `dual`, or `owned`.** `dual` mirrors every write the engine makes through
  `basicly.br` onto the kit's owned event log under `.basicly/ledger/`, with `br` still
  authoritative for reads. `owned` flips `br.read_record` — the one record-read seam — to
  answer out of that log, while `br` is still written, because the other ten subcommands
  the engine spawns still read out of it. Repos that declare nothing keep the pre-cutover
  behaviour exactly: no ledger is created and the kit is never loaded.

  A write the ledger cannot record **fails the command** rather than warning. Two stores
  are only worth running side by side while they hold the same facts, and the moment a
  missing mirror is cheap to fix is before the next write lands on top of it — so a br
  write with no owned-ledger translation, an `update` flag with no mapped field, and a
  ledger that refuses the append are all errors at the call site.

  The dual write is also the writer `differential.KIND_GATE` was defined for. The JSONL
  export carries no gate field at all, so the import step had nothing to load and the
  shadow differential reported *inconclusive* on the gate query for every population it
  could build — clean, and unable to say that clean meant anything. With `gate report`
  mirrored, a run over a population built through the seam comes back clean **and**
  conclusive, which is the condition `docs/requirements/work-tracker.md` §5 step 4 licenses the
  flip on (`basicly-vkh0.19`).

- **The owned scheduler ranks the ready set with a pure score that reads no clock.** A repo
  on `[tracker] mode = "owned"` now takes its dispatch order from the kit's
  `tracker/scheduler.py` instead of `br scheduler`, through `br.read_ranking` — the
  ranking's own seam, the shape `br.read_record` already has for a record. The ordering is
  `priority ASC, dependents DESC, id ASC` over the ready set: `br`'s fallback policy sorted
  by `created_at`, which made dispatch order depend on when a ledger happened to be written
  rather than on the graph. Nothing on the ranking's input carries a timestamp, so the same
  work graph ranks identically however long it has been sitting there (`basicly-vkh0.20`).

  The score is one integer holding both terms, and `scheduler.explain()` decodes it back
  into "P0, three dependents" — so a dispatch marker recorded months ago stays readable
  without the graph it was computed over. Each answer names the policy that produced it
  (`schema: basicly.scheduler.v1`), which is what tells a rank recorded under the owned
  scorer from one recorded under `br.scheduler.v1`.

  Two things a consumer will notice if they flip. The dependent count is over **blocking
  edges to still-live dependents** only, so a `related` dependent and a closed one both
  count for nothing. And the owned ranking has an opinion where `br` had none: `br scheduler`
  recommends only unclaimed work, while this ranks every ready record, `in_progress`
  included. Repos on `external` or `dual` are unaffected — `br scheduler` still answers, with
  its own schema and sort recorded exactly as before.

- **A new `kit-deployment` gate enforces the two host rules the tracker kit needs, instead
  of stating them in a docstring.** Both were required in prose and satisfied nowhere:

  - the event log must be declared `-text`, or a normalising checkout rewrites bytes whose
    event ids are **content-derived** — so a rewritten byte is a changed id, and every later
    id with it;
  - the ledger's derived files must be ignored, or a fold of the log gets committed beside
    it and recreates the dual-store failure the event log exists to escape.

  The gate reads the log glob and the derived-file patterns off the host's own kit rather
  than spelling them a second time, asks **git** what it does with sample paths
  (`check-attr`, `check-ignore`, `ls-files`) rather than reading the config text, and fails
  naming the rule the host lacks and the exact line to add. `--repo` points it at any
  checkout, so a consumer can check its own.

  This repo's ignore rules name the two derived files individually rather than ignoring the
  ledger directory: `.basicly/ledger/` is a *committed* directory, and a rule that swallowed
  the log would delete the truth to save a cache (`basicly-vkh0.21`).

### Changed

- **A lane is now bounded by what it spends and whether it is alive, not by the clock.**
  `[runner] runner_timeout` was the only terminal bound the engine had, and it is the one
  signal that says nothing about whether work is happening — so it had been calibrated
  inside the upper tail of real work, killing lanes that were fine: the longest
  *successful* lane on this repo's ledger ran 1712s against an 1800s cap, 95.1% of it,
  with 10 of 68 successes finishing past 80%. Two bounds replace it, both read off the
  per-turn event stream every metered dispatch already emits (`basicly-rupz`). A new
  `[runner] quiet_after` (default 1800s) kills a dispatch whose stream has gone silent,
  which is proof of a wedge in a way an unchanged worktree never was — an agent thinking,
  or waiting on a long test run, writes no file but still emits. And the D3 grant ceiling
  now binds *during* a dispatch rather than only between passes: `spend_status` was read
  before a pass and written after it with nothing in between, which is how a 20,000,000
  token grant was overshot to 22,164,783 by lanes that were still in flight when the check
  ran. `runner_timeout` stays, terminal, moved back to its 3600s default and demoted to a
  backstop for what neither new bound can see — a process that hangs holding the pipe, or
  a stream that stops while the process does not exit. A killed lane's run record now names
  which bound stopped it, so `quiet_after` — declared without a measurement, because until
  now the stream was paid for and discarded — can finally be calibrated against evidence
  rather than re-declared (`basicly-lpsf`).

- **A bead is read through one seam with one absence contract.** `basicly.br` was already
  the only place that *spawns* `br`, but not the only place that *reads* it: the
  single-record unwrap was written out at **eleven call sites across eight modules**, and
  they disagreed about failure four ways — two raised, two returned `None`, four returned a
  local empty, one carried a typed absence. A twelfth site guarded the payload shape not at
  all and would have raised `AttributeError` on a non-object payload.

  Now there are two functions and one rule. `br.read_record` returns the record or `None`
  for every way a read comes back without one — `br` absent, a spawn that raises, a non-zero
  exit, output that is not JSON, an empty array, a payload that is not an object.
  `br.require_record` is the hard half and raises **one** message naming the bead, so a
  caller no longer has to know whether it is looking at a missing bead, a missing binary or
  a malformed payload to say what went wrong.

  A tree guard fails the build if any module outside `basicly.br` writes the unwrap again —
  the same reason one reader exists for both of `br`'s dependency spellings. It matches the
  unwrap *expression* rather than any list check, because a plain shape guard on JSON is not
  the defect.

  This is what made the tracker cutover a change to one function instead of eleven
  decisions: the replacement chooses what "not found" means, and an empty list is the
  natural in-process answer — which against the old eleven would have split six sites from
  five, at runtime, across eight modules (`basicly-tcmy.14`).

- **`br` is still required. This release owns the work *store*, not yet the floor.**
  The kit's append-only event log is complete and checkable — provenance on every
  edge, collision-budgeted ids, a derived snapshot with rotation and a staleness
  header, `fsck` and `rebuild`, import with tombstones, and a shadow differential
  that refuses a comparison against a re-import of its own export. `[tracker] mode`
  puts a repo on a rung of the cutover.

  What it does **not** do is remove the `br` binary from what a consumer needs
  installed, and an earlier draft of the roadmap said it did. `owned` flips
  `br.read_record` — one seam — while 44 further spawn sites remain, 26 of them
  `comments`, which is the carrier for every checkpoint, gate marker, grant and
  rework record. Measured with no `br` on `PATH` and the flip forced on:
  `policy.gate_status` and `policy.definition_of_ready` both still raise
  `br is not on PATH; the harness requires the beads tracker`.

  So install `br` as before. The claim that you will not need to is carried to
  `v1.0.0`, whose acceptance test drives a fresh consumer repo with no `br`
  through one unit of work to a landed commit — a test that can fail, rather than
  a sentence in release notes that cannot (`basicly-vkh0.22`).

### Fixed

- **The tracker design's speed argument quoted a p95 as a typical call, overstating the
  advantage of owning the tracker by ~90×.** It cited 113 ms for one `br` CLI read and
  concluded an in-process read was "~175× cheaper". Both numbers were wrong.

  Re-measured from this repo's own committed call ledger — 1,420 recorded engine calls to
  `br` — the median is **14.2 ms** and 113 ms is approximately the **p95**. And the 175×
  ratio compared that p95 against a *single-record* read of a ledger a third of today's
  size: the slow end of one distribution against the fast end of another.

  Held to one comparison at a time, against the live 2.30 MB / 642-record ledger: a full
  fold is **~1.9×** cheaper than the median call, and a single-record read **~15×**. A fold
  is O(events) while a spawn is roughly constant, so the fold ratio *narrows* as the ledger
  grows unless the carried aggregate keeps the common query off the fold.

  This mattered because speed is one of the stated arguments for owning the tracker, and a
  175× claim justifies a release where a 1.9× claim does not. The arguments that do carry it
  are untouched: ownership of the harness's own state, the licence rider restricting a class
  of users, and twelve paid-for defects carried as requirements. The correction removes a bad
  reason for a good decision. The same figure was stale in `architecture.md`, which the bead
  had not named and which outlives the design document (`basicly-rxc1`).

- **A lane killed by `[runner] runner_timeout` no longer loses its work.** The kill
  takes the agent out before its last step, which is the commit — so the harness now
  commits whatever the worktree holds and lets the landing judge that diff, because a
  timeout is the harness's own decision and is not evidence against the change. The
  three killed runs on this repo's ledger discarded 47.8M tokens of it, nine tenths of
  everything ever paid for work that did not land, one of them a finished change that
  passed every check when it was committed by hand. Judged, never trusted: a red gate
  reworks the lane with real findings where an uncommitted tree could only produce
  "not-ready" and a second full dispatch, and the stall decision item is still queued
  either way, so a timeout stays visible to a human (`basicly-yvx9`).

## v0.7.1 - 2026-08-06

Delta: v0.7.0..v0.7.1

### Added

- **A new shipped skill, `interface-facts`, makes a third-party fact something you fetch
  rather than recall.** Before writing code, a design note, or any claim that depends on how
  an external interface behaves — a CLI flag, an API field, a model id, a price, a limit, a
  version — the skill has you establish it against the vendor's current documentation, and it
  applies the same standard to a claim a repo document already asserts.

  It exists because a recalled interface fact reads exactly like a verified one. A design
  document stated that one supported agent CLI reported no token counts, four hundred lines
  above its own section documenting the extraction mechanism and the runner code that
  implements it; the stale summary was read in preference to the section it cited and repeated
  to the owner as fact. Nothing in the harness could have caught that, because every gate the
  repo runs checks structure or behaviour — not whether a sentence about somebody else's tool
  is still true (`basicly-x8r1`).

### Changed

- **A lane records its changelog entry in its own file, so two lanes can never
  collide on one anchor.** A lane writes `changelog.d/<bead-id>.<category>.md`
  instead of editing `CHANGELOG.md`. The filename carries the bead id, so it is
  unique by construction and the collision becomes *impossible* rather than
  detected — the shape that blocked three of the four unattended-run attempts on
  2026-08-05/06 was two lanes at one anchor in a file no bead declared, each attempt
  in a different file, so enumerating them could never finish.

  `basicly release` assembles the fragments into the dated section, grouped under
  their Keep a Changelog heading and ordered by category then filename, and deletes
  them in the release commit. A hand-curated `## [Unreleased]` body still publishes
  alongside them, and a fragment whose category the operator already opened is
  appended to that section rather than opening a duplicate heading. An empty
  fragment, an unparseable filename, or a changelog with no `[Unreleased]` heading
  refuses the release before anything is written, because a lane's release note is
  never allowed to vanish quietly.

  `CHANGELOG.md` therefore leaves `[worktree] append_only_paths`, which is the point
  rather than a regression: that list bought detection by serializing every lane
  that touched the path, and there is now nothing to serialize (`basicly-4746`).

- **The `harness-loop` skill now opens with the tracker-write habit that a measured data loss
  earned.** Run `br sync --status` before any `br` write on a checkout you did not just leave,
  and `br sync --import-only` first if it reports the committed export is newer. A mutating
  command on a checkout in that state auto-flushes the *older database over the newer file*:
  measured once at a 426-record database published over a 612-record export, deleting 187
  records, 47 of them open, while `br create` reported success and no gate fired.

  Two details are what make it a habit rather than a note. The export is recoverable only
  because it is committed, so git is the backstop and the database is the side that gets
  corrupted. And the status line is computed from *timestamps*, so it also says the export is
  newer on a healthy checkout where the content is byte-identical and the import is a no-op —
  which is exactly how people learn to ignore it. The skill also asks you to check the shape of
  a tracker diff before committing: filing two beads is `+2` lines, so large deletions mean this
  is in progress.

  **This is guidance and a regression test, not a fix.** The underlying defect is still open
  (`basicly-b2n2`); what shipped is the habit that avoids it and a gate holding the requirement
  that a publish which would shrink the export must be refused rather than silent, so the
  eventual fix cannot land without satisfying it.

- **Two shipped skills absorbed process traps that had to be re-learned to be believed.** Both
  cost a real session, and both are the kind of thing a rule cannot convey by warning about it
  in general terms — so each is now a named section with the commands that work.

  The `harness-loop` skill gained a *Watching a lane* section. A dispatched lane is a
  subprocess of the engine rather than a subagent of the driving session, so nothing in an
  agent's own tooling lists it; the section carries the four read commands that do answer it,
  the rule that a worktree name replaces dots with hyphens (so watching the dotted path reports
  "no worktree" forever), and both ways process-polling fails. `pgrep -f <pattern>` and
  `pkill -f <pattern>` match the *caller's own* command line: the kill signals the invoking
  shell and the target survives, and an `until ! pgrep -f …` wait can never exit — it spins to
  timeout and reports the job as still running long after it succeeded, which is the damaging
  half.

  The `session-finish` skill now requires a durable artifact to be written straight to its final
  path, and forbids a background process outliving the session. The scratchpad is cleaned
  mid-session, which cost an 846-line design document and the transcript that produced it
  (`basicly-yjwu`).

### Fixed

- **A lane bounced by a landing conflict is re-dispatched with the conflict as its
  task, and an identical repeat escalates without spending the rework cap.** A
  bounced lane was already re-dispatched, but the bounce published nothing, so the
  supervisor assembled the prompt the agent had already satisfied — for work already
  committed on its branch. The agent changed nothing, the landing re-derived the
  identical conflict, and the second attempt escalated having learned nothing. This
  fired three times on 2026-08-05/06, and every one of those conflicts was resolvable
  by hand in about two minutes.

  The bounce now publishes a `coupling` found-info record naming the conflicting
  paths, which lanes landed over them, and both sides — the same channel the
  supervisor already used for a collision it *predicted*, which the collision it
  *observed* never got. It is written once the pass is over, not at the bounce, so no
  pass ordering reaches a durable record. There is still no merge-time resolution: the
  lane's own agent resolves on its own branch.

  A landing that then fails with the same cause on the same paths as that lane's
  previous one escalates to the decision queue immediately, and the attempt the loop
  charged for it is refunded — re-applying one branch to one anchor cannot converge,
  so the attempt could not have changed the outcome (`basicly-bdd4`).

- **A rework loop that is not converging now stops on the finding set, not on the
  attempt count.** Every gate that reports findings — a verify run's failed checks, a
  lane's failed rubric checks, a landing's own report — records them on the bead as a
  canonical member list, and the next round is compared against the previous one
  rather than merely counted. The count was never the measure: an attempt that
  re-derives the previous attempt's verdict verbatim was charged in full, and at
  `[policy] max_rework = 2` a node could reach a human having spent its whole budget
  re-reporting a finding set already on its own bead.

  One repeated round **warns**, on the bead and in the escalation the cap raises, so
  whoever triages it can see that a re-dispatch would learn nothing — a gate only
  reports what it checks, so one repeat may still hide a real change. Two consecutive
  repeated rounds **escalate immediately**, and the attempt is refunded so the
  remaining cap survives for whatever the human answers. A finding set that *grew*
  escalates on its first occurrence: the previous findings are all still open and new
  ones joined them. The refund is spendable once per bead and gate, so a node nobody
  answers still reaches its cap instead of being forgiven forever.

  The signature history and the comparison now live in one place next to the rework
  counter that owns this accounting, and the merge gate's repeat-bounce check
  (`basicly-bdd4`) delegates to it. Only the threshold stays per gate: a repeated
  landing conflict escalates on the first repeat, because re-applying one branch to
  one anchor provably cannot converge (`basicly-m4zv.5`).

## v0.7.0 - 2026-08-06

Delta: v0.6.0..v0.7.0

### Added

- **`basicly loop preflight <root>` answers the whole pre-run checklist as a command.**
  Read-only — it dispatches nothing, provisions nothing and writes no tracker state — and
  it exits non-zero when a run would be blocked, so CI or a wrapper can gate on it. One
  invocation reports the clean base (a dirty one refuses the landing *after* the lanes
  have already cost money), live worktrees, stale bindings that will be repaired, the
  resolved runner and its timeout, the grant and what remains under it, whether a metered
  runner has no budget covering it, how many lanes are dispatchable versus merely
  seedable, the measured per-lane cost, and either the live pass bound or a forecast for a
  full fan-out.

  Every one of those was previously an operator's recollection. A consumer installs the
  engine and inherits none of it, which makes such knowledge an undocumented runtime
  dependency — so the deterministic parts belong in a command, not a note (`basicly-ze8z`,
  which carries the audit classifying what the repo already enforces, what it does not,
  and what was never about running basicly).

- **A declared model tier now resolves to a concrete model at dispatch, or the
  dispatch refuses.** The seam that makes the tier vocabulary and the committed
  map do something: `basicly.models` reads the map and resolves
  (tier, vendor, surface) to the one id that surface accepts, and the runner pins
  it. Resolution is most-specific-first — an explicit `model` on
  `[[runner.agents]]`, then that agent's `tier`, then `[runner] default_tier`. An
  explicit id still wins, because naming one when a tier exists is a deliberate
  override.

  **An unresolvable tier refuses before anything is spawned**, naming the agent
  and the config key, so a dispatch never quietly runs on some other tier's
  model — the silent demotion the map's keyless `unavailable` cells exist to
  prevent. Nothing reads the network on this path; the map is committed data.

  The run record now carries the provenance rather than just the id: the tier,
  which input decided it, whether it was honoured, the models the adapter reported
  it **actually** used, and any mismatch between the two. Measured per family
  rather than assumed — claude reports its model three ways and keys `modelUsage`
  by the *dated* build while carrying the short `canonicalModel`; copilot reports
  it as its session store's `modelMetrics` keys, and one dispatch can name more
  than one; codex 0.146.0 reports no model anywhere, so codex is recorded as
  **unobserved** instead of assumed to match. Comparison tolerates a surface
  spelling and a dated build, so a healthy run is never flagged while a genuinely
  different model still is. A tier aimed at a family that cannot pin one at all
  (the handoff runner) is recorded as *not honoured* rather than as satisfied
  (`basicly-kjc5.59`).

- **A committed model map resolves a tier per vendor and per surface.**
  `.basicly/core/models/anchors.yaml` names one anchor model per (tier, vendor)
  and `.scripts/generate_model_map.py` resolves it against models.dev into
  `.basicly/core/models/model-map.json`: 4 tiers x 4 vendors (Anthropic, OpenAI,
  Moonshot AI, Google) x each surface serving them, with that surface's own
  published input/output cost and token limits. This is what makes the declared
  `tier` resolvable without pinning a provider id anywhere.

  All three axes matter. The same model is `claude-haiku-4-5` to Anthropic and
  `claude-haiku-4.5` to Copilot; **cost differs by surface too** — `gpt-5.6-luna`
  is 0.2/1.2 USD per MTok direct from OpenAI and 1/6 through Copilot — so a single
  per-vendor price would be wrong. And a tier can legitimately have **no** model
  on a surface: Copilot serves exactly one Moonshot model, so five of the 32 cells
  are `status: unavailable` with a reason and deliberately **no** `model` key. A
  consumer reading it fails loudly instead of silently getting a different tier's
  model. Vendors with a three-class ladder declare an explicit `collapse` of
  `maximum` onto `high`, cross-checked against the ids, rather than repeating a
  row silently. Anchors must clear a stated general-model rule (text in, text-only
  out, tool calling), so an image, TTS or embedding model can never become a tier.

  `--check` fetches and reports drift, naming the id and the change, and never
  writes: models.dev is community-contributed, so a bad upstream edit must
  surface as a red check rather than silently change which model runs your code.
  It is deliberately not a `[[verify.checks]]` entry — it needs the network, and
  a gate that needs the network must not run on every commit. The fetch happens
  at authoring and check time only, never in the dispatch path, so nothing gains
  a runtime network dependency.

  `model-map.json` is a standalone, self-describing artifact: plain JSON with a
  `schema_version`, a published schema beside it, a provenance stamp, and no
  basicly-internal structure. Copy that one file into an unrelated project and
  drive your own spawner from it — see `.basicly/core/models/README.md`
  (`basicly-kjc5.61`).

- **Subagents now project to the GitHub Copilot agents root as well as Claude's.**
  `basicly agents-build` — and therefore `basicly install` — writes each catalog
  subagent to `.claude/agents/<slug>.md` **and** to `.github/agents/<slug>.agent.md`.
  A consumer repo gains a projected directory it did not have before; commit it,
  like every other projection. `basicly agents-check` covers both roots with no
  opt-in flag, deliberately unlike `skills-build`, which still needs
  `--all-default-roots`.

  This reopens a decision `basicly-ajq` closed, on new facts rather than a fresh
  reading of the old ones. VS Code does read the Claude format out of
  `.claude/agents`, which is why one root sufficed — but it is not the only Copilot
  surface, and the others read only the documented root. The double-load objection
  is retired by measurement: Copilot deduplicates by the config file name minus
  `.md`/`.agent.md`, so `<slug>.md` and `<slug>.agent.md` collapse to one agent. A
  probe with `.claude/agents` moved aside confirmed the documented root alone
  carries the whole roster, so nothing rests on undocumented discovery. The tool
  alias table is pinned as reviewed data and the write-tool set is **derived** from
  it, so adding a write alias widens the read-only posture check automatically. The
  codex decline stands (`basicly-8sxf`).

- **A portable tier resolver ships into consumer repos**, at
  `.basicly/core/kit/tier_resolver.py`. It answers the same question
  `basicly.models` answers inside the harness — which concrete model does this tier
  mean on this host — under one hard constraint: **no basicly**. No `import
  basicly`, nothing on `PATH`, no third-party package, no network, no subprocess, no
  LLM. Two files are the entire dependency set, the module and `model-map.json`, so
  they can be copied into an unrelated project to drive its own spawner. Proved with
  `env -i`, `python -S -I` and an empty `PATH`.

  It is importable as a library and runnable as a CLI, and it resolves a tier
  declared by a **consumer's own** agent definition, not only by a basicly catalog
  source — that is what makes the tier vocabulary portable rather than an internal
  id. The one deliberate difference from the in-harness resolver: this one **fails
  closed and quiet** where that one raises. It runs in the spawn path, and on the
  Copilot host the hook can only be installed per machine, so it is invoked in
  repositories that have no map at all; returning an empty result leaves the spawn
  untouched and the host's own default applies. Empty is never silent — every empty
  result carries the reason it came back empty, and the CLI exits non-zero and
  prints it as JSON. Its mirrored surface table is cross-checked against
  `models.model_for` over all 4x4x3 cells (`basicly-wbsz.1`).

- **A Claude Code subagent now spawns on the tier its definition declares**, via
  `.basicly/core/kit/claude_tier_hook.py` — the injection half of the portable kit,
  wired in as a `PreToolUse` hook matching the `Agent` tool and carrying the same
  no-basicly constraint as the resolver beside it.

  **It writes an alias, not a model id**, because the two are different surfaces of
  the same host: the Agent tool's `model` parameter is a four-value enum
  (`sonnet | opus | haiku | fable`) that rejects `claude-opus-5`, while the
  definition *frontmatter* documents a full id as legal. `HOST_MODEL_ALIASES` on the
  kit holds the one tier→alias table, so the installer and any later host hook reuse
  it rather than each owning a copy, and a test holds that table to the map through
  `models.same_model` — the repo's own rule for whether a bare alias names an id —
  so it cannot drift into pinning a tier to the wrong class of model. An alias is
  never set without a model, so a cell the map marks `unavailable` pins nothing
  rather than naming what the map denies.

  **A repository with no map of its own is left completely alone.** The resolver's
  kit-adjacent fallback is deliberately switched off here (`beside_the_kit=False`):
  the kit is by definition always beside itself, so with the fallback on, a hook
  installed at user level — which is how it applies to every repo on a machine —
  would inject a model into unrelated projects. The hook also stands down when
  `CLAUDE_CODE_SUBAGENT_MODEL` is set (it outranks the parameter the hook writes, so
  a rewrite would be inert), when the spawn or the definition already names a model,
  and when nothing resolves. `updatedInput` *replaces* the tool input rather than
  merging into it, so the whole original input is carried through.

  Exercised the way a consumer would: a `basicly install` into a fresh scratch repo
  materialized both kit files, and that installed hook — run under `env -i`,
  `python -S -I` and no `PATH` — injected `opus` for a consumer-authored agent
  declaring `tier: high`, declined for a shipped agent that declares no tier, and
  declined from a directory with no map while reachable by absolute path
  (`basicly-wbsz.2`).

- **The tier injection kit installs itself**, from `.basicly/core/kit/install_hook.py`
  and the new `tier-injection` skill — the deliberate opt-in the kit needed, still
  with no basicly import, nothing on `PATH` and no third-party package. Default
  scope is the repository's own `.claude/settings.json`; `--user` is the explicit
  opt-in to every repository on the machine, and `--dry-run` prints what it would
  write. The user-level path reads `CLAUDE_CONFIG_DIR` rather than guessing a
  location per platform.

  **It is asymmetric by host and says so.** Claude Code gets a `PreToolUse` hook on
  the `Agent` tool. Copilot gets **nothing**, plus the reason: on CLI 1.0.77 there is
  no hook surface that fires for a spawn — no `hooks` directory under `~/.copilot`,
  no hook key in its settings, no hook option in `--help`, and a repo-level
  `.github/hooks` hook never fired across three earlier probes. Reporting success
  for a hook that can never fire would be worse than declining, so a run that
  installed nothing exits non-zero.

  Re-running converges rather than appending, matching an existing entry by the
  script it runs, so a moved interpreter replaces its own stale entry instead of
  racing it. Hooks the consumer wrote are untouched and unrelated settings keys
  survive. A `settings.json` that exists but cannot be parsed is **refused, never
  overwritten** — it is the consumer's file.

  **A run that writes now ends by saying the host CLI process must be quit and
  relaunched**, because hooks are read once at startup and clearing the conversation
  reloads neither them nor agent definitions — so the success line was where a
  consumer stopped, with every diagnostic they could reach reporting the hook
  correctly installed. A dry run and an already-installed converge run stay silent
  about it: nothing changed for a restart to pick up (`basicly-e3z6`).

- **The tier injection kit is documented**, in `.basicly/core/kit/README.md` (how to
  use it) and `docs/requirements/tier-injection-kit.md` (why it is shaped this way). They
  state which host resolves a tier dynamically and which falls back to static
  frontmatter plus `copilot --model`, name the four Claude hook traps the rewrite
  depends on — `updatedInput` replaces rather than merges, `model` is absent unless
  the caller set it, the `Agent` tool's `model` is a four-value alias enum rather
  than an id, and `CLAUDE_CODE_SUBAGENT_MODEL` outranks the injection — and show a
  consumer driving the map from another harness with the kit's four files under
  `env -i`. Every command shown was run against the shipped code.

  They also document the trap a new consumer hits first: **installing the hook does
  nothing until the host CLI process is quit and relaunched.** Clearing the
  conversation reloads neither hooks nor agent definitions, so the hook appears
  inert while every diagnostic reports it correctly installed (`basicly-wbsz.4`).

- **The kit's injection is now proven end to end, live, against a negative control.**
  Earlier verification drove the installed hook's emitted envelope; this closes the
  remaining gap — that the host honours it. With the hook installed and the process
  relaunched, a probe declaring `tier: low` spawned on `claude-haiku-4-5-20251001`
  from a `claude-opus-5` host, while a byte-identical probe with only the `tier` key
  removed spawned on the host default. Both models were read off the subagent
  transcripts rather than off the agents' own claims. The control is the point: a
  one-sided proof passes by pinning everything (`basicly-wbsz.3`, `basicly-wbsz`).

  Exercised against a real `basicly install` whose `.claude/settings.json` already
  carried basicly's own managed hooks and a 25-pattern deny list: all of them
  survived the merge, the second run reported `already installed` and changed
  nothing, and the exact command string the installer wrote — run verbatim under
  `env -i` — injected `haiku` for a `tier: low` agent and stayed silent for a
  shipped agent that declares none (`basicly-wbsz.3`).

- **A landed commit carries the model that produced it**, as a `Harness-Model` git
  trailer on the engine-assembled envelope, so model provenance survives a clone
  rather than living only in a local run record. The same trailer name the merge
  path already stamps, so `git log --format='%(trailers)'` reads the same fact off a
  work commit and a landing commit. It stamps the **pinned** value, since one
  trailer cannot carry the several models a session may switch between, and it is
  filtered to work phases so a decider dispatch cannot stamp the agent's commit.
  Nothing demanded, no trailer; a tier demanded but unanswerable **refuses** the
  envelope rather than emitting an empty or placeholder one (`basicly-kjc5.60`).

- **`basicly decompose` now forecasts spend and wall clock per model**, not only the
  working set. The governor only ever forecast working set — the context a lane
  needs — and measured spend on the three metered lanes ran **160–420x** that,
  because an agentic loop re-sends its context every turn. The forecast is three
  separately-replaceable ratios (tokens per working-set token, USD per million
  tokens, seconds per million tokens), seeded from a declared prior derived from
  those three packages and replaced by measured per-model history once
  `calibration_min_samples` is reached.

  **A seeded number is labelled seeded** on the surface a human reads, next to the
  number itself and not only in the recorded marker: a seeded figure that reads as
  measured is worse than no figure. An unpredictable metric prints as `unknown`
  rather than as a confident zero (`basicly-jr0l.21`).

- **`basicly release` refuses to tag while a shipped capability has zero recorded
  executions.** Exercised-or-unproven: the capabilities the repo *declares* it ships are
  derived from its own `[[verify.checks]]` and each is looked up in the ledgers already on
  disk — the `tool-usage` counters and the committed tracker-surface ledger. One with no
  execution refuses the release naming it, alongside every other pre-flight refusal and
  before the first byte is written.

  It is the deterministic form of the rule that a capability claim on a consumer-facing
  surface must be exercised before it is published: a false claim in code is caught by a
  gate, one in a README is caught by a consumer. The gate **fails closed** — declared
  capabilities with no ledger at all are unproven, not exercised, because reading a
  git-ignored file's absence as a pass is how a gate ends up green while doing nothing.
  The inventory is derived rather than curated for the same reason: a hand-listed one can
  be curated down to nothing and then passes forever (`basicly-irrm`).

- **`vulture` runs as a declared verify check, and a merge is gated on a reference from
  outside the module.** The wired-or-deleted gate fails when a symbol, config key,
  command or record field is referenced only inside its own module or under `tests/`.
  `vulture` was declared at `pyproject.toml:37` and called from nowhere — not by a
  check, not by a script — so the dependency that finds instruments nobody connected
  was itself an instrument nobody connected, and it is this gate's own first finding.
  Scoped to `src` and `.scripts`, and the omission of `tests` is the point: a symbol
  used only by its own tests is exactly what the gate is looking for. Suppressions live
  in `[tool.vulture] ignore_names`, vulture's only mechanism, and the gate fails on any
  entry that stops reproducing, so a suppression cannot outlive the finding it silenced.
  Confidence stays at vulture's default 60 rather than being raised, because the tiers
  above it report only unreachable code (`basicly-uexy`).

- **The tier ladder and the unit of cost ship as guidance, not just as a design
  document.** A new path-scoped `model-tier-routing` fragment loads when an agent edits
  `.basicly/core/agents/**`, `.basicly/core/models/**` or `basicly.toml` — the three
  places a tier is actually chosen. It states the four-tier ladder (`low`, `medium`,
  `high`, `maximum`) with the per-vendor classes behind it, and the rule that cost is
  measured **per landed correct change** rather than per dispatch, so a tier is picked
  for the reliability a role needs instead of for its sticker price.

  Until now nothing the harness distributed said either thing, so every agent choosing a
  model — and the roster design itself — reasoned from the price of one dispatch, while
  the weaker model's mistakes came back as rework, review cycles and bounced merges
  billed to the same change. Scoped rather than always-on because the always-on baseline
  is at its calibrated cap; it costs the claude and copilot baselines nothing and was
  written to the codex headroom that was left (`basicly-5xcj`).

### Changed

- **A run record carries the context the lane actually consumed.** `RunRecord` has
  carried `scope_tokens` and `forecast_tokens` since `basicly-jr0l.34` and has never
  carried the actual beside them, so every working-set number this engine gates on has
  been a proxy checkable only against its own output — which is how `working_set_max`
  came to be derived twice from a formula validated against itself. `record_dispatch`
  now writes `context_tokens` from `runner.context_occupancy`, the same final-turn
  occupancy the supervisor's context ceiling already meters, null wherever the adapter
  cannot report one (a chars/4 guess from stdout length would be worse than nothing —
  a calibration cannot tell an invented actual from a measured one).

  It matters more than the estimator change shipped beside it. Measured across those
  same 24 lanes, a lane's real context occupancy correlates with its declared scope at
  **R² = 0.095** — against 0.863 for turn count — and six lanes declaring no scope at
  all still occupied 106k–209k tokens. The term the formula is missing is a large
  ambient one, not a better read model, and no ambient constant is invented here on
  purpose: fitting a factor before the measurement existed is exactly how
  `basicly-z2wi`'s 216× happened (`basicly-fcls`).

- **A dispatch says which model ran, and a running lane reports itself.** The dispatch
  line named the adapter (`via claude`) and nothing about the model, so a run that
  resolved to a cheaper or dearer model than its declared tier read exactly like a correct
  one — and tier resolution is the entire point of the model map. It now carries the
  requested tier, which input decided it, the resolved id, the models actually observed
  when they disagree with the pin, and an explicit flag when the tier was **not** honoured
  (`basicly-e5a6`).

  Separately, a lane emitted nothing between adoption and completion: a healthy 519.6s run
  was indistinguishable from a wedge, and `pgrep` was the only way to tell. Each in-flight
  lane now reports its elapsed time on the heartbeat that already ticks during dispatch,
  stamped inside the worker so a lane queued behind the concurrency cap is not credited
  with run time, and measured on a monotonic clock. Tokens-so-far is `basicly-wctc`: the
  runner drains its pipes only after the process is down, so there is nothing incremental
  to read without restructuring the kill and timeout paths (`basicly-vu6u`).

- **`--runner` and `--autonomy` work on every loop command that can dispatch**, not only
  `supervise`. One committed `[runner] default` had to serve two incompatible modes — a
  real agent so a supervised pass dispatches at all, and the handoff so an interactive
  build does not re-implement the node in a second process — and the only escape was an
  uncommitted `basicly.local.toml` that no consumer inherits. `--runner manual` now
  restores the handoff for one invocation, and an unknown name is refused rather than
  silently read as the default (`basicly-nvm1`).

- **The scaffolded and built-in `[worktree] concurrency` default is 5**, up from 4, so a
  consumer inherits the parallelism this repo runs. Five also matches the default agent
  process budget of 8, which splits into exactly 5 lane slots plus the reserved decider and
  helper slots — the worktree cap and the process budget now agree instead of one silently
  throttling the other (`basicly-nvm1`).

- **The committed runner default is a real agent, so a supervised run dispatches
  out of the box.** `basicly.toml` shipped `[runner] default = "manual"` and the
  working default lived in a gitignored `basicly.local.toml`, which meant the
  committed intent never took effect and no consumer inherited it. The default is
  now `auto` — claude, then codex, then copilot on `PATH` — keeping the choice
  agent-agnostic rather than pinning one vendor, and `[worktree] concurrency` rises
  from 4 to 5.

  `[runner] runner_timeout` drops from the 3600s default to **1800s**. That is a
  cost control, not a preference: while an unsizeable lane defeats both dispatch
  cost gates (`basicly-vz78`), a per-lane wall clock bound is the only ceiling a
  runaway lane actually meets. Measured on the first supervised lane under this
  config — 4079243 tokens and 3.66 USD in 519.6s against a 3000000-token grant
  ceiling, a 36% overrun the ceiling could not prevent, because dispatch admission
  is read once per pass before any runner starts (`basicly-euyt`).

- **BREAKING: an agent source declares a model `tier`, not a provider `model`.**
  `.basicly/core/agents/<slug>/agent.yaml` — and its `.basicly-local/agents`
  overlay — now takes `tier: low | medium | high | maximum`, the portable model
  tier from the roster design, and a `model:` key fails `basicly catalog lint`.
  No projected agent file carries a `model` frontmatter line any more, for any
  agent family.

  **Migration.** Replace `model: <id-or-alias>` with the tier that alias sat in:
  `haiku` → `low`, `sonnet` → `medium`, `opus` → `high`, `fable` → `maximum`.
  Then run `basicly agents-build` to drop the `model` line from the projected
  file. The lint failure names the source and spells the four tiers, so the fix
  needs no reading of our docs.

  A provider model id is never portable across agent families: models.dev spells
  the same model `claude-haiku-4.5` for Copilot and `claude-haiku-4-5` for
  Anthropic, and only Claude reads a `model` frontmatter key at all — so a
  pinned id landed verbatim in one family's file and was invisible to every
  other. Declaring the tier is what makes the resolution above possible without
  re-authoring every source (`basicly-kjc5.58`).

- **The model tier vocabulary is validated in the agents overlay, not only in
  core.** The `tier` enum reached `.basicly/core/agents/*/agent.yaml` through JSON
  Schema validation, but `.basicly-local/agents` was never schema-validated, so an
  overlay source declaring `tier: turbo` was accepted in silence while the same
  source in core was rejected. Both are now checked, and by the same enum.

  **Migration.** If an overlay agent source carries a tier outside
  `low | medium | high | maximum`, `basicly catalog lint` now fails where it
  previously passed. The failure names the source and spells the four tiers
  (`basicly-axqe`).

- **The read-only posture check matches write tools case-insensitively**, and
  `Create` is now in the set. Copilot's tool aliases are explicitly case
  insensitive and its `edit` primary grants `Edit`, `MultiEdit`, `Write` and
  `NotebookEdit` — so a source declaring `edit`, `write` or `notebookedit` in
  lowercase passed our read-only check and was then granted real filesystem writes.
  `Create` had no Claude spelling at all, so the set structurally could not catch
  Copilot's file-creating primary.

  **Migration.** An agent source that declares a read-only posture while naming a
  write tool in any casing now fails `basicly catalog lint` where it previously
  passed. Either drop the write tool or drop the read-only posture
  (`basicly-e9jc`).

- **The working-set band is enforced at dispatch, not only at decompose.** The
  sizing governor refused an out-of-band plan at decompose and nothing re-checked
  the band when a lane started, so the band bound only work that arrived through
  decompose — a supervised pass over pre-existing leaf beads dispatched whatever
  the scheduler ranked first, at any size. Measured on this repo's own ready set,
  the top-ranked lane estimated 70% over the ceiling a plan would have been refused
  for.

  The two ends of the band earn different severities, deliberately. **Above the
  ceiling the dispatch is refused** and a pending queue item holds the lane, because
  the run would overflow the window it was sized against and the remedy — split the
  package — is a decompose action no engine can take. **Below the floor it escalates
  and then proceeds**, because an under-size lane still delivers and blocking it
  would strand deliverable work over an economic inefficiency. A lane whose scope
  cannot be read at all is **admitted**: most open beads carry no `## Scope` section,
  so failing closed on a missing estimate would turn a sizing governor into a ban on
  hand-filed work (`basicly-jr0l.16`).

- **A supervisor pass is admitted on what it is about to spend, not only on what it
  has spent.** The D3 ceiling compared spend *already recorded* against the grant's
  budget, so a pass was admitted whenever the previous ones happened to fit: a
  5000000-token ceiling admitted a pass that then spent 46026602 and halted on the
  pass after the money was gone. With concurrent lanes one pass can spend an
  unbounded multiple of a budget nothing checked it against. A pass now sums the
  forecast spend of the lanes it is about to start and refuses when that will not
  fit the remainder.

  **No running agent is ever interrupted.** The check runs before anything spawns,
  in-flight lanes still land through the routing layer, and a refusal costs no
  prompt assembly — cost is bounded by sizing the work, never by killing a working
  agent. Two rules keep the sum honest: a lane the working-set band already refuses
  is not counted, because it will not dispatch and charging the pass for it would
  refuse over money nobody was going to spend; and a lane whose scope cannot be read is
  counted at a conservative measured bound and **named as an assumption**, never
  presented as a forecast (`basicly-jr0l.22`, corrected by `basicly-vz78` below — this
  gate originally admitted a pass it could not forecast at all, which made it inert for
  most of a real tracker).

- **Three verification rules were added to the shipped skills**, each traceable to a
  wrong statement that reached a human. `harness-loop` now says to re-measure a
  bead's third-party claims before building on them and to record the check on the
  bead — a bead passes the Definition-of-Ready gate on structure, not on facts.
  `test-discipline` now says a zero result needs a positive control, in a search and
  in an absence assertion alike. `tool-br` now says to read tracker semantics
  (grants, gate results, derived phase) through the engine and not by grepping the
  export, which stays correct only for whole-tracker counting (`basicly-hsrs`).

- **`basicly verify` records the run's verdict as an artifact.** `basicly-m4zv.13`
  shipped the mechanism — a phase may declare a required evidence artifact and the
  advance is refused unless the declared path exists and is non-empty — but no producer:
  verify streams every check straight to the terminal and captured only on the diagnostic
  re-run, so a *passing* run wrote nothing anywhere and declaring an artifact for the
  verify phase would have refused every advance. `run_verify` now writes
  `.basicly/usage/verify-run.json` with the mode, timestamp, aggregate verdict and each
  check's name, status, return code and detail. Written from the one entry point every
  run goes through, so the CLI, the loop's build→verify transition and the merge queue's
  per-worktree run all produce it with no separate wiring. Self-ignored, like the run
  records, because a landing refuses dirt outside `.beads/` and every run rewrites it
  (`basicly-m0s4`).

- **Two shipped skills gained guidance their own incidents earned.** The
  `worktree-isolation` skill now warns that a *relative* `core.hooksPath` silently skips
  every gate in a linked worktree — the failure is silent, which is what makes it worth a
  line (`basicly-l7zo`). The `python` skill now names `pyright` as part of the pre-commit
  gate and gives the structural-typing convention for test doubles, and drops a stale
  line citation (`basicly-sco6`).

### Fixed

- **A validation error no longer leaks a home directory into a pasted log.** A load-time
  `ValidationError` rendered its source as an absolute path while `catalog lint` reported
  its own violations repo-relative, so one lint run showed the same finding in two path
  styles and the absolute one carried a username into anything pasted into an issue or a
  CI log. Both now render through one `display_path` helper: repo-relative inside the
  root, absolute outside it, since a path spelled with `..` would mislead more than it
  clarifies (`basicly-ky5z`).

- **A generated artifact every lane rebuilds no longer bounces the last lane to land.**
  The second variety of the class below, and the one none of that fix's remedies fit.
  `.basicly/generated-manifest.json` is regenerated by every catalog edit and appears in
  no bead's `## Scope`, so a three-lane pass over the worktree-isolation skill, the
  fragments and the python skill — provably disjoint sources — landed two lanes and then
  escalated the third on `rebase ... hit conflicts in: .basicly/generated-manifest.json
  (rework 2/2)`. Serialising the lanes buys nothing (the conflict is not semantic — the
  file is a function of the tree), giving one lane the entry is meaningless (every lane's
  edit legitimately changes it), and a union merge would corrupt it outright (it is JSON,
  not a line-oriented log).

  Such artifacts are now declared in `[worktree] generated_paths` with the deterministic
  `regenerate_command` that rebuilds them. When a landing rebase stops and **every**
  unmerged path is on that list, the queue discards both sides, re-runs the command in
  the lane's worktree and continues — no bounce, no rework, and no coupling recorded,
  because there is none to learn. The bound is the point: one undeclared path in the set
  and the whole rebase is aborted and handed back to the lane untouched, so the queue's
  standing rule that a source conflict is never resolved here is intact. A path list with
  no command is refused rather than silently doing nothing, a glob is refused for the same
  reason it is in `append_only_paths`, and the resolution is named in the landing's own
  detail line — an auto-resolution nobody is told about is indistinguishable from a rebase
  that never conflicted. `loop preflight` reports a `regen:` line beside `contend:`, since
  the two are the same collision with opposite remedies and this one was otherwise
  discoverable only at the merge queue. Nothing can land a wrong artifact quietly: the
  `projection-*` checks fail on a stale projection, so a bad rebuild bounces on the gate
  it already had (`basicly-lyro`). The engine ships the mechanism here; this repo declares
  its own manifest one commit later, because a landing runs the base engine against the
  worktree's config and a lane that adds a key and uses it in one commit cannot land
  (`basicly-69az`).

- **A path every lane appends to and no bead declares no longer serialises a pass
  invisibly.** `CHANGELOG.md` is written by essentially every code lane — the landing
  convention expects an `[Unreleased]` entry — and it appears in no bead's `## Scope`,
  so it was invisible to `decompose`'s grouping and to `loop preflight`'s band table.
  A three-lane pass over provably disjoint scopes (`schema.py`, `config.py`,
  `usage.py`) preflighted as `VERDICT: ready`, then two lanes landed and the third
  rebased onto an anchor that had moved twice, hit conflicts and spent both its rework
  retries there. The existing `shared` declaration cannot help: it only ever
  reclassifies a path a child already declared, and no child declares this one.

  Such paths are now declared once in `[worktree] append_only_paths` and fed into the
  same grouping `shared` feeds, from the other side — each one serialises the children
  that would collide on it, so the sizer orders them instead of the merge queue
  discovering them. A child that genuinely does not collide declares the path in its
  own `scope` *and* under `shared` and stays parallel. `decompose --dry-run` names the
  configured path and says where it came from, and `loop preflight` reports a
  `contend:` line naming the path and the lanes that will each append to it — the one
  collision knowable before any lane starts. The check is inert (and says so) until a
  consumer lists a path; a glob is refused rather than ignored. Auto-resolving such a
  conflict is deliberately *not* offered: a union merge of two prose entries is
  consumer-facing release copy nobody reviewed (`basicly-o8p0`).

- **An unknown section or key in `basicly.toml` / `basicly.local.toml` now fails the
  load instead of being silently ignored.** A `concurrency` written under `[loop]`,
  whose real home is `[worktree]`, was dropped without a word: the only symptom was
  the committed default of 5 continuing to apply, which is indistinguishable from the
  override having worked at the value it was already at, and it cost a dispatch
  decision made against a forecast the operator believed they had bounded. The
  overlay is gitignored and machine-local, so a stale or misplaced key there diverges
  one machine's behaviour from committed intent with no diff to review.

  A strict allowlist over the whole config *surface* (`config.CONFIG_SCHEMA`), not a
  denylist and not a schema derived from `config.py`'s own loaders — two live
  entries, `[[verify.checks]]` and `[[privacy.denied]]`, are read by a hook rather
  than by the module. The refusal names the file, the containing section, what that
  section accepts, and which sections accept a name like it, so the reported case
  reports `unknown section 'loop' ... its 'concurrency' is accepted in [worktree]`.
  Every command surfaces it; `basicly loop preflight` reports it as a first-line
  verdict rather than dying of a traceback partway down its checklist.

  **Forward compatibility, decided and recorded:** the refusal is unconditional — no
  warn-then-error staging, no narrowing to near-misses — so a repo pinned to an older
  basicly whose config carries a key added since fails until it upgrades or removes
  the key. That is the honest answer rather than a regression: an engine that cannot
  honour a key and runs anyway is the defect above, one version apart. Staging was
  rejected as unendable (the engine ships from `main`) and unread (the incident
  already printed a visibly wrong number that was skimmed past); near-miss narrowing
  leaves a genuinely novel key silent. The cost is bounded by the message, which
  names the engine version and says upgrading is one of the two fixes
  (`basicly-1piy`).

- **`basicly usage report` no longer presents heredoc terminators and Python keywords as
  terminal tools.** The counter file accumulates across sessions and is deliberately never
  reset, so it still carries rows written by recorders that have since been fixed: on this
  repo's ledger the tools table led with `t` (123), `-` (121), `-d` (120), `def` (90),
  `assert` (83), `PYEOF` (33) and `EOF` (28). That pollution was disqualifying in both
  directions — it invented tools nobody ran, and a real command shredded into fragments was
  undercounted, so a genuinely unused tool could read as used. The table is the culling
  input for `session-finish`, which is exactly the audit where only the never-used side can
  be fabricated.

  A recorded head now reaches the table only if this checkout can resolve it to a command:
  on `PATH`, in a repo-local bin dir (`node_modules/.bin`, `.venv/bin`, `.venv/Scripts` —
  `markdownlint-cli2`'s 168 runs are only ever reached through `npx`), or among the commands
  the catalog's own shell fences teach, so a tool this machine has not installed stays a
  tool. Everything else is counted into a named **Unresolved heads** bucket with its count
  and last-used date rather than dropped: those dates are what say the misses are historical,
  and a silently discarded miss is how the next recorder regression would go unnoticed. On
  this repo's counters the split is 108 tools against 393 unresolved heads, none of the
  latter recorded after 2026-07-31. Classifying at read time keeps the recorder's job
  observing and the reader's judging; the counter file is not rewritten (`basicly-3ymj`).

- **A dispatch now records its forecast in the unit its actual is metered in, so the
  forecast/actual pair is a comparison rather than a unit conversion.** `record_dispatch`
  wrote `forecast_tokens` — a *working set*, the context a lane holds at once — while the
  same record's `tokens` is *whole-lane spend*, which an agentic loop re-sends its context
  to accumulate. Comparing them yielded 64x-793x (median 307x) across 27 paired write
  dispatches, and that number read as a forecast wrong by two orders of magnitude:
  `basicly-gczc` was dispatched under an 8,000,000-token L3 grant on a forecast of 66,780
  and spent 16,963,245, so the grant halted after the work was done and the ship checkpoint
  dropped to a human. Every step of the engine behaved correctly; the number was wrong.

  The right-unit number already existed and was already trusted — `decompose.forecast_spend`
  computes it and `supervise.admit_pass_spend` refuses a pass on it — it simply never
  reached the record. It does now, as `forecast_spend_tokens`, beside the working set rather
  than replacing it: each has an actual of its own (`context_tokens` and `tokens`) and the
  turn multiplier still has to be measured from the cross-unit ratio, so both halves stay.
  The assumed bound a lane with no readable scope is gated at moves to the same field, being
  a quantile of measured lane actuals: in the working-set slot it paired at ~1x and looked
  like a perfect forecast of the wrong quantity.

  `decompose.spend_accuracy` is the gate, and `basicly usage forecast` now reports it under
  the existing table: actual over forecast **in one unit**, per recorded write dispatch,
  which must stay inside one order of magnitude either way — under-forecasting spends money
  no grant admitted, over-forecasting refuses a pass that would have fitted. It binds on the
  history that already exists rather than only on records written from now on, by re-applying
  today's calibration to the working set an older dispatch recorded; on this repo's committed
  ledger the same 26 comparable dispatches come in at 0.19x-2.37x, median 0.94x. A record
  whose working-set forecast the band itself would refuse cannot be converted and is named
  rather than dropped — one exists, `basicly-tcmy.31`, carrying a factor of ~193 from the
  spend-derived calibration `basicly-z2wi` deleted (`basicly-tcmy.34`).

- **An answered question no longer holds every delegated ship in the session until its
  bead closes.** The L3 lights-out preconditions counted `needs-input` and rework-escalation
  markers by their presence alone, and only a *closed* bead discounted them — so one open
  bead carrying a question a human had already answered refused every later delegated ship.
  Measured on the 2026-08-02 `basicly-tcmy` pass: two merged, verified children could not
  ship under the grant until the answered sibling was closed, at which point both were
  delegated with no further human input. Answering is a resolution exactly as closing is, so
  both marker families now retire on it, read from the decision queue's existing answer
  marker — no new state. An unanswered question still refuses, and a fact that blocks again
  after a wrong answer re-opens under the next generation and counts as live again
  (`basicly-jr0l.65`).

- **The exercised-or-unproven release gate now reads the engine's own record of a check,
  not who typed the tool's name.** Its witness was the check's `command[0]` counted by the
  `tool-usage` hook — a count of what an agent typed at a shell — which made the gate
  *unsatisfiable* for a check nobody types (`vulture` exists only as a `[[verify.checks]]`
  entry, so no verify run could ever create its counter, and the gate refused to tag
  v0.7.0 over a check it had just watched pass) and *unfalsifiable* for a check behind a
  wrapper (`wired-or-deleted` runs as `uv run python ...`, and `uv` at 6,091 executions
  would look identical with the check deleted outright). `basicly verify` now records every
  check it runs and watches pass into `.basicly/usage/verify-checks.json`, and the gate
  keys each capability by the check's own name — unique per declaration, and earnable only
  by the engine running that declaration. A tag therefore needs each declared check
  exercised in a mode that declares it; a check the engine has never run still refuses, and
  the fail-closed stance on a missing ledger is unchanged (`basicly-3yi3`).

- **A registered subcommand with no handler now fails loudly at every command group,
  not just at the top level.** Six sibling dispatchers spelled `return handler(args) if
  handler else 0` and a seventh (`usage`) did the same in a different shape, so a
  registered name nobody wired up printed nothing and exited **0** — indistinguishable
  from a command that ran, which is how such a mistake survives its own smoke test and
  reaches a consumer. `basicly-tcmy.4` had fixed exactly one of the eight sites. All
  eight now route through one `_dispatch` helper that exits 2 naming the offending
  subcommand, so a group added later cannot inherit the defect by copying its neighbour.
  The regression test derives its site list **from the parser** and is parametrised over
  every site, with a positive control that fails if the derivation ever stops recursing —
  the previous test asserted `len(actions) == 1` against the root parser and so never
  reached a nested group, which is precisely why the seventh site went unnoticed
  (`basicly-8ry8`).

- **Concurrent lanes can no longer read the shared tracker export half-written.**
  `scrub_export` rewrote the export in place while every lane read it through
  `.beads/redirect`, and `export_records` skips a line it cannot parse rather than
  raising — so a torn read returned a *partial issue set with no error at all*. It now
  publishes through a pid-scoped temp file and a rename, waiting out a reader that still
  holds the destination (Windows refuses `os.replace` while it is open, which would
  otherwise have made this a Windows-only failure) and leaving the export whole rather
  than half-written when it cannot win. A `DATABASE_ERROR` from the tracker is now
  classified transient and backed off, and the supervisor charges such a loss to the
  tracker gate instead of the lane's bounded rework budget, so a lane that never ran is
  not parked for the store's contention. The gate runs four real reader processes against
  a live writer with no retry in the read path; reverting the atomic write turns it red,
  with a reader observing 1,669 of 3,000 records (`basicly-vkh0.10`).

- **A dispatch that never started an agent no longer halts the whole grant.** The
  fail-closed rule from `basicly-jr0l.35` is about an agent run nobody could meter: its
  chars/4 floor cannot see the prompt, the tools or the cache writes, so counting it as
  spend would let the ceiling pass on a number that is not the session's spend. A
  dispatch that dies in pre-flight is the other case — no process ran, so nothing is
  hiding under the floor and the engine's own captured error is the whole transcript.
  Records now carry an `unstarted` outcome, and `session_spend` counts one as an estimate
  but not as an unmeterable dispatch; a completed run whose usage the adapter could not
  parse still halts, unchanged. A pre-flight failure also leaves telemetry now, where
  before the pass kept no evidence the lane had been attempted at all (`basicly-jr0l.64`).

  **This does not close the 2026-08-02 incident it was filed for.** The `tokens: 182`
  record that halted that grant is `phase: decide` — the *decider* agent invoked on the
  escalation the failed lane enqueued, not the lane. That halt is fixed separately, below
  (`basicly-gczc`).

- **A delegated decision no longer halts the grant, because the decider is now metered
  for real.** `decisions.invoke_decider` wrote a run record and carried a comment saying
  it was "metered like every other dispatch" — but it never passed `capture_usage`, so the
  record held a chars/4 floor flagged `estimated`, and under `session_spend` an estimated
  agent run *is* an unmeterable one, which zeroes the grant's remaining budget. One
  delegated decision was enough to end a pass, whether or not a lane ever failed; on the
  live record set the single unmetered dispatch among 213 is exactly that
  `basicly-tcmy.11` `phase: decide` entry. `rubrics.evaluate`'s judged dispatch had the
  same defect and the same halt.

  Two paths still halt, and deliberately: a dispatch that timed out, and one whose
  envelope does not parse at all. Neither reported usage, so neither is measurable, and a
  grant that cannot be metered is the one thing autonomy may not assume — the halt is the
  correct answer there rather than a residue of this defect.

  Both now pass the flag, which was never a one-line change: the same flag that makes
  usage reportable also wraps the reply — claude in a result object, codex in a JSONL event
  stream — and `parse_verdict` takes first-`{` to last-`}`, so it would have parsed the
  *envelope*, found no `decision` key, and failed closed to an abstention on every
  delegated decision while the token numbers finally looked right. So `runner.result_text`
  undoes the envelope (claude's `result` field on either envelope, codex's last
  `agent_message`, copilot's stdout untouched — it measures out of band), and both call
  sites read the answer back through it. Every field was taken off a live probe of the argv
  the engine really dispatches, not from documentation.

  Measured on a real confined decider dispatch: 17,648 adapter-reported tokens and
  \$0.179 where the floor would have reported 1,297 — **13.6x under** — and against the
  real 213-dispatch record set the fixed dispatch leaves `unmetered_dispatches` unchanged
  and an L3 grant funded, where the pre-fix shape of the same dispatch halts it. Each call
  site also carries a test that fails if the flag and the prose beside it stop agreeing,
  which is the defect class that put a false metering claim in the comment to begin with
  (`basicly-gczc`).

- **Scope read-cost sizes the material a lane reads, not the whole of every file it
  names.** A scope of `src/basicly/cli.py` cost all 45,556 of its tokens, so a
  three-line change to it estimated 139,448 working-set tokens and the band *refused*
  it — while the harness's own always-on `tool-usage` guidance told the same agent to
  "read only the ranges you need". The estimator and the instructions described
  different agents, and the estimator held the gate: nothing touching `cli.py`,
  `supervise.py` or `architecture.md` could be decomposed at all.

  Re-measured over 185 (lane, file) pairs from 24 recorded headless lanes, taking the
  union of the line ranges each lane actually read: 78% of `Read` calls are ranged, a
  file under roughly 4,000 tokens is read whole, and above that the material taken out
  is *flat* at ~1,500 tokens however large the file gets. So the model is a per-file
  cap rather than a curve, and `decompose.SCOPE_FILE_READ_CAP` is 4,000 — the
  transition itself, which covers the material actually read in 86% of those pairs and
  over-states the large end by about 1.5×, on the standing rule that over-reading costs
  a false refusal a human can see while under-reading admits work the band should have
  refused. Capped per *file*, so a lane naming three large modules still outsizes one
  naming a single module. The glob **grammar** is untouched — eleven consumers read a
  scope glob as a set of paths and only the sizing chain reads it as a quantity — and
  one test per consumer now pins grouping, scope-overlap collision detection and merge
  coupling attribution as invariant to the file size the cap acts on.

  `working_set_max` follows the estimator down, 112,000 → 56,000 → **72,000**, by the
  same rule `basicly-3w44` derived it with. The third move is the instructive one: 56,000
  was derived from `basicly-tcmy.31` while the lane deriving it was still running, and the
  record that lane wrote on finishing — 72,000 — contradicted the constant it had just
  committed, so its own gate refused its own landing. Anything derived from the dispatch
  record is true only as of the last dispatch, and the derivation is a ratchet whose input
  is a lane's own declared scope (`basicly-qorx`). Both outcome populations are now sized
  by *one*
  function from *one* source: a recorded `scope_tokens` is denominated in whatever
  measure was current when that dispatch ran, so preferring it mixes two quantities
  into the one comparison the gate exists to make. That symmetry also retires a claim
  the ceiling rested on — `basicly-kjc5.42` and `basicly-kjc5.44` declare the identical
  class and the identical scope, and one completed while the other was SIGTERMed, so no
  function of (class, scope) can separate that pair and no ceiling can be credited with
  refusing the second. The previous derivation appeared to only because the
  completed-side query dropped kjc5.42's success on the same optional-field filter
  `basicly-ipx2` had just removed from the failure side (`basicly-fcls`).

- **The `docs-claims` gate runs on Windows.** It was wired as a bare
  `python .scripts/docs_claims.py`, on the reasoning that this matched the bare-binary
  convention of every other check. That convention holds for *console scripts* — `ruff`,
  `pyright`, `bandit`, `pytest`, `basicly` — which the venv installs into its
  `bin`/`Scripts` directory; it does not hold for the *interpreter*. On windows-latest a
  bare `python` resolves to a system interpreter with neither `yaml` nor `basicly`
  importable, so the script died at import time and this one check failed the Windows
  quality-gates job while passing on ubuntu and macos. Its `fix_command` carried the same
  defect, so a Windows contributor's stale block was never regenerated either. Both now
  run through `uv run python`, as every other repository script invocation already did,
  and so does the repair hint the failure prints.

  `tests/test_verify.py::test_no_verify_check_invokes_a_bare_python_interpreter` reads the
  invocation form out of the config rather than running it, so a future check added with a
  bare interpreter fails on every platform instead of only on the runner that would break
  — the fourth platform-only defect to reach main is what put the rule in a test
  (`basicly-tcmy.32`).

- **The permissions projection is gated like the other four.** `basicly` shipped
  `permissions-build` and `permissions-check`, and `install` ran the build — but
  `permissions-check` appeared in no `[[verify.checks]]` entry, no pre-commit hook and no
  CI workflow. Editing `.basicly/core/permissions/permissions.yaml` and committing
  therefore shipped an unbuilt agent deny-list while all four documented projection gates
  reported green: the fifth pair had the exact hole the other four were added to close.
  A `projection-permissions` check now runs in `fast` and `full`, so the drift fails at
  commit time and names the missing pattern and the file it is missing from.

  The always-on commands fragment (and `CONTRIBUTING.md`) list the fifth gate with the
  others, and `tests/test_verify.py` no longer hand-maintains the set it asserts: it
  derives the required subcommands from the CLI's own handler registry, for both the
  verify wiring and the documented list. A sixth pair cannot be omitted from either the
  same way (`basicly-tcmy.23`).

- **The repo's only architectural gate now describes modules that exist, and fails when
  one imports upward.** `.importlinter` declared a single `forbidden` contract naming
  `basicly.fragments` and `basicly.targets`. Neither module existed and neither
  structurally could — fragments and targets are YAML under `.basicly/core/`, never
  Python under `src/basicly/` — so `lint-imports` reported `1 kept, 0 broken` over 48
  files and 149 dependencies forever, in this repo and in every consumer repo, on both
  the `fast` and `full` verify paths. Nothing else enforced layering; the real ordering
  existed as convention plus two `# noqa: PLC0415` comments.

  It is replaced by two `layers` contracts: `engine-layering`, the engine's fourteen
  tiers from `cli` down to the dependency-free leaves, and `renderer-layering`, the
  per-target renderers above their shared helpers. Both set `exhaustive = True`, so a
  new module cannot join the package without being placed in a tier. Siblings are
  declared independent, so a tier is a tier and not a bucket.

  The two surviving cycles (`loop`/`supervise`, `policy`/`decisions`) are carried as
  `ignore_imports` entries for the deferred direction only. That is not a weakening:
  `unmatched_ignore_imports_alerting` defaults to `error`, so removing a cycle breaks
  the contract until its exemption is removed with it.

  `tests/test_import_contracts.py` is the control pair the old contract could never have
  passed — the same staged copy of the package checked unchanged and again with one
  violation injected, asserting both module names appear in the failure
  (`basicly-tcmy.2`).

- **`skills-check` now reports a hand-authored file under a projected skills root instead
  of exiting zero.** `check_synced_skills` iterated the *catalog sources* and compared each
  against its projection, so a directory no source named was never visited. The
  `release-process` skill lived that way: a tracked, hand-written
  `.claude/skills/release-process/SKILL.md` with no `skill.yaml`, therefore never projected
  to `.agents/skills/` — Codex could not see it — while `skills-check
  --all-default-roots`, `catalog lint` (it scans only `.basicly/core/`) and the generated
  manifest all passed. For a tool whose claim is one catalog projected under drift gates, a
  skill the projector did not know about was a hole in the product. The check now also
  scans each root for entries no source accounts for and names them; a deselected skill
  keeps its own `excluded by technology selection` reason. It **reports, never prunes** —
  `skills-build` mirrors only inside a directory it owns, and deleting a file no source
  describes would destroy the only copy — so the remedy line says so rather than advising a
  rebuild that cannot help. `release-process` now projects from
  `.basicly/core/skills/release-process/skill.yaml`, trimmed to `basicly release` plus the
  two steps it deliberately leaves to a human (decide the version, push); the hand-run
  workflow it contradicted — whose commit subject the repo's own `commit-msg` gate would
  have rejected, and which documented changelog sections `CHANGELOG.md` does not have — is
  gone, as is the stray `.claude/skills/README.md` that taught the same wrong model
  (`basicly-tcmy.8`).

- **A declared scope no longer counts the virtualenv, dependency trees or caches as the
  lane's working set.** `decompose._scope_files` globbed with no ignore list, so
  `SCOPE_EXCLUDED_DIRS` (`.git`, `.venv`, `venv`, `node_modules`, `__pycache__`, the tool
  caches) now drops those paths. Measured here: `**/*.py` matched **2229** files of which
  **2077 were the virtualenv** — 147 were source; after the fix it reads 147 files and
  710,316 tokens instead of 6,337,230. `tests/**` fell from 1,796,401 to 383,569 tokens,
  because `__pycache__` `.pyc` files were being read as text via `errors="replace"`.

  This was not merely a wrong number. The band refuses a lane over `working_set_max` and
  that refusal sets `human_required` on the queued escalation, so an inflated estimate held
  a lane pending a human; the same read-cost feeds `calibrated_build_factors`, so every
  calibration sample inherited it.

  Exclusion is by **directory name**, never by a leading dot — `.basicly`, `.claude`,
  `.github` and `.beads` are legitimate scope, and excluding them would silently zero their
  read-cost. `dist`, `build` and `site` are deliberately **not** excluded: basicly installs
  into consumer repositories where each can be a real source package, and a wrong exclusion
  under-reads a lane and admits work the band should have refused (`basicly-jr0l.63`).

- **Fan-out provisioning now picks the highest-ranked dispatchable children, and skips a
  lane the band refuses.** `_ensure_child_worktrees` computed `loop_state.ready_ranked` —
  documented as "ranked by `br scheduler` (highest priority first)" — and then reduced it
  to a membership set, iterating br's dependents order instead. Because provisioning is
  capped at `[worktree] concurrency`, that arbitrary order decided *which lanes were in
  the pass at all*: `supervise.ready_lanes` rank-orders dispatch, but it can only order
  the set provisioning already chose. So the ranking was computed and thrown away.

  Measured on `basicly-jr0l` before the fix: the five slots went to four children with no
  readable scope — each then counted at the 16,002,352-token unsizeable-lane assumption —
  plus one under the floor, while five in-band, DoR-ready children of the same root were
  never provisioned. A grant sized for the measured lanes would have funded the unmeasured
  ones.

  Provisioning also consulted no sizing at all, so an over-ceiling child took a worktree
  that dispatch then discarded — `escalate_working_set` leaves a pending decision and
  `ready_lanes` filters on it — spending a concurrency slot on a lane nothing runs in. An
  **unsizeable** child is still provisioned: an unreadable scope is not a refusal
  (`admit_working_set` sets `refused` on the ceiling alone), and dropping it here would
  lose work rather than defer it (`basicly-jr0l.62`).

- **The bound for a lane with no readable scope is a high quantile of measured lane
  actuals, not their median.** `[policy.sizing] unsized_lane_quantile` (default `0.9`)
  replaces the median, and the target is stated as an overrun rate: at most one lane in
  ten should exceed its bound.

  The median was chosen when the recorded population looked bimodal — leaves apparently
  856,182–4,079,243 tokens and lane packages 7,674,671–20,594,047 — so any high quantile
  would have priced a leaf like a package. **More data refuted that split**: four leaf
  lanes measured 9,418,977, 10,834,801, 11,478,450 and 11,867,602 tokens, inside the
  supposed package band. The population is one wide spread, so the median was not the
  centre of a tight cluster but the midpoint of an order-of-magnitude range — exceeded
  by 8 of 17 recorded actuals (47%). A four-lane pass forecast at 16,316,972 tokens
  spent 43,599,830 against a 21,000,000 grant (`basicly-jr0l.58`).

  **An unsizeable lane now also records the bound it was gated on as its forecast**
  (`forecast_source: assumed:<source>`, namespaced so an assumption cannot be read as an
  estimate off a declared scope). Without it the calibration telemetry was unobtainable
  from exactly the dispatches that needed it: after a completed four-lane run,
  `basicly usage forecast` still reported no dispatch carrying both halves.

- **A lane queued behind the concurrency cap no longer starts once the grant is
  exhausted.** Spend admission was a pass-entry verdict: `dispatch_lanes` read the
  ceiling once, before any runner started, and nothing re-checked while the pass ran.
  Lanes waiting for a slot were therefore cleared to run on a reading taken before any of
  them had spent anything. The ceiling is now re-read at the moment each lane actually
  starts, and a lane whose turn comes after the budget is gone does not start.

  Measured on the first multi-lane run: a pass admitted at a 16,316,972-token forecast
  ran to 43,599,830 against a 21,000,000 grant, and the halt printed only after the last
  lane had exited (`basicly-jr0l.59`).

  **This bounds the queued case only.** A lane already running is never interrupted —
  cost is bounded by sizing the work, not by killing a working agent — so lanes started
  concurrently inside one cap-sized batch are still bounded by their forecast alone.
  Closing that gap needs in-flight token accounting, which `runner.run` cannot yet
  provide because it drains its pipes only after the process exits (`basicly-wctc`), and
  a forecast that is not biased low (`basicly-jr0l.58`).

- **One shared path no longer collapses every child into a single serial group.**
  Grouping is the transitive closure of scope overlap, so several children that each
  declared a common `pyproject.toml`, lockfile or config manifest beside their own
  distinct module all overlapped each other through that one file — the closure merged
  them into one group and serialized work that was almost entirely parallel. The more
  honest the plan, the worse the grouping, because a careful author is *more* likely to
  declare the manifest they will touch.

  A child may now list part of its `scope` as `shared` — the paths it touches but does not
  own — and overlap through a path **both** sides declared shared no longer serializes
  them. One child *owning* the path still blocks everyone who touches it, so the
  declaration is only ever as strong as the weakest claim on the file. The hatch is
  deliberately narrow, because a plan is agent-authored and must not be able to hide a
  real collision: an entry must appear verbatim in `scope` (so the recorded `## Scope`
  stays the whole truth for sizing and merge-time attribution) and must be one literal
  path, never a glob, so no subtree can be exempted behind a wildcard.

  Declared or not, the collapse is no longer silent. `basicly decompose` (dry run and real
  run) and the loop's advance detail now **name the load-bearing path**: every declared
  glob whose removal would leave the plan in more parallel groups, with the count both
  ways, marked as still collapsing or as already defused by a `shared` declaration. A
  serial chain with no stated reason was most of the damage — the one-line fix was
  available all along and nothing said where to make it (`basicly-jr0l.45`).

- **A projected Claude hook resolves from any working directory.** The command was
  rendered with a **relative** script path, justified by mirroring the pre-commit entries.
  That precedent does not transfer: a pre-commit hook always runs from the repo root, while
  a Claude Code handler runs in the *current* directory — so every consumer's managed hook
  failed the moment the working directory drifted. Seen here as `tool-usage.py` failing
  from a subdirectory; the `PreToolUse` case is worse in kind, because `protect-generated`
  is a guard and a guard that cannot start protects nothing.

  Now `uv run --no-project --no-python-downloads python
  "${CLAUDE_PROJECT_DIR}/<path>"` — the host substitutes the placeholder as a plain string
  before any shell sees it, so it also holds under PowerShell, and no machine-specific
  absolute path lands in a tracked file. `basicly-dukb` had already established this from
  the vendor docs and the tier-injection kit already shipped it, so the repo simply was not
  eating its own dog food. Re-projection replaces the old form instead of duplicating it,
  because the managed-group matcher keys on the relpath-qualified script the new command
  still contains (`basicly-f3mi`).

- **An unsizeable lane no longer defeats both dispatch cost gates.** Both keyed on
  `decompose.dispatch_sizing`, which returns `None` for any bead with no `## Scope`
  heading — 56 of 83 open beads here — and both read that as "nothing to compare" and
  admitted. `PassSpendAdmission.refused` is `violation is not None`, so a pass of
  hand-filed lanes had **no forward bound at all**, and nothing printed the missing
  coverage. Measured: one lane spent **4079243 tokens against a 3000000-token ceiling**,
  a 36% overrun the ceiling could not prevent, because dispatch admission is read once
  per pass before any runner starts and no running lane is interrupted.

  Such a lane is now counted at `decompose.unsized_lane_tokens` — the median of recent
  measured lane actuals, falling back to a declared seed — and the coverage is reported
  on **every** pass, admitted ones included, because an unbounded pass previously looked
  identical to a checked one. The statistic is deliberately a central estimate, not a
  worst case: the lane population is bimodal (leaves 856182–4079243 tokens, lane
  packages driving sub-tasks 7674671–20594047) and nothing in a run record tells them
  apart, so a maximum would set every leaf's bound from a package and refuse passes that
  genuinely fit. It is one layer of three — `runner_timeout` bounds a lane hard, and the
  retrospective halt bounds the session — and it still refuses the case that failed
  (`basicly-vz78`).

- **`loop supervise` can start work.** It could not: `ready_lanes` returns only lanes at
  phase `build`, a bead reaches `build` only by acquiring a worktree binding, and the code
  that provisions one sits on no supervise path — so a cold root printed "no ready lanes
  and nothing to land" and exited while dozens of dependency-unblocked children sat at
  `intake`. Three handovers documented that command as the one that runs the factory. The
  pass now seeds by delegating to the root's own advance, so the decompose checkpoint, the
  worktree cap and the ready-set filter keep their single definition; a root that cannot
  seed reports why and stops rather than spinning (`basicly-t73d`).

- **A metered dispatch requires a token budget.** Both halves of the spend ceiling key on
  the grant — `spend_status` reports `halted=False` and `check_pass_spend` admits any
  forecast against a `None` remainder — so an ungranted session had no bound whatsoever.
  Latent while the supervisor could not seed itself; one command deep once it could. A
  headless dispatch now refuses without a covering budget and says how to issue one, while
  a handoff proceeds because it spends nothing. Checked **before** provisioning, so a
  doomed pass no longer pays for a `uv sync` and an `npm install` per lane
  (`basicly-kkux`).

- **A worktree binding that outlives its worktree no longer wedges its bead.**
  `derive_phase` reaches the `build` rung on the *binding*, which is tracker state, while
  the worktree is filesystem state — so a bead whose worktree vanished derived `build`
  forever, invisible to `ready_lanes` (non-live) and skipped by `advance_parked`: past
  classify and undispatchable at once. `derive_session` already flagged the case and its
  own comment said such a lane "needs a re-dispatch, not an adoption"; nothing acted on
  it. The supervisor now disposes of it, clearing the ref when the branch proves nothing
  is unlanded and escalating when commits could be orphaned (`basicly-1koh`).

- **The wait meter no longer fails the verify gate on clock granularity.**
  `_assert_interval` gave the upper bound slack for real `br` round-trip cost but left the
  lower bound bare, which asserted that the tracker's whole-second stamp can never land
  ahead of the local clock reading. Under four-worker load it did: `600 <= 599`. A flake
  inside `verify` is a factory defect rather than a test annoyance, because a flaky gate
  consumes a lane's rework budget as if the work were wrong (`basicly-5h0g`).

- **An autonomy grant now covers a track assembled from gating edges, and says how
  many beads it covers.** A grant's session was its root plus that root's
  parent-child descendants, so a grant issued on a root that *gates* its work rather
  than parenting it covered exactly one bead — its own. A release epic is exactly
  that shape: a bead's parent is its epic of origin and nothing is re-parented, so
  the release holds its track as `blocks` dependencies spanning several parents plus
  beads with no parent at all. The first checkpoint under an L3 grant on such a root
  still demanded a confirm code, and the grant's token ceiling metered nothing.

  The session walk now follows both edges — parent-child dependents for the
  decomposition, `blocks` dependencies for the cross-cutting track. The direction is
  asymmetric on purpose: work the root waits *on* is the track the grant was issued
  over, while work waiting *on* the root is downstream of it and stays outside. The
  widening applies to the whole session contract, so a gated bead's spend now counts
  against the budget and its needs-input and rework events now carry the "any
  wrinkle" weight L3 already claimed for them.

  Coverage is invisible from the grant marker itself — an L3 with a 25000000-token
  ceiling reads the same over twenty beads as over one — so issuance and the ledger
  read now both report the count, and a session of one names itself as such
  (`basicly-jr0l.40`).

- **The tier injection kit no longer writes a machine-specific command into a
  committed file.** At its default project scope the installer rendered both the
  interpreter and the hook script as absolute paths, so installing it wrote a home
  directory and a username into `.claude/settings.json` — a tracked, shared file —
  and produced an entry that was broken for every teammate and every other machine.
  The repository's file now gets a command with nothing machine-specific in it: the
  hook is named through `${CLAUDE_PROJECT_DIR}`, which the host substitutes itself
  and which therefore does not depend on the directory a spawn happened in, and it
  runs under `uv run --no-project --no-python-downloads` — no absolute path, network
  free, and identical on Windows, Linux and macOS. `--interpreter` overrides that for
  a consumer without uv. **`--user` scope is deliberately unchanged**: that file is
  machine-local, so absolute paths are correct there and nothing needs to be on
  `PATH`. A project-scope install that cannot name the hook relative to the
  repository now refuses rather than falling back to the absolute rendering.

  The reason the suite could not see this is fixed too. Every test installed into a
  bare `tmp_path` while running the installer out of basicly's own checkout, so the
  hook was never inside the repository being written to and no test could observe how
  a real consumer's committed file gets addressed; the tests now install into a
  repository that contains the kit. The assertion that had pinned the defect was
  justified by an unverified claim in its own docstring — that claim turned out to be
  true and simply never to have been an argument for an absolute path (`basicly-dukb`).

- **A closed bead's rework escalation no longer blocks lights-out forever.** Rework
  is recorded as append-only comment markers and nothing marks an escalation
  resolved, so once any bead in a session tree reached `max_rework` its count never
  decreased — a bead that shipped days earlier, with its checkpoint answered by a
  human, was still read as a live session-wide violation and every ship under that
  root demanded a confirm code despite an active grant. Closed beads are now
  excluded, for the escalation rule and the `needs-input` rule both, through one
  shared reader so the grant rule and the escalation rule stay one principle. An
  **open** bead's escalation still blocks, unchanged (`basicly-i1s8`).

- **A hook script change can pass the landing verify from a worktree.**
  `hooks-check` compared the installed package's hook directory against the repo's,
  and skipped the comparison when the two resolved to the same path — but a landing
  verify runs with the repo root set to the lane's worktree, so an editable install
  compared the pre-merge base copy against the post-change worktree copy and
  reported the change itself as stale projection. It is now compared as a
  projection. The remedy line was wrong too: it named `basicly hooks-build`, which
  deliberately does not copy hook scripts and cannot fix a script mismatch. The
  message now names the command that applies, and says that `basicly install`
  overwrites the local copy — so a deliberate hook-script edit is redirected to its
  catalog source instead of being destroyed by the fix (`basicly-9o6s`).

- **A confirm-code challenge names the precondition that declined it.** A grant that
  covered the checkpoint, was not spend-halted, and still declined for a specific
  reason produced a bare `CONFIRMATION REQUIRED` — indistinguishable from having no
  grant at all, which made a ship refused by a wrinkle in a **sibling** issue
  unreadable. The reason now prints first, because it is the only part an operator
  can act on. A session with no grant reads exactly as it always did
  (`basicly-5ltn`).

- **`basicly usage report` credits the real tool behind a wrapper.** Command
  resolution stopped at the wrapper, so `uv run --directory <worktree> pytest`
  credited the worktree's basename and never credited `pytest`, and `env -C <dir>
  <cmd>` credited `env`. Wrappers, their subcommands and their value-taking flags
  are now walked past to the actual command; inline code is not counted as a tool,
  and a shell function defined in the command text is not counted as one either.
  This matters because the report is what names never-used catalog skills as
  culling candidates, so noise in it can drive a real culling decision
  (`basicly-m0p1`).

- **A vanishing bytecode cache no longer races the hook-sync test** under
  `pytest -n 4`. CPython writes a `.pyc` as a uniquely named temp file and renames
  it, so a concurrent tree walk could stat a name that no longer existed. The test
  fixture was copying the catalog hooks directory raw while production already
  filtered the same walk, so the fix was to make the fixture filter too rather than
  to suppress bytecode writing. A flake in a gate costs more than its runtime: it
  burns the loop's bounded rework budget (`basicly-y1wk`).

- **A stale context-window constant was truncating healthy lanes, and the window is now
  declared per agent with a falsifier.** The engine declared `claude`'s window as
  `200_000` while the dispatched model serves `1_000_000`, so the finalize trigger sat
  near 120000 instead of ~600000 and lanes were cut short and spun into follow-up beads
  for months — twelve of them. The repo's own ledger had contradicted the constant the
  whole time: a recorded occupancy of 223221 cannot fit a 200000 window.

  The window now lives in `[runner.context_windows]` in `basicly.toml` rather than in
  engine code, because a repo whose runner pins no model must *declare* what it
  dispatches — the model is only knowable after the run, from what the CLI reports it
  ran. And the declaration is falsifiable: `runner.window_violations` reports every
  recorded occupancy above its agent's declared window, wired to a test that fails
  naming both figures the first time a lane records an occupancy the declaration says is
  impossible. Had it existed it would have caught the 200000 the first time a lane
  recorded 210721.

  **This class of constant may not be fixed by pasting in a fresher number** — that is
  the same unchecked declaration one generation on. It is the one kind of value that is
  correct when written and rots silently as the vendor ships, so no gate catches it and
  no review re-reads it. Where a field measures the same quantity a constant declares,
  wire the comparison as a check (`basicly-23ep`).

- **The context ceiling now applies on the single-track dispatch path, not only the
  supervised one.** The ceiling constants and the finalize protocol lived only in
  `supervise.py`, and the protocol had exactly one caller — so `basicly loop run`
  measured a lane's context occupancy and then did nothing with it. The two write paths
  could reach opposite conclusions about a bead's fate for reasons having nothing to do
  with the bead. Both now call one shared `meter_context_ceiling`, replacing the
  supervised path's inline copy, because a duplicated ceiling is how the two came to
  disagree in the first place (`basicly-7kxq`).

- **A `deferred` child is no longer sized, funded or dispatched.** Open children were
  defined as `status != "closed"`, and beads has at least three non-closed statuses — so
  deferring a bead removed it from nothing: it stayed in the candidate set, was sized
  into the band table, counted toward the open-child total, and was funded by the pass
  forecast. It also held its epic open indefinitely. Excluded now at both sites that ask
  the question (`basicly-toj6`).

- **`basicly loop preflight` refuses its verdict when no lane could be provisioned.** It
  reported `VERDICT: ready` for a pass that then dispatched nothing, which is the one
  situation the command exists to prevent — its whole job is to answer the pre-run
  checklist before a fan-out costs wall-clock and money. Three distinct causes reach that
  state: an epic whose children have all closed, an epic whose every child is refused by
  the band ceiling, and an unapproved `decompose` checkpoint that a covering grant cannot
  serve. The verdict now refuses and names which one:

  ```text
  provision: NONE - 8 child(ren), none open; nothing left to provision a lane from
  VERDICT:   not ready - the session has no open child to provision a lane from
  ```

  It also reports the root's own pending checkpoints, distinguishing one a live grant
  delegates from one it cannot serve — reporting every unapproved checkpoint as a blocker
  would make the verdict noise. Still read-only, and it still exits non-zero when a run
  would be blocked, so CI or a wrapper can gate on it (`basicly-cdhq`).

- **The security scan now covers the portable kit, and a directory can no longer arrive
  outside it unnoticed.** `bandit`'s `[[verify.checks]]` entry named `.scripts` and
  `.basicly/core/hooks` — the whole set when it was written. `.basicly/core/kit` arrived
  later, and nothing failed: a scan cannot notice a directory it was never pointed at,
  which is the one failure shape a green security gate hides. That directory is the least
  acceptable one to miss, since `basicly install` ships it into consumer repos and it runs
  in an agent spawn path.

  The kit is now a declared target, and because the target list is one a human maintains,
  a test sweeps the tracked Python under `.scripts` and `.basicly/core` and fails when any
  directory holding it sits outside the check — so the *next* such directory is caught
  here instead of inheriting the same silence. Coverage in the argv being necessary and not
  sufficient, a second test runs the declared command verbatim against a tree with an
  unsafe module in the kit and asserts it fails, with the same command minus the kit target
  over the same tree as the discriminator: that one passes, which is precisely the silent
  green being removed (`basicly-5gn2`).

## v0.6.0 - 2026-07-31

Delta: v0.5.1..v0.6.0

### Added

- **The parallel factory.** `basicly supervise` runs a standing supervisor that
  dispatches several beads concurrently, one worktree per lane, ranked by the
  tracker's scheduler and capped by configured concurrency. It records the score
  and rank behind every dispatch, meters each lane's context occupancy against
  the model's window, flags a stalled lane instead of waiting for the hard kill,
  cancels a lane whose merge a sibling landing broke, and carries a held lane to
  the next pass rather than re-dispatching it (`basicly-kjc5.5`,
  `basicly-kjc5.6`, `basicly-kjc5.7`, `basicly-vkh0.3`).
- **A serial merge queue.** Lanes land one at a time in dependency order.
  Conflicts are detected mechanically — no model sits in the merge path — and a
  colliding lane is bounced back to its owner alone, with the missed coupling
  attributed from the declared scopes rather than from landing order
  (`basicly-kjc5.32`).
- **A decision queue.** `basicly decisions`, `basicly decide` and `basicly
  answer` let a lane that cannot resolve a judgment park it for a human instead
  of guessing, and let a second session answer it (`basicly-kjc5.4`).
- **Autonomy grants, L0–L3, with a spend ceiling.** `basicly policy grant`
  issues a session grant that may resolve the checkpoints its level delegates,
  bounded by a token budget metered from issuance. The ceiling is enforced at
  dispatch admission, so a grant cannot overspend by racing (`basicly-kjc5.3`,
  `basicly-jr0l.15`, `basicly-jr0l.17`).
- **`basicly loop run`** drives a whole phase boundary from one command,
  resolving every checkpoint it is authorized to resolve on the way.
- **`basicly commit`** assembles the commit envelope from engine state, and
  **`basicly release`** automates a release up to (and not past) the annotated
  tag — it never pushes (`basicly-kjc5.42`).
- **Work sizing.** A working-set estimator and Definition-of-Ready governor size
  a package before dispatch; `basicly decompose --dry-run` reports the sizing
  band verdict, frozen against calibration drift; `basicly policy scaffold`
  prints the sections a work type owes (`basicly-kjc5.2`).
- **Cost and effort evidence.** Run records carry token telemetry read from each
  adapter's own usage report, a forecast-versus-actual rollup written onto the
  bead at ship, and the human wait time behind a session (`basicly-kjc5.1`,
  `basicly-kjc5.50`, `basicly-kjc5.51`).
- **A path-scoped rules tier.** A fragment may declare `paths:` and project to
  `.claude/rules/*.md`, activating only when a matching file is read — guidance
  that costs an always-on surface nothing (`basicly-a3ab.6`).
- **The invocation axis on skills**, a recall eval measured against a
  no-guidance control, and a committed ledger of the tracker surface the harness
  actually uses (`basicly-m4zv.1`, `basicly-agzx.1`, `basicly-vkh0.1`,
  `basicly-vkh0.2`).
- **`internal-info-scan`**, a hook that keeps internal-only identifiers out of
  committed content (`basicly-0n3d`).

### Changed

- **BREAKING: `invocation` is now a required field on every skill source.** Every
  `skill.yaml` must declare who can reach the entry: `model` for one the agent
  discovers and routes to, which keeps its `description` and pays context load
  every turn, or `user` for one only a human types, which carries no
  `description`. A source without the field fails `basicly catalog lint`.

  **Migration.** Add `invocation: model` to every `skill.yaml` you author. That
  one line is sufficient and preserves existing behaviour — before this change
  `description` was itself required, so any source that passed lint on v0.5.1
  already satisfies the model-invoked pairing rule and needs no second edit.
  Change an entry to `invocation: user` only when you also remove its
  `description`; nothing can route to a user-invoked entry, so a description
  there is context load bought for no reach.

  There is deliberately no default and no migration command. The field exists so
  that "does this entry route correctly" is a well-posed question, and a
  defaulted value would answer it by inertia rather than by declaration.

- **BREAKING: acceptance criteria are now required on every bead, including a
  `chore`.** The Definition-of-Ready check previously derived its required
  sections from the per-work-type template, and a `chore` was never asked for
  acceptance criteria. Every type is now asked, in either carrier — `br`'s
  structured `acceptance_criteria` field or an `## Acceptance Criteria` heading
  in the description body.

  **Migration.** An in-flight bead without them blocks at the classify
  checkpoint rather than failing loudly, so add them to anything already open:
  `br update <id> --acceptance-criteria "Given ... when ... then ..."`. The
  reason for the change is that a rubric's validate gate asks whether the change
  evidences its acceptance criteria, and a bead with none makes that gate read as
  green having proved nothing (`basicly-kjc5.36`).

- **BREAKING: two new hooks run on every commit.** `tracker-path-scan` refuses a
  tracker export carrying machine-specific absolute paths, and
  `internal-info-scan` refuses internal-only identifiers in committed content.
  Both are `always_run`, so a commit that passed on v0.5.1 can now fail
  (`basicly-vkh0.5`, `basicly-0n3d`).

  The `markdownlint` hook also changed how it starts: it now runs
  `.basicly/core/hooks/markdownlint.py`, which resolves node itself, instead of
  `npx --no-install markdownlint-cli2`. A hook shell has no profile, so with nvm
  off `PATH` a WSL interop lookup resolved `npx` to the Windows nodejs, which
  cannot express a worktree's UNC path. Re-run `basicly hooks-build` to pick up
  both (`basicly-jr0l.14`).

- **BREAKING: every rubric must carry at least one deterministic check.** A
  judged-only rubric is refused at load. Its gate could never fail — gate status
  is deterministic-first — so promoting it to required bought nothing and read as
  green having proved nothing. A consumer's judged-only rubric now fails
  `basicly catalog lint`; add a `verify_mode` or `command` check to it.

  In the same change a deterministic check gained a portable form: `verify_mode`
  runs the consumer repo's own configured verify checks instead of a fixed
  command. This matters because rubrics ship in the core catalog to every
  consumer, and the bug rubric's hardcoded `uv run pytest` would have answered
  "no" in any repo that is not this one (`basicly-kjc5.19`).

- **The ship phase derives only on evidence that the node landed.** A bead with a
  ship checkpoint recorded but no green required gate now derives a *lower* phase
  than it did before, so the next advance re-runs the landing instead of closing
  the bead. This re-interprets recorded tracker state, not just new work: a
  missing worktree binding used to mean "torn down after the merge", but a node
  that never built has no binding either, and an out-of-order ship approval
  therefore closed it with zero work done. The checkpoint prompt now also states
  that the merge has already happened and that approving publishes nothing
  (`basicly-k35r`, `basicly-jr0l.49`, `basicly-jr0l.39`).

- **Generated `SKILL.md` bytes differ per destination root.** A user-invoked
  skill projects with no `description` to `.claude/skills` (Claude loads it and
  still lists it by name) and with a short synthesized one to `.agents/skills`
  (codex rejects the file outright without the field). `basicly skills-check`
  reports drift until you re-run `basicly skills-build --all-default-roots`
  (`basicly-m4zv.10`).

- **`basicly verify --mode full` now runs the four projection gates locally.**
  They were CI-only, which left a fragment edit with no rebuild passing every
  local hook and reaching the remote stale. Verify can now fail where it passed
  (`basicly-m4zv.11`).

- **A check may declare `fix_command`.** When it does, the pre-commit hook
  applies the repair to staged files and `basicly verify --fix` applies it ahead
  of the checks, so a mechanically fixable failure is fixed rather than reported.
  Opt-in: a config without the key behaves as before (`basicly-kjc5.43`).

- **The codex adapter now passes `--sandbox workspace-write -a never`.** The
  sandbox is the safety boundary and `never` fails closed in headless exec, where
  there is no approver to escalate to. Note that the approval value shipped
  wrong for most of this range — `on-failure` is not in the CLI's enum, so every
  codex dispatch exited at argument parsing until it was fixed; `basicly runner
  dry-run` now validates both values against the installed CLI and names a
  rejected one (`basicly-t0kt`, `basicly-jr0l.36`, `basicly-jr0l.38`).

- **The pinned `br` version is stated in one place** and any drift from it warns
  once per process. It is a warning, not a gate — the harness still runs
  (`basicly-o7z5`).

### Fixed

- **A dispatch no longer hangs on inherited stdin.** `codex exec` reads
  additional input from stdin, so an arg-prompt dispatch blocked until the
  timeout. Stdin is now closed for it (`basicly-jr0l.36`).
- **A timed-out dispatch kills its whole process tree**, with a portable fallback
  signal, instead of leaving orphans behind.
- **An unreliable gate no longer spends a lane's rework budget or livelocks it.**
  A gate that fails for a known dependency defect is scored as unreliable and
  escalates rather than consuming an attempt (`basicly-55yh`, `basicly-jr0l.41`).
- **A `br` clock rejection is retried within a bounded deadline** and a
  chronically unreliable gate escalates (`basicly-jr0l.41`, `basicly-jr0l.42`).
- **The tracker export no longer commits machine-specific absolute paths**
  (`basicly-vkh0.5`).
- **A piped run stays observable**: stdout is line-buffered, so step lines are
  not withheld behind a block buffer (`basicly-8veb`).
- **A worktree is provisioned against the caller's repo root, not the process
  cwd**, and a worktree teardown keeps its telemetry by following the tracker
  redirect (`basicly-vkh0.8`).
- **Phase epics no longer gate their own children** (`basicly-axf1`), a
  decomposed child carries its parent's labels and priority
  (`basicly-jr0l.25`, `basicly-jr0l.26`), and an answered rework retry is
  executable (`basicly-4tjt`).
- **A skipped tracker-state commit is surfaced rather than omitted**
  (`basicly-f7li`), and the loop blocks when the tracker refuses the verify gate
  (`basicly-o7z5`).
- **`pytest` workers are capped** so the tracker's global write lock stops
  timing out under `-n auto` (`basicly-9s59`).
- **A confirm-code challenge says the caller may run it** once a human approves,
  instead of reading as "hand this over and wait" (`basicly-kjc5.34`).

## v0.5.1 - 2026-07-20

Delta: v0.5.0..v0.5.1

### Fixed

- **Install now activates git hooks on a fresh consumer repo**: hook activation
  runs pre-commit through `uv tool run` (uvx), which provisions the tool in an
  ephemeral environment, instead of `uv run`, which only resolved pre-commit when
  the consumer repo already declared it as a dependency and otherwise failed with
  "program not found". A target with no `.git` is now skipped with clear guidance
  (run `git init`, then `basicly hooks-build`) instead of an opaque pre-commit
  error, and the "run manually" hints point at `uvx pre-commit install`
  (basicly-x5gh).

## v0.5.0 - 2026-07-20

Delta: v0.4.0..v0.5.0

### Added

- **Per-agent health scoring and behavioral drift**: `basicly health [--json]
  [--window N] [--fleet]` derives a per-agent dispatch failure rate, a rework
  signal, and a bounded health score from the run-record log, and flags an agent
  whose recent failure rate regressed against a rolling baseline read off the
  log's own timestamps (basicly-y886).
- **Cross-repo fleet rollup**: `basicly status --fleet [--root PATH]` rolls each
  housed repo's status snapshot and run-record summary into one read-only JSON
  payload (basicly-h0f0).
- **Opt-in per-agent bot git identity**: a runner spec may pin a
  `git_name`/`git_email`; the dispatch seam commits the agent's work under that
  bot identity, and `identity-guard` validates the effective (env-aware) identity
  so a bot email is bound by the allow-email pattern (basicly-smzg).
- **Runner model field and attribution**: a runner adapter may pin a `model`,
  injected at the invocation seam and recorded in the run-record; landings and
  gate results carry the dispatched agent and model as `Harness-Runner` /
  `Harness-Model` attribution (basicly-45ld, basicly-140a).
- **Headless capability probe**: `auto` runner selection probes a candidate's
  headless flag before choosing it, so a renamed flag no longer gets picked and
  then fails at dispatch (basicly-bveo).
- **Action-boundary guardrails**: copilot deny-tool flags injected at dispatch
  (basicly-lqz5), captured runner output redacted for secret shapes at the source
  (basicly-3p2i), and a commit-time backstop blocking staged edits to generated
  files (basicly-yw28).
- **Human-checkpoint enforcement**: loop checkpoint approvals require an
  interactive terminal or a one-time confirm code, so a non-interactive process
  cannot self-approve ship (basicly-shgo).
- **Structured needs-input outcome**: a dispatched agent that cannot resolve a
  required fact writes a sentinel and the loop blocks instead of landing a guess
  (basicly-o774).
- **Agent-skills directories and skill taxonomy**: skills project as full
  agent-skills spec directories with optional frontmatter into both skill roots,
  split into universal core skills and technology-tagged optional skills (python,
  node, wsl) (basicly-q1w9 and children).
- **Structured acceptance-criteria for Definition of Ready**: the DoR gate
  accepts `br`'s structured `acceptance_criteria` field, not only a description
  heading (basicly-58iu).

### Fixed

- **Loop landing no longer strands uncommitted work**: a worktree whose build was
  not committed on its branch now blocks with clear guidance instead of
  misreporting a rebase conflict and burning rework attempts (basicly-4psl).
- **Ship refuses an unmerged worktree**: the ship transition blocks a node whose
  worktree branch has not landed, so a bead can no longer close with its code
  stranded (basicly-o0q3).
- **Pre-commit rewrite preserves unmanaged hooks**: projecting the managed hook
  block no longer drops a consumer's own comments or hook ordering (basicly-wd7u).
- **Windows path handling in the rubric runner**: a Windows executable path no
  longer breaks POSIX shell parsing on CI (basicly-5tjk).

## v0.4.0 - 2026-07-17

Delta: v0.3.1..v0.4.0

### Added

- **Per-run record at the dispatch seam**: every runner dispatch writes a
  metadata-only record keyed by bead id (agent, outcome, return code, duration,
  redacted command) to a self-ignored `.basicly/usage/run-records.json`
  (basicly-z6dh).
- **Catalog-managed agent deny-list**: a `permissions.yaml` catalog source
  projects a baseline Claude Code `deny` list into `.claude/settings.json`
  (`permissions build` / `permissions check`), and the repo dogfoods it
  (basicly-u0zg).
- **Stdlib secret-scan pre-commit gate**: a dependency-free hook scans staged
  added lines for common secret shapes, honoring a `pragma: allowlist secret`
  marker (basicly-yzyd).
- **Rubric-based behavioral eval**: `basicly rubric eval` runs YAML-authored
  rubric checks (deterministic first, judged advisory) and reports an advisory
  `rubric` gate (basicly-0122).

### Fixed

- **The loop no longer strands a commit**: `loop advance` refuses the build and
  ship transitions when run from a linked worktree, and worktree cleanup drops a
  session record whose branch is already gone (basicly-9niw).
- **Accurate tool-usage telemetry**: the counter no longer records
  backslash/dash heredoc bodies, flag-led pipeline segments, or inline
  `python -c` / `-m` code as tool names (basicly-v7eu).
- **Prefix-anchored commit id detection**: `beads-commit-msg` matches issue ids
  by the configured prefix (like `br`'s own commit scanner) instead of any
  hyphenated word, so ordinary phrases are never mis-flagged and the error names
  the real cause (basicly-jms0).
- **`.env` deny-list uses the form Claude Code accepts**: the guardrail keeps
  only the `Edit(...)` globs (which cover every file-mutation tool) and drops the
  `Write`/`MultiEdit`/`NotebookEdit` file rules Claude Code rejects at startup
  (basicly-7ihd).

## v0.3.1 - 2026-07-17

Delta: v0.3.0..v0.3.1

### Changed

- **CI runtimes bumped to Node 24**: every marketplace action pin
  (`actions/checkout`, `actions/setup-node`, `astral-sh/setup-uv`,
  `softprops/action-gh-release`) moved to its floating major that targets
  `node24`, clearing GitHub's Node 20 deprecation warning. No shipped-package
  change.

## v0.3.0 - 2026-07-17

Delta: v0.2.0..v0.3.0

### Changed

- **BREAKING — CLI namespace grouping**: the flat authoring and inspection
  subcommands moved under a `basicly catalog <verb>` group and the old names were
  removed (no aliases). `catalog-lint` → `catalog lint`, `catalog-verify` →
  `catalog verify`, `review` → `catalog review`, `list`/`skills-list`/`agents-list`
  → `catalog list [fragment|skill|agent]`, and
  `fragment-new`/`skills-new`/`agents-new` → `catalog new <fragment|skill|agent>`.
  The consumer projection pairs (`build`/`check`, `skills-build`/`skills-check`,
  `agents-build`/`agents-check`, `hooks-build`/`hooks-check`) and the harness
  commands stay top-level. Consumers who script the old names — including the
  scaffolded CI `catalog lint` step — must update them; re-run `basicly install`
  to refresh the scaffolded workflow.
- **Always-on size-warning cap raised to 9000** for the claude and copilot
  targets, calibrated to warn before the projected instruction files dilute
  attention rather than at an arbitrary round number; codex stays at 12000.
- **Every `br` invocation routes through one adapter seam**, giving tracker
  access a single, testable boundary.
- **Refreshed branding**: a redesigned logo and landing-page flow diagram.

### Added

- **`basicly status`**: a read-only snapshot of the harness/tracker/worktree
  state (with `--json`), safe to run anywhere — it never mutates and always
  exits 0.
- **`basicly usage`**: a report over the tool-usage telemetry, alongside a
  gitignored `basicly.local.toml` overlay that layers per-machine
  `[worktree]`/`[verify]`/`[policy]`/`[runner]` settings over the committed
  harness config.
- **Zero-touch tracker in loop worktrees**: worktrees share the base tracker
  through a `.beads/redirect` (capability probed at provisioning), and the engine
  owns tracker commits at provisioning, landing, and ship — agents no longer
  stage `.beads` on a harness branch.
- **Core-upgrade resilience**: the loader survives upgrades that remove a
  replaced fragment id and gates sources on `schema_version`.
- **OS-matrix release gating**: the release workflow runs on ubuntu/windows/macos
  with a fresh-repo install smoke test and attaches built wheels, and every
  release page now carries a copy-paste, tag-pinned `uvx` install command.
- **`session-finish` skill** and skill-invocation counting.
- **`hooks-check` diagnoses a missing `uv`**, and the committer requirements are
  documented in the README and CONTRIBUTING.

### Fixed

- **Harness-loop correctness**: hook scripts derive the repo root from cwd;
  staged and verify checks fail when the underlying `git` call fails; policy
  markers are matched token-exactly with a hook-floor compile test; the merge
  queue validates beads upfront, aborts failed merges, and guards dirty
  worktrees; co-owned writes are atomic with a byte-exact check and safe sweeps;
  the loop honors the configured base branch and concurrency cap; and
  `verify --issue` refuses to record a gate from a linked worktree so the landing
  advance records it from base.
- **Windows compatibility**: `basicly status` and the CLI degrade gracefully when
  `git` is absent from PATH, unencodable output is downgraded on narrow/cp1252
  consoles, unrunnable-command detection accepts the Windows "not found" detail,
  and the CLI test helpers stop stripping `PATH` from the subprocess env.
- **Tool-usage telemetry** counts only the real command at each quote-aware
  pipeline head — quoted-string bodies, flag values, and heredoc bodies are no
  longer miscounted as tools.
- **commit-msg** now names the offending character when a description is
  rejected, and the `conventional-commits` skill documents the lowercase-only
  charset (put version numbers and proper nouns in the body).
- **CI hygiene**: tracker-only pushes no longer trigger builds, the pytest gate
  runs in parallel via xdist (dropping a duplicate pre-commit step), workflow
  jobs have descriptive names, and the usage-report tests are hermetic against
  live telemetry.

## v0.2.0 - 2026-07-16

Delta: v0.1.3..v0.2.0

### Added

- **Tool-usage telemetry hook**: a PostToolUse hook for both Claude Code and
  GitHub Copilot counts every shell command's pipeline heads into
  `.basicly/usage/tool-usage.json` (self-ignored from git) — token-free,
  deterministic data on which terminal tools agents actually use, for tailoring
  the catalog with real evidence. Ships in the catalog and is dogfooded here.
- **Copilot hook manager**: `hooks.yaml` entries now target one of three
  managers — `git` (pre-commit config), `claude` (`.claude/settings.json`, with
  per-spec event and matcher), or `copilot` (managed
  `.github/hooks/basicly-<id>.json` files, synced and pruned like every other
  projection).
- **Runner auto-dispatch in the harness loop**: `basicly loop advance` on a
  ready leaf provisions the worktree and dispatches the selected headless
  runner inside it; the `manual` runner preserves the block-and-resume handoff
  (this repo pins `[runner] default = "manual"`).
- **Bootstrap shims**: `.scripts/bootstrap.sh` (curl-able POSIX sh) and
  `.scripts/bootstrap.ps1` install `uv` when absent, then run the pinned
  install — one command on a machine with no Python at all.
- **Rich terminal output**: styled status lines, real tables, and `--help`
  grouped by audience (consumer / contributor / harness); piped and CI output
  stays byte-identical plain text. Adds `rich` as a runtime dependency.
- **Branding and a landing page**: a project logo, README badges, a
  GitHub-rendered architecture diagram, a root `CONTRIBUTING.md`, and a
  GitHub Pages site at <https://niksavis.github.io/basicly/>.

### Changed

- **README rewritten user-first**: overview → quick start (copy-pasteable
  install, upgrade, uninstall) → reference; `PYTHONPATH=` relics removed, every
  flag explained, hook stages vs the pre-commit framework filename clarified.
- **architecture.md now describes shipped behavior plainly**: implementation
  status markers were removed everywhere except the genuinely deferred items,
  which are collected in one section.
- `.claude/settings.json` is committed: the deny-list is tracked in git and
  carries the tool-usage hook wiring.

## v0.1.3 - 2026-07-16

Delta: v0.1.2..v0.1.3

### Added

- **Technology scoping for the catalog**: sources (skills, fragments, agents,
  hooks) may declare `technologies: [python, zsh, ...]`; an untagged source is
  universal and always ships. `basicly install --technologies python,zsh`
  records the selection under `[catalog]` in `basicly.toml`; the projection
  commands then skip non-matching sources, previously projected skills/agents
  the selection excludes are pruned, and excluded managed hooks are stripped
  from `.pre-commit-config.yaml` and `.claude/settings.json`. The tag
  vocabulary is a controlled list enforced by `catalog-lint` and every loader,
  and the stack-specific skills (`tool-uv`, `tool-zsh`, `tool-tmux`,
  `tool-starship`, `tool-wezterm`) are tagged. With no selection recorded the
  full catalog ships, exactly as before.
- **Agents as a catalog kind**: subagents are authored as composable
  `agent.yaml` sources plus shared `*.block.yaml` building blocks, projected to
  `.claude/agents/` with schema validation, composition lint (unknown block
  refs, read-only postures granting write tools, portable size cap), and
  uninstall sweep. Three core agents ship: `code-reviewer`, `test-runner`,
  `security-auditor`.
- **A `quirks` fragment category** wired to the self-improvement retro: one
  real incident, one bullet (environment/timing/platform traps).

### Changed

- **Scoped rules are single-sourced**: the Copilot `scoped_instructions`
  output was retired in favor of one scoped-rules source per target, and
  `basicly build` now sweeps manifest-tracked outputs that drop out of the
  plan, so retiring an output converges consumers instead of stranding stale
  projections.
- The committed Claude settings deny `.env*` writes in addition to reads, and
  catalog guidance was pruned/tightened to fit projection size advisories.

### Fixed

- **Feature fan-in no longer collides with self-landed children**: a parent
  feature whose children each landed and closed through their own loop
  advances build -> verify instead of failing with "no worktree session
  named"; already-merged, torn-down children count as landed.
- Projected instruction files render lint-clean (their markdownlint ignores
  were dropped), and new worktrees receive uncommitted tracker state so the
  first in-worktree commit does not trip the beads hook.

## v0.1.2 - 2026-07-16

Delta: v0.1.1..v0.1.2

### Fixed

- **Release tags could ship stale package metadata**: the v0.1.1 tag was cut
  without a version bump, so `basicly --version` at that tag prints `0.1.0`
  and consumer `install.json` files get stamped with the stale
  `basicly_version`, breaking version-based upgrade/drift detection. The
  package version is now single-sourced from `src/basicly/__init__.py`
  (hatchling dynamic version) so `pyproject.toml` and the module can no
  longer drift, and it is correctly bumped for this release. The v0.1.1 tag
  itself is left untouched; re-running `basicly install` at this tag
  refreshes a consumer's recorded version.

### Added

- **Release gate for version mismatches**: the release workflow now fails
  before publishing when the pushed tag name and the package version
  disagree, so a tag can no longer ship mismatched metadata.

## v0.1.1 - 2026-07-16

Delta: v0.1.0..v0.1.1 (documentation-only patch)

### Changed

- **`tool-br` skill**: new Common Pitfalls bullet — never commit with a guessed
  issue id; `br create` assigns a random base, so run it alone, read the
  generated id from its output, and commit separately (chaining with `|| true`
  silently swallows the hook rejection).
- **`conventional-commits` skill**: description rule now states that version
  strings and filenames (dots/uppercase, e.g. a tag name or `AGENTS.md`) can
  never appear verbatim in a commit description and must be reworded, with a
  matching invalid example.

### Added

- The full agent-file state-of-the-art research report (building-blocks table,
  phrasing rules, determinism ledger, prioritized recommendations, source
  evaluations) is persisted as a comment on epic `basicly-84v` in the tracker.

## v0.1.0 - 2026-07-15

Delta: initial..v0.1.0

### Highlights

- **One-command lifecycle**: `basicly install` performs first install *and* every
  upgrade (idempotent converge: managed core sync with provenance guards,
  overlay + `basicly.toml` scaffolding that never overwrites user content, then
  fragment/skill/hook projection with git-hook activation). `basicly uninstall
  [--purge]` is the inverse. Install also initializes a beads (`br`) tracker
  workspace with a repo-derived prefix, scaffolds VS Code tasks
  (build/skills-build/hooks-build/update/uninstall) and a consumer CI gates
  workflow (`.github/workflows/basicly-gates.yml`).
- **Complete harness loop**: `basicly loop` drives tracked issues through
  intake → classify → build → verify → ship with engine-enforced human
  checkpoints, isolated sibling git worktrees per track, a serial merge queue,
  and a bounded rework policy — all state lives in the `br` tracker.
- **Deterministic gates, consumer-appropriate**: the shipped pre-commit/pre-push
  hooks run whatever `[[verify.checks]]` each repo configures (fast at commit,
  full at push) instead of a hard-coded stack; commit messages are gated on
  Conventional Commits + a tracked beads issue id; `catalog-lint` and
  markdownlint round out the local + CI floor. A repo with no checks configured
  is never blocked by tooling it lacks.
- **Curated catalog**: 26 skills, 17 always-on/scoped fragments, and the hook
  set project from YAML sources into each agent's native format — `CLAUDE.md` +
  `.claude/rules`, `AGENTS.md` (Codex, verified against July 2026 capabilities),
  `copilot-instructions.md` + `.github/instructions`, and skills into
  `.claude/skills` + `.agents/skills` (the `.github/skills` copy was dropped:
  Copilot reads all roots, so it only tripled discovery).
- **Customization without forking**: consumer overlays add or override
  (`override: true` + `replaces`) any core fragment from
  `.basicly-local/fragments/user/`; upgrades keep them byte-for-byte.
- **Validated end-to-end** in the `terminal` repo (first real consumer):
  install → customize → upgrade → uninstall/reinstall round-trip → a full
  harness-loop track, with every defect found during the run fixed in this
  release.

### Changed

- **BREAKING (CLI):** `basicly install` replaces `init` and `update` — one
  idempotent converge command performs first install *and* every upgrade
  (materialize the bundled catalog, scaffold overlay + `basicly.toml` without
  overwriting user content, then `build` + `skills-build` + `hooks-build` with
  hook activation). The legacy-layout migration and legacy-source pruning that
  `update` performed now run inside `install`.
- Upgrades really sync the managed core now: a repeat `install` overwrites core
  files changed upstream, deletes files the bundle no longer ships, and — using
  the provenance snapshot — keeps hand-edited core files with a warning
  (`--force` overwrites them); files of unknown origin are never deleted. The
  overlay and `basicly.toml` are untouched. `hooks-build` no longer copies hook
  scripts (core content is owned by `install`) and errors when the core was
  never materialized.
- **BREAKING (catalog source format):** catalog content is now authored as YAML
  sources — skills as `core/skills/<slug>/skill.yaml` and fragments as
  `core/fragments/**/<id>.fragment.yaml` — instead of the discoverable `SKILL.md`
  and `*.fragment.md` names. The projectors render the agent-loaded `.md` files
  (`SKILL.md`, `CLAUDE.md`, `AGENTS.md`, `copilot-instructions.md`, rules and
  instructions) at the target roots only, so a broadly-scanning agent can no
  longer double-load a skill. Rendered output is unchanged except for a
  "generated" marker on projected `SKILL.md` files.

### Added

- `basicly uninstall [--purge]`: removes everything basicly manages (core,
  state, manifest-listed generated files, projected skills carrying the
  generated marker, and the managed pre-commit block — deleting the config and
  uninstalling the git hooks when nothing else remains). The overlay and
  `basicly.toml` survive unless `--purge`; the authoring repo refuses.
- Install provenance: `basicly install` writes `.basicly/state/install.json`
  (basicly version, timestamp, per-file sha256 snapshot of the managed core as
  materialized), and `basicly check` reports hand-edited/removed core files and
  an installed-vs-current version mismatch as advisory notes. The authoring
  repo records no state.
- JSON Schemas for skill and fragment sources (`core/schemas/`), referenced from
  each source via a `# yaml-language-server` header for editor/agent validation.
- `catalog-authoring` skill and an always-on authoring fragment covering how to
  write and project catalog sources.
- `basicly skills-new` and `basicly fragment-new` scaffold commands.
- `basicly catalog-lint` gate (schema validation, no `.md`-named sources, single
  `.yaml` extension), wired as a pre-commit hook and a CI step.

### Migration

- `basicly install` prunes legacy discoverable-name sources (`SKILL.md`,
  `*.fragment.md`) from the managed core, so installing basicly over a
  pre-migration hand-copied catalog cleans up the old sources automatically. The
  user overlay (`.basicly-local/`) is never touched.

### Commit delta (auto-generated)

- docs(readme): add the pinned install command for the release (basicly-zrj.16) (8fec978)
- chore(beads): close the skills root-drop (basicly-sqn) (f02f4ed)
- feat(skills)!: drop the github-skills projection root to stop copilot triple discovery (basicly-sqn) (c7e2685)
- chore(beads): record sqn claim (basicly-sqn) (d1cb968)
- chore(beads): file the skills root-drop task and copilot dedup question (basicly-sqn) (e52f04a)
- chore(beads): close the terminal acceptance with the full run writeup (basicly-zrj.15) (b1c6b39)
- chore(beads): file the loop tracker-state race (basicly-djt) (4ca1e54)
- chore(beads): close the catalog-lint ladder fix (basicly-7o8) (e2087f6)
- fix(hooks): resolve the catalog-lint cli through a consumer-safe ladder (basicly-7o8) (37b72e6)
- chore(beads): record 7o8 claim (basicly-7o8) (6b7198a)
- chore(beads): file the consumer catalog-lint hook bug (basicly-7o8) (30b1616)
- chore(beads): close the legacy overlay warning fix (basicly-v1y) (dfbb868)
- fix(loader): warn loudly when legacy fragment-md sources are present (basicly-v1y) (20c0498)
- chore(beads): record v1y claim (basicly-v1y) (db83055)
- chore(beads): file the silent overlay legacy-md ignore bug (basicly-v1y) (760e427)
- chore(beads): close the legacy engine migration fix (basicly-u9o) (a5392a9)
- fix(cli): remove the legacy vendored engine dir during install migration (basicly-u9o) (245e758)
- chore(beads): record u9o claim (basicly-u9o) (7f7afff)
- chore(beads): file the legacy engine dir migration gap (basicly-u9o) (bb30672)
- chore(beads): close the consumer ci workflow scaffold (basicly-7kh) (df1f987)
- feat(cli): scaffold a consumer ci gates workflow on install (basicly-7kh) (0dc3e87)
- chore(beads): record 7kh claim (basicly-7kh) (5317d6d)
- chore(beads): file the agent-file sota adoption epic and children (basicly-84v) (59ae564)
- chore(beads): close the config-driven hooks fix (basicly-yp3) (29dba7e)
- fix(hooks)!: pre-commit and pre-push run configured verify checks not a hard-coded stack (basicly-yp3) (82e05d2)
- chore(beads): record yp3 claim (basicly-yp3) (9c1c6d7)
- chore(beads): file the config-driven hooks bug and consumer ci workflow feature (basicly-yp3) (46c3aeb)
- chore(beads): close the lockfile rename fix (basicly-cjb) (c82e3e2)
- fix(build): pin the npm package name so worktree installs stop renaming the lockfile (basicly-cjb) (48282b7)
- chore(beads): record cjb claim and dor rewrite (basicly-cjb) (5fdefcc)
- chore(beads): close the vscode tasks scaffold (basicly-0eo) (9fbdcfd)
- feat(cli): scaffold vscode tasks for the harness operations on install (basicly-0eo) (7681cbc)
- chore(beads): record 0eo claim (basicly-0eo) (80be717)
- chore(beads): record 0eo filing (basicly-0eo) (aa54225)
- chore(beads): close the install beads-init feature (basicly-em9) (7b99899)
- feat(cli): install initializes the beads workspace with a derived prefix (basicly-em9) (5af233b)
- chore(beads): record em9 filing and claim (basicly-em9) (73a67aa)
- chore(beads): close the codex reassessment (basicly-joj) (67ce2ba)
- docs(architecture): correct codex capabilities and set codex cap allowance (basicly-joj) (2d04834)
- chore(beads): record joj claim and verified codex research (basicly-joj) (c22583e)
- chore(beads): file the projector markdownlint cleanliness follow-up (basicly-gdi) (236aa2e)
- chore(beads): close the markdownlint gate wiring (basicly-4j0) (194cb53)
- chore(hooks): wire markdownlint-cli2 into pre-commit and ci (basicly-4j0) (6899497)
- chore(beads): record 4j0 claim and worktree binding (basicly-4j0) (f09ce5f)
- docs(architecture): unwrap line rendering as accidental plus-list (basicly-4j0) (1a54f36)
- chore(beads): file the worktree package-lock rename bug (basicly-cjb) (a12f893)
- chore(beads): close the obsolete copilot size-cap split issue (basicly-4ce) (107a42a)
- chore(beads): close the consumer robustness epic (basicly-zrj.13) (cb364ae)
- chore(beads): close the verify runner robustness fix (basicly-zrj.13.2) (0dd9e20)
- fix(verify): fail cleanly on unrunnable check commands and stop scaffolding python-only checks (basicly-zrj.13.2) (725c8b3)
- chore(beads): record zrj-13-2 claim scaffold decision and dor rewrite (basicly-zrj.13.2) (1456c69)
- chore(beads): close the beads hook workspace skip fix (basicly-zrj.13.1) (c7320e2)
- fix(hooks): skip beads id check cleanly when no workspace exists (basicly-zrj.13.1) (ea1f6e0)
- chore(beads): record zrj-13-1 claim and dor rewrite (basicly-zrj.13.1) (4df376f)
- chore(beads): close the worktree hook clobber fix (basicly-zrj.13.3) (2f72656)
- fix(worktree): reinstall base checkout hooks on teardown (basicly-zrj.13.3) (898952a)
- chore(beads): record zrj-13-3 claim and dor rewrite (basicly-zrj.13.3) (a991c87)
- chore(beads): close the pushed-ref install verification (basicly-zrj.14) (0da8e63)
- docs(architecture): record verified pushed-ref uvx install (basicly-zrj.14) (95384cd)
- chore(beads): record zrj-14 claim and worktree binding (basicly-zrj.14) (8d60b4f)
- chore(beads): prune orphaned duplicate issue and normalize tombstones (basicly-joj) (1f5ce62)
- chore(beads): recover the agents-md cap reassessment issue lost in reconcile (basicly-joj) (7141402)
- chore(beads): close the lifecycle epic and set the next pickup (basicly-zrj.12) (afed186)
- feat(cli): add basicly uninstall for clean removal (basicly-zrj.12.3) (e7ccc3e)
- chore(beads): record uninstall claim and dor rewrite (basicly-zrj.12.3) (34c4c18)
- feat(cli): provenance-guarded core upgrade sync in install (basicly-zrj.12.2) (ebe2f67)
- chore(beads): record core sync claim and dor rewrite (basicly-zrj.12.2) (b26c20f)
- feat(state): record install provenance and report drift in check (basicly-8fg) (f9ff97a)
- chore(beads): record 8fg claim and dor rewrite (basicly-8fg) (83d80ca)
- chore(beads): close the install task and file the worktree hook clobber bug (basicly-zrj.12.1) (c16ede2)
- feat(cli)!: replace init and update with one-command install (basicly-zrj.12.1) (9269575)
- chore(beads): record lifecycle claims and progress notes (basicly-zrj.12) (e773393)
- docs(architecture): redesign lifecycle around one-command install and uninstall (basicly-zrj.12.4) (943d499)
- chore: close fv6 and mark basicly-8fg as the next pickup (ca52c25)
- docs(catalog): resolve dependency-confirmation and test-command ambiguities (35f809f)
- chore: close the oversized-fragments issue (4856b92)
- docs(catalog): dedupe and reframe repeated always-on guidance (763d37c)
- chore: record lce progress and ship-decision note (b721559)
- docs(catalog): tighten oversized always-on fragments under the 8000-char cap (8243d7e)
- chore: close the semantic-review issue (acef9a5)
- feat(review): add advisory agent-assisted semantic review command (357b55f)
- chore: close the projection-unification issue (8f530a3)
- refactor: unify skills hooks and build onto a shared projection engine (8dfebc1)
- chore: close the catalog-verify issue (fb2b97f)
- feat(catalog): add catalog-verify content checks and build --verify (9a9eea7)
- chore: close the enforced-by lint issue (a137619)
- feat(catalog): add enforced-by field and enforcement-pointer lint (233419e)
- chore: close git-hook-gates umbrella and mark next task (9374ba5)
- chore: close the quality-gate verification rule issue (311cf32)
- docs: strengthen the quality-gate verification rule (cc17cdb)
- feat(catalog): prune legacy sources on basicly update (3398d41)
- docs: record the catalog yaml source migration (6ba2361)
- feat(catalog): add catalog-lint gate with pre-commit hook and ci (668b9b0)
- feat(catalog): add yaml source schemas authoring skill and scaffolds (bfa7fd9)
- feat(fragments): author fragments as yaml sources (20aa7cb)
- feat(skills): author skills as yaml sources rendered to target roots (1040009)
- chore: plan the catalog yaml source migration epic (54c924e)
- feat(loop): add agent-agnostic runner adapters (7c53d00)
- feat(loop): author projected harness-loop guidance (e357427)
- chore: plan the projected orchestration guidance session (bd3317f)
- feat(loop): wire the basicly loop cli (5c18f41)
- chore: record the resume pointer for the loop cli child (3d1f5cb)
- feat(loop): add the checkpoint-gated loop state machine (5b41a30)
- chore: plan the loop state machine session (63bc631)
- fix(ci): validate the full commit message in the commit-messages gate (bb172c5)
- feat(loop): add the classify step (0ec4158)
- chore: plan the classify-step session (5b5f3e9)
- feat(loop): add the resumable loop state model (0616b22)
- chore: plan the loop engine decompose-first session (e7a75a8)
- feat(decompose): add the feature decomposer and dependency graph builder (1138657)
- chore: record next-session plan for the decomposer (basicly-onb.4) (7279c41)
- chore: close the merge orchestrator feature (basicly-onb.5) (e6d2d88)
- feat(merge): add serial merge orchestrator for harness worktrees (4894974)
- chore: record next-session plan for the merge orchestrator (basicly-onb.5) (4010f4a)
- chore: close the gate policy engine feature (basicly-onb.3) (23feb87)
- feat(policy): add gate and checkpoint policy engine (221ddd6)
- chore: record next-session plan for the gate policy engine (basicly-onb.3) (4302ddc)
- chore: close the verify runner feature (basicly-onb.2) (8aa77e1)
- feat(verify): add config-driven verify runner with br gate reporting (273abd1)
- chore: record next-session plan for the verify runner (basicly-onb.2) (b401f87)
- chore: close the work-isolation feature and its tasks (basicly-onb.1) (da90df9)
- docs(skills): add agent-agnostic worktree-isolation skill (f0c285a)
- feat(worktree): add consent-gated claude bg-isolation setting (28a5dbd)
- test(worktree): cover provision command selection and base-untouched (8252551)
- chore: record next-session findings for the worktree isolation tasks (basicly-onb.1) (d809c57)
- chore: record worktree isolation task closures (basicly-onb.1) (b54109c)
- feat(worktree): add worktree cli subcommands and config (efdaa08)
- feat(worktree): add worktree cleanup and teardown (552e575)
- feat(worktree): add sibling worktree create and provision (74ff8e5)
- chore: set the committed project settings as the bg-isolation install target in the plan (basicly-onb.1.6) (0a6e175)
- chore: track the claude bg-isolation install step in the harness plan (basicly-onb.1.6) (cc1c76f)
- chore: plan the harness epic with feature and task tree (basicly-onb) (b0f2225)
- docs: specify the harness in architecture and fill tool-br skill gaps (basicly-43l) (f38c1c4)
- chore: add committed trusted-workstation claude permissions (basicly-oda) (caf01d2)
- feat: activate git hooks on hooks-build and flag uninstalled gates (basicly-ed2.3) (17df629)
- feat: ship identity-guard in the hooks manifest (basicly-ed2.2) (3a7267e)
- fix: accept dotted beads ids in commit-msg gate and align its skill (basicly-ed2.1) (0ffe253)
- feat: enforce replaces and override validation on fragment load (basicly-q49) (6514b01)
- docs: warn against hand-rolled bulk-create loops in tool-br skill (basicly-f3m) (a77cdec)
- feat: add dogfood-gate and verification-scope rules to quality gate (basicly-zrc) (6baf504)
- docs: align section 9 with implemented init and honest git install verification (basicly-zrj.11) (7e02fa4)
- fix: prefer source catalog over stale packaged copies and dedup the walker (basicly-zrj.10) (43f8d7b)
- fix: resolve one core root from config for init and hooks (basicly-zrj.8) (ef846bc)
- fix: quote hook script path in pre-commit entry string (basicly-zrj.9) (34bebb0)
- fix: compare and edit only managed hooks in pre-commit config (basicly-zrj.7) (b9ac894)
- docs: mark init and hooks projection implemented and close gates epic (basicly-zrj.3) (13a4833)
- feat: add hooks-build and hooks-check to install the gate hooks (basicly-lku, basicly-t51) (cb787dd)
- feat: add basicly init to scaffold a consumer repo (basicly-xwt) (a2737ca)
- chore: close the packaging epic after all children complete (basicly-zrj.1) (db3c816)
- docs: mark packaging resolved and document the uvx install flow (basicly-8u2) (d1cf4ec)
- feat: bundle core catalog into the package for init to materialize (basicly-juj) (e2d1623)
- build: enable packaging with hatchling backend (basicly-8a7) (251a810)
- build(deps): promote jinja2 to a runtime dependency (basicly-8if) (e2d59b5)
- chore: break down the initial release roadmap into beads epics and tasks (basicly-zrj) (72e5c96)
- feat: add generic git identity guard hook and per-host identity setup tooling (basicly-4on) (92f9efa)
- feat: exclude scoped fragments from baselines and refresh agent config catalog (basicly-0e9) (e3df46d)
- chore: pin beads prefix and ignore transient br artifacts and document gotchas (basicly-77f) (247a7bf)
- docs: close beads issues before the resolving commit not after (basicly-fcl) (3bcd369)
- chore: close basicly-9j9 (basicly-9j9) (08e5e6a)
- fix: sort imports in test-loader and test-skills for ruff i001 (basicly-9j9) (de95c83)
- chore: close basicly-akn (basicly-akn) (eccbc38)
- feat: harden commit-msg description rules and add self-improvement retro fragment (basicly-akn) (18040c3)
- chore: close basicly-1da (basicly-1da) (95f613b)
- fix: stop cli integration tests from mutating the real repo manifest (basicly-1da) (727af06)
- chore: close basicly-sr2 (basicly-sr2) (c9c7c40)
- fix: clarify description must be entirely lowercase in commit-msg hook and skill (basicly-sr2) (25f4e7b)
- feat: support conventional commits breaking-change marker and add commit skill (basicly-sr2) (404adab)
- feat: add basicly harness distribution engine and fragment catalog (basicly-7ph, basicly-idr) (0220a35)

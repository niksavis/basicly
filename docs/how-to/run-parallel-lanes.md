# How to run several lanes in parallel

One `feature` or `epic`, many children, one worktree per child, a **serial merge
queue** at the end. This is the path `basicly loop run` does not cover — it
drives a single bead.

Prerequisite: you have shipped a single track first
([tutorial](../tutorial/first-loop.md)). Everything below assumes you know what
a phase transition and a landing look like.

## 1. Write the child plan

Children come from a plan file, not from the model's memory. The **plan gate**
requires a **list** of acceptance criteria, a scope, a declared dependency list and an end-to-end demonstration.
The engine derives required verification from scope. A token limit is optional and comes only from an explicit user request.

```toml
[[children]]
title = "Add an install note"
acceptance = ["Given a reader when they open docs/install.md then the install command is shown"]
scope = ["docs/install.md"]
depends_on = []
demonstration = "open `docs/install.md` and run the command it shows"

[[children]]
title = "Add a loop note"
acceptance = ["Given a reader when they open docs/loop.md then the loop commands are shown"]
scope = ["docs/loop.md"]
depends_on = []
demonstration = "run `basicly loop status <issue>` as `docs/loop.md` documents it"
```

- `depends_on` names **sibling titles**, not issue ids — the plan is written
  before anything is created. Write `depends_on = ["Add an install note"]` and
  that edge is recorded as a `blocks` dependency on the tracker, so `basicly tracker blocked`
  carries the ordering even between children whose scopes never overlap and
  nothing would otherwise serialize. `[]` is a declaration ("nothing blocks
  this"); omitting the key is not, and is refused.
- `budget_tokens` optionally carries an explicit user limit. Omit it when no limit was requested.
- Historical `integrity` metadata is optional. The engine selects required checks from the actual scope.
- `demonstration` is how the child is exercised end to end — a command to run, a
  request to make, or a test that goes through the consumer surface — with the
  runnable part in backticks. A child that cannot name one has no
  consumer-visible behaviour yet, which means it was sliced horizontally ("add
  the model", "add the service", "add the CLI") and nothing at verify can derive
  a check for it. Splitting it the other way is cheap here and expensive later,
  which is why the refusal is at plan time.

`acceptance` is a list even with one entry; a bare string is refused:

```text
Error: children[0] 'acceptance' must be a non-empty list of non-empty strings
```

A missing required field is refused before the engine creates children. Optional spending and historical classification fields do not require user input.

A demonstration is refused twice over — once for being absent, and once for
naming nothing anybody could run:

```text
Error: children[0] ('Add a loop note') declares no demonstration; a child that cannot name how it is exercised end to end has no consumer-visible behaviour for a check to be derived from, so split the plan differently rather than describing this one
Error: children[0] ('Add a loop note') declares a demonstration naming nothing runnable ('the docs will describe the loop'); name the command to run, the request to make or the test that exercises it through the consumer surface, backticked, as a scope glob is
```

So is a cycle in the declared graph, naming its members:

```text
Error: the declared dependency graph has a cycle through a -> b -> a
```

## 2. Preview the grouping before you create anything

```sh
basicly decompose myrepo-9vf --plan plan.toml --dry-run
```

```text
decompose (dry-run): 2 children in 2 parallel group(s)
  [group 0] #0 Add an install note
      scope: docs/install.md
  [group 1] #1 Add a loop note
      scope: docs/loop.md
sizing (D8 working-set band):
  Add an install note: 2742 tokens (scope 0 x build factor + overhead)
forecast spend (model unresolved):
  Add an install note: 916925 tokens, $0.67, 1 min — prior (0 paired record(s) for task)
verdict: within band
```

Read three things off it:

- **Parallel groups.** Children whose scopes overlap land in one group and
  run serially. Two groups of one is maximum parallelism; one group of six
  means the scopes collide and you are paying for isolation you do not get.
  The grouping reads **scopes only**, so it is an upper bound: a `depends_on`
  you declared also orders two lanes, and the group count does not show it —
  read `basicly tracker blocked` after creating them for the ordering you will get.
- **Sizing.** Each child is estimated from what its scope globs actually match.
  `scope 0` means the globs matched no file yet — greenfield, or a broken path.
- **The band verdict.** Only `REFUSED - too large, split it` blocks a dispatch.
  A refusal is a property of the *files* the scope names, not of the size of
  your change: a one-line fix in a huge module estimates the same as a rewrite.

Then create them:

```sh
basicly decompose myrepo-9vf --plan plan.toml
```

```text
decompose: created 2 children under myrepo-9vf in 2 parallel group(s)
  group 0: myrepo-9vf.1
  group 1: myrepo-9vf.2
```

## 3. Preflight — always, it writes nothing

```sh
basicly loop preflight myrepo-9vf
```

Read the final `VERDICT` and each named blocker. Preflight writes nothing.
Run it from the base checkout so it can read recorded usage and forecast evidence.

`lanes: 0 dispatchable now` can mean that worktrees are not provisioned yet.
`basicly loop run <id>` provisions the worktree of the record it drives.

## 4. Clear what the verdict named

Commit unrelated base changes before landing. The engine owns the tracker commits for loop work.
Resolve readiness, dependency, scope and work-in-progress refusals using the details in the verdict.
The task request already authorizes normal classification, decomposition and completion within that scope.
Do not request an L-level grant or mandatory budget to clear those transitions.

If the user explicitly requests a token ceiling, record it:

```sh
basicly policy budget myrepo-9vf --tokens 30000000
```

The number is an example, not a default budget. Without an explicit limit, omit that command.
Observed usage and forecasts remain available without turning either into consent questions.
An explicit exhausted limit remains a blocker until the user changes or removes it.

## 5. Run the lanes

```sh
basicly loop run myrepo-9vf.1
basicly loop run myrepo-9vf.2
basicly loop session myrepo-9vf
```

Run `basicly loop run` once for each ready child record.
Each run provisions the lane worktree and drives it to its next boundary. `basicly loop session` shows the
lanes, the pending decisions and the spend, and writes nothing. Re-run preflight
until no child is left.

Confirm a landing from the `[merged]` line, never from the exit code.
A run can stop at a named missing fact or failed gate. Read the
run's own summary block; `grep`-ing the output for `[merged]` hides a failure
whose message you did not predict.

## 6. Declare the files every lane touches

Two config declarations prevent the collision class that kills unattended runs:

```toml
[worktree]
append_only_paths = ["CHANGELOG.md"]

[worktree.regenerate_commands]
".basicly/generated-manifest.json" = ["basicly", "build"]
"docs/plan.md" = ["python", "gen_plan.py", "--fix", "--block", "counts"]
```

- **`append_only_paths`** — a file your convention has every lane append its own
  entry to, which therefore appears in no child's `## Scope`. Declaring it
  *serializes* the lanes that would collide there and makes preflight warn
  (`contend:`). Without it the collision is invisible until the merge queue
  bounces the later lanes — one rework attempt each.
- **`[worktree.regenerate_commands]`** — artifacts that are a function of the
  tree (a manifest, a lockfile, a generated block). A landing rebase whose
  conflicts are *all* keyed here is resolved by re-running **each path's own**
  command in the lane's worktree; a conflict touching anything else still
  bounces to the lane. A path only partly generated is safe to declare: if the
  rebuild leaves a conflict marker behind — the conflict was in the
  hand-authored half — the landing bounces instead of staging it.

Serializing is the second-best answer. Where the shared file can be split —
one changelog fragment per bead instead of one `CHANGELOG.md` — split it, and
the collision becomes impossible rather than merely detected.

## Run one lane without a prompt under auto mode

A worker session under auto mode runs the whole lane cycle without a prompt when it names the lane folder with `git -C`:

```sh
basicly worktree create <name> --record <record>
git -C ../<repo>.worktrees/<name> add <path>
git -C ../<repo>.worktrees/<name> commit -m "<subject> (<record>)"
git -C ../<repo>.worktrees/<name> push -u origin harness/<name>
gh pr create --head harness/<name> --fill
basicly worktree cleanup <name>
```

- Auto mode treats a lane folder as part of the project only when the user's `autoMode` settings say so. `orch automode plan` and `orch automode apply` write these entries, with the guarded landing, cleanup and tag lines (see `packages/basicly-orch/README.md`, section "orch automode").
- Run one guarded step per tool call. The classifier judges a call as a whole, so a call that bundles a safe step with a risky one is refused whole.
- `basicly worktree merge` no longer lands a lane. Merge the pull request with `gh pr merge` once CI is green on its head, then clean up the lane.
- A lane folder can hold another branch than its lane name gives. `basicly worktree cleanup` removes the lane when that branch is merged and the folder is clean. It deletes that branch too when it starts with `harness/`, no lane record names it and the base holds each of its commits. Else the branch stays, and the command gives the reason. When the branch is not merged or the folder is not clean, the command names the branch and the reason and removes nothing, also with `--force`. In such a lane `--force` also keeps the unmerged branch of the lane itself. This protection needs the lane record: in a folder without a lane record, `--force` removes the folder and its branch, merged or not.
- `basicly worktree cleanup` without `--force` keeps a lane that holds work which `git status` does not show: a used submodule, a hidden edit, another worktree inside its folder, or an unfinished rebase, `git am`, merge, cherry-pick, revert or bisect. While one of these operations is stopped in any worktree of the repository, or basicly cannot read the git folder of a worktree, the sweeps `basicly worktree prune` and `basicly worktree prune-merged` keep every lane and every branch. `basicly cleanup` and `basicly worktree cleanup` without `--force` then keep every branch. They then also delete no branch on `origin`. The message names the worktree, so finish or abort the operation there. Another worktree inside a lane folder also holds that lane in both sweeps and in `basicly cleanup`. The message gives the command that removes it. When it is locked, the message gives the reason of the lock, and the command also unlocks it. Git refuses the command while that worktree is not clean. When you moved the folder of that worktree by hand, run `git worktree repair <new path>` first. When the folder is gone and you need nothing from it, run `git worktree prune`. When git keeps the entry because it is locked, run `git worktree unlock <old path>` first. This forgets the operation for good. When you delete the lane folder by hand, the next cleanup also removes the submodule data of that lane, with each commit in it that you never pushed.
- `basicly worktree cleanup` without `--force` deletes the branch of the lane only when the history of the base holds each commit of it, also when a later commit reverted the work. The message names the last commit, so you can take the work back with `git branch <name> <commit>`. The base is its copy on `origin`, so push the base first. The local base counts only in a repository without `origin`.
- In every other case the branch of the lane stays, and the command gives the reason. A squash or a rebase makes new commits, so the branch stays after one, also when the files are the same. Read the branch with the `git log -p` command from the message. When you need none of it, run `basicly worktree cleanup <name> --force`. That command removes only the local branch and works while the lane record stays.
- A lane that is only pushed to its own branch on `origin` did not land. When no lane record names the base, the branch of the main checkout is the base. In a shallow clone, or when Git cannot compare the two, a branch that is not merged stays. The default branch, the base of a lane and a branch that has a second name always stay, local and on `origin`, also with `--force`.
- `basicly worktree create` locks the lane, so a plain `git worktree remove` refuses it. The cleanup commands of basicly lift their own lock, also when the lane lost its metadata, and on Linux the lock of a Claude Code session whose process ended. A folder that holds no branch keeps its lock, also after you moved it by hand. When the folder is gone or moved, basicly lifts only its own lock that matches the metadata of the lane. For any other lock, run `git worktree repair <new path>` when you moved the folder, or `git worktree unlock <old path>` when it is gone. basicly trusts the process list only when the name of process 1 is exactly `systemd` or `init`. In most containers and sandboxes it is another program, so basicly cannot prove there that a session ended, and the lock stays. The process list shows only its own system, so do not share a lane with a session on another system, such as Windows beside WSL. Every other lock stays, also with `--force`. `basicly worktree cleanup` then gives the reason of the lock and the unlock command. `basicly worktree prune` copies the ignored files of a lane with a left-over lock, except files that a tool makes again, such as `.venv` and `node_modules`, to `.git/basicly-preserved` before it removes the lane, as `basicly worktree cleanup` does. To remove a lane by hand, run `git worktree unlock <path>`, then `git worktree remove <path>`.
- On Linux, `basicly cleanup`, `basicly worktree cleanup`, `basicly worktree prune` and `basicly worktree prune-merged` keep a lane while another process works in its folder, also with `--force`. A process works there when its current folder, or that of one of its threads, is in the lane. A process that only has a file of the lane open does not count. The message names that process. The clean-up at the ship step and in `basicly loop kill` does the same. `basicly worktree cleanup` does not count the programs that started it, such as your shell, or a command that reads its output through a pipe, so you can call it from a shell in the lane. Other work that the same shell started in the lane holds the lane. basicly sees only the processes that you may read and that the process list of the same computer or container shows. It does not see a process that reached a subfolder of the lane through a mount of that subfolder. On macOS and Windows basicly cannot see such a process.
- `basicly worktree cleanup <name>` without `--force`, and the clean-up that a `git pull` starts, save the git-ignored files of a lane in `.git/basicly-preserved/<lane>-<id>/`, such as usage logs, build output and local config. `--force` makes no copy. `basicly worktree prune` makes a copy only for a lane with a left-over lock, so copy local config yourself before you run one of these two. A `git pull` that merges removes such a folder when it is 7 days old, the lane folder is gone and no unmerged branch of the lane is left, also when another session made it. `basicly session start` and `basicly worktree prune-merged` do the same. This is on purpose: the session that made the folder is normally gone by then. To keep a file, copy it to a place outside `.git/basicly-preserved` before the 7 days end. The output names each removed folder and its age, except when `basicly session start` does the pull: then only the log names them. `.git/basicly-removals.jsonl` also names the pull hook and, when it is known, the session that made the folder.

## Watching a lane

A dispatched lane is a subprocess of the engine, not a subagent of your session.
Four reads answer everything:

```sh
basicly loop status <id>
basicly worktree list
git -C <repo>.worktrees/<name> status --short
git -C <repo>.worktrees/<name> log --oneline main..HEAD
```

A worktree name replaces dots with hyphens: `myrepo-9vf.1` provisions
`myrepo-9vf-1`. Watching the dotted path reports "no worktree" forever.

Do **not** poll for the process. `pgrep -f "loop run <id>"` matches the waiter's
own command line, so a `until ! pgrep …` loop can never exit and reports the job
as still running long after it succeeded — and `pkill -f` on the same pattern
kills the invoking shell instead of the target. The loop keeps no side-state, so
`loop status` plus the worktree's git state is the authoritative read.

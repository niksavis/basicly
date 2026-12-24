# How to unblock a commit a hook refused

A basicly repo enforces at **commit time**: eleven git hooks across pre-commit,
commit-msg and pre-push, and a refusal at either of the first two leaves the tree
exactly as it was. Find your message below, apply the fix, re-run the same
`git commit`.

Never reach for `--no-verify`. The hook is the floor the whole harness rests on,
and skipping it moves the failure to CI or to a reviewer.

## `Commit message does not reference a tracked issue id`

```text
ERROR: Commit message does not reference a tracked issue id.
```

Every commit names the tracked issue it belongs to, as a parenthetical after the
description. File one if it does not exist yet, then re-commit:

```sh
basicly tracker write -- create "Title" -t task -p 2 --parent <parent-id> --json
git commit -m "fix(cli): stop the parser eating a trailing flag (myrepo-4f2)"
```

The id must be one the tracker holds — the hook reads the ledger, so a
plausible-looking id is not enough. This is also the first thing a fresh install
hits, because the install output itself is a commit.

## `no rank-1 floor declared`

```text
catalog lint: routing: rank-1 rate 92/99 = 92.9% (no floor declared)
catalog lint: FAILED
  no rank-1 floor declared — set `[catalog] rank1_floor` in basicly.toml below
  the measured baseline (currently 92.0%)
```

The hook measured how often the correct skill ranks first for its own eval
queries and refuses to pick your threshold for you. Set it just below the
measured rate in `basicly.toml`:

```toml
[catalog]
rank1_floor = 0.90
```

From then on it is a ratchet: a new skill whose description collides with an
existing one drops the rate and fails the commit until you make the two
descriptions distinguishable.

## `files were modified by this hook`

```text
pre-commit-script........................................................Failed
- hook id: pre-commit-script
- files were modified by this hook
```

Something in the staged set is a **generated or cached** artifact that a hook
rewrites as it runs. The usual cause on a fresh install is `__pycache__`: the
hook scripts are Python, and the `.gitignore` basicly writes covers only
`basicly.local.toml`, so a `git add -A` sweeps the `.pyc` files in and every
subsequent commit fails.

```sh
printf '__pycache__/\n' >> .gitignore
git rm -r --cached .basicly/core/hooks/__pycache__
```

If it is not `__pycache__`, run `git diff` right after the failure — the hook
already applied its repair, so staging that repair and re-committing is
usually the whole fix.

## `Stale generated files detected`

```text
Stale generated files detected. Run `basicly build` to fix.
  AGENTS.md: expected sha256:c2f9975…, found sha256:66fc965…
```

You (or an agent) hand-edited a **projected** file. `CLAUDE.md`, `AGENTS.md`,
`.github/copilot-instructions.md`, everything under `.claude/skills/`, and
`.basicly/lefthook.yml` are outputs, not sources — the fix belongs in the
fragment, and the file is then regenerated:

```sh
basicly build
```

To keep the edit, move it into the overlay first:
[customize the catalog](customize-the-catalog.md). `basicly check` is the same
comparison as a standalone command; it exits 1 on drift and 0 when clean, which
is what the scaffolded CI workflow runs.

## A verify check failed

```text
  notes-present: PASS
  always-fails: FAIL
[verify] FAIL: always-fails
```

That is your own check, wired in `basicly.toml` — fix the code it is complaining
about. Re-run just the gate without committing:

```sh
basicly verify --mode fast
```

Add `--fix` to apply each check's declared `fix_command` (formatters and other
lossless mechanical repairs) before the checks run. See
[wire up the verify gate](wire-up-the-verify-gate.md).

## `discard-guard: refusing`

The hook of the agent refuses a git command that discards work and a force push. The message
names the command and what to run in its place. When the person approved the command, the message
shows how to write the approval.

The guard reads each place where the shell runs a command: loops, conditions, functions,
substitutions, and what stands behind `sudo`, `env`, `timeout`, `xargs` or `find -exec`. It reads
a quoted text as code only behind the programs in this list:

- the shells `bash`, `sh`, `zsh`, `dash`, `ksh`, `mksh`, `ash`, `fish`, `powershell` and `pwsh`
  with `-c`, also when they stand behind an unknown program, as in `docker exec box bash -c TEXT`
- `su`, `runuser`, `script`, `flock` and `sg` with `-c`, `cmd` with `/c`, `npx` and `npm` with
  `-c` or `--call`
- `ssh`, `wsl`, `watch`, `parallel`, `eval`, `iex`, `trap`, `env`, `timeout`, `nice`, `nohup`,
  `stdbuf`, `taskset`, `xargs` and `trun`
- the texts that git itself runs: an alias with `!`, `submodule foreach`, `rebase --exec` and
  `bisect run`

Behind another program a quoted text is not code. `gh pr close 5 -c "git stash is refused"` passes.
So the guard does not see these commands:

- a command for `tmux`, `screen`, `nix-shell --run`, `python3 -c` or another program outside the list
- a here document for a shell behind another program, as in `ssh box bash <<E`
- `source` of a text that another command makes, shell aliases, brace expansion and
  `echo WORDS | xargs git`
- a program name that a command makes, as in `G="$(which git)"; $G stash`

A git command in separate words behind an unknown program is refused: `acme run git stash`. Put the
words in quotes when they are only text.

A very long or deeply nested text is refused only when it holds git and the name of a discarding
subcommand or the word `push`. Split it into several commands.

The guards for credentials, local tests and deletes through `gh api` see less. Behind `ssh`,
`docker` or another unknown program the credential guard finds only a simple command, and the other
two find nothing. Those two also do not see a command behind a `timeout` whose time is a variable.
They refuse a text that is too long to read whole when it holds the words that they look for.

## The commit is fine but the landing refuses

```text
base:      DIRTY - 7 path(s); a landing will refuse until committed
VERDICT:   not ready - base checkout is dirty
```

This is not a hook. Landing a worktree mutates the base checkout, so it counts
**untracked** files there too. Check it:

```sh
git -C /path/to/base status --short
```

If the dirt is yours, commit it. If it belongs to another session sharing that
checkout, **hold the branch until that session commits** — never `git clean`,
`git checkout --` or stash someone else's files to unblock a merge.

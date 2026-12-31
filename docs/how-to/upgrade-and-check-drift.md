# How to upgrade, check drift, and uninstall

The basicly release pins Lefthook in its artifact manifest. Re-running install
replaces an older `.basicly/bin/lefthook` (or `lefthook.exe`) with that release's
verified bundled executable and license. This upgrade needs no global Lefthook
installation or separate binary download, and preserves consumer-owned hook
configuration. Lefthook follows the basicly release you selected; it does not
silently switch to an unreviewed upstream version.

## Install options

The [README](../../README.md#install) gives the default install. It runs the latest
release script through a pipe. The scripts install `uv` when it is missing, select
Python 3.14 or later, and run `basicly install` from a versioned release wheel. They
never install unreleased code from `main`, never prompt, and add no project
dependency. A failed install exits with a nonzero status. In the pipe form, a failed
download can still exit 0, so save the script first when you need to see that failure.

### A pinned release or explicit failure handling

Save the script first. Then you can see a download failure and pass arguments:

```sh
installer=$(mktemp)
curl -fsSL https://niksavis.github.io/basicly/install.sh -o "$installer"
sh "$installer" --ref v0.81.12
rm -f "$installer"
```

```powershell
$installer = Join-Path ([IO.Path]::GetTempPath()) (([guid]::NewGuid().ToString()) + '.ps1')
Invoke-WebRequest https://niksavis.github.io/basicly/install.ps1 -OutFile $installer -ErrorAction Stop
& ([scriptblock]::Create((Get-Content -Raw $installer))) -Ref v0.81.12
```

Leave out `--ref` or `-Ref` to install the latest release. The PowerShell form runs the
saved script as a script block, so a restrictive execution policy does not block it.

### The release wheel, with uv already installed

```sh
uvx --python '>=3.14' --from https://github.com/niksavis/basicly/releases/download/v0.81.12/basicly-0.81.12-py3-none-any.whl basicly install
```

### Offline

Copy the [release wheel](https://github.com/niksavis/basicly/releases) to the machine.
Run the same `uvx` command once on that machine while it is online, so uv caches the
Python dependencies. Then run it offline:

```sh
uvx --offline --python '>=3.14' --from ./basicly-0.81.12-py3-none-any.whl basicly install
```

The package carries the pinned Lefthook binaries for each platform. Install writes only
the executable for this machine, with its MIT license, into the ignored `.basicly/bin/`.
Neither the package build nor `basicly install` downloads Lefthook.

### From a source checkout

Release wheels replace direct Git installs of the engine. To develop basicly itself,
follow [the development setup](../../CONTRIBUTING.md#development-setup).

## Upgrade

### Markdown gate prerequisites

A first install in a repository without `package.json`, `basicly.toml` and
`markdownlint-cli2` turns the markdown gate off. It writes `[hooks.markdownlint]` with
`enabled = false` into the new `basicly.toml` and prints how to turn the gate on.

In every other repository the markdown gate is enabled by default. The hook refuses a missing `markdownlint-cli2`
entry point or an unusable Node runtime. Install runs the same prerequisite check before
writing files, including with `--dry-run`.

If your repository already declares and locks `markdownlint-cli2`, restore its packages:

```sh
npm ci
```

Otherwise, get the repository owner's approval before adding the dependency:

```sh
npm install --save-dev markdownlint-cli2
```

Commit the package files. For a missing Node runtime, install Node, for example with
`nvm install --lts`. On WSL, the hook refuses a Windows Node reached through `/mnt`.
Install never adds dependencies.

The enabled hook runs without positional file arguments, so the repository must select
inputs in `.markdownlint-cli2.jsonc`, `.markdownlint-cli2.yaml`, `.markdownlint-cli2.cjs`
or `.markdownlint-cli2.mjs`. Keep an existing configuration and its input and rule choices.
Style-only `.markdownlint.json` files configure rules, not CLI2 inputs. When a repository has
no markdownlint configuration, the first install writes a `.markdownlint-cli2.jsonc` that
ignores only the files that basicly generates. Your own files keep every default rule.
Later installs refresh that file until you edit it.

For a throwaway tutorial repository with a clean `README.md`, an explicit owner choice is:

```json
{"globs": ["README.md", "NOTES.md"]}
```

Put this in `.markdownlint-cli2.jsonc` only when no CLI2 configuration already exists.
It keeps every default rule enabled and selects only these consumer files. Choose the
inputs for your real repository deliberately; this example does not claim coverage of
all Markdown or generated files. The first commit lints the real README; the later
`NOTES.md` change is also checked. Commit the configuration with your package files.

A repository owner can explicitly opt out in configuration:

```toml
[hooks.markdownlint]
enabled = false
```

The hook and install then print `markdownlint: opted out by hooks.markdownlint.enabled=false`.
They read `basicly.toml`, sorted `basicly.d/*.toml`, then `basicly.local.toml`. Later settings
win. A malformed setting refuses. A technology selection excluding Node omits this gate
and needs no markdown runtime. `hooks-build --runtime-only` also remains available without Node.

### Optional compiler verification cache

Existing consumers continue to execute verification freshly. To enable local
reuse of proven Pyright results after upgrading, set `cache = true` under
`[verify]` and declare `reuse = "pyright"` on supported checks. Unsupported
commands and tests remain fresh. Use `basicly verify --no-cache` for an explicit
fresh run. See [the verification cache](wire-up-the-verify-gate.md#reuse-compiler-results-across-commands)
for input guards, evidence and runtime limits.

### Protected agent configuration

An agent sandbox can protect `.codex`, `.agents` and the Git hook directory even
when ordinary source edits are allowed. Install checks planned catalog,
instruction, skill, Codex configuration and Git hook changes before updating the
repository. It skips unchanged protected outputs. Unchanged Git launchers and
foreign hook backups are left in place.

If preflight refuses access, it names the destination and the normal command to
retry. For an upgrade you already authorized, the agent requests task-scoped
execution review for that command in the same checkout. The standalone CLI
cannot grant itself access; you can also run the command from your own terminal.
This retry keeps hooks, signing, loop checkpoints and dotenv protections active.
It does not require changing a machine-wide permissions profile.

### From v0.24.1: tracker compaction

Post-merge tracker hooks now report pending shards without folding, staging or creating
commits. Re-running install replaces the managed hook behavior while preserving foreign
hooks and consumer settings. The existing `fold_on_merge = true` setting enables the
read-only reminder. The standalone tracker's `update --fold-on-merge` refreshes its marked
hook block in the same way.

Run `basicly tracker fold` explicitly outside Git hooks when the reminder names pending
shards. The harness loop already folds at its explicit tracker commit boundaries.
Standalone consumers run `basicly-tracker compact .basicly/ledger` and commit the result
through their normal Git checks. Pending shards remain readable until compaction.

### Re-run install

There is no `update` command. **Re-running install *is* the upgrade** — it is
idempotent and converges the repo onto whatever version you pin:

```sh
uvx --from https://github.com/niksavis/basicly/releases/download/v0.81.12/basicly-0.81.12-py3-none-any.whl basicly install
```

`uvx` is one of three ways to reach the same verb, not the command itself:
`uv run basicly install` works inside a checkout of basicly itself, and a bare
`basicly install` works once the executable is on `PATH` (put it there with
`uv tool install`). Install syncs the catalog into your repo; it never puts
`basicly` on `PATH`.

The first line tells you what moved in the managed catalog:

```text
Synced core catalog at .basicly/core: 0 new, 0 updated, 0 removed, 147 unchanged
```

Your overlay is not in that count. `.basicly-local/`, `basicly.toml`, and any
scaffolded file you have edited are left alone — install reports
`already exists; left unchanged` for each. One exception keeps CI away from tracker
records: in `.github/workflows/basicly-gates.yml`, install removes the
`tracker-commit-msg.py` step and adds `--ci` to `verify --mode full`, prints
`Migrated` for each change and keeps your previous copy as `.basicly-bak`. When the
workflow still reads records in a shape install does not know, install changes nothing,
names the line and the fix, and exits 1. `basicly check` names every such line in
`.github/workflows` and exits 1. A file you added to the *managed*
tree is kept but warned about on every run:

```text
Warning: files of unknown origin in the managed core were kept
(move yours to the overlay; core is managed by basicly install)
```

A repository that an old release installed can have no `.basicly/state/install.json`.
Install then compares each managed file with every version that an earlier release
shipped. It updates a file that matches one, and it removes the file when this release
dropped it. A file that matches no shipped version is a hand edit, and it is kept
unless you pass `--force`. When a kept file would mix kit modules that cannot load
together, install refuses before it writes anything and names the kept files.

Confirm the repo actually converged. The version that wrote your generated files
is recorded in `.basicly/state/install.json`, and `basicly status` compares it
against the engine you just ran — `(matches engine)` is the line to look for:

```text
engine: basicly 0.8.0
catalog: installed by basicly 0.8.0 at 2026-08-07T17:15:18Z (matches engine)
drift: generated files up to date
```

## Check drift

`basicly check` re-renders every manifest-tracked output and compares hashes. It
exits **1** when something drifted and **0** when clean:

```text
Stale generated files detected. Run `basicly build` to fix.
  AGENTS.md: expected sha256:c2f9975…, found sha256:66fc965…
```

```text
All generated files and manifest are up to date.
```

`basicly check` covers the instruction files and path-scoped rules only. Skills,
output styles, subagents, hooks and the permissions allow and deny lists have their own
checks, all of which exit 0 when in sync:

```sh
basicly check
basicly skills-check
basicly styles-check
basicly agents-check
basicly hooks-check
basicly permissions-check
```

```text
Projected skills are up to date in .claude/skills, .agents/skills.
Projected output styles are up to date in .claude/output-styles.
Projected agents are up to date.
Projected hooks are up to date.
Projected permissions allow and deny lists are up to date.
```

Install scaffolds `.github/workflows/basicly-gates.yml` to run this in CI, and
`.vscode/tasks.json` to run it from the editor. Both wrap the same pinned
commands.

## Keep every committer working

The projected git hooks run `uv run python …`, so **every** committer to the repo
needs uv on `PATH` and Python 3.14+ — not just whoever ran install. Diagnose it
before it bites at commit time:

```sh
basicly hooks-check
```

The harness loop needs nothing further. The work tracker is an append-only event
ledger the repository owns and commits, so there is no binary to install and no
version to keep in step across a team.

## Uninstall

```sh
uvx --from https://github.com/niksavis/basicly/releases/download/v0.81.12/basicly-0.81.12-py3-none-any.whl basicly uninstall
```

This removes everything basicly manages — the managed core, install state,
generated instruction files, projected skills and subagents, and the managed
hooks. Your overlay, `basicly.toml`, and your own content survive.

Add `--purge` to also remove the overlay, `basicly.toml`, and the scaffolded VS
Code tasks and CI workflow — the last two only while still unedited.

Uninstall does not remove the basicly lines in `.gitignore` and `.gitattributes`, or the
agent settings and output styles in `.claude/` and `.codex/`. Remove those by hand.

The tracker is not basicly's to delete: `.basicly/ledger/` and your record history stay
either way.

## Lefthook after a clone

Lefthook is installed at `.basicly/bin/lefthook` (`lefthook.exe` on Windows).
The directory is ignored, so a fresh checkout restores the packaged runtime
before checking hook configuration:

```sh
basicly hooks-build --runtime-only
basicly hooks-check
```

Use the repository's pinned basicly invocation if `basicly` is not on `PATH`:

```sh
uvx --from https://github.com/niksavis/basicly/releases/download/v0.81.12/basicly-0.81.12-py3-none-any.whl basicly hooks-build --runtime-only
uvx --from https://github.com/niksavis/basicly/releases/download/v0.81.12/basicly-0.81.12-py3-none-any.whl basicly hooks-check
```

In a basicly source checkout, use `uv run basicly` instead. Prepare the Lefthook
archives as described in [Contributing](../../CONTRIBUTING.md#development-setup)
first if the runtime command reports missing build artifacts.

Codex's generated-file hook matches `apply_patch`, leaving shell tools available
to run these repair commands. A missing runtime prints the repair steps, and the
installed agent instructions tell the agent to run them and retry. Keep the hooks
enabled: after setup, generated-file edits remain refused.

### When Lefthook replaced the git hooks

A plain `lefthook run` or `lefthook install` writes its own launchers over those of
basicly. The basicly checks then do not run, and `basicly hooks-check` fails and names
the hooks. `basicly hooks-build` does not move a file that it did not write. It changes
nothing, exits 1 and prints both commands. Copy them from the message: they run the
version of basicly that asks. For one hook they are:

```sh
basicly hooks-build --back-up pre-commit
basicly hooks-build --keep pre-commit
```

- `--back-up` is right when Lefthook wrote the hook. The file moves to
  `basicly-backup` in the hooks folder. The basicly launcher starts Lefthook itself,
  so the jobs in `lefthook.yml` still run. It also moves a hook that you kept before, so
  it takes back an earlier `--keep`.
- `--keep` is right when you wrote the hook. It runs before the basicly checks. A Lefthook
  launcher that you keep runs the checks twice.

A repository that used Lefthook before basicly gets this question once per clone.
`basicly install` writes all other files, asks the same question and exits 1.

`hooks-build` finds the word `lefthook` outside a comment line. It does not find a hook
that starts Lefthook through another script. It keeps such a hook and runs it.

`basicly worktree create` and `basicly worktree cleanup` leave the git hooks as they are
when another version of basicly installed the repository. They print both versions and the
command that repairs the difference.

### What the runtime command changes

The first command installs only the pinned executable and MIT license from the
basicly package. It preserves hook configuration and does not activate Git hooks.
The second command checks configuration without rewriting it. Install adds this
setup to the standard scaffolded hook-check command during an upgrade, retaining
consumer steps and backing up the previous workflow. Custom CI commands should
add the same runtime setup before `hooks-check`.

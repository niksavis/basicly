# basicly-tracker

The tracker keeps your work records in your git repository.
It runs without the basicly harness or third-party runtime packages.
It includes a CLI, a board for people, agent skills, a plugin exporter and MCP tools.

Start in local mode.
The records are files in `.basicly/ledger/`, and you commit them with your code.
Local mode needs no server and no remote, and every clone gets the records.

Choose a [vault](#use-a-vault) instead when one of these is true.
A vault is a separate git repository that holds only records.

- Several code repositories share one backlog.
- The code repository is public and the backlog must stay private.
- Several machines must see a claim before anyone pushes code.

## Install

You need git, [uv](https://docs.astral.sh/uv/) and Python 3.14 or later.

```sh
uv tool install 'git+https://github.com/niksavis/basicly@v0.81.12#subdirectory=packages/basicly-tracker'
```

## Install with a coding agent

Copy this prompt into a coding agent that runs in the root of your git repository.

```text
Install the basicly work tracker in this git repository, as
https://github.com/niksavis/basicly/blob/main/packages/basicly-tracker/README.md
describes. Do these four steps in order. When a command fails, stop and show me its output.

1. Install. Run these two commands:
   uv tool install 'git+https://github.com/niksavis/basicly@v0.81.12#subdirectory=packages/basicly-tracker'
   basicly-tracker init --scope project
   Tell me which files the second command wrote in my home folder.
2. Configure. Choose a short id prefix from the name of this repository and set it.
   It starts with a letter and holds only lowercase letters and digits:
   basicly-tracker config .basicly/ledger set prefix PREFIX
   Do not choose my holder name. Tell me to run `git config basicly.holder NAME`,
   and that the ledger shows this name to everyone who can read the repository.
3. Use. List the work that can start, and tell me how many records it shows:
   basicly-tracker ready .basicly/ledger
4. See. Start the page in the background:
   basicly-tracker serve .basicly/ledger
   When the port is taken, add --port with a free port. Check that the printed URL answers.
   Then give me the URL and the command that starts the page again.

Commit nothing. I review the new files first.
```

## Local mode from start to close

Run these commands from the root of your git repository.
Each command in this section exits with code 0.
The examples use a repository in a folder named `clock`.
Each output block shows some of the lines that the command above it prints.

### 1. Set up the repository

```sh
basicly-tracker init --scope project
git config basicly.holder dev-sam
```

```text
tracker: created the ledger .basicly/ledger
tracker: the id prefix is clock, from the folder name 'clock'; change it with `basicly-tracker config .basicly/ledger set prefix NAME`, or pass --prefix NAME to create
tracker: commit-msg now refuses a code commit on a record you do not hold
```

The holder is the name that a claim records.
Choose a pseudonym, because the ledger is committed.

### 2. Create a record

```sh
basicly-tracker create .basicly/ledger --title "Fix the flaky clock test" \
  --field issue_type=task \
  --description "## Context
When the suite runs in parallel, the clock test fails." \
  --acceptance "When the suite runs with -n 8, the clock test shall pass."
```

```text
"record": "clock-9r6z",
"schema": "basicly.tracker.create.v2"
```

Your record gets a different id.
Use it in place of `clock-9r6z` in the next commands.

### 3. Review it

A review says how you will check each acceptance criterion.
The `criterion` text must be the same as in the record.

```sh
basicly-tracker review .basicly/ledger clock-9r6z --evidence '{"checks": [{"criterion": "When the suite runs with -n 8, the clock test shall pass.", "command": ["pytest", "-n", "8"], "expected": "all tests pass"}]}'
```

```text
"appended": true,
"schema": "basicly.tracker.review.v1"
```

### 4. Claim it

```sh
basicly-tracker claim .basicly/ledger clock-9r6z
```

```text
"appended": true,
"schema": "basicly.tracker.claim.v2"
```

### 5. Confirm the result

A confirmation says what you saw when you ran each check.

```sh
basicly-tracker confirm .basicly/ledger clock-9r6z --evidence '{"checks": [{"criterion": "When the suite runs with -n 8, the clock test shall pass.", "command": ["pytest", "-n", "8"], "result": "12 passed", "exit_code": 0}]}'
```

```text
"appended": true,
"schema": "basicly.tracker.confirm.v1"
```

### 6. Close it

```sh
basicly-tracker close .basicly/ledger clock-9r6z --reason "The clock test passes with -n 8."
```

```text
"appended": true,
"schema": "basicly.tracker.close.v2"
```

### 7. Commit the code with the records

Name the record in the commit subject.

```sh
git add -A
git commit -m "fix: make the clock test stable (clock-9r6z)"
```

## Local states

| State | You run | Exit | Message | Next |
| --- | --- | --- | --- | --- |
| No ledger yet | `basicly-tracker ready .basicly/ledger` | 1 | `.basicly/ledger is not a ledger directory` | `basicly-tracker init --scope project` |
| No git repository | `basicly-tracker init --scope project` | 1 | `so nothing was written` | `git init`, then `basicly-tracker init --scope project` |
| First run | `basicly-tracker init --scope project` | 0 | `created the ledger .basicly/ledger` | `basicly-tracker create` |
| Second run | `basicly-tracker init --scope project` | 0 | `pinned the ledger to tracker` | Nothing, the records stay |
| Clone of a repository with a ledger | `basicly-tracker init --scope project` | 0 | `commit-msg now refuses a code commit` | `basicly-tracker ready .basicly/ledger` |

## Use a vault

Everyone who can read a vault can read all its projects.

For an existing local tracker, keep using its current storage until migration passes.
Use the migration reference before switching an existing ledger.
Never attach existing history by writing vault configuration alone.

For a new repository and an empty vault, initialize and attach explicitly.
Run these commands from the repository root.
Replace the vault address and prefix with your choices.

```sh
basicly-tracker vault-init --vault VAULT-ADDRESS --prefix PROJECT-PREFIX
basicly-tracker vault-init --vault VAULT-ADDRESS --prefix PROJECT-PREFIX --yes
```

The first command previews publication.
The confirmed command publishes genesis and attaches only after its safeguards pass.
In a checkout with no tracker, `--yes` without `--prefix` refuses before it pushes, because it would attach nothing.

Run the same two commands to attach a second repository to an existing vault, with a new prefix for that repository.
The first command then says `joins an existing vault` and names the prefixes in it, so you can see a wrong address.
The second command writes only to the repository.
It refuses a prefix that the vault already holds.
For a second clone of an attached repository, run `git pull`.

Existing history requires the migration procedure instead.
A vault attachment uses `.basicly-tracker.toml` and a frozen `.basicly/ledger` guard.
Keep that guard intact.
Keep `.basicly/ledger-archive/` until you retire it.
To retire it, run this command.

```sh
basicly-tracker migrate .basicly/ledger --to-vault --retire --prefix PROJECT-PREFIX
```

The command verifies every event against the vault again.
It then marks the guard as retired and removes the archive.
Commit both changes.
After a retire, a check refuses the archive if it comes back.

## Install options

Plain `basicly-tracker init` installs the tracker skills for the user, under `~/.claude/skills/` and `~/.agents/skills/`.
It leaves repository files alone.
`--user` and `--scope user` select the same scope.
Repository options such as `--into` and `--sandbox` select project installation.
An explicit user scope refuses repository options before writing files.
The installer refuses to overwrite a skill it does not own.

This command writes only the tracker skill, to `.agents/skills/tracker/` in the repository.
Codex and Copilot read that folder.

```sh
basicly-tracker init --repo-skills
```

## Register agent tools

MCP exposes discoverable tools with typed input fields.
The adapter calls the existing tracker CLI and preserves its admission and refusal rules.
It uses the [MCP stdio transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports).
Each server process binds to one repository root.
Tool arguments cannot select another repository, vault, prefix or identity.

Print registration for the client you use.
The default scope is the user.

```sh
basicly-tracker mcp-config --client codex --repository "$PWD"
basicly-tracker mcp-config --client claude --repository "$PWD"
basicly-tracker mcp-config --client copilot --repository "$PWD"
```

Merge the returned `configuration` into its named `destination`.
Preserve unrelated settings and existing server entries.
The command prints configuration and writes nothing.
Use `--name` to distinguish registrations for different repositories.
Keep user configuration private because it contains the repository's local path.

Codex requires `env_vars` to forward tracker identity and state selection into MCP.
The generated configuration includes that field.
Each client configuration forwards the holder and optional state locations.
Copilot reads `~/.copilot/mcp-config.json` for the user and `.github/mcp.json` for a project.
It also reads `.mcp.json`, which is shared with Claude, and an entry with the same name there wins.
A Copilot session needs no tracker session of its own: the tracker uses the id that Copilot sets.
The server and Git hooks must use the same state location to share the machine writer identity.
The [Codex MCP guide](https://developers.openai.com/codex/mcp) describes the configuration.
The [Claude MCP guide](https://code.claude.com/docs/en/mcp) describes its client configuration.

Set `BASICLY_HOLDER` to the holder name you choose.
The foreground launcher creates a unique tracker session for each new client process.
The launcher and generated MCP configuration identify the client as a coding agent.
The agent, its MCP children and its Git hooks must receive that same identity.

```sh
basicly-tracker agent -- codex --no-daemon
basicly-tracker agent -- claude
```

Use Codex's `--no-daemon` option to isolate the new client's environment from an existing shared server.
The launcher does not change an already-running desktop client or shared agent server.
Those clients need their supported environment configuration for each separate agent session.
Do not persist one shared `BASICLY_TRACKER_SESSION` value in client registration.
A missing session causes the existing vault claim refusal.

For an intentional resume, pass the previously recorded tracker session explicitly.
Choose the corresponding client conversation when it resumes.
Provider conversation ids and tracker session ids remain separate.

```sh
basicly-tracker agent --session EXISTING-SESSION -- codex --no-daemon resume
```

An agent discovers tools, finds work, creates or refines a record, reviews it and claims it.
Only a settled successful claim authorizes work.
Then the agent sets `status` to `in_progress` through `tracker_update`.
Use `add_labels` and `remove_labels` to change labels without replacing unrelated labels.
Only an agent can remove `refine`, after the record passes its readiness check.
It confirms observed evidence before closing the record.
Every tool result preserves the command's exit code and tracker report.
Inspect `isError`, `exit_code` and pending status before continuing.

The CLI remains available when an agent has no MCP client.

```sh
basicly-tracker ready .basicly/ledger
basicly-tracker show .basicly/ledger RECORD-ID --view current
basicly-tracker claim RECORD-ID
basicly-tracker update .basicly/ledger RECORD-ID --status in_progress
basicly-tracker comment RECORD-ID --text "What changed"
basicly-tracker sync
```

These claim and comment forms use vault configuration from the repository root.
The [command reference](../../.basicly/core/kit/tracker/REFERENCE.md) also covers local ledger forms.

## Install per repository

The optional sandbox mode bundles the same tracker and agent adapter in one Python archive.
It writes repository skills and needs no user installation.

```sh
uvx --from git+https://github.com/niksavis/basicly@v0.81.12#subdirectory=packages/basicly-tracker basicly-tracker init --sandbox --with-instructions
python3 .basicly/tracker.pyz mcp --repository "$PWD"
```

`--with-instructions` updates existing agent instruction files with a marked tracker block.
When no instruction file exists, it prints the block for the file your agent reads.
It preserves unrelated instructions.
Print project registration with `--scope project`.
Add `--sandbox` when registering the repository bundle.
Use `--python` when the client needs a different interpreter command.
Project configuration uses relative paths.
Run its client from the repository root.
The tracker never silently replaces existing client configuration.

## Use with the basicly harness

The basicly harness ships the same kit, adapter and its `work-tracker` skill.
Use its installed tracker rather than creating another tracker or vendored copy.
Launch the installed adapter from the repository root.

```sh
python3 .basicly/core/kit/tracker/mcp_server.py --repository "$PWD"
```

Print client registration directly from the installed kit when no standalone package is installed.

```sh
python3 .basicly/core/kit/tracker/mcp_config.py --client codex --repository "$PWD"
```

The existing `basicly tracker` commands remain available.
The harness provides the same foreground launcher.

```sh
basicly tracker agent -- codex --no-daemon
```

Existing headless dispatch preserves its inherited owner context.
Provider conversation ids do not automatically become tracker session ids.
Installing the standalone tracker does not install the harness.

## Human board and portable plugin

The package includes the human board and HTTP API.

```sh
basicly-tracker serve .basicly/ledger
basicly-tracker plugin --out ./tracker-plugin
```

The plugin exports agent guidance, the command reference and a bundled `scripts/tracker.pyz`.
That archive includes the same MCP adapter.
Export refuses an existing destination without changing its contents.
The bundle requires Python but no installed tracker or basicly engine.

The [command reference](../../.basicly/core/kit/tracker/REFERENCE.md) covers imports, process evidence and migration.
The [format specification](../../.basicly/core/kit/tracker/SPEC.md) describes storage and ownership rules.

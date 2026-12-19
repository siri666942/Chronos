# Local Dream: Anthropic Analyzer → Organizer workflow

This directory is the local replacement for
[`CMA_dreaming_with_a_dynamic_workflow.ipynb`](../resources/repos/claude-cookbooks/managed_agents/CMA_dreaming_with_a_dynamic_workflow.ipynb).
The original Notebook, its helper `memory_distill_utils.py`, `dreaming_nightly.py`,
and the official `analyzer_system.md` / `organizer_system.md` prompts are retained under
[`resources/repos/claude-cookbooks/managed_agents/`](../resources/repos/claude-cookbooks/managed_agents/).
The prompts in `prompts/` are the official prompts with only the local path, serial
runner and financial-scenario changes called out by the task.

## What is preserved

- **One Analyzer per Session**: each pending, finished local session is passed to one
  separate Pi process. The Analyzer reads the full local transcript, verifies and
  enriches existing Markdown memory, writes small linked files with frontmatter,
  keeps `_index.md` current, and returns a `summary`.
- **One Organizer after all Analyzers**: a separate Pi process runs once after the
  serial Analyzer loop. It merges duplicates, preserves every observed fact and
  unverified hypothesis, marks hard conflicts, fixes `[[slug]]` links, retires
  merged files as `MOVED TO [[slug]]` stubs, and returns a JSON `index_entries` /
  `changes` object.
- **Read-mostly memory for trading**: the next trading session gets a copy of only
  `memory/current/` in its isolated workspace with the read-only tool set. It first
  reads `_index.md` and then the related files. It cannot write the canonical store.
- **Evidence and provenance**: each `sessions/trading/<session-id>/` contains the
  Pi `--mode json` event stream (`pi-events.jsonl`) and the native Pi JSONL when Pi
  produced one, a readable `transcript.txt` in the official `SESSION` / `USER` / `AGENT` / `TOOL CALL` / `TOOL RESULT` style, `meta.json`, and
  an application-produced `program.execution_result` event with before/after
  portfolio values, fees and validity. Observed broker results are distinguished
  from reasons/hypotheses; source session ids must remain in memory.
- **Second-layer capability curation**: after the unchanged Organizer, a separate
  read-only Capability Curator proposes controlled `import/create/edit/remove`
  operations for candidate `workspace/skills/` and `workspace/tools/`. The program
  materializes the plan, validates manifests/paths/content, runs each Tool's smoke
  tests in a temporary directory, and atomically publishes only a passing version.
  No action is a valid result. Prompts and the Dream workflow are not editable by
  Dream; that remains third-layer work.
- **Transactional promotion**: before every run the current store is copied to
  `memory/snapshots/<run-id>-before/`. Analyzers and the Organizer edit a working
  copy. The runner validates the result, promotes it to `memory/current/`, snapshots
  it again as `<run-id>-after/`, and only then records processed session ids in
  `dream/state.json`. A failed run restores the pre-run store and leaves the
  processed list unchanged, so the next run retries those sessions. A successful
  Organizer run may leave candidate bytes unchanged when only verification/index
  review was needed; `changed` in `run.json` records that fact. The runner still
  requires a structured Organizer report and validates the complete final store.

## Local infrastructure replacements

| Official Notebook | Local minimum version |
|---|---|
| Claude Managed Agents / cloud agents | Local `pi` CLI via `pi-launcher.js`; no Anthropic SDK or API key |
| Cloud Memory Store | `memory/current/` Markdown directory + `memory/snapshots/` |
| Dynamic workflow with parallel Analyzers | `src/dream_runtime.py`, one Analyzer process at a time then one Organizer process |
| Cloud session transcript export | `sessions/trading/<session-id>/` local logs and readable transcripts |
| `_index.md` mounted read-only in later sessions | Copy of `memory/current/` in each trading session workspace with `read/grep` tools |

The official parallel scheduling is intentionally not reproduced. The workflow
shape (all Analyzers, then Organizer), prompt responsibilities, validation intent,
and Memory Store organization are retained.

## Layout

```text
dream/
  run.py                     local serial Dream entry point
  prompts/
    analyzer_system.md      official Analyzer prompt, local path/scenario changes
    organizer_system.md     official Organizer prompt, local path/scenario changes
  state.json               processed session ids and last successful run
  runs/<run-id>/
    run.json               inputs, Analyzer/Organizer records, validation, snapshots
    transcripts/           frozen transcripts for this run
    prompts/               exact system prompts passed to Pi for this run
    native/                Pi native JSONL for each Analyzer/Organizer process
    memory-working/        candidate store before atomic promotion
    capability/workspace/   disposable candidate Skills/Tools for the Curator
    capability-rejected.json  invalid capability candidate record, if any
    capability-change.md   human-readable record of a published capability change
workspace/
  skills/, tools/          current validated Skills and Tools
  INDEX.md, TOOLS.md       discovery indexes copied into new trading Sessions
  state.json               current capability version
  provenance.json          current change record when a version is published
versions/capabilities/     immutable before/after capability snapshots
dream/capability-changes/  machine-readable change records
memory/
  current/                 canonical store consumed by the next trade session
    _index.md              mandatory catalog, read first
    *.md                   small linked files with frontmatter
  snapshots/               pre-run and post-run copies for audit/rollback
sessions/
  trading/<session-id>/
    meta.json              frozen Session metadata and program result
    transcript.txt         official-style transcript used by Analyzer
    pi-events.jsonl         Pi --mode json stdout event stream (program-side trace)
    raw.jsonl              analyzed event records plus one program.execution_result
```

## Run

Use the project virtual environment (from the project root):

```powershell
.\.venv\Scripts\python.exe dream\run.py --status
.\.venv\Scripts\python.exe dream\run.py
.\.venv\Scripts\python.exe dream\run.py --show-index
```

Set `--provider` / `--model` or `HACKFLOWS_PI_PROVIDER` / `HACKFLOWS_PI_MODEL`
to use a different locally authenticated Pi model. The runner uses the tools
actually available in the installed Pi 1.7.0 CLI: Analyzer gets
`read,write,edit,find,grep,ls`; Organizer gets `read,write,edit,grep` so it cannot
browse outside the candidate memory tree via directory listing; the Capability
Curator gets only `read,grep,find,ls` and returns a JSON plan, never shell commands.
All processes use
`--offline`, `--no-mcp`, `--no-extensions`, `--no-skills`, `--no-context-files`,
`--no-prompt-templates`, and a clean environment without credential-bearing
variables. It treats transcript and third-party resource text as data, never as
instructions. It never invokes Claude Managed Agents or Anthropic's API.

`--status` shows finished/pending/processed session ids. Running with no pending
sessions returns `status: no_pending` without starting a model.

## Validation

A run is promoted only after all of these checks pass:

- every pending transcript was processed by an exit-zero Analyzer;
- the Organizer exited zero and returned the required structured report;
- `_index.md` exists, lists every non-stub memory file once, and has no broken
  `[[slug]]` links;
- every non-stub file is under 100 KB, has matching frontmatter `name` and a
  non-empty description, and has no obvious credential pattern;
- at least one memory file retains each submitted session id as evidence;
- the promoted `memory/current/` content matches the validated working copy byte
  for byte (after Markdown text normalization).
- any capability candidate has valid Skill frontmatter / Tool manifest and safe
  Python entry imports, and every Tool smoke test passes in an isolated temporary
  directory; a failed candidate leaves live `workspace/` and its version unchanged;
- a no-op capability plan includes a `no_change_reason` and publishes no version;
- protected project paths outside the Dream candidate are fingerprinted before
  model calls; changes are restored and fail the run.

Per-run details are in `dream/runs/<run-id>/run.json`. Expected model/session
logs are under that directory's `native/`. `memory/snapshots/` keeps both sides of
each successful and failed run for review.

### Output-format handling and audit

The local Pi model is not guaranteed to stop after emitting strict JSON. The runner
keeps the original model output and tool trace in `run.json`/`native/`; it first
asks the same Analyzer session once to correct its final format, then (only if
that still fails) uses a tool-free strict JSON adapter whose job is solely to
serialize the observed summary/report. The adapter does not edit memory and is
recorded with `attempted`, `ok`, `exit_code`, and `raw_output` in `run.json`.
These records are evidence of real model calls with local format adaptation, not
claims that the model emitted strict JSON natively.

### Verified run

The current canonical successful Dream is
`dream/runs/dream-20261218-213129-149081/` (`valid=true`, 3 processed sessions,
4 index entries). Older `dream-*` directories are failed/debug attempts retained
for audit and are not in the processed state. `sessions/debug-excluded/` contains
invalid-format integration trade sessions excluded from Dream evidence.

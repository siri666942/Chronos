# Case Study: Second-layer capability iteration and Pi reuse

This case study shows the **L2** capability environment: how a Skill and a Tool are
created, validated, registered, and then invoked by a later real Pi session. It also
records a real Curator observation that legitimately chose **no change**.

## The mechanism

After the Dream Organizer, a separate read-only **Capability Curator** proposes controlled
`import/create/edit/remove` operations. The program materializes the plan in a disposable
candidate tree, validates manifests and content, runs each Tool's smoke tests in a
temporary directory, checks for path escapes, credential leakage, and Python escape
primitives, and only then atomically publishes a passing version.

Key implementation paths:

- `src/capability_store.py::CapabilityCurator` — applies the plan and publishes.
- `src/capability_store.py::test_tool` — isolated Tool smoke tests.
- `src/dream_runtime.py::_run_capability_curator` — the Dream-side stage.

## Offline validation

`results/capability-iteration-validation/full-test-output.txt` records the offline
regression for this layer: import/create/edit/remove, Session discovery, legal no-op,
invalid candidate rejection, path-escape rejection, manifest validation, escape-primitive
rejection, float-tolerance smoke tests, and rollback. The current full suite is summarized
in `results/integration-final-unittest.txt` (57 tests passing on the merged code).

## A real Curator observation that chose no change

`dream/runs/capability-probe-real/validation-outcome.json` is a **real model** Curator
call against the project's existing session evidence. Because only session metadata was
available and there was not enough transcript evidence, the model legitimately returned
`no_change_reason`. This is a valid outcome of the mechanism: no update is published when
the evidence is insufficient.

## A validated capability change record

`results/capability-iteration-validation/session-project-4/dream/capability-changes/session-validation-v0001.json`
is a real change record for a validation fixture. It contains:

- the modified files (`skills/return-check/SKILL.md`, `tools/price-return/tool.json`,
  `tools/price-return/main.py`)
- before/after SHA-256 hashes
- the source session (`validation-session`)
- the `independent-generation` origin marker

The published result is in
`results/capability-iteration-validation/session-project-4/dream/runs/session-validation/capability/published-workspace/`.

> This fixture is **not** a natural experiment that produced a valuable production
> capability. It exists to prove that the create → validate → register path works. The
> canonical project `workspace/state.json` remains `v0000`.

## A later Pi session invokes the new capability

`results/capability-iteration-validation/pi-session-integrated-evidence.json` is a real
Pi session against the registered fixture. The evidence record shows:

- `read_skill_index = true`
- `read_tools_index = true`
- `invoked_tool = true`
- the model ran `price-return 100 105` through its existing shell and received
  `{"return": 0.05}`

The raw session log is under
`results/capability-iteration-validation/session-project-integrated/sessions/trading/trade-20261219-042322-545122-26ce4e1e/`.

## What this proves

- The second-layer engineering loop is implemented and exercised end to end:
  create → validate → smoke-test → register → discover → invoke.
- A later real model session can read the capability indexes and actually execute a
  registered Tool, with the returned value matching the Tool's declared smoke test.

## What it does not prove

- It is a **capability-reuse validation**, not a trading experiment. The `VALIDATION`
  symbol and the `price-return` tool are deterministic test fixtures.
- It does not show that natural experiments produced a valuable capability, nor that
  Chronos has optimized any skill or tool for trading performance.
- The canonical workspace remains at version `v0000`, reflecting the absence of a
  published production capability.

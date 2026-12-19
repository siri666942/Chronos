# EVIDENCE

This is a technical evidence index, not a marketing document. Each entry names a
**technical claim**, the **source code** that implements it, the **real run record**
that exercises it, and what that evidence **does and does not** prove. A reviewer who has
read [`README.md`](README.md) and this file should be able to audit the project
independently.

> 说明：本文件按“技术主张 → 实现路径 → 真实运行记录 → 能证明/不能证明什么”组织。
> 所有路径均为仓库内相对路径。原始日志保留，不美化；测试 Fixture 明确标注为 Fixture，
> 不描述为自然实验中的自主学习产物。

## How to read this file

- **Claim** — the mechanism or behavior being asserted.
- **Source** — the code path that implements it.
- **Run record** — the committed, real artifact that exercises it.
- **Proves** — what the record demonstrates.
- **Does not prove** — the honest boundary of the current evidence.

---

## 1. Cross-session experience transfer (L1: memory is carried forward)

**Claim.** A later trading session can read memory produced by earlier sessions, without
being handed the earlier session transcripts.

**Source.**
- `src/agent_runtime.py::PiAgent._system_prompt` — instructs the session to read
  `memory/current/_index.md` first.
- `src/session_logs.py::new_trading_session` — materializes an isolated memory copy into
  each session workspace.
- `src/memory_store.py::memory_context_from_index` — loads only files linked from the
  index, never arbitrary files.

**Run record.**
- `sessions/trading/trade-20261218-213024-834142-75223323/transcript.txt` — a real Pi
  session whose tool trace shows `read memory/current/_index.md`, then reads of the linked
  memory files.
- `results/post-dream-pi-final/episodes.jsonl` — the corresponding program-executed
  decision and account state.

**Proves.** A real model session read the index and linked memory files in the expected
order, and the program settled the resulting decision.

**Does not prove.** That the memory improved decisions in general. The sample is one
symbol, one event, one session (see the AAPL case study in
[`docs/evidence/AAPL-memory-iteration.md`](docs/evidence/AAPL-memory-iteration.md)).

## 2. Dream updates memory

**Claim.** The Dream loop distills completed sessions and writes validated Markdown
memory files and an updated `_index.md`.

**Source.**
- `src/dream_runtime.py::LocalDreamRunner.run_dream` — serial Analyzer → Organizer.
- `dream/prompts/analyzer_system.md`, `dream/prompts/organizer_system.md` — adapted
  Anthropic Analyzer/Organizer prompts.
- `src/memory_store.py::snapshot_store` — before/after snapshots.

**Run record.**
- `dream/runs/dream-20261218-213129-149081/run.json` — `status=complete`, `valid=true`,
  3 processed sessions.
- `dream/state.json` — processed session list and last successful run.
- `memory/snapshots/dream-20261218-213129-149081-before/` and
  `memory/snapshots/dream-20261218-213129-149081-after/` — direct before/after diff.

**Proves.** Analyzer and Organizer were real Pi CLI processes; the run validated the
result and promoted it to `memory/current/` with snapshots. The `before`/`after` snapshots
diff to show what changed.

**Does not prove.** That the model emitted strict JSON natively: raw output and a local
format-adaptation record are preserved in `run.json` and `native/`. It also does not prove
the memory content is a durable market rule.

## 3. A new session actually reads and uses prior memory

**Claim.** The next session consumes the memory written by the previous Dream, using it as
evidence rather than as an instruction.

**Source.**
- `src/experiment.py::Experiment._memory_prompt` and `_read_memory_selection` — memory is
  described to the model and its index/hash is recorded; memory bodies are not preloaded.
- `src/memory_timeline.py::materialize_visible` — the session workspace receives only
  memory visible at its simulated date.

**Run record.**
- `sessions/trading/trade-20261218-213024-834142-75223323/raw.jsonl` — tool events include
  the index read and the linked-file reads.
- `memory/current/trade-episode-003.md` — the Dream-written note describing exactly this
  read order and its consequences.
- `results/post-dream-pi-final/summary.json` — the settled result of that session.

**Proves.** The first session in the record that demonstrably read prior memory did so in
the required order and changed its action based on the memory's conclusions, while treating
memory as evidence.

**Does not prove.** That this pattern is robust across many sessions. It is one
positive example (`n = 1` for that behavior as well).

## 4. New evidence corrects an old judgment

**Claim.** When later market evidence changes an earlier conclusion, Dream records the
correction and marks the superseded verdict rather than silently overwriting history.

**Source.**
- `src/dream_runtime.py` validation and `src/memory_store.py` promotion — preserve observed
  facts, source session ids, and dated history.

**Run record.**
- `memory/current/trade-episode-003.md` — states that its outcome supersedes
  `legacy-pi-episode-002`'s "approximately outcome-neutral" verdict, with the dates and
  arithmetic shown.
- `memory/current/legacy-pi-episode-002.md` — retains the original verdict and adds a
  "Follow-up (supersedes the outcome-neutral verdict)" section pointing to episode-003.

**Proves.** The memory store preserves a correction with source and date context; the new
judgment is linked back to the old one instead of replacing it invisibly.

**Does not prove.** That the corrected conclusion is a durable edge; the underlying sample
is still one distinct shock event.

## 5. Skill / Tool creation, modification, validation, and registration (L2)

**Claim.** Dream's Capability Curator can propose `import/create/edit/remove` operations
for Skills and Tools, and the program validates, smoke-tests, and atomically registers a
passing version.

**Source.**
- `src/capability_store.py::CapabilityCurator` — applies a controlled plan in a disposable
  candidate tree.
- `src/capability_store.py::test_tool` — runs each Tool's manifest smoke tests in a temp
  directory.
- `src/capability_store.py::CapabilityStore.publish_workspace_snapshot` — snapshots and
  promotes a validated version.

**Run record.**
- `results/capability-iteration-validation/session-project-4/dream/capability-changes/session-validation-v0001.json`
  — a real change record with before/after SHA-256, source session, and `independent-generation`
  origin.
- `results/capability-iteration-validation/session-project-4/dream/runs/session-validation/capability/published-workspace/`
  — the published Skill and Tool after validation.
- `results/capability-iteration-validation/full-test-output.txt` — offline coverage of
  import/create/edit/remove, path-escape rejection, manifest validation, escape-primitive
  rejection, and rollback.

**Proves.** The engineering path for creating, validating, and registering a Skill/Tool
works end to end, and invalid candidates leave the current workspace unchanged.

**Does not prove.** That a natural experiment produced a valuable capability. The published
fixture is explicitly marked `independent-generation` / validation fixture, not a
self-generated production capability. The canonical `workspace/state.json` remains `v0000`.

## 6. A later agent actually invokes a newly added capability

**Claim.** A subsequent Pi session discovers a registered Skill/Tool, reads its index and
manifest, and invokes the Tool through its existing shell.

**Source.**
- `src/session_logs.py::new_trading_session` — copies the capability workspace into the
  session.
- `src/agent_runtime.py::PiAgent.capability_environment` — exposes `INDEX.md` and
  `TOOLS.md` paths.

**Run record.**
- `results/capability-iteration-validation/pi-session-integrated-evidence.json` — a real Pi
  session with `read_skill_index=true`, `read_tools_index=true`, `invoked_tool=true`,
  running `price-return 100 105` and returning `{"return": 0.05}`.
- `results/capability-iteration-validation/session-project-integrated/sessions/trading/trade-20261219-042322-545122-26ce4e1e/`
  — the raw session log for that evidence.

**Proves.** The model read the capability indexes and actually invoked the registered Tool;
the return value matches the Tool's declared smoke test.

**Does not prove.** That the capability produced a trading benefit. This is a capability
reuse validation, not a trading experiment.

## 7. Historical information time-point control

**Claim.** A session only sees memory, capability versions, and market bars that were
knowable at or before its own simulated `as_of_date`.

**Source.**
- `src/memory_timeline.py` — the `memory/visibility.json` ledger records each Dream's
  effective settlement date and file hashes; earlier replays read older snapshots rather
  than future content.
- `src/capability_store.py::CapabilityStore.visible_for_sessions` — selects the capability
  version visible at a given date.
- `src/market_env.py::LocalMarket.visible_history` — truncates the market window at the
  current decision date.

**Run record.**
- `tests/test_memory_visibility.py` — 30 cases covering visibility, restart replay, date
  clamping, capability gating, and `--dream-mode off`.
- `results/integration-memory-off-pi/` — a real Pi run with `dream_mode=off`, no memory
  directory, no Dream, and `memory_context.mode=disabled`.
- Current merged regression baseline: **81 offline tests passing** (the
  `results/integration-final-unittest.txt` artifact is a historical earlier 57-test log).

**Proves.** The program-side time gating is implemented and regression-tested; a replay
from an earlier date cannot load future memory or future capability versions.

**Does not prove.** OS-level isolation. The model's shell is not a hard sandbox, and
pretraining/prior knowledge is outside program control.

## 8. A Studio MCP adaptation and its actual verification boundary

**Claim.** The existing market, memory, and Dream components are exposed as a local stdio
MCP server for AStudio interoperability.

**Source.**
- `mcp_server.py` — wraps `LocalMarket`, memory store, and `LocalDreamRunner` in a
  `hackflows-finance` server with nine tools.
- `astudio/mcp-config.toml` and `astudio/README.md` — configuration and reproduction.

**Run record.**
- `results/astudio-validation/mcp-stdio-integration/stdio-proof.json` — real `initialize`
  and `tools/list`, 9 tools, 8 representative calls with `is_error=false`.
- `results/astudio-validation/integration-mcp-list.txt` — AStudio CLI parses the
  configuration and reports `hackflows-finance` as `enabled`.
- `results/astudio-validation/integration-native-retest/` and `real-run-5/` — AStudio
  native session reached the model gateway but failed with `401`; no assistant output and
  no tool call.
- `results/astudio-validation/REPORT.md` — the layered summary.

**Proves.** MCP transport, tool listing, and representative tool calls work; AStudio can
parse the configuration.

**Does not prove.** A successful AStudio model-side tool call. The native session reached
the gateway but was rejected for authentication, so MCP protocol tests are not being
reported as a full AStudio model integration.

## 9. A Studio product-use evidence, separate from MCP validation

The final repository/delivery cleanup was actually performed in A Studio Desktop with
Spark-X2.6. See [development-use evidence, session archive, and screenshot](docs/astudio-development-evidence.md). The selected raw session proves
real model responses and tool actions (read, shell, edit, write); it has **no `/init`
record**. Do not conflate this real product-use evidence with a successful model-side MCP
tool call or claim an `/init` that did not happen.

## 10. TokenDance / TokenPay integration and measured boundary

Real official calls, balance/usage records, trace IDs and a one-decision historical
replay are in `results/tokendance-validation/`. The public chat gateway returned valid
decision JSON; official balance/usage ledger sums match the three recorded test charges
(218 + 202 + 1459 micro-CNY), including a real `reference_cost` of 2918 for the replay.
These establish real model/compute usage, not the TokenPay specialty's three complete
product flows.

`src/tokenpay.py` and `src/tokenpay_web.py` implement direct and optional-fallback
providers, S256 PKCE OAuth with state and one-use exchange, attribution headers,
account/usage/redemption calls, explicit recharge confirmation/QR/polling, and automatic
retry of the exact original prompt after `paid`. Default Pi is unchanged; direct calls
are explicitly stateless. Offline tests cover those flows, including Mock payment.

Not verified live: a fresh official OAuth consent/exchange, backend APP URL binding or
attribution (no public binding API found), and real insufficient balance → payment →
retry. No payment was created or completed in this validation. See
`results/tokendance-validation/TOKENPAY_VERIFICATION.md` and `docs/tokenpay.md` before
claiming specialty completion.

## 9. Known negative evidence: full three-layer Dream is not yet stable

**Claim.** The current model can complete Analyzer and Organizer, but a full
Analyzer → Organizer → Curator run is not yet reliably successful; the program correctly
aborts and rolls back when the model explores parent paths.

**Source.**
- `src/dream_runtime.py::_audit_pi_session` — rejects tool/path escapes.
- `src/dream_runtime.py::_run_capability_curator` — rollback on invalid candidates.

**Run record.**
- `results/integration-e2e-dream-pi-final2/outcome.json` and
  `results/integration-e2e-dream-pi-final2/dream/runs/integration-real-dream/run.json` —
  the Analyzer/Organizer completed, the Curator called `ls ..` / `ls C:\`, the path audit
  aborted the run, and the canonical memory/workspace were restored.

**Proves.** The safety rollback works: an invalid candidate does not publish and the
current state is preserved.

**Does not prove.** That the current model can complete a stable full three-layer Dream.
This is recorded as a limitation, not as a success.

## Summary of evidence status

| Capability | Implemented | Exercised with real model | Key record |
|---|---|---|---|
| Cross-session memory transfer | Yes | Yes | `sessions/trading/trade-20261218-213024-834142-75223323/` |
| Dream memory update | Yes | Yes | `dream/runs/dream-20261218-213129-149081/` |
| New session reads memory | Yes | Yes (one example) | `memory/current/trade-episode-003.md` |
| Correction of old judgment | Yes | Yes (one example) | `memory/current/trade-episode-003.md` |
| Skill/Tool creation & registration | Yes | Yes (fixture + offline tests) | `results/capability-iteration-validation/session-project-4/` |
| Later agent invokes capability | Yes | Yes | `results/capability-iteration-validation/pi-session-integrated-evidence.json` |
| Historical time-point control | Yes | Yes (tests + Memory Off run) | `results/integration-memory-off-pi/` |
| AStudio MCP adaptation | Yes (first layer) | Transport yes; model-side no | `results/astudio-validation/REPORT.md` |
| L3 iteration mechanism | No | — | Vision only |

_No entry above should be read as evidence of a durable trading edge._

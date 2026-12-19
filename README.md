# Chronos: A Self-Evolving Financial Research Agent

**Chronos** is a research prototype that keeps a financial research agent improving across
independent sessions. Instead of freezing a strategy in code, Chronos replays historical
market data, lets an agent make and settle one decision per session, and uses an offline
"Dream" stage to distill what happened into durable memory and into the agent's own
Skill/Tool environment. The result is a small, auditable loop for studying how an agent
can iterate on its decisions, its capabilities, and (in principle) the iteration mechanism
itself.

> 中文简介：Chronos 是一个研究原型。它回放历史行情，让 Agent 在独立 Session 中做出并结算
> 交易决策，再通过离线 Dream 阶段把经验沉淀为持久记忆和 Agent 自身的 Skill/Tool 能力。
> 目标是提供一个小而可审计的闭环，用于研究 Agent 如何在策略、能力环境与迭代机制三个层面
> 持续自改进。

The project is deliberately minimal and local. It uses only historical OHLCV data already
downloaded to disk, a deterministic simulated trading environment, and a locally
authenticated model CLI. It does **not** place real orders, does **not** fetch live or
future market data, and does **not** claim a durable trading edge.

---

## Motivation

Most financial agents are static: a strategy is written once, evaluated once, and then
frozen. They do not carry experience forward, and they cannot change the tools or skills
they use to reason. That misses a key source of long-run capability: the agent itself
should be able to learn from practice.

Chronos starts from a simple question: what happens if an agent is given a persistent
memory and an editable capability environment, and then is allowed to update both after
each batch of practice? The design follows the **Bitter Lesson**: rather than hand-coding
an exhaustive set of financial rules, prefer a richer environment, more practice, and a
scalable self-improvement mechanism. Chronos is a concrete, small-scale test of that
principle — a scaffold for recursive self-improvement, not a finished trading system.

## Architecture

Chronos has three cooperating subsystems: a **historical market replay** environment, an
**agent decision session**, and an offline **Dream loop** that writes memory and, at a
second layer, edits the agent's Skill/Tool environment.

```mermaid
flowchart LR
    CSV[Local OHLCV CSV] --> ENV[Historical Market Replay]
    ENV --> S[Independent Agent Session]
    S --> E[Program Execution Result]
    E --> EP[episodes.jsonl]
    EP --> DREAM[Dream Loop]
    DREAM --> M[(memory/current)]
    DREAM --> CAP[workspace Skills/Tools]
    M --> S
    CAP --> S
    DREAM --> V[versions/capabilities snapshots]
```

- **Historical Market Replay** wraps `gym_trading_env.TradingEnv` and exposes only the
  past bars visible at each simulated date.
- **Agent Session** is one short-lived model process per decision. It works in an isolated
  directory that contains a read-only copy of memory and the current capability index.
- **Dream Loop** runs after every N decisions: Analyzer → Organizer → Capability Curator.
  It validates and atomically promotes memory and capability changes, with before/after
  snapshots and a change ledger.

> 中文：系统由三部分协作：历史市场回放、独立 Agent 决策 Session、离线 Dream 循环。
> Dream 循环在每 N 次决策后运行，经过 Analyzer、Organizer、Capability Curator 三个阶段，
> 校验并以原子方式发布记忆与能力变更，同时保留前后快照与变更记录。

## Historical Market Replay

The replay environment (`src/market_env.py`) is a thin adapter over
`gym_trading_env.environments.TradingEnv` (pinned at 0.3.5). It does not reimplement
settlement: the environment owns position changes, fees, and portfolio accounting.

- One asset, one account, starting cash 10,000.
- Discrete target positions `0.0`, `0.5`, `1.0` (0%, 50%, 100% exposure).
- Trading fee `0.001`, no borrowing, no shorting, no leverage.
- A rolling ~30-bar OHLCV window that always ends at the current decision date.
- `--start-date` warms up flat until the requested date, so a replay never exposes bars
  or outcomes that are later than the decision being made.

Market data is local CSV only. `scripts/download_data.py` is a one-time download step
(not part of the trading loop); the shipped experiments use AAPL/MSFT/NVDA daily bars
from 2026-06-18 to 2026-12-17 (127 completed sessions). The CSVs are third-party market
data and are **not** redistributed by this repository.

## Dream Loop

The Dream loop is Chronos' cross-session experience mechanism. It is a local, serial
adaptation of Anthropic's Analyzer → Organizer workflow from the Claude cookbook notebook
`CMA_dreaming_with_a_dynamic_workflow.ipynb`; the prompts are copied with only the
storage path, runner, and financial-scenario changes.

```mermaid
flowchart TD
    A[Completed sessions] --> B[Analyzer per session]
    B --> C[Working memory copy]
    C --> D[Organizer]
    D --> E[Validate + promote memory]
    D --> F[Capability Curator]
    F --> G[Validate + smoke-test Skills/Tools]
    G --> H[Atomic publish + snapshot]
    E --> I[memory/current + snapshots]
    H --> J[workspace + versions + change ledger]
```

- **Analyzer** reads one frozen session transcript, verifies existing memory, enriches it,
  writes small linked Markdown files, and returns a summary.
- **Organizer** merges duplicates, preserves observed facts and unverified hypotheses,
  fixes `[[slug]]` links, and returns a structured report.
- **Capability Curator** (second layer) proposes controlled `import/create/edit/remove`
  operations for Skills and Tools, but never edits memory, prompts, experiment code, or
  logs.
- **Promotion is transactional**: the store is snapshotted before a run, changes are
  validated, and only a passing result is promoted to `memory/current/` and
  `workspace/`. A failed run restores the previous state.

The next trading session never reads old sessions directly. It reads the updated
`memory/current/_index.md`, then only the linked files it needs.

## Three Levels of Self-Improvement

Chronos organizes self-improvement into three nested levels. L1 and L2 are implemented;
L3 is a research direction, not an implemented feature.

| Level | What improves | Status |
|---|---|---|
| **L1 — Strategy & Experience** | The agent's decisions improve through practice, feedback, Dream, and memory updates. | Implemented and exercised. |
| **L2 — Capability Environment** | The agent can add, modify, validate, register, and use its own Skills and Tools. | Implemented and exercised. |
| **L3 — Iteration Mechanism** | The agent could edit Dream's reflection procedure, prompts, and evaluation. | Vision only; not implemented. |

This is the recursive-self-improvement idea made concrete: moving from improving
*decisions*, to improving the *capabilities* behind decisions, and ultimately to
improving the *process* that produces those improvements. Chronos currently validates
only the first two layers; it does **not** claim to implement full recursive
self-improvement.

## Experimental Evidence

The repository ships real run artifacts so the mechanisms can be reviewed directly. The
canonical examples are:

- **10-decision real-model run** — `results/pi-run/`: 10 independent real Pi decisions
  using the legacy single-file memory fallback, final portfolio 9,874.94 USD
  (−1.2506%), with `episodes.jsonl`, `dream_log.jsonl`, and an equity curve.
- **Successful multi-file Dream** — `dream/runs/dream-20261218-213129-149081/`:
  `valid=true`, 3 processed sessions, Analyzer and Organizer were real Pi CLI calls,
  with before/after memory snapshots.
- **Post-Dream trading session** — `results/post-dream-pi-final/`: one real Pi decision
  made after the Dream above; its transcript shows it read `memory/current/_index.md`
  first, then the linked memory files.
- **Memory iteration case** — `memory/current/trade-episode-003.md` and
  `memory/snapshots/dream-20261218-213129-149081-{before,after}/`: the concrete
  AAPL cross-session evidence chain, summarized in [`docs/evidence/`](docs/evidence/).
- **Capability iteration** — `results/capability-iteration-validation/`: offline tests,
  a real Curator no-op observation, and a real Pi session that reads the Skill/Tool
  indexes and invokes a Tool.
- **A Studio integration** — `results/astudio-validation/REPORT.md`: MCP stdio proof,
  configuration parsing, and the honest boundary that AStudio model-side tool calls were
  not verified end to end.
- **Regression tests** — `python -m unittest discover -s tests`: 81 offline tests passing
  on the current merged code (the earlier 57-test log is retained as a dated record).

All of these are raw records, not summaries. The small sample (AAPL, a single historical
event) is explicitly **not** evidence of a trading edge.

## A Studio Integration

`mcp_server.py` exposes the existing `LocalMarket`, memory store, and `LocalDreamRunner`
as a local stdio MCP server named `hackflows-finance` with nine tools: `market_status`,
`history_query`, `account_status`, `trade_decide`, `advance_time`, `memory_index`,
`memory_read`, `dream_status`, and `run_dream`. Configuration fragments and reproduction
steps are in [`astudio/README.md`](astudio/README.md); the project constraint is in the
root [`AGENTS.md`](AGENTS.md).

The verified scope is deliberately limited:

- MCP transport, tool listing, and representative tool calls pass via the official
  MCP client (`results/astudio-validation/mcp-stdio-integration/`).
- AStudio's own CLI can parse the configuration and reports the server as `enabled`.
- An AStudio native session was launched and reached the model gateway, but the gateway
  returned a `401` authentication error; there was no assistant output and no tool call.

These facts are kept separate. MCP protocol testing is **not** proof of a successful
AStudio model-side tool call, and this project does not claim that it is.

Separately, A Studio Desktop with Spark-X2.6 was actually used to reorganize the final
repository and delivery docs. That real development session is documented in
[`docs/astudio-development-evidence.md`](docs/astudio-development-evidence.md); its raw
records and screenshots are packaged with the final submission. It did not contain an
`/init` record, so it does not satisfy that strict competition field by itself.

## Optional TokenDance / TokenPay Integration

`src/tokenpay.py` reuses Chronos's `Agent` protocol and HTTP boundary in three ways:
an optional stateless fallback when a Pi **decision** call has a transient invocation
failure (timeout, disconnect, 408/429/5xx); `run.py --backend tokendance`, a direct
tool-free historical decision replay; and a local in-memory OAuth workbench at
`python -m src.tokenpay_web`. Default Pi and normal runs remain unchanged without
credentials. Direct TokenDance runs disable Memory, tools and Dream; they are not
claimed as a replacement for Pi's tool environment.

The provider sends the official Bearer key, model and stable `X-App-URL`; optional
environment/file configuration keeps real keys out of Git and logs. OAuth uses S256
PKCE, a local callback, HttpOnly state cookie, one-use exchange and process-memory
storage. Account status and optional usage/redemption use the same key. Recovery
headers distinguish top-up, reauthorization and period quota. A top-up requires an
explicit integer-yuan amount confirmation; the UI polls the official status URL and
retries the identical original request once only after server status `paid`.

**Verified live:** real official model call and historical-market replay, balance and
usage queries, same-trace charge reconciliation and real `reference_cost`. **Mock-tested,
not verified live:** fresh OAuth consent/exchange, dashboard APP URL binding and
attribution, and an insufficient-balance → real payment → retry round trip. Request
headers were sent, but the public usage API doesn't expose APP URL and no binding
endpoint is documented. Configuration, evidence and manual handoff are in
[`docs/tokenpay.md`](docs/tokenpay.md) and
[`results/tokendance-validation/INDEX.md`](results/tokendance-validation/INDEX.md).

## Quick Start

Requirements: Windows PowerShell, Python 3.12, and (for model-backed runs) Node.js plus a
locally authenticated Pi CLI. Install and run the default loop:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

The default runs 10 decisions on `data/raw/AAPL.csv`, triggers a local Dream every 5
decisions, and writes results to a new `results/<backend>-<timestamp>/` directory.
A local TokenDance workbench is available with
`.\.venv\Scripts\python.exe -m src.tokenpay_web`; see `docs/tokenpay.md` for OAuth,
billing, attribution and manual verification boundaries. The same repository now has
100 offline tests (`unittest discover -s tests`); `scripts/verify_offline.py` is the
clean-directory Mock smoke path and does not claim a model run.

Downloading market data is a separate one-time step:

```powershell
.\.venv\Scripts\python.exe scripts\download_data.py
```

Useful flags:

```powershell
.\.venv\Scripts\python.exe run.py --run-dir results/my-pi --decisions 10 --dream-every 5
.\.venv\Scripts\python.exe run.py --backend mock --run-dir results/my-mock --decisions 10
.\.venv\Scripts\python.exe run.py --dream-mode off --decisions 1
.\.venv\Scripts\python.exe plot_equity.py --run-dir results/my-pi
```

`--backend mock` is a deterministic test double for plumbing; its output is always marked
`backend: "mock"` and is not a model experiment. Run Dream standalone:

```powershell
.\.venv\Scripts\python.exe dream\run.py --status
.\.venv\Scripts\python.exe dream\run.py
```

Run the offline regression suite:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Limitations & Future Work

What Chronos does **not** do, stated plainly:

- **No durable trading edge.** The evidence is a single symbol and a single historical
  shock event. Nothing here supports a claim of excess return.
- **Structured market data only.** Real markets involve earnings, research reports, news,
  other assets, and sentiment. Chronos replays OHLCV only; richer information is a future
  direction.
- **Not an operating-system sandbox.** The Pi model's shell is not hard-isolated;
  path auditing and isolated workspaces are program-level guards, not OS-level
  isolation.
- **Model output is not guaranteed strict JSON.** The runner keeps raw output and performs
  a clearly-labeled local format correction when needed.
- **L3 is not implemented.** Dream prompts and the iteration mechanism are not editable
  by the agent.
- **AStudio is first-layer only.** No dynamic MCP/Tool-schema registration, no second-layer
  AStudio flow, no frontend, no database.

Future directions: richer multi-dimensional market context, multi-symbol portfolios,
held-out and benchmarked evaluation, a stronger isolation boundary, and — at L3 — letting
the agent propose changes to its own Dream procedure under human review.

## References & Credits

- **Dream / Analyzer–Organizer workflow.** Anthropic, `claude-cookbooks`,
  `managed_agents/CMA_dreaming_with_a_dynamic_workflow.ipynb`
  (commit `6456e20168a6041444f863c702f8b742497b27a1`). The local `dream/` directory is a
  serial, local adaptation of this notebook's Analyzer → Organizer workflow.
- **Trading environment.** `gym-trading-env` 0.3.5, used unmodified for settlement and
  portfolio accounting.
- **Open-source resource pool.** The Skill and Tool pool is collected and indexed in
  [`resources/INDEX.md`](resources/INDEX.md), with machine-readable provenance in
  `resources/SOURCES.json`. Third-party repositories and their licenses are listed there;
  license-restricted material is obtained through the resource index and setup script
  rather than committed.
- **The Bitter Lesson.** R. Sutton, *The Bitter Lesson* (2019): long-run capability comes
  from richer environments, more compute, and general self-improvement rather than
  hand-encoded domain knowledge.

## Repository Layout

```text
run.py                        entry point (trading + local Dream)
mcp_server.py                 stdio MCP server (AStudio integration)
src/                          market replay, agent runtime, memory, dream, capabilities
dream/                        Dream entry point, prompts, run state, run artifacts
memory/current/               canonical Markdown memory store
memory/snapshots/             before/after memory snapshots
workspace/                    current validated Skills/Tools and indexes
versions/capabilities/        immutable capability version snapshots
resources/                    resource index, provenance, verification
scripts/                      data download, legacy import, resource setup, validation helpers
tests/                        offline regression suite
results/                      curated run artifacts and validation reports
docs/evidence/                focused case-study writeups
EVIDENCE.md                   canonical evidence index for reviewers
```

_Chronos is a research scaffold for studying self-improving agents. It is not investment
advice and is not a production trading system._

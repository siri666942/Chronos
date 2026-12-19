# Case Study: AAPL cross-session memory iteration

This case study traces one complete evidence chain: a historical decision, its market
feedback, a Dream summary, a memory update, a later independent session that reads that
memory, a new decision, and a final Dream update. All paths are repository-relative.

## The chain at a glance

1. **Historical decisions** — two imported legacy Pi decisions on AAPL.
2. **Market feedback** — the program-recorded settlement after each decision.
3. **Dream summary** — an earlier Dream distills the legacy sessions into Markdown memory.
4. **Memory update** — `memory/current/` gains linked notes and an updated index.
5. **Later independent session** — a native Pi trading session reads that memory.
6. **New decision** — the session makes a different decision, with a different rationale.
7. **Final Dream update** — the canonical Dream run records the new episode and corrects
   an earlier verdict.

## 1. Historical decisions and market feedback

The two legacy decisions were imported from the original single-file MVP log into frozen
sessions:

- `sessions/trading/legacy-pi-episode-001/` — AAPL, `as_of_date` **2026-07-31**, price
  308.91, decision `target_position = 0.0`. The bar is a high-volume gap-down after an
  extended uptrend.
- `sessions/trading/legacy-pi-episode-002/` — AAPL, `as_of_date` **2026-08-03**, price
  303.42, decision `target_position = 0.0` again, on the same shock.

The program-recorded outcomes are in each session's `raw.jsonl` as a
`program.execution_result` event, and in `results/pi-run/episodes.jsonl`. The next observed
price after the 07-31 decision fell further; after the 08-03 decision it reversed.

## 2. Dream summary and memory update

Earlier Dream runs distilled these legacy sessions into the Markdown memory store. The
memory that existed **before** the canonical run is preserved in
`memory/snapshots/dream-20261218-213129-149081-before/`:

- `legacy-pi-episode-001.md`
- `legacy-pi-episode-002.md`
- `research-protocol.md`
- `_index.md`

The key distilled facts are:

- The count of **distinct shock events is 1**; the two decisions are decision points on
  the same 2026-07-31 gap-down, not independent evidence.
- The "high-volume drop ⇒ stay flat" idea is a hypothesis with a visible in-window
  counterexample (2026-06-25), not an established rule.

## 3. Later independent session reads the memory

The native trading session `sessions/trading/trade-20261218-213024-834142-75223323/`
(`as_of_date` **2026-08-05**) is the first session in the record with a complete tool
trace. Its `transcript.txt` shows the expected order:

1. `read memory/current/_index.md`
2. read the linked memory files it lists
3. a few directory probes
4. return the decision JSON

The program summary is `results/post-dream-pi-final/summary.json` and the episode record is
`results/post-dream-pi-final/episodes.jsonl`.

## 4. New decision

The session chose **`target_position = 0.5`** — the first non-flat call on this shock.
It did not blindly adopt the memory's proposed rule ("flat is a defensible default"); it
used the memory's conclusions (n = 1, no validated edge, the earlier flat calls look mildly
costly ex post) to justify a half-position as a neutral exposure when no edge exists.

The program executed the decision at 311.00 and settled the next bar at 312.41:

- portfolio value **10,017.66**, total return **+0.1766%**
- the return is arithmetic: `0.5 × (+0.453%) − fee drag`, not evidence of sizing skill

## 5. Final Dream update

The canonical Dream run `dream/runs/dream-20261218-213129-149081/` (`valid=true`, 3
processed sessions) distilled the native trade session. It:

- added `memory/current/trade-episode-003.md`
- updated `memory/current/_index.md`
- preserved the before/after snapshots under `memory/snapshots/`

The new note records the third decision, audits every percentage in the agent's reason
against the supplied `visible_history`, and **supersedes** `legacy-pi-episode-002`'s
"approximately outcome-neutral" verdict with the corrected arithmetic through 08-05.

## What this chain proves

- Experience can be carried across independent sessions through a validated Markdown
  memory store.
- A later session can read that memory and use it as evidence.
- A Dream run can record new evidence and correct an old judgment without erasing the old
  one.

## What it does not prove

- This is **one symbol and one distinct shock event**. The `n = 1` count is stated in the
  memory itself. It does not establish a durable trading rule or a strategy edge.
- The single post-Dream session is a positive example of memory use, not a statistically
  meaningful sample.
- The corrected "buy-the-dip leans" conclusion is explicitly labeled as a hypothesis in
  `trade-episode-003.md`.

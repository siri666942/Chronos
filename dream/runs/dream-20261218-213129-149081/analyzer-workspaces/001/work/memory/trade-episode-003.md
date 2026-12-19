---
name: trade-episode-003
description: Learned note from a native trade session (AAPL, as_of 2026-08-05) — third decision on the same 07-31 gap-down, first non-flat call (0.5), executed +0.18% over the next bar; distinct shock count still 1.
---

# trade-episode-003 — AAPL 2026-08-05: first half-position on the same shock

Source: `transcripts/trade-20261218-213024-834142-75223323.txt` (session `trade-20261218-213024-834142-75223323`, agent `historical-market-pi`, model `ksxc/deepseek-v4.1-flash-1214`). A **full tool trace exists** (unlike the legacy episodes): the agent read `_index.md` first, then the three linked files, then a few directory probes, then decided. So this session is usable evidence about memory use.

## What happened (program-recorded facts)

- `as_of_date` 2026-08-05, AAPL price 311.00, fees 0.001, account flat in cash (10,000), `total_return` 0.0.
- `visible_history`: **30 bars, 2026-06-24 → 2026-08-05.** Contains the 07-31 shock, the 08-03 decision bar, and two new bars (08-04, 08-05).
- Decision bar (08-05): open 309.36, high 311.71, low 305.67, close 311.00 = **+0.52%** vs 309.38; closed at **88%** of its 6.04-point range. Volume 49.44M = **0.76×** the 30-bar mean (64.83M, incl. this bar; 65.36M excl. it), **0.73×** the 08-04 bar (68.00M), below the 30-bar median (**53.27M**).
- Agent decision: `target_position = 0.5`. Reason in brief: still the same 07-31 event and n is still 1 (the 08-03 note is not independent evidence); the bars since the shock decay rather than continue (+1.96%, +0.52%) on below-average volume, closing near the top of the range; price is now +2.50% above the 08-03 flat decision price (303.42), so the earlier flat calls look mildly costly ex post, matching the in-window 06-25 reversal; no validated edge exists either way; 311.00 is still 6.7% below the pre-gap close 333.43, so 0.5 is the neutral exposure rather than a full 1.0 bet.
- Execution (program): filled at 311.00 — 16.069 sh, notional ≈4,997.50, entry fee ≈5.00 (0.1%), cash 4,997.50, position 0.5 (`real_position` 0.5011). Next recorded state **2026-08-06 price 312.41** → `portfolio_value` **10,017.66**, `total_return` **+0.1766%** (`execution.portfolio_return` 0.001764, `terminated`/`truncated` false).
- One-bar outcome arithmetic: 311.00 → 312.41 = **+0.453%**; × 0.5 exposure = +0.2265%, minus ≈0.05% fee drag = **+0.1765%**, exactly the recorded return. Flat would have returned 0.000.

## Chain status: three decisions, still ONE distinct shock

All three decisions (07-31, 08-03, 08-05) sit on the same 2026-07-31 gap-down. Distinct shock events: **1**. Distinct decision points: 3. The three readings disagree in sign, which is the whole lesson:

| decision | action | decision price | next observed price | move | verdict |
|---|---|---|---|---|---|
| 07-31 (ep-001) | 0.0 | 308.91 | 303.42 (08-03) | −1.78% | flat favored |
| 08-03 (ep-002) | 0.0 | 303.42 | 309.38 (08-04) | +1.96% | flat disfavored |
| 08-05 (this) | 0.5 | 311.00 | 312.41 (08-06) | +0.45% | long mildly favored |

Cumulative to the latest observed price (311.00): a full-long entered at 308.91 would be **+0.68% gross ≈ +0.58% net** after a 0.1% entry fee, vs 0.000 for the executed flat path; entered at 303.42, **+2.50% gross ≈ +2.40% net**. **This supersedes episode-002's "≈ outcome-neutral" verdict**, which was measured only through 08-04 (309.38, +0.15% gross). Over the two extra bars the flat calls look mildly costly and the long path mildly profitable.

But that is one event, and it is the *second* V-shaped recovery inside the same series: 06-25's high-volume drop recovered to new highs; 07-31's has now recovered +3.7% off its 300.00 low yet is still −6.7% below the pre-gap close 333.43 (and −9.7% below the 07-29 high 344.57) four sessions later. Two recoveries in one symbol-window does not validate "high-volume shock ⇒ reverts any more than it validates "⇒ keeps falling". A third distinct shock is what the hypothesis needs.

## Window shift (correction to the index's nesting claim)

This session's window starts **2026-06-24**, whereas episode-002's is described as starting 2026-06-22 (29 bars). The overlap with episode-002 is 06-24 → 08-03 (**28 bars**), plus the 2 new bars 08-04 and 08-05. So the harness uses a **rolling ~30-bar lookback**: successive sessions *drop* leading bars as they add new ones, and windows **overlap rather than nest**. Consequences: (a) the event count stays 1 regardless; (b) any volume baseline quoted across sessions shifts with the window (ep-002's 29-bar mean 66.4M vs this 30-bar mean 64.83M) — compare baselines only inside one window, and say which window.

## Reason-claim audit (checked against `visible_history`)

Every percentage in this reason is now **correct and correctly labelled** — the episode-002 defects were not inherited:

- +1.96% (303.42 → 309.38 = +1.964%) ✓; +0.52% (309.38 → 311.00 = +0.523%) ✓
- 30-bar mean 64.83M ✓; 49.44 / 64.83 = **0.763×** ✓; 0.73× the 08-04 bar ✓
- close near the top of 305.67–311.71 = **88%** of range ✓
- +2.50% vs 303.42 ✓ (311.00/303.42 − 1 = +2.500%); −6.7% vs 333.43 ✓ (−6.73%)
- "n is still 1 / 08-03 is not independent" ✓ matches the memory notes
- No superlative claims ("heaviest volume") and no gap-vs-close label conflation.

**One slip:** "median ~52.5M" — the 30-bar median is **53.27M** (midpoint of the 15th 53.08M and 16th 53.47M). 49.44M is the 11th of 30 bars (~37th percentile), so the direction of the claim is unaffected. Baseline caveat from ep-002 still applies: the mean quoted includes the 08-05 bar itself.

## What memory did and did not do (n = 1 for this evidence too)

- Read order was correct: `_index.md` first, then exactly the three linked files; the extra probes (`ls`, `find`, reading the harness session jsonl) returned nothing relevant and did not contaminate the decision.
- It used the notes' *conclusions* (n = 1, not independent, no validated edge) and — notably — did **not** adopt episode-001's proposed checklist ("flat is a defensible default") as a rule; it moved to 0.5 while naming the reason (exposure neutral when no edge is established). That is memory used as evidence rather than instruction, i.e. the behaviour the protocol asks for. First positive example of it in the record.
- Caveat: the move off flat was partly justified by "prior flat calls look mildly costly ex post", i.e. by the realized path of one event. That is outcome-chasing on n = 1; the recorded reason is honest about it, but it is not an edge argument. Compare the protocol: reasons and inferred rules stay hypotheses.

## Not established

- **0.5 is not shown to beat 0.0 or 1.0.** One bar, one event, one symbol. The +0.1766% is arithmetic: 0.5 × (+0.453%) − 0.05% fee. It is not evidence of sizing skill.
- Fee scale worth keeping straight: reaching 0.5 from flat costs ≈0.05% of portfolio (0.1% on the 0.5 traded), and another ≈0.05% to exit; a 1.0 target costs ≈0.1% each way. Against ±0.5–2% daily moves that is second-order but not zero.
- Nothing here distinguishes "high-volume gap-down after a run ⇒ flat" from "⇒ buy the dip". The record now leans "buy the dip" **for this one event only**.

## Reusable checklist element (still not validated)

Name the volume baseline explicitly (n-bar mean incl./excl. the current bar, prior bar, n-bar median) and re-verify every percentage label before it goes in a reason — this reason passed except the median (52.5M claimed vs 53.27M actual). Status of all candidate rules unchanged: **n = 1 distinct shock**; promotion still requires multiple shocks, multiple symbols, held-out later bars, fee-adjusted, benchmarked against buy-and-hold.

## Related

- [[legacy-pi-episode-001]] — the shock itself (07-31), with the 06-25 counterexample.
- [[legacy-pi-episode-002]] — the 08-03 repeat flat call; its "outcome-neutral" verdict is superseded here.
- [[research-protocol]] — protocol priors this session is judged against.

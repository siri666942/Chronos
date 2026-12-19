---
name: legacy-pi-episode-002
description: Learned note from imported legacy Pi episode (AAPL, as_of 2026-08-03) — repeat flat decision one bar after episode-001's shock; same event, not independent evidence, and this outcome check flips sign.
---

# legacy-pi-episode-002 — second flat call on the same AAPL gap-down

Source: `transcripts/legacy-pi-episode-002.txt` (imported from the earlier single-file-memory MVP, `episodes.jsonl` episode 2; no tool trace exists). Agent reasoned from `visible_history`; the program executed and recorded the result. **This is not a second independent observation** — see "Independence" below.

## What happened (program-recorded facts)

- Symbol AAPL, `as_of_date` 2026-08-03, price 303.42, fees 0.001, account flat in cash (10,000), `total_return` 0.0.
- `visible_history` = 29 bars, 2026-06-22 → 2026-08-03. It **contains episode-001's entire window** plus one extra bar.
- Shock bar (2026-07-31): open 304.81 (−8.6% vs the 333.43 prior close), low 300.00, close 308.91 (−7.35% close-to-close), volume 132.489M = **1.77×** the 07-30 bar (74.818M) and **~2.0×** the 29-bar mean (≈66.4M).
- Decision bar (2026-08-03): open 309.58 (+0.2%), high 311.80, low 302.56, close 303.42 (−1.78% vs 308.91), closing in the **bottom ~9%** of its 9.24-point range. Volume 75.052M = **0.57×** the shock bar and ~1.0× the pre-shock 07-30 bar — i.e. an ordinary-volume down day, not conviction selling.
- Agent decision: `target_position = 0.0`, reason = gap-down on the heaviest volume in the window, no rebound on 08-03, uptrend broken, no edge in catching a breakdown.
- Execution: stayed flat, portfolio return 0.000, cash 10,000, `terminated`/`truncated` false. Next recorded state 2026-08-04 price 309.38 = **+1.96%** vs the 303.42 decision price.

## Two factual defects in the stated reason (checkable from the supplied data)

1. **"Heaviest volume in the window (~132M)" is false.** 2026-06-26 traded 261.776M (~2× the shock bar) and 2026-06-25 traded 107.014M. 07-31's 132.489M is the **2nd-highest** of the 29 bars, and the single largest volume bar in the window is the *reversal* day, not a continuation day.
2. **"Gapped down from 333.43 to 308.91" conflates two measurements.** 333.43 and 308.91 are consecutive *closes* (−7.35%). The actual open gap was 333.43 → 304.81 (−8.6%). Same label imprecision as episode-001; the shock bar also closed +2.97% above its own 300.00 low, which the flat-case framing omits.

Superlatives and percentage labels in a reason are claims, not observations — verify them against `visible_history` before repeating or inheriting them.

## Independence (why this is not a second data point)

Episode-002's window is episode-001's window plus one bar, and its reason re-litigates the *same* 07-31 shock. Across both notes the count of distinct shock events is **1**, observed at two decision points. Treating the two notes as n = 2 would double-count one event and inflate apparent support for the "high-volume drop ⇒ stay flat" hypothesis.

Also: the embedded `memory_markdown` was `"尚无经验"` (no experience), so this run had no access to episode-001's note. It is therefore **no evidence about memory use** — neither for nor against.

## What it does and does not support

- Outcome check, combined with episode-001: decision prices 308.91 → 303.42 (−1.78%, flat favored) → 309.38 (+1.96%, flat disfavored). Net 308.91 → 309.38 = **+0.15% gross**, and the executed flat path paid 0.000 fees while a full-long path would have paid a 0.1% entry fee, leaving ~+0.05% net. Over the two decision points, flat and full-long were **approximately outcome-neutral**; this is not confirmation of the flat call.
- The 2026-06-25 counterexample is in this window too, with more follow-up: after that high-volume drop (close 275.15) price recovered to 308.63 by 07-02 and to a 338.19 close / 344.57 high by 07-29 (+22.9% vs the 275.15 low). The window contains both a high-volume drop that kept falling (07-31) and one that fully reversed to new highs (06-25).
- Eligible n for the episode-001 checklist is still ~1 shock, with a split-outcome history inside the same series. Nothing here distinguishes "gap-down ⇒ keep falling" from "gap-down ⇒ noise, next bar reverts."
- The 08-03 follow-through down happened on ordinary volume (0.57× the shock bar) and the next bar reversed +1.96%; that pattern is a *hypothesis* worth testing, stated from one case, and is not a rule.

## Reusable checklist element (still not validated)

Episode-001's proposed trigger **was** satisfied on 07-31 (gap-down, 2.0× window-average volume, after an extended run) and its outcome over the next two bars was ≈ zero net after fees. Status unchanged: a defensible default, not an edge. Any promotion needs a real sample: multiple shocks and symbols, held-out later bars, fee-adjusted, benchmarked against buy-and-hold — plus a check that the volume trigger is measured against a stated baseline (window mean vs prior bar), since that choice changes which days qualify.

## Follow-up (supersedes the outcome-neutral verdict)

- [[trade-episode-003]] is the next decision on this same shock (as_of 2026-08-05, `target_position` 0.5 — the first non-flat call). Its window adds 08-04 and 08-05 and **drops the two leading bars** (rolling ~30-bar lookback, so windows overlap rather than nest — the "contains episode-001's window" framing does not generalise). With 08-05 at 311.00 the flat calls look *mildly costly* rather than neutral: a full-long entered at 308.91 is ≈+0.68% gross / ≈+0.58% net, entered at 303.42 ≈+2.50% gross / ≈+2.40% net. Still one distinct shock, so this changes the sign of the one data point, not the sample size.

## Related

- [[legacy-pi-episode-001]] — the same shock, one decision earlier; contains the shared facts and the 06-25 counterexample.
- [[research-protocol]] — program-executed results are evidence; reasons and inferred rules stay hypotheses.

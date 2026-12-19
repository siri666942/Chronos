---
name: legacy-pi-episode-001
description: Learned note from an imported legacy Pi episode (AAPL, as_of 2026-07-31) — one high-volume gap-down decision; n=1, unvalidated.
---

# legacy-pi-episode-001 — AAPL high-volume gap-down, stay flat

Source: `transcripts/legacy-pi-episode-001.txt` (imported from the earlier single-file-memory MVP, `episodes.jsonl` episode 1; no tool trace exists). Agent reasoned from `visible_history`; the program executed and recorded the result. Single decision, **n = 1** — a data point, not an edge.

## What happened (program-recorded facts)

- Symbol AAPL, `as_of_date` 2026-07-31, price 308.91, fees 0.001, account started flat in cash (10,000).
- Prior context: steady uptrend from the 2026-06-25 low (close 275.15) to 2026-07-29 (close 338.19, intraday high 344.57).
- 2026-07-31: gap down to open 304.81 vs previous close 333.43 (**−8.6% open gap**), closed 308.91 (**−7.35% close-to-close**), low 300.00, volume 132.5M vs 74.8M the prior day (**1.77×**).
- Agent decision: `target_position = 0.0`, reason = gap-down on unusually high volume breaking the uptrend; avoid catching a falling knife.
- Execution: remaining flat, portfolio return 0.000, cash 10,000, `terminated`/`truncated` false. Next recorded state 2026-08-03 price 303.42 (**−1.78%** vs the 308.91 decision price).

## What it does and does not support

- Outcome check: staying flat was not penalized in this sample — the next observed price fell a further ~1.8%, so being long at 1.0 would have lost roughly that much before fees.
- **In-sample counterexample in the same visible history:** 2026-06-25 was also a high-volume down day in an uptrend (close 293.08 → 275.15, −6.1%, volume 107.0M vs ~53M prior), and price regained and exceeded the pre-shock level within ~5 sessions (close 308.63 on 2026-07-02). "High-volume drop ⇒ continue down" is therefore a **hypothesis with a visible counterexample**, not an established rule.
- One observation with no held-out data cannot establish a durable market edge; treat the flat call here as consistent-with, not confirmation of, the rule.
- Reason-label calibration: the agent's stated "~7.4%" is the close-to-close change; the opening gap was ~8.6%. Magnitudes quoted in reasons should say which measurement they use.
- **Follow-up:** [[legacy-pi-episode-002]] is the next decision on this same shock (as_of 2026-08-03, still flat). Its window contains this whole one, so it adds no independent event; it also records the 08-04 price 309.38 (+1.96% vs 303.42), which reverses the sign of this note's short-horizon outcome check.

## Reusable checklist element (not yet validated)

When the latest bar is a large gap-down on >1.5× average volume after an extended run, the prior trend is at least interrupted; if the mandate permits only flat/half/full, flat is a defensible default. Test against a real sample (multiple symbols, held-out later bars, fee-adjusted, compared to a buy-and-hold benchmark) before promoting this to a rule.

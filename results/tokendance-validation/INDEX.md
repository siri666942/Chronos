# TokenDance validation index

No API key, Authorization header, browser session, or service credential is included.

## Real official API calls

- `model-response.json` — unedited successful HTTP 200 model response, model
  `deepseek-v4.1-flash-1214`, response ID
  `3cfa2c81c47b476c8d2e4c4b9cdbcf3f`, 145 input + 73 output tokens, 1.12 seconds,
  response usage `cost=0.000874`. The successful request included
  `X-App-URL: app://chronos-historical-agent`. This proves a real call with the header,
  not dashboard binding or attributed traffic.
- `direct-experiment/` — one real historical-market replay using the same provider
  through `Experiment`, historical AAPL CSV with 30 visible bars and
  `as_of_date=2026-09-01`. Selected 0.5, settled on 2026-09-02 at portfolio value
  9992.38426133751 (total return −0.0761574%), no Dream and no Memory. Trace
  `bc10c45b77a5752fa7415cdacc93dcf3`; request ID
  `fbef05758e8c4d25a65c643333002573`; 2526 input + 98 output tokens.
- `sessions/trading/trade-20261219-074107-249876-a652e764/` — corresponding archived
  session with visible-history prompt, raw output, transcript, and execution record.
  It is a stateless chat log, not a Pi tool trace.

## TokenDance dashboard evidence

The following user-supplied dashboard screenshot shows the three successful Chronos model calls (2026-12-19, local time). Cropped to the three relevant rows to exclude unrelated account history; no credential is shown. The displayed 2.5K input tokens are rounded; the exact usage is documented below.

![TokenDance dashboard: three successful model calls](dashboard-calls.webp)

This screenshot corroborates the real API calls and charges; it is not evidence of application attribution, OAuth completion, or an actual payment retry.

## Balance and usage reconciliation

Official `GET /portal/api/v1/user/balance` and `GET /portal/api/v1/usage`, using the
same key without storing it in these files.

| Official trace | Usage ID | Created (UTC) | Cost (micro-CNY) | Reference cost | Total tokens | Balance movement |
|---|---|---|---:|---:|---:|---|
| `879fa99f2bb8418107077a2306ec2ace` | `01MA6JTJSW1K026S65KP1KHSBN` | 2026-12-19 07:21:25 | 218 | — | 218 | used `97584348 → 97584566`, balance `12415652 → 12415434` |
| `ebbd04ac239a7ff3c941068a0dc489ff` | `01MA6KV3EMCXZDPC56T0HFP2BT` | 2026-12-19 07:39:11 | 202 | — | 265 | earlier `credits_used=97584566`, later total used `97586227` |
| `bc10c45b77a5752fa7415cdacc93dcf3` | `01MA6KYQA6NQFPFXJT5SNBK29J` | 2026-12-19 07:41:09 | 1459 | 2918 | 2624 | final used `97586227`, balance `12413773` |

For the first call, the model response reported `usage.cost=0.000874`; official usage
reported `cost=218` micro-CNY. These fields are preserved as returned and are not
normalized into a claim that they use the same unit. The best reconciliation is the
ledger itself: 218 + 202 + 1459 = 1879, matching `97586227 − 97584348`. Other recent
usage rows belong to another key name and are not counted as Chronos calls.

## Mock and manual boundary

The offline suite uses local HTTP doubles. It covers OAuth PKCE/state/single-use
exchange, all three recovery-action branches, integer recharge validation, QR
generation, pending polling and terminal/expired states, one identical-prompt retry
after `paid`, direct-provider attribution and no-Dream behavior. It does not prove:

1. a real user login and consent through the official OAuth page;
2. a dashboard-bound APP URL or backend-attributed traffic;
3. a real insufficient-balance failure, payment, `paid` status, or retry round trip.

The real account currently has positive balance. No payment was created or completed
for this validation, and no automatic spend-down was done. See `TOKENPAY_VERIFICATION.md`
for the precise test status and manual handoff.

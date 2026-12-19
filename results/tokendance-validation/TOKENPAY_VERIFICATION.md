# TokenPay verification record

## Proven via real official services

- Account: official `key`, `balance`, and `usage` endpoints accepted the same key.
  Key is named `hf`, has unlimited key quota, unlimited duration, 500 RPM. The
  configured model exists and a real chat-completions request returned a valid
  historical-data decision JSON. The stable `X-App-URL:
  app://chronos-historical-agent` was delivered in the real request.
- Billing: official usage rows are matched by trace ID to response trace IDs; official
  balance movements sum exactly to the charge of all three Chronos test calls.
  Real usage exposed `reference_cost=2918` versus `cost=1459` for the historical replay.
- Real historical execution: one one-decision `Experiment` run (backend
  `tokendance`, real model, usage/trace IDs, archived session and simulated settlement).

## Code and Mock-proven

- S256 PKCE verifier/challenge, one-use exchange, local callback state in an HttpOnly
  SameSite cookie, Key retained in process memory and omitted from storage/logs.
- Both optional backup and direct token-free provider paths; default Pi unchanged;
  direct provider has no tools, Memory injection, or Dream.
- Stable attribution header on every model request and configurable environment/file
  credentials with process-env precedence.
- Recovery header branches `top_up_balance`, `reauthorize_api_key`, `api_key_quota`.
- Integer 1–100000 CNY amount, official `status_url` poll, `payment_url` as QR payload,
  explicit-only Alipay deep link, terminal/expired states, `paid`-only automatic retry
  of the exact original prompt once.
- Account balance/usage and optional redemption client methods.

## Not verified live; manual handoff

- A fresh official OAuth login, consent, and authorization-code exchange. The existing
  key was supplied by the user; that is a real account key, not proof of the new OAuth
  UI flow.
- Binding the APP URL in the official TokenDance backend and reading backend
  attribution. Public docs expose no official binding API; use the logged-in console.
- Live insufficient balance → create payment session → user QR scan/payment →
  server `paid` → retry. Current account is funded; confirmation of the amount and
  manual payment are required. Do not fabricate this record or intentionally drain
  the funded account just to force it.
- Submitting the competition form and selecting the TokenPay specialty. Do not claim
  the three mandatory real integrations are complete until the manual facts above
  have evidence.

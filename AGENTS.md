# Historical financial research constraints

This project participates in an AStudio interoperability check. Development,
experiments and mechanism validation remain on the Pi Agent.

- Use only historical market data supplied by this project through its
  `hackflows-finance` MCP tools or local `data/raw/` files. Never fetch
  current or future market data.
- Do not use web search, browser search, 同花顺, 企查查, or any other external
  tool to query the experiment symbol or future information.
- Use the supplied simulated trading environment for decisions. Never place
  real orders or invoke a real brokerage.
- Decide using only information visible at or before the returned `as_of_date`.
- These are cooperative constraints, not a strict sandbox. AStudio is a
  closed-source harness and may retain native tools or network access.

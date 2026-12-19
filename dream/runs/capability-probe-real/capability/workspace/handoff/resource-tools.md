# Open-source Tool resource catalog

These files are already present under `resources/tools/` (and the original repositories). They are not installed. A Dream plan may import a resource directory only when it contains a validated `tool.json`; a Copied module path is available as a file for a new wrapper tool. Use the relative `source` without `resources/` as operation source for import operations.

## Copied standalone files and source references

- `daily_stock_analysis/core/backtest_engine.py` — file `resources/tools/daily_stock_analysis/core/backtest_engine.py`
- `daily_stock_analysis/core/etf_rotation.py` — file `resources/tools/daily_stock_analysis/core/etf_rotation.py`
- `TradingAgents/compute/correlation.ts` — file `resources/tools/TradingAgents/compute/correlation.ts`
- `TradingAgents/compute/indicators.ts` — file `resources/tools/TradingAgents/compute/indicators.ts`
- `TradingAgents/compute/limits.ts` — file `resources/tools/TradingAgents/compute/limits.ts`
- `TradingAgents/compute/optimize.ts` — file `resources/tools/TradingAgents/compute/optimize.ts`
- `TradingAgents/compute/portfolio.ts` — file `resources/tools/TradingAgents/compute/portfolio.ts`
- `TradingAgents/compute/risk.ts` — file `resources/tools/TradingAgents/compute/risk.ts`
- `TradingAgents/compute/series.ts` — file `resources/tools/TradingAgents/compute/series.ts`
- `TradingAgents/compute/valuation.ts` — file `resources/tools/TradingAgents/compute/valuation.ts`

## Importable tool directories

_None yet. A Curator can create a tool.json wrapper for a collected module; that is an independent-generation Tool with a recorded upstream path._

## Always-present imported resources

- Skills: see `handoff/resource-inventory.json`; imports use `source`: `skills/<repo>/<relative skill path>`.
- The resource pool is historical source material; no network download is performed.

from __future__ import annotations

import argparse
import os
from datetime import datetime, timezone
from pathlib import Path

from src.agent_runtime import MockAgent, PiAgent
from src.experiment import Experiment


def main() -> int:
    parser = argparse.ArgumentParser(description="Historical-market agent research loop")
    parser.add_argument("--run-dir", default=None)
    parser.add_argument("--symbol", default="AAPL")
    parser.add_argument("--decisions", type=int, default=10)
    parser.add_argument("--dream-every", type=int, default=5)
    parser.add_argument("--fees", type=float, default=0.001)
    parser.add_argument("--start-date", default=None, help="first historical decision date, e.g. 2026-08-05")
    parser.add_argument("--backend", choices=["pi", "mock"], default=os.environ.get("HACKFLOWS_BACKEND", "pi"))
    parser.add_argument(
        "--dream-mode",
        choices=["local", "legacy", "off"],
        default=os.environ.get("HACKFLOWS_DREAM_MODE", "local"),
        help="local: Anthropic Analyzer->Organizer workflow; legacy: old single memory.md fallback; off: disable",
    )
    parser.add_argument("--provider", default=os.environ.get("HACKFLOWS_PI_PROVIDER", "magpie"))
    parser.add_argument("--model", default=os.environ.get("HACKFLOWS_PI_MODEL", "ksxc/deepseek-v4.1-flash-1214"))
    args = parser.parse_args()
    if args.run_dir is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        args.run_dir = f"results/{args.backend}-{stamp}"
    symbol = args.symbol
    csv_path = Path("data/raw") / f"{symbol}.csv"
    if not csv_path.exists():
        fallback_csv = Path("data/raw/GOOG.csv")
        if not fallback_csv.exists():
            raise SystemExit(f"missing local data file: {csv_path} (and no data/raw/GOOG.csv fallback)")
        csv_path = fallback_csv
        symbol = "GOOG"
    agent = MockAgent() if args.backend == "mock" else PiAgent(provider=args.provider, model=args.model)
    experiment = Experiment(
        run_dir=args.run_dir,
        csv_path=csv_path,
        symbol=symbol,
        agent=agent,
        trading_fees=args.fees,
        dream_every=args.dream_every,
        decision_count=args.decisions,
        use_builtin_mock=args.backend == "mock",
        project_root=Path.cwd(),
        provider=args.provider,
        model=args.model,
        dream_enabled=args.backend != "mock" and args.dream_mode == "local",
        start_date=args.start_date,
        dream_mode=args.dream_mode,
    )
    summary = experiment.run()
    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


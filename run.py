from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

from src.agent_runtime import MockAgent, PiAgent
from src.config import load_config, setting
from src.experiment import Experiment
from src.tokenpay import TokenDanceProvider, tokenpay_settings


def main() -> int:
    root = Path.cwd().resolve()
    config = load_config(root)
    parser = argparse.ArgumentParser(description="Historical-market agent research loop")
    parser.add_argument("--run-dir", default=None)
    parser.add_argument("--symbol", default="AAPL")
    parser.add_argument("--decisions", type=int, default=10)
    parser.add_argument("--dream-every", type=int, default=5)
    parser.add_argument("--fees", type=float, default=0.001)
    parser.add_argument("--start-date", default=None, help="first historical decision date, e.g. 2026-08-05")
    parser.add_argument("--data-dir", default=None, help="local historical CSV directory")
    parser.add_argument(
        "--backend",
        choices=["pi", "tokendance", "mock"],
        default=setting(config, "backend", env="HACKFLOWS_BACKEND", default="pi"),
    )
    parser.add_argument(
        "--dream-mode",
        choices=["local", "legacy", "off"],
        default=setting(
            config, "dream_mode", env="HACKFLOWS_DREAM_MODE", default="local"
        ),
        help="local: Analyzer->Organizer workflow; legacy: old memory.md fallback; off: disable persistence",
    )
    parser.add_argument("--provider", default=None)
    parser.add_argument("--model", default=None)
    args = parser.parse_args()
    if args.backend == "tokendance":
        args.dream_mode = "off"
    if args.run_dir is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        args.run_dir = f"results/{args.backend}-{stamp}"
    symbol = args.symbol
    data_dir = Path(args.data_dir).expanduser().resolve() if args.data_dir else root / "data" / "raw"
    csv_path = data_dir / f"{symbol}.csv"
    if not csv_path.exists():
        raise SystemExit(f"missing local data file: {csv_path}")
    if args.backend == "tokendance":
        selected = tokenpay_settings(root)
        if args.model:
            selected["HACKFLOWS_TOKENDANCE_MODEL"] = args.model
        tokenpay = TokenDanceProvider.from_env(selected)
        if tokenpay is None:
            raise SystemExit(
                "TokenDance is not configured: set HACKFLOWS_TOKENDANCE_API_KEY and "
                "HACKFLOWS_TOKENDANCE_MODEL in the environment or config/tokenpay.env"
            )
        args.provider = "tokendance"
        args.model = tokenpay.model
        agent = tokenpay
    else:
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
        project_root=root,
        provider=args.provider,
        model=args.model,
        dream_enabled=args.backend == "pi" and args.dream_mode == "local",
        start_date=args.start_date,
        dream_mode=args.dream_mode,
    )
    summary = experiment.run()
    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


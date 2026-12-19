from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Plot an experiment equity curve")
    parser.add_argument("--run-dir", default="results/pi-run")
    args = parser.parse_args()
    run_dir = Path(args.run_dir)
    rows = json.loads((run_dir / "equity_curve.json").read_text(encoding="utf-8"))
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    from datetime import datetime

    dates = [datetime.fromisoformat(row["date"]) for row in rows]
    values = [row["portfolio_value"] for row in rows]
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(dates, values, marker="o", linewidth=2, color="#1f77b4")
    ax.axhline(10_000, color="#888888", linestyle="--", linewidth=1, label="Initial capital")
    ax.scatter([dates[0]], [values[0]], color="#2ca02c", zorder=5, label="Start")
    ax.scatter([dates[-1]], [values[-1]], color="#d62728", zorder=5, label="End")
    ax.set_title("AAPL historical simulation — portfolio value (Gym-Trading-Env)")
    ax.set_xlabel("Visible decision date")
    ax.set_ylabel("Portfolio value (USD)")
    ax.grid(alpha=0.25)
    ax.legend(loc="best")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d"))
    fig.autofmt_xdate()
    fig.tight_layout()
    output = run_dir / "equity_curve.png"
    fig.savefig(output, dpi=160)
    plt.close(fig)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


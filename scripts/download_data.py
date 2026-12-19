from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from pathlib import Path


SYMBOLS = ("AAPL", "MSFT", "NVDA")
FALLBACK_URL = "https://raw.githubusercontent.com/kernc/backtesting.py/master/backtesting/test/GOOG.csv"


def download_yfinance(outdir: Path) -> dict[str, tuple[str, str, int]]:
    import yfinance as yf

    today = datetime.now(timezone.utc).date()
    end = today
    start = today - timedelta(days=183)
    downloaded: dict[str, tuple[str, str, int]] = {}
    for symbol in SYMBOLS:
        for attempt in range(3):
            try:
                frame = yf.download(
                    symbol,
                    start=str(start),
                    end=str(end),
                    interval="1d",
                    auto_adjust=False,
                    progress=False,
                    threads=False,
                )
                if frame is None or frame.empty:
                    raise RuntimeError("empty yfinance response")
                if getattr(frame.columns, "nlevels", 1) > 1:
                    frame.columns = frame.columns.get_level_values(0)
                frame = frame[
                    [c for c in ["Open", "High", "Low", "Close", "Adj Close", "Volume"] if c in frame.columns]
                ]
                frame = frame.dropna(how="all")
                frame = frame[frame.index.normalize() < end]
                if frame.empty:
                    raise RuntimeError("no completed trading days in response")
                frame.to_csv(outdir / f"{symbol}.csv")
                downloaded[symbol] = (
                    frame.index.min().date().isoformat(),
                    frame.index.max().date().isoformat(),
                    len(frame),
                )
                break
            except Exception as exc:
                if attempt == 2:
                    print(f"{symbol}: yfinance failed after 3 attempts: {exc!r}")
                else:
                    time.sleep(2)
    return downloaded


def download_fallback(outdir: Path) -> None:
    from urllib.request import urlopen

    target = outdir / "GOOG.csv"
    with urlopen(FALLBACK_URL, timeout=30) as response:
        target.write_bytes(response.read())
    print(f"fallback written to {target}")


def main() -> int:
    outdir = Path("data/raw")
    outdir.mkdir(parents=True, exist_ok=True)
    downloaded = download_yfinance(outdir)
    if not downloaded:
        print("no yfinance symbols succeeded; trying Backtesting.py GOOG.csv fallback")
        try:
            download_fallback(outdir)
            return 0
        except Exception as exc:
            print(f"fallback failed: {exc!r}")
            return 1
    print(downloaded)
    return 0 if len(downloaded) == len(SYMBOLS) else 2


if __name__ == "__main__":
    raise SystemExit(main())

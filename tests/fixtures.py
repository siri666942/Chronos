from __future__ import annotations

import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MARKET_FIXTURE = ROOT / "data" / "fixtures" / "AAPL.csv"


def install_market_fixture(root: Path, symbol: str = "AAPL") -> Path:
    """Provide a self-contained synthetic replay CSV in a temporary project."""
    target = root / "data" / "raw" / f"{symbol}.csv"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(MARKET_FIXTURE, target)
    return target


def ensure_repo_market_data() -> Path:
    """Use the real local CSV when present; in a clean checkout use the fixture."""
    real = ROOT / "data" / "raw" / "AAPL.csv"
    if real.is_file():
        return real
    target = install_market_fixture(ROOT)
    # A generated ignored local file; tracked fixture data is untouched.
    return target

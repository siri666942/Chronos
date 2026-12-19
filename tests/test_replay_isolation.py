from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.market_env import LocalMarket
from src.session_logs import new_trading_session
from tests.fixtures import MARKET_FIXTURE, install_market_fixture


class ReplayIsolationTests(unittest.TestCase):
    def test_visible_history_ends_at_decision_date(self) -> None:
        market = LocalMarket(MARKET_FIXTURE, symbol="AAPL", start_date="2026-07-10")
        self.assertEqual(market.state()["date"], "2026-07-10")
        visible = market.visible_history()
        self.assertEqual(visible[-1]["date"], market.state()["date"])
        self.assertTrue(all(row["date"] <= market.state()["date"] for row in visible))
        self.assertNotIn("2026-07-13", [row["date"] for row in visible])
        step = market.step(0.5)
        self.assertEqual(step["before"]["date"], "2026-07-10")
        self.assertEqual(step["after"]["date"], "2026-07-13")

    def test_small_historical_file_fails_clearly(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "short.csv"
            path.write_text(
                "Date,Open,High,Low,Close,Volume\n2026-07-01,1,1,1,1,1\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError) as context:
                LocalMarket(path, symbol="AAPL", history_size=3)
            self.assertIn("history_size", str(context.exception))

    def test_session_workspaces_are_independent_and_logged(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            install_market_fixture(root)
            first, _, first_ws = new_trading_session(root, "trade", as_of_date="2026-07-10")
            second, _, second_ws = new_trading_session(root, "trade", as_of_date="2026-07-10")
            self.assertNotEqual(first, second)
            self.assertNotEqual(first_ws, second_ws)
            (first_ws / "scratch.txt").write_text("first only", encoding="utf-8")
            self.assertFalse((second_ws / "scratch.txt").exists())
            self.assertEqual(
                sorted(path.name for path in (root / "sessions" / "trading").iterdir()),
                sorted([first, second]),
            )
            self.assertFalse((root / "sessions" / "trading" / first / "meta.json").exists())


if __name__ == "__main__":
    unittest.main()

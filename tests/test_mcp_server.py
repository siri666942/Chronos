from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from mcp_server import FinanceSession, build_server
from tests.fixtures import ensure_repo_market_data

ensure_repo_market_data()


def call(server, name: str, arguments: dict | None = None) -> dict:
    result = asyncio.run(server.call_tool(name, arguments or {}))
    if result.is_error:
        raise AssertionError(result.content[0].text)
    return json.loads(result.content[0].text)


class McpServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.session = FinanceSession(
            Path(__file__).resolve().parents[1],
            start_date="2026-08-03",
            run_dir=Path(self.tmp.name),
        )
        self.server = build_server(self.session)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_tool_catalog_contains_first_layer_capabilities(self) -> None:
        tools = asyncio.run(self.server.list_tools())
        self.assertEqual(
            {tool.name for tool in tools},
            {
                "history_query",
                "market_status",
                "account_status",
                "trade_decide",
                "advance_time",
                "memory_index",
                "memory_read",
                "dream_status",
                "run_dream",
            },
        )

    def test_history_and_account_are_visible_at_start_date(self) -> None:
        status = call(self.server, "market_status")
        self.assertEqual(status["date"], "2026-08-03")
        history = call(self.server, "history_query", {"limit": 5})
        self.assertEqual(history["rows"][-1]["date"], "2026-08-03")
        self.assertLessEqual(max(row["date"] for row in history["rows"]), status["date"])
        account = call(self.server, "account_status")
        self.assertEqual(account["position"], 0.0)
        self.assertEqual(account["cash"], 10_000.0)

    def test_trade_and_advance_use_existing_market_engine(self) -> None:
        trade = call(self.server, "trade_decide", {"target_position": 0.5, "reason": "test"})
        self.assertEqual(trade["target_position"], 0.5)
        self.assertEqual(trade["after"]["date"], "2026-08-04")
        self.assertEqual(trade["before"]["position"], 0.0)
        self.assertEqual(trade["after"]["position"], 0.5)
        advanced = call(self.server, "advance_time")
        self.assertEqual(advanced["advanced_from"]["date"], "2026-08-04")
        self.assertEqual(advanced["result"]["after"]["date"], "2026-08-05")
        self.assertEqual(advanced["result"]["target_position"], 0.5)

    def test_invalid_position_and_future_history_are_rejected(self) -> None:
        with self.assertRaises(Exception):
            call(self.server, "trade_decide", {"target_position": 0.25, "reason": "test"})
        history = call(self.server, "history_query", {"limit": 120, "end_date": "2026-08-03"})
        self.assertTrue(history["rows"])
        self.assertTrue(all(row["date"] <= "2026-08-03" for row in history["rows"]))
        self.assertNotIn("2026-08-04", [row["date"] for row in call(self.server, "history_query", {"limit": 120})["rows"]])

    def test_memory_access_uses_index_and_rejects_path_escape(self) -> None:
        index = call(self.server, "memory_index")
        self.assertIn("[[research-protocol]]", index["index"])
        self.assertIn("research-protocol.md", index["files"])
        protocol = call(self.server, "memory_read", {"name": "research-protocol.md"})
        self.assertIn("# Historical-market research protocol", protocol["content"])
        with self.assertRaises(Exception):
            call(self.server, "memory_read", {"name": "../dream/state.json"})
        with self.assertRaises(Exception):
            call(self.server, "memory_read", {"name": "/etc/passwd"})

    def test_calls_are_journaled(self) -> None:
        call(self.server, "market_status")
        records = [json.loads(line) for line in self.session.journal_path.read_text(encoding="utf-8").splitlines()]
        self.assertTrue(any(record["type"] == "tool.call" and record["payload"]["tool"] == "market_status" for record in records))
        self.assertTrue(any(record["type"] == "tool.result" and record["payload"]["tool"] == "market_status" for record in records))

    def test_dream_status_reuses_local_runner(self) -> None:
        status = call(self.server, "dream_status")
        self.assertIn("pending_sessions", status)
        self.assertIn("processed_sessions", status)

    def test_run_dream_delegates_to_existing_runner(self) -> None:
        class FakeRunner:
            def __init__(self) -> None:
                self.called = False

            def run_dream(self) -> dict:
                self.called = True
                return {"status": "no_pending", "pending": 0}

        runner = FakeRunner()
        self.session._dream_runner = lambda: runner
        result = call(self.server, "run_dream")
        self.assertTrue(runner.called)
        self.assertEqual(result["status"], "no_pending")


if __name__ == "__main__":
    unittest.main()

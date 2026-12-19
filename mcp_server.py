from __future__ import annotations

import argparse
import json
import os
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp.server.mcpserver import MCPServer  # noqa: E402

from src.dream_runtime import LocalDreamRunner  # noqa: E402
from src.config import load_config, setting  # noqa: E402
from src.market_env import LocalMarket  # noqa: E402
from src.memory_store import current_dir, ensure_memory, memory_files  # noqa: E402
from src.memory_timeline import (  # noqa: E402
    visible_file_text as visible_memory_text,
    visible_files as visible_memory_files,
    visible_index,
)


class FinanceSession:
    """One MCP process owns one market account and appends every action to a journal."""

    def __init__(
        self,
        project_root: str | Path,
        *,
        symbol: str = "AAPL",
        start_date: str | None = None,
        initial_cash: float = 10_000.0,
        history_size: int = 30,
        run_dir: str | Path | None = None,
        data_dir: str | Path | None = None,
    ) -> None:
        self.root = Path(project_root).resolve()
        self.symbol = symbol.upper()
        self.data_dir = Path(data_dir).resolve() if data_dir else self.root / "data" / "raw"
        csv_path = self.data_dir / f"{self.symbol}.csv"
        if not csv_path.is_file():
            raise ValueError(f"symbol {self.symbol!r} is not present in {self.data_dir}")
        self.market = LocalMarket(
            csv_path,
            symbol=self.symbol,
            initial_cash=initial_cash,
            history_size=history_size,
            start_date=start_date,
        )
        ensure_memory(self.root)
        self.run_dir = Path(run_dir).resolve() if run_dir else self._new_run_dir()
        self._lock = threading.RLock()
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.journal_path = self.run_dir / "mcp_events.jsonl"
        self.journal_path.write_text("", encoding="utf-8")
        self._journal("session.started", {
            "project_root": str(self.root),
            "symbol": self.symbol,
            "data_file": str(csv_path),
            "start_date": start_date,
            "initial_cash": initial_cash,
            "history_size": history_size,
            "market": self.market.state(),
        })

    def _new_run_dir(self) -> Path:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        return self.root / "results" / "astudio-runs" / stamp

    def _journal(self, kind: str, payload: dict[str, Any]) -> None:
        record = {
            "type": kind,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": payload,
        }
        with self.journal_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")

    def _call(self, tool: str, arguments: dict[str, Any], action):
        with self._lock:
            self._journal("tool.call", {"tool": tool, "arguments": arguments})
            before = self.market.state()
            result = action()
            after = self.market.state()
            self._journal(
                "tool.result",
                {"tool": tool, "before": before, "after": after, "result": result},
            )
            return result

    def market_status(self) -> dict[str, Any]:
        def action() -> dict[str, Any]:
            return {
                "date": self.market.state()["date"],
                "symbol": self.symbol,
                "market_status": "closed" if self.market.done else "historical_simulation",
                "is_last_bar": self.market.done,
                "legal_position_targets": self.market.legal_actions(),
                "history_size": self.market.history_size,
                "data_source": "local CSV only",
            }
        return self._call("market_status", {}, action)

    def history_query(self, limit: int = 30, start_date: str | None = None, end_date: str | None = None) -> dict[str, Any]:
        def action() -> dict[str, Any]:
            if limit < 1 or limit > 120:
                raise ValueError("limit must be between 1 and 120")
            rows = self.market.visible_history(max(self.market.history_size, limit))
            if start_date:
                rows = [row for row in rows if row["date"] >= start_date]
            if end_date:
                rows = [row for row in rows if row["date"] <= end_date]
            return {
                "symbol": self.symbol,
                "as_of_date": self.market.state()["date"],
                "source": "local CSV, visible history only",
                "rows": rows[-limit:],
            }
        args = {"limit": limit, "start_date": start_date, "end_date": end_date}
        return self._call("history_query", args, action)

    def account_status(self) -> dict[str, Any]:
        return self._call("account_status", {}, self.market.state)

    def trade_decide(self, target_position: float, reason: str) -> dict[str, Any]:
        def action() -> dict[str, Any]:
            if not reason.strip():
                raise ValueError("reason is required")
            result = self.market.step(target_position)
            return result
        return self._call("trade_decide", {"target_position": target_position, "reason": reason}, action)

    def advance_time(self) -> dict[str, Any]:
        def action() -> dict[str, Any]:
            current = self.market.state()
            result = self.market.step(current["position"])
            return {"advanced_from": current, "result": result}
        return self._call("advance_time", {}, action)

    def memory_index(self) -> dict[str, Any]:
        def action() -> dict[str, Any]:
            ensure_memory(self.root)
            as_of = self.market.state()["date"]
            index = visible_index(self.root, as_of)
            visible = visible_memory_files(self.root, as_of)
            files = sorted(
                name
                for name in visible
                if visible_memory_text(self.root, name, visible=visible) is not None
            )
            return {
                "root": "memory/current",
                "as_of_date": as_of,
                "index": index,
                "files": files,
            }
        return self._call("memory_index", {}, action)

    def memory_read(self, name: str) -> dict[str, Any]:
        def action() -> dict[str, Any]:
            current = current_dir(self.root).resolve()
            requested = Path(name)
            if requested.is_absolute() or ".." in requested.parts or requested.suffix.lower() not in {".md", ".txt"}:
                raise ValueError("memory file must be a relative .md/.txt path in memory/current")
            target = (current / requested).resolve()
            if current not in target.parents:
                raise ValueError("memory file must stay inside memory/current")
            as_of = self.market.state()["date"]
            visible = visible_memory_files(self.root, as_of)
            rel = requested.as_posix()
            content = visible_memory_text(self.root, rel, visible=visible)
            if rel == "_index.md":
                content = visible_index(self.root, as_of)
            if content is None:
                raise FileNotFoundError(
                    f"memory file not visible at {as_of}: {rel}"
                )
            return {"name": rel, "content": content}
        return self._call("memory_read", {"name": name}, action)

    def dream_status(self) -> dict[str, Any]:
        def action() -> dict[str, Any]:
            runner = self._dream_runner()
            pending, sessions = runner.pending_sessions()
            return {
                "completed_sessions": len(sessions),
                "pending_sessions": [session["session_id"] for session in pending],
                "processed_sessions": runner._state().get("processed", []),
                "last_success_run": runner._state().get("last_success_run"),
            }
        return self._call("dream_status", {}, action)

    def run_dream(self) -> dict[str, Any]:
        def action() -> dict[str, Any]:
            runner = self._dream_runner()
            return runner.run_dream()
        with self._lock:
            # Dream uses a long-lived Pi subprocess; journal only the result.
            self._journal("tool.call", {"tool": "run_dream", "arguments": {}})
            result = action()
            self._journal("tool.result", {"tool": "run_dream", "result": result})
            return result

    def _dream_runner(self) -> LocalDreamRunner:
        config = load_config(self.root)
        return LocalDreamRunner(
            self.root,
            provider=setting(config, "provider", env="HACKFLOWS_PI_PROVIDER"),
            model=setting(config, "model", env="HACKFLOWS_PI_MODEL"),
            timeout=int(
                setting(
                    config,
                    "dream_timeout",
                    env="HACKFLOWS_DREAM_TIMEOUT",
                    default=240,
                )
            ),
        )


def build_server(session: FinanceSession) -> MCPServer:
    server = MCPServer(
        name="hackflows-finance",
        version="0.1.0",
        instructions=(
            "Historical financial research environment backed by local CSV data and Gym-Trading-Env. "
            "Use only these tools for market data and simulated trades. Never use external search, "
            "real brokerage tools, or information after the returned as_of_date. Read memory_index first, "
            "then memory_read for relevant linked files. run_dream is an optional first-layer maintenance action."
        ),
    )

    @server.tool(name="history_query")
    def history_query(limit: int = 30, start_date: str | None = None, end_date: str | None = None) -> dict[str, Any]:
        """Query historical OHLCV only through and including the current simulation date."""
        return session.history_query(limit=limit, start_date=start_date, end_date=end_date)

    @server.tool(name="market_status")
    def market_status() -> dict[str, Any]:
        """Return the historical simulation's current date, status and legal position targets."""
        return session.market_status()

    @server.tool(name="account_status")
    def account_status() -> dict[str, Any]:
        """Return the simulated account price, position, cash, shares, fees and total return."""
        return session.account_status()

    @server.tool(name="trade_decide")
    def trade_decide(target_position: float, reason: str) -> dict[str, Any]:
        """Make a simulated decision using target_position in {0.0, 0.5, 1.0}; this advances one bar."""
        return session.trade_decide(target_position, reason)

    @server.tool(name="advance_time")
    def advance_time() -> dict[str, Any]:
        """Advance the simulation by one historical bar without changing the current position."""
        return session.advance_time()

    @server.tool(name="memory_index")
    def memory_index() -> dict[str, Any]:
        """Read memory/current/_index.md and its file catalog. Read this before other memory files."""
        return session.memory_index()

    @server.tool(name="memory_read")
    def memory_read(name: str) -> dict[str, Any]:
        """Read one safe relative Markdown/text file from memory/current."""
        return session.memory_read(name)

    @server.tool(name="dream_status")
    def dream_status() -> dict[str, Any]:
        """Check pending sessions and whether the first-layer local Dream runner has run."""
        return session.dream_status()

    @server.tool(name="run_dream")
    def run_dream() -> dict[str, Any]:
        """Run the existing first-layer Analyzer-to-Organizer local Dream workflow when sessions are pending."""
        return session.run_dream()

    return server


def main() -> int:
    parser = argparse.ArgumentParser(description="Hackflows finance MCP server")
    parser.add_argument("--project-root", default=str(ROOT))
    parser.add_argument("--symbol", default=os.environ.get("HACKFLOWS_MCP_SYMBOL", "AAPL"))
    parser.add_argument("--start-date", default=os.environ.get("HACKFLOWS_MCP_START_DATE"))
    parser.add_argument("--initial-cash", type=float, default=float(os.environ.get("HACKFLOWS_MCP_INITIAL_CASH", "10000")))
    parser.add_argument("--history-size", type=int, default=int(os.environ.get("HACKFLOWS_MCP_HISTORY_SIZE", "30")))
    parser.add_argument("--run-dir", default=None)
    parser.add_argument(
        "--data-dir",
        default=os.environ.get("HACKFLOWS_MCP_DATA_DIR"),
        help="optional local CSV directory (defaults to <project-root>/data/raw)",
    )
    args = parser.parse_args()
    session = FinanceSession(
        args.project_root,
        symbol=args.symbol,
        start_date=args.start_date,
        initial_cash=args.initial_cash,
        history_size=args.history_size,
        run_dir=args.run_dir,
        data_dir=args.data_dir,
    )
    print(f"[hackflows-finance] run journal: {session.journal_path}", file=sys.stderr)
    server = build_server(session)
    server.run("stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

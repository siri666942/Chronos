from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402


async def main() -> int:
    run_dir = ROOT / "results" / "astudio-validation" / "mcp-stdio-proof"
    run_dir.mkdir(parents=True, exist_ok=True)
    server = StdioServerParameters(
        command=sys.executable,
        args=[
            str(ROOT / "mcp_server.py"),
            "--project-root",
            str(ROOT),
            "--symbol",
            "AAPL",
            "--start-date",
            "2026-08-03",
            "--run-dir",
            str(run_dir),
        ],
    )
    async with stdio_client(server) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            init = await session.initialize()
            tools = await session.list_tools()
            calls = {}
            for name, args in [
                ("market_status", {}),
                ("history_query", {"limit": 3}),
                ("account_status", {}),
                ("memory_index", {}),
                ("memory_read", {"name": "research-protocol.md"}),
                ("dream_status", {}),
                ("trade_decide", {"target_position": 0.5, "reason": "MCP transport verification"}),
                ("advance_time", {}),
            ]:
                result = await session.call_tool(name, args)
                payload = json.loads(result.content[0].text)
                calls[name] = {"is_error": result.is_error, "result": payload}
            # Do not run a real Dream from a transport smoke test: there are no
            # pending sessions and a model-backed maintenance action has side effects.
            calls["run_dream_exposed"] = {"tool_in_list": "run_dream" in [tool.name for tool in tools.tools]}
            evidence = {
                "transport": "stdio",
                "server": {"name": init.server_info.name, "version": init.server_info.version},
                "protocol_version": init.protocol_version,
                "tool_names": [tool.name for tool in tools.tools],
                "calls": calls,
            }
            (run_dir / "stdio-proof.json").write_text(
                json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(json.dumps({"server": evidence["server"], "tools": evidence["tool_names"], "calls": list(calls)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))



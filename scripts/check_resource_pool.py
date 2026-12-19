from __future__ import annotations

import json
import subprocess
from pathlib import Path


CHECK = {
    "financial-services": "https://github.com/anthropics/financial-services",
    "ai-hedge-fund": "https://github.com/virattt/ai-hedge-fund",
    "TradingAgents": "https://github.com/TauricResearch/TradingAgents",
    "dexter": "https://github.com/virattt/dexter",
    "claude-cookbooks": "https://github.com/anthropics/claude-cookbooks",
    "TradingAgents-CN": "https://github.com/hsliuping/TradingAgents-CN",
    "daily_stock_analysis": "https://github.com/ZhuLinsen/daily_stock_analysis",
}


def git(path: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(path), *args], text=True, encoding="utf-8").strip()


def main() -> int:
    root = Path("resources/repos")
    report = {}
    for name, url in CHECK.items():
        path = root / name
        report[name] = {
            "path": str(path),
            "url": url,
            "head": git(path, "rev-parse", "HEAD"),
            "status_clean": git(path, "status", "--porcelain") == "",
            "license_files": sorted(
                item.name
                for item in path.iterdir()
                if item.is_file() and item.name.upper().startswith(("LICENSE", "LICENCE", "COPYING"))
            ),
            "license_note": (
                "README declares MIT; no LICENSE file is present in pinned upstream commit"
                if name == "dexter"
                else ""
            ),
        }
    reference = Path("resources/repos/claude-cookbooks/managed_agents/CMA_dreaming_with_a_dynamic_workflow.ipynb")
    report["dream_reference_notebook"] = {
        "path": str(reference),
        "exists": reference.is_file(),
        "bytes": reference.stat().st_size if reference.is_file() else 0,
    }
    data = {}
    for symbol in ("AAPL", "MSFT", "NVDA"):
        csv = Path("data/raw") / f"{symbol}.csv"
        data[symbol] = {
            "path": str(csv),
            "bytes": csv.stat().st_size,
            "rows_excluding_header": len(csv.read_text(encoding="utf-8").splitlines()) - 1,
        }
    report["market_data"] = data
    Path("resources/VERIFY.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    required = CHECK.keys()
    ok = all(report[name]["status_clean"] and len(report[name]["head"]) >= 7 for name in required)
    ok = ok and report["dream_reference_notebook"]["exists"]
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())


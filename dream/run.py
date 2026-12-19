from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.dream_runtime import LocalDreamRunner  # noqa: E402


def _default_provider() -> str | None:
    return os.environ.get("HACKFLOWS_PI_PROVIDER") or "magpie"


def _default_model() -> str | None:
    return os.environ.get("HACKFLOWS_PI_MODEL") or "ksxc/deepseek-v4.1-flash-1214"


def main() -> int:
    parser = argparse.ArgumentParser(description="Local serial Dream workflow")
    parser.add_argument("--root", default=str(ROOT), help="project root containing memory/ and sessions/")
    parser.add_argument("--provider", default=_default_provider())
    parser.add_argument("--model", default=_default_model())
    parser.add_argument("--timeout", type=int, default=240)
    parser.add_argument("--status", action="store_true", help="show pending session count and memory index")
    parser.add_argument("--show-index", action="store_true", help="print memory/current/_index.md")
    args = parser.parse_args()
    runner = LocalDreamRunner(
        args.root,
        provider=args.provider,
        model=args.model,
        timeout=args.timeout,
    )
    if args.show_index:
        print(runner.show_index())
        return 0
    pending, sessions = runner.pending_sessions()
    if args.status:
        print(
            json.dumps(
                {
                    "completed_sessions": len(sessions),
                    "pending_sessions": [session["session_id"] for session in pending],
                    "processed_sessions": runner._state().get("processed", []),
                    "last_success_run": runner._state().get("last_success_run"),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    try:
        result = runner.run_dream()
    except Exception as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

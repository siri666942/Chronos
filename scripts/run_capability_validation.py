from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.capability_store import CapabilityCurator, CapabilityStore  # noqa: E402
from src.dream_runtime import LocalDreamRunner  # noqa: E402


def main() -> int:
    """Optional real-model capability review on the project's existing evidence."""
    provider = os.environ.get("HACKFLOWS_PI_PROVIDER") or "magpie"
    model = os.environ.get("HACKFLOWS_PI_MODEL") or "ksxc/deepseek-v4.1-flash-1214"
    runner = LocalDreamRunner(ROOT, provider=provider, model=model, timeout=240)
    run_id = "capability-probe-real"
    run_dir = runner.runs_root / run_id
    if run_dir.exists():
        raise SystemExit(f"run directory already exists: {run_dir}")
    run_dir.mkdir(parents=True)
    cwd = run_dir / "workspace"
    cwd.mkdir()
    store = CapabilityStore(ROOT)
    store.ensure()
    # Reuse completed session evidence; do not reprocess or mutate Dream state.
    observations = []
    for session in runner._completed_sessions():
        observations.append(
            {
                "session_id": session["session_id"],
                "as_of_date": session.get("as_of_date"),
                "symbol": session.get("symbol"),
                "kind": session.get("kind"),
                "note": "See the frozen session transcript for the evidence.",
            }
        )
    result = runner._run_capability_curator(
        cwd=cwd,
        run_dir=run_dir,
        memory_source=runner.memory_root,
        observations=observations,
        pending=runner._completed_sessions(),
    )
    compact = {
        "ok": result.get("ok"),
        "error": result.get("error"),
        "publish": (result.get("publish") or {}).get("change_id"),
        "no_change_reason": result.get("no_change_reason"),
        "curator_exit_code": (result.get("curator") or {}).get("exit_code"),
    }
    (run_dir / "validation-outcome.json").write_text(
        json.dumps(compact, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(compact, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())

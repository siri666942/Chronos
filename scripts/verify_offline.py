from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    """Run a clean-directory Mock replay without a model API or machine paths."""
    with tempfile.TemporaryDirectory(prefix="hackflows-offline-") as temp:
        root = Path(temp)
        data = root / "historical"
        data.mkdir()
        shutil.copy2(ROOT / "data" / "fixtures" / "AAPL.csv", data / "AAPL.csv")
        run_dir = root / "run"
        completed = subprocess.run(
            [
                sys.executable,
                str(ROOT / "run.py"),
                "--backend",
                "mock",
                "--dream-mode",
                "off",
                "--data-dir",
                str(data),
                "--run-dir",
                str(run_dir),
                "--decisions",
                "3",
                "--dream-every",
                "0",
            ],
            cwd=root,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
        )
        if completed.returncode != 0:
            print(completed.stderr, file=sys.stderr)
            print(completed.stdout, file=sys.stderr)
            return completed.returncode
        summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
        result = {
            "status": "ok",
            "backend": summary["backends"],
            "decisions": summary["decisions"],
            "dreams": summary["dreams"],
            "dream_mode": summary["dream_mode"],
            "sessions": len(list((root / "sessions" / "trading").iterdir())),
            "clean_directory": True,
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())

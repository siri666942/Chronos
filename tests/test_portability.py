from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

from src.agent_runtime import PiAgent
from src.config import load_config, pi_command, setting
from src.dream_runtime import LocalDreamRunner


class PortabilityTests(unittest.TestCase):
    def test_pi_command_uses_config_without_user_path(self) -> None:
        config = {"pi": {"launcher": "pi-launcher", "provider": "local", "model": "local-model"}}
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(pi_command(config), ["pi-launcher"])
            self.assertEqual(setting(config, "provider"), "local")

    def test_pi_command_supports_node_launcher_and_environment_override(self) -> None:
        config = {"pi": {"launcher": "/opt/pi/pi-launcher.js", "node": "node-custom"}}
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(pi_command(config), ["node-custom", "/opt/pi/pi-launcher.js"])
        with mock.patch.dict(os.environ, {"HACKFLOWS_PI_LAUNCHER": "/usr/local/bin/pi"}):
            self.assertEqual(pi_command(config), ["/usr/local/bin/pi"])

    def test_config_file_and_environment_defaults(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config_dir = root / "config"
            config_dir.mkdir()
            (config_dir / "pi.toml").write_text(
                '[pi]\nprovider = "file-provider"\nmodel = "file-model"\n',
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {}, clear=True):
                config = load_config(root)
                self.assertEqual(setting(config, "provider"), "file-provider")
                self.assertEqual(setting(config, "model"), "file-model")
            with mock.patch.dict(
                os.environ, {"HACKFLOWS_PI_MODEL": "environment-model"}, clear=True
            ):
                self.assertEqual(setting(config, "model", env="HACKFLOWS_PI_MODEL"), "environment-model")

    def test_agent_and_dream_runtime_share_config_defaults(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "config").mkdir()
            (root / "config" / "pi.toml").write_text(
                '[pi]\nprovider = "configured-provider"\nmodel = "configured-model"\n',
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {}, clear=True):
                agent = PiAgent(project_root=root, cwd=root)
                runner = LocalDreamRunner(root, prompts_dir=Path(__file__).resolve().parents[1] / "dream" / "prompts")
                self.assertEqual(agent.provider, "configured-provider")
                self.assertEqual(agent.model, "configured-model")
                self.assertEqual(runner.provider, "configured-provider")
                self.assertEqual(runner.model, "configured-model")

    def test_no_machine_specific_defaults_in_source(self) -> None:
        root = Path(__file__).resolve().parents[1]
        files = [
            root / "run.py",
            root / "mcp_server.py",
            root / "dream" / "run.py",
            root / "src" / "agent_runtime.py",
            root / "src" / "dream_runtime.py",
            root / "src" / "experiment.py",
        ]
        combined = "\n".join(path.read_text(encoding="utf-8") for path in files)
        self.assertNotIn("C:\\Users\\KC", combined)
        self.assertNotIn("ksxc/deepseek-v4.1-flash-1214", combined)
        self.assertNotIn('or "magpie"', combined)

    def test_mock_backend_runs_with_custom_data_dir(self) -> None:
        import subprocess
        import tempfile

        fixture = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "AAPL.csv"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = root / "historical"
            data.mkdir()
            (data / "AAPL.csv").write_bytes(fixture.read_bytes())
            run_dir = root / "run"
            completed = subprocess.run(
                [
                    sys.executable,
                    str(Path(__file__).resolve().parents[1] / "run.py"),
                    "--backend",
                    "mock",
                    "--dream-mode",
                    "off",
                    "--data-dir",
                    str(data),
                    "--run-dir",
                    str(run_dir),
                    "--decisions",
                    "2",
                    "--dream-every",
                    "0",
                ],
                cwd=root,
                text=True,
                encoding="utf-8",
                capture_output=True,
                check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
            summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["decisions"], 2)
            self.assertEqual(summary["backends"], ["mock"])
            self.assertEqual(summary["dreams"], 0)
            episodes = [
                json.loads(line)
                for line in (run_dir / "episodes.jsonl").read_text(encoding="utf-8").splitlines()
            ]
            self.assertTrue(all(episode["after"]["date"] <= episode["after"]["date"] for episode in episodes))
            self.assertTrue(all(value["date"] <= episode["input"]["as_of_date"] for episode in episodes for value in episode["input"]["visible_history"]))


if __name__ == "__main__":
    unittest.main()

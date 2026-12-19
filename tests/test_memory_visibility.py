from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from src.agent_runtime import MockAgent, PiAgent
from src.capability_store import CapabilityCurator, CapabilityStore
from src.experiment import Experiment
from src.memory_timeline import (
    effective_date,
    ledger_path,
    materialize_visible,
    record_dream,
    session_known_date,
    visible_files,
)
from src.memory_store import current_dir, ensure_memory
from src.session_logs import new_trading_session
from tests.test_capability_iteration import CapabilityFixture, skill_operation
from tests.fixtures import MARKET_FIXTURE
from mcp_server import FinanceSession

ROOT = Path(__file__).resolve().parents[1]


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _session_folder(root: Path, session_id: str, *, as_of: str, settled: str) -> Path:
    folder = root / "sessions" / "trading" / session_id
    _write(
        folder / "meta.json",
        json.dumps({"session_id": session_id, "as_of_date": as_of, "status": "finished"}),
    )
    _write(
        folder / "raw.jsonl",
        json.dumps(
            {
                "type": "custom",
                "customType": "program.execution_result",
                "data": {"after": {"date": settled}},
            }
        )
        + "\n",
    )
    return folder


class MemoryTimelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        ensure_memory(self.root)

    def _dream(
        self,
        name: str,
        *,
        sessions: list[tuple[str, str, str]],
        files: dict[str, str],
        finished_at: str | None = None,
    ) -> None:
        for session_id, as_of, settled in sessions:
            _session_folder(self.root, session_id, as_of=as_of, settled=settled)
        after = self.root / "memory" / "snapshots" / f"{name}-after"
        if after.exists():
            shutil.rmtree(after)
        shutil.copytree(current_dir(self.root), after)
        for relative, text in files.items():
            _write(after / relative, text)
        for path in after.rglob("*"):
            if path.is_file():
                target = current_dir(self.root) / path.relative_to(after)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
        _write(
            self.root / "dream" / "runs" / name / "run.json",
            json.dumps(
                {
                    "status": "complete",
                    "valid": True,
                    "label": name,
                    "memory_after_snapshot": str(after),
                    "pending_sessions": [session_id for session_id, _, _ in sessions],
                    "finished_at": finished_at or f"2026-12-18T00:00:0{len(sessions)}Z",
                }
            ),
        )

    def test_session_known_date_uses_settlement_not_decision_date(self) -> None:
        folder = _session_folder(self.root, "s-1", as_of="2026-07-31", settled="2026-08-03")
        self.assertEqual(session_known_date(folder), "2026-08-03")

    def test_empty_session_memory_has_no_persistent_file(self) -> None:
        from src.memory_timeline import empty_workspace_memory

        workspace = self.root / "empty"
        destination = workspace / "memory" / "current"
        _write(destination / "_index.md", "future")
        empty_workspace_memory(workspace)
        self.assertFalse((workspace / "memory").exists())

    def test_memory_filtered_by_simulation_date(self) -> None:
        self._dream(
            "dream-a",
            sessions=[("s-1", "2026-07-31", "2026-08-03")],
            files={
                "_index.md": (
                    "# Research memory\n\n"
                    "- [[research-protocol]]\n"
                    "- [[episode-a]]\n"
                ),
                "episode-a.md": "---\nname: episode-a\n---\n\nSettled 2026-08-03.\n",
            },
        )
        self.assertEqual(effective_date(self.root), "2026-08-03")
        before = visible_files(self.root, "2026-07-31")
        self.assertNotIn("episode-a.md", before)
        self.assertIn("research-protocol.md", before)
        self.assertIn("episode-a.md", visible_files(self.root, "2026-08-03"))

        workspace = self.root / "ws-before"
        manifest = materialize_visible(self.root, workspace, "2026-07-31")
        self.assertEqual(manifest["files"], ["_index.md", "research-protocol.md"])
        copied = workspace / "memory" / "current"
        self.assertFalse((copied / "episode-a.md").exists())
        self.assertNotIn("episode-a", (copied / "_index.md").read_text(encoding="utf-8"))

    def test_replay_earlier_date_after_dream_cannot_see_future_settlement(self) -> None:
        self._dream(
            "dream-a",
            sessions=[("s-1", "2026-07-31", "2026-08-03")],
            files={
                "_index.md": "# Research memory\n\n- [[research-protocol]]\n- [[episode-a]]\n",
                "episode-a.md": "---\nname: episode-a\n---\n\nSettled 2026-08-03.\n",
            },
        )
        replayed = self.root / "ws-replay"
        manifest = materialize_visible(self.root, replayed, "2026-07-31")
        self.assertEqual(manifest["files"], ["_index.md", "research-protocol.md"])
        self.assertNotIn(
            "2026-08-03",
            (replayed / "memory" / "current" / "_index.md").read_text(encoding="utf-8"),
        )

    def test_newer_version_not_pulled_back_by_older_name(self) -> None:
        self._dream(
            "dream-a",
            sessions=[("s-1", "2026-07-31", "2026-08-03")],
            files={
                "_index.md": "# Research memory\n\n- [[research-protocol]]\n- [[episode-a]]\n",
                "episode-a.md": "---\nname: episode-a\n---\n\nSettled 2026-08-03.\n",
            },
        )
        self._dream(
            "dream-b",
            sessions=[("s-2", "2026-08-05", "2026-08-06")],
            files={
                "_index.md": (
                    "# Research memory\n\n- [[research-protocol]]\n"
                    "- [[episode-a]]\n- [[episode-b]]\n"
                ),
                "episode-a.md": (
                    "---\nname: episode-a\n---\n\nUpdated after 2026-08-06 settlement.\n"
                ),
                "episode-b.md": "---\nname: episode-b\n---\n\nSettled 2026-08-06.\n",
            },
        )
        self.assertEqual(effective_date(self.root), "2026-08-06")
        on_old = visible_files(self.root, "2026-08-04")
        self.assertIn("episode-a.md", on_old)
        self.assertNotIn("episode-b.md", on_old)
        workspace = self.root / "ws-old"
        materialize_visible(self.root, workspace, "2026-08-04")
        text = (workspace / "memory" / "current" / "episode-a.md").read_text(encoding="utf-8")
        self.assertIn("Settled 2026-08-03", text)
        self.assertNotIn("Updated after 2026-08-06", text)

    def test_record_dream_dates_never_go_backwards(self) -> None:
        self._dream(
            "dream-a",
            sessions=[("s-1", "2026-07-31", "2026-08-06")],
            files={"episode-a.md": "---\nname: episode-a\n---\n\nFuture result.\n"},
        )
        record_dream(self.root, session_dates=["2026-08-04"], run="replay")
        self.assertEqual(effective_date(self.root), "2026-08-06")
        self.assertNotIn("episode-a.md", visible_files(self.root, "2026-08-04"))

    def test_bootstrap_recovers_dates_from_existing_runs(self) -> None:
        self._dream(
            "dream-a",
            sessions=[("s-1", "2026-07-31", "2026-08-03")],
            files={"episode-a.md": "---\nname: episode-a\n---\n\nSettled 2026-08-03.\n"},
        )
        ledger_path(self.root).unlink(missing_ok=True)
        self.assertEqual(effective_date(self.root), "2026-08-03")
        self.assertFalse(visible_files(self.root, "2026-07-31").keys() & {"episode-a.md"})

    def test_same_effective_date_keeps_latest_real_promotion(self) -> None:
        self._dream(
            "dream-z",
            sessions=[("s-1", "2026-07-31", "2026-08-03")],
            files={"_index.md": "# Memory\n\n- [[episode-z]]\n", "episode-z.md": "first\n"},
            finished_at="2026-12-18T00:00:01Z",
        )
        self._dream(
            "dream-a",
            sessions=[("s-2", "2026-08-03", "2026-08-03")],
            files={"_index.md": "# Memory\n\n- [[episode-z]]\n", "episode-z.md": "second\n"},
            finished_at="2026-12-18T00:00:02Z",
        )
        workspace = self.root / "ws-same-day"
        materialize_visible(self.root, workspace, "2026-08-03")
        self.assertEqual(
            (workspace / "memory" / "current" / "episode-z.md").read_text(encoding="utf-8"),
            "second\n",
        )

    def test_nested_memory_file_is_materialized(self) -> None:
        self._dream(
            "dream-nested",
            sessions=[("s-1", "2026-07-31", "2026-08-03")],
            files={
                "_index.md": "# Memory\n\n- [[sub-episode]]\n",
                "notes/sub-episode.md": "nested content\n",
            },
        )
        workspace = self.root / "ws-nested"
        manifest = materialize_visible(self.root, workspace, "2026-08-03")
        self.assertIn("notes/sub-episode.md", manifest["files"])
        self.assertEqual(
            (workspace / "memory" / "current" / "notes/sub-episode.md").read_text(
                encoding="utf-8"
            ),
            "nested content\n",
        )


class DreamOffTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CapabilityFixture()
        self.fixture.setUp()
        self.root = self.fixture.root
        current = ensure_memory(self.root)
        _write(current / "episode-past.md", "---\nname: episode-past\n---\n\nPast settlement.\n")
        index = (current / "_index.md").read_text(encoding="utf-8")
        _write(current / "_index.md", index.rstrip() + "\n- [[episode-past]]\n")
        record_dream(self.root, session_dates=["2026-07-30"], run="seed")

    def tearDown(self) -> None:
        self.fixture.tearDown()

    def _experiment(
        self,
        *,
        dream_mode: str,
        run_name: str,
        decisions: int = 3,
        start_date: str = "2026-07-31",
    ) -> Experiment:
        class RecordingAgent(MockAgent):
            """Deterministic MockAgent that also records the prompt it saw."""

            def __init__(self) -> None:
                super().__init__()
                self.prompts: list[dict] = []

            def decide(self, prompt: str):
                self.prompts.append(json.loads(prompt))
                return super().decide(prompt)

        self.agent = RecordingAgent()
        return Experiment(
            run_dir=self.root / run_name,
            csv_path=MARKET_FIXTURE,
            symbol="AAPL",
            agent=self.agent,
            use_builtin_mock=True,
            project_root=self.root,
            dream_every=1,
            decision_count=decisions,
            dream_enabled=False,
            start_date=start_date,
            dream_mode=dream_mode,
        )

    def test_dream_mode_off_mounts_no_memory_and_starts_no_dream(self) -> None:
        experiment = self._experiment(dream_mode="off", run_name="run-off")
        self.assertIsNone(experiment.dream_runner)
        self.assertEqual(
            experiment._memory_prompt(),
            "Memory is disabled for this run. Do not assume any prior memory.",
        )
        self.assertEqual(experiment._read_memory_selection("2026-07-31")["mode"], "disabled")
        _, _, session_workspace = new_trading_session(
            self.root, "trade", as_of_date="2026-07-31", include_memory=False
        )
        self.assertFalse((session_workspace / "memory").exists())
        self.assertFalse((session_workspace / "memory.md").exists())
        disabled = experiment._read_memory_selection("2026-07-31")
        self.assertEqual(disabled["capability_workspace_version"], "v0000")
        self.assertIsNotNone(disabled["capability_index_sha256"])

    def test_dream_off_keeps_timed_capabilities_and_reports_them(self) -> None:
        _session_folder(
            self.root, "source-known", as_of="2026-07-31", settled="2026-08-03"
        )
        curator = CapabilityCurator(self.root, "cap-off")
        result = curator.apply(
            {
                "actions": {"inspected": [], "no_change_reason": None},
                "operations": [
                    skill_operation(
                        "known-skill",
                        content=(
                            "---\nname: known-skill\n"
                            "description: Verified capability available without Memory.\n---\n\n"
                            "# Known skill\n\nUse this optional Skill without reading Memory.\n"
                        ),
                        session="source-known",
                    )
                ],
            }
        )
        self.assertTrue(result["ok"], result)
        self.assertIsNotNone(
            curator.publish(source_sessions=["source-known"])
        )
        experiment = self._experiment(
            dream_mode="off",
            run_name="run-off-with-capability",
            decisions=1,
            start_date="2026-08-03",
        )
        selection = experiment._read_memory_selection("2026-08-03")
        self.assertEqual(selection["mode"], "disabled")
        self.assertEqual(selection["capability_workspace_version"], "v0001")
        self.assertIsNotNone(selection["capability_index_sha256"])
        self.assertIsNotNone(selection["tools_index_sha256"])

        summary = experiment.run()
        self.assertEqual(summary["dream_mode"], "off")
        self.assertEqual(summary["dreams"], 0)
        session = next(
            path
            for path in (self.root / "sessions" / "trading").iterdir()
            if path.name.startswith("trade-")
        )
        workspace = session / "workspace"
        self.assertFalse((workspace / "memory").exists())
        self.assertTrue((workspace / "workspace/skills/known-skill/SKILL.md").is_file())
        payload = self.agent.prompts[0]
        self.assertEqual(payload["memory_context"]["mode"], "disabled")
        self.assertEqual(payload["memory_context"]["capability_workspace_version"], "v0001")
        self.assertFalse(payload["memory_context"]["loaded_files"])

    def test_default_dream_enabled_false_still_mounts_memory_without_dream(self) -> None:
        experiment = Experiment(
            run_dir=self.root / "run-legacy-default",
            csv_path=MARKET_FIXTURE,
            symbol="AAPL",
            agent=MockAgent(),
            use_builtin_mock=True,
            project_root=self.root,
            dream_every=1,
            decision_count=1,
            dream_enabled=False,
            start_date="2026-07-31",
        )
        self.assertEqual(experiment.dream_mode, "local")
        self.assertIsNone(experiment.dream_runner)
        summary = experiment.run()
        self.assertEqual(summary["successful_dreams"], 0)
        self.assertEqual(
            {json.loads(line)["status"] for line in experiment.dream_log_path.read_text(encoding="utf-8").splitlines()},
            {"disabled"},
        )
        sessions = list((self.root / "sessions" / "trading").iterdir())
        self.assertTrue(
            any(
                (session / "workspace" / "memory" / "current" / "episode-past.md").exists()
                for session in sessions
            )
        )

    def test_dream_mode_off_run_never_records_dream_or_leaks_memory(self) -> None:
        experiment = self._experiment(dream_mode="off", run_name="run-off")
        summary = experiment.run()
        self.assertEqual(summary["dreams"], 0)
        self.assertEqual(experiment.dream_log_path.read_text(encoding="utf-8"), "")
        self.assertFalse(experiment.legacy_memory_path.exists())
        self.assertFalse((self.root / "dream" / "state.json").exists())
        for session in (self.root / "sessions" / "trading").iterdir():
            memory = session / "workspace" / "memory" / "current"
            if memory.exists():
                self.assertEqual([path.name for path in memory.iterdir()], [])
        self.assertTrue(self.agent.prompts)
        for payload in self.agent.prompts:
            self.assertEqual(payload["memory_context"]["mode"], "disabled")
            self.assertNotIn("Memory is available under memory/current", payload["instruction"])
            self.assertNotIn("episode-past", payload["instruction"])

    def test_dream_off_pi_system_prompt_forbids_memory(self) -> None:
        prompt = PiAgent._system_prompt(False)
        self.assertNotIn("ALWAYS read memory/current/_index.md", prompt)
        self.assertIn("Persistent memory is disabled", prompt)
        self.assertIn("ALWAYS read memory/current/_index.md", PiAgent._system_prompt(True))

    def test_normal_run_mounts_only_visible_memory(self) -> None:
        experiment = self._experiment(dream_mode="local", run_name="run-on", decisions=2)
        summary = experiment.run()
        self.assertEqual(summary["dream_mode"], "local")
        payload = self.agent.prompts[0]
        self.assertEqual(payload["as_of_date"], "2026-07-31")
        self.assertIn(
            "episode-past.md",
            payload["memory_context"]["visible_memory_files"],
        )
        self.assertEqual(payload["memory_context"]["mode"], "local-dream")


class ReplayIsolationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CapabilityFixture()
        self.fixture.setUp()
        self.root = self.fixture.root
        current = ensure_memory(self.root)
        _write(
            current / "future-result.md",
            "---\nname: future-result\n---\n\nContains 2026-08-06 settlement.\n",
        )
        index = (current / "_index.md").read_text(encoding="utf-8")
        _write(current / "_index.md", index.rstrip() + "\n- [[future-result]]\n")
        record_dream(self.root, session_dates=["2026-08-06"], run="future-dream")

    def tearDown(self) -> None:
        self.fixture.tearDown()

    def test_restart_from_earlier_date_session_dir_has_no_future_memory(self) -> None:
        experiment = Experiment(
            run_dir=self.root / "replay",
            csv_path=MARKET_FIXTURE,
            symbol="AAPL",
            agent=MockAgent(),
            use_builtin_mock=True,
            project_root=self.root,
            dream_every=0,
            decision_count=1,
            dream_enabled=False,
            start_date="2026-07-31",
            dream_mode="local",
        )
        experiment.run()
        sessions = list((self.root / "sessions" / "trading").iterdir())
        self.assertTrue(sessions)
        for session in sessions:
            current = session / "workspace" / "memory" / "current"
            self.assertFalse((current / "future-result.md").exists())
            index_text = (current / "_index.md").read_text(encoding="utf-8")
            self.assertNotIn("future-result", index_text)
            self.assertNotIn("2026-08-06", index_text)


class DreamDerivedVisibilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CapabilityFixture()
        self.fixture.setUp()
        self.root = self.fixture.root
        ensure_memory(self.root)

    def tearDown(self) -> None:
        self.fixture.tearDown()

    def test_completed_dream_is_derived_from_run_and_snapshot_without_a_hook(self) -> None:
        _session_folder(self.root, "s-1", as_of="2026-07-31", settled="2026-08-03")
        _session_folder(self.root, "s-2", as_of="2026-08-03", settled="2026-08-04")
        after = self.root / "memory" / "snapshots" / "dream-derived-after"
        current = current_dir(self.root)
        _write(
            current / "episode.md",
            "---\nname: episode\n---\n\nSettled 2026-08-04.\n",
        )
        index = (current / "_index.md").read_text(encoding="utf-8")
        _write(current / "_index.md", index.rstrip() + "\n- [[episode]]\n")
        if after.exists():
            shutil.rmtree(after)
        shutil.copytree(current, after)
        _write(
            self.root / "dream" / "runs" / "dream-derived" / "run.json",
            json.dumps(
                {
                    "status": "complete",
                    "valid": True,
                    "label": "dream-derived",
                    "memory_after_snapshot": str(after),
                    "pending_sessions": ["s-1", "s-2"],
                    "finished_at": "2026-12-18T00:00:00Z",
                }
            ),
        )
        self.assertFalse(ledger_path(self.root).exists())
        self.assertEqual(effective_date(self.root), "2026-08-04")
        self.assertIn("episode.md", visible_files(self.root, "2026-08-04"))
        self.assertNotIn("episode.md", visible_files(self.root, "2026-08-03"))


class CapabilityVisibilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CapabilityFixture()
        self.fixture.setUp()
        self.root = self.fixture.root

    def tearDown(self) -> None:
        self.fixture.tearDown()

    def _publish_skill(
        self,
        *,
        run: str,
        session: str,
        name: str,
        body: str,
        operation: str = "create",
    ) -> dict:
        content = (
            f"---\nname: {name}\n"
            "description: Regression fixture for simulation-time capability visibility.\n---\n\n"
            f"# {name}\n\n{body}\n"
        )
        curator = CapabilityCurator(self.root, run)
        result = curator.apply(
            {
                "actions": {"inspected": [], "no_change_reason": None},
                "operations": [
                    {
                        **skill_operation(name, op=operation, content=content, session=session),
                        "reason": "Regression fixture for capability timing",
                    }
                ],
            }
        )
        self.assertTrue(result["ok"], result)
        record = curator.publish(source_sessions=[session])
        self.assertIsNotNone(record)
        return record

    def test_future_capability_is_not_mounted_on_earlier_replay(self) -> None:
        _session_folder(
            self.root,
            "source-future",
            as_of="2026-08-05",
            settled="2026-08-06",
        )
        self._publish_skill(
            run="cap-future",
            session="source-future",
            name="future-capability",
            body="Known only after the 2026-08-06 settlement.",
        )
        self.assertEqual(
            CapabilityStore(self.root).visible_for_sessions("2026-07-31"),
            (None, 0),
        )
        _, _, early = new_trading_session(
            self.root, "trade", as_of_date="2026-07-31"
        )
        self.assertFalse(
            (early / "workspace/skills/future-capability/SKILL.md").exists()
        )
        self.assertFalse((early / "workspace").exists())

        experiment = Experiment(
            run_dir=self.root / "capability-replay",
            csv_path=MARKET_FIXTURE,
            symbol="AAPL",
            agent=MockAgent(),
            use_builtin_mock=True,
            project_root=self.root,
            dream_every=0,
            decision_count=1,
            dream_enabled=False,
            start_date="2026-07-31",
            dream_mode="local",
        )
        selection = experiment._read_memory_selection("2026-07-31")
        self.assertIsNone(selection["capability_workspace_version"])
        self.assertIsNone(selection["capability_index_sha256"])
        self.assertIsNone(selection["tools_index_sha256"])

        _, _, later = new_trading_session(
            self.root, "trade", as_of_date="2026-08-06"
        )
        self.assertTrue(
            (later / "workspace/skills/future-capability/SKILL.md").is_file()
        )

    def test_earlier_session_uses_previous_capability_snapshot(self) -> None:
        _session_folder(
            self.root, "source-early", as_of="2026-07-31", settled="2026-08-03"
        )
        self._publish_skill(
            run="cap-early",
            session="source-early",
            name="timed-capability",
            body="EARLY-SNAPSHOT-MARKER",
        )
        _session_folder(
            self.root, "source-late", as_of="2026-08-05", settled="2026-08-06"
        )
        self._publish_skill(
            run="cap-late",
            session="source-late",
            name="timed-capability",
            body="LATE-SNAPSHOT-MARKER",
            operation="edit",
        )

        _, _, middle = new_trading_session(
            self.root, "trade", as_of_date="2026-08-04"
        )
        skill = middle / "workspace/skills/timed-capability/SKILL.md"
        self.assertIn("EARLY-SNAPSHOT-MARKER", skill.read_text(encoding="utf-8"))
        self.assertNotIn(
            "LATE-SNAPSHOT-MARKER", skill.read_text(encoding="utf-8")
        )

        _, _, latest = new_trading_session(
            self.root, "trade", as_of_date="2026-08-06"
        )
        self.assertIn(
            "LATE-SNAPSHOT-MARKER",
            (latest / "workspace/skills/timed-capability/SKILL.md").read_text(
                encoding="utf-8"
            ),
        )


class McpVisibilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        data = self.root / "data" / "raw" / "AAPL.csv"
        data.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(MARKET_FIXTURE, data)
        ensure_memory(self.root)

    def _completed_memory_dream(
        self,
        *,
        name: str,
        session_id: str,
        settled: str,
        files: dict[str, str],
    ) -> None:
        _session_folder(
            self.root, session_id, as_of=settled, settled=settled
        )
        snapshot = self.root / "memory" / "snapshots" / f"{name}-after"
        if snapshot.exists():
            shutil.rmtree(snapshot)
        shutil.copytree(current_dir(self.root), snapshot)
        for relative, text in files.items():
            _write(snapshot / relative, text)
        for path in snapshot.rglob("*"):
            if path.is_file():
                target = current_dir(self.root) / path.relative_to(snapshot)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
        _write(
            self.root / "dream" / "runs" / name / "run.json",
            json.dumps(
                {
                    "status": "complete",
                    "valid": True,
                    "label": name,
                    "memory_after_snapshot": str(snapshot),
                    "pending_sessions": [session_id],
                    "finished_at": settled + "T00:00:00Z",
                }
            ),
        )

    def test_mcp_memory_reads_historical_snapshot_after_later_dream(self) -> None:
        self._completed_memory_dream(
            name="dream-mcp-early",
            session_id="s-mcp-early",
            settled="2026-08-03",
            files={
                "_index.md": (
                    "# Research memory\n\n"
                    "- [[research-protocol]]\n"
                    "- [[early-only]]\n"
                ),
                "early-only.md": (
                    "---\nname: early-only\n---\n\n"
                    "Early content from the 2026-08-03 settlement.\n"
                ),
            },
        )
        current = current_dir(self.root)
        (current / "early-only.md").unlink()
        _write(
            current / "_index.md",
            (
                "# Research memory\n\n"
                "- [[research-protocol]]\n"
                "- [[late-only]]\n"
            ),
        )
        _write(
            current / "late-only.md",
            "---\nname: late-only\n---\n\nLate 2026-08-06 settlement.\n",
        )
        self._completed_memory_dream(
            name="dream-mcp-late",
            session_id="s-mcp-late",
            settled="2026-08-06",
            files={},
        )

        session = FinanceSession(
            self.root,
            start_date="2026-08-04",
            run_dir=self.root / "mcp-run",
        )
        index = session.memory_index()
        self.assertEqual(index["as_of_date"], "2026-08-04")
        self.assertIn("early-only.md", index["files"])
        self.assertNotIn("late-only.md", index["files"])
        self.assertIn("[[early-only]]", index["index"])
        self.assertNotIn("late-only", index["index"])

        read = session.memory_read("early-only.md")
        self.assertIn("Early content", read["content"])
        self.assertNotIn("2026-08-06", read["content"])
        with self.assertRaises(Exception):
            session.memory_read("late-only.md")


if __name__ == "__main__":
    unittest.main()

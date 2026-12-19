from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.capability_store import CapabilityCurator, CapabilityStore, file_manifest
from src.dream_runtime import LocalDreamRunner
from src.session_logs import new_trading_session
from tests import test_capability_iteration as capability_fixture
from tests.test_memory_visibility import _session_folder

ROOT = capability_fixture.ROOT
skill_operation = capability_fixture.skill_operation


class DreamCapabilityIntegration(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = capability_fixture.CapabilityFixture()
        self.fixture.setUp()
        self.root = self.fixture.root
        self.store = self.fixture.store
        self.runner = LocalDreamRunner(self.root, prompts_dir=ROOT / "dream" / "prompts")
        self.session_dir = self.runner.sessions_root / "s-test"
        self.session_dir.mkdir(parents=True)
        (self.session_dir / "meta.json").write_text(
            json.dumps(
                {
                    "session_id": "s-test",
                    "status": "finished",
                    "transcript_file": "transcript.txt",
                }
            ),
            encoding="utf-8",
        )
        (self.session_dir / "transcript.txt").write_text(
            "SESSION s-test: repeated research workflow\nUSER:\nrun a return calculation\n"
            "AGENT:\nI calculated returns twice.\n",
            encoding="utf-8",
        )
        self.run_dir = self.runner.runs_root / "run-integration"
        self.run_dir.mkdir(parents=True)
        self.cwd = self.run_dir / "workspace"
        self.cwd.mkdir()

    def tearDown(self) -> None:
        self.fixture.tearDown()

    def _patch_pi(self, plan: dict):
        def fake_run(command, task, cwd, timeout, native_dir):
            return (
                mock.Mock(returncode=0, stdout=json.dumps(plan), stderr=""),
                json.dumps(plan),
                [],
            )

        return mock.patch.object(LocalDreamRunner, "_run_pi_audited", side_effect=fake_run)

    def test_protected_paths_are_restored_if_a_dream_subprocess_tampered(self) -> None:
        protected = self.root / "src" / "settlement_rules.py"
        protected.parent.mkdir(parents=True, exist_ok=True)
        protected.write_text("INITIAL = True\n", encoding="utf-8")
        raw_log = self.root / "results" / "raw-original.json"
        raw_log.parent.mkdir(parents=True, exist_ok=True)
        raw_log.write_text('{"raw": 1}\n', encoding="utf-8")
        guard = self.runner._begin_protected_guard()
        protected.write_text("INITIAL = False\n", encoding="utf-8")
        raw_log.write_text('{"raw": 2}\n', encoding="utf-8")
        created = self.root / "results" / "tampered.json"
        created.write_text("new\n", encoding="utf-8")
        errors, restored = self.runner._check_protected_guard(guard)
        self.assertTrue(restored)
        self.assertEqual(protected.read_text(encoding="utf-8"), "INITIAL = True\n")
        self.assertEqual(raw_log.read_text(encoding="utf-8"), '{"raw": 1}\n')
        self.assertFalse(created.exists())
        self.assertTrue(any("src/settlement_rules.py" in error for error in errors))
        self.assertTrue(any("results/raw-original.json" in error for error in errors))
        self.assertTrue(any("results/tampered.json" in error for error in errors))

    def test_curator_stage_calls_program_materializer_and_publishes(self) -> None:
        plan = {
            "actions": {"inspected": ["existing-skills.md"], "no_change_reason": None},
            "operations": [
                skill_operation(
                    "repeat-return-check",
                    content=(
                        "---\nname: repeat-return-check\n"
                        "description: Check repeated return calculations in a transcript.\n---\n\n"
                        "# Repeat return check\n\nVerify both observed calculations before reporting.\n"
                    ),
                )
            ],
        }
        with self._patch_pi(plan):
            result = self.runner._run_capability_curator(
                cwd=self.cwd,
                run_dir=self.run_dir,
                memory_source=self.root / "memory" / "current",
                observations=[
                    {
                        "session_id": "s-test",
                        "repeated_workflows": [
                            {"pattern": "calculate return twice", "evidence": "both calls"}
                        ],
                    }
                ],
                pending=[{"session_id": "s-test"}],
            )
        self.assertTrue(result["ok"], result["error"])
        self.assertIsNotNone(result["publish"])
        self.assertTrue((self.root / "workspace/skills/repeat-return-check/SKILL.md").is_file())
        self.assertTrue((self.run_dir / "native/capability-curator").is_dir())
        self.assertTrue((self.run_dir / "prompts/capability_curator.md").is_file())
        self.assertTrue(
            (self.run_dir / "capability/published-workspace/skills/repeat-return-check/SKILL.md").is_file()
        )

    def test_curator_no_change_leaves_version_and_workspace_unchanged(self) -> None:
        before = file_manifest(self.root / "workspace")
        plan = {
            "actions": {
                "inspected": ["capability-observations.json"],
                "no_change_reason": "The single reference did not justify a new capability.",
            },
            "operations": [],
        }
        with self._patch_pi(plan):
            result = self.runner._run_capability_curator(
                cwd=self.cwd,
                run_dir=self.run_dir,
                memory_source=self.root / "memory" / "current",
                observations=[],
                pending=[{"session_id": "s-test"}],
            )
        self.assertTrue(result["ok"])
        self.assertIsNone(result["publish"])
        self.assertEqual(file_manifest(self.root / "workspace"), before)
        self.assertIn("did not justify", result["no_change_reason"])

    def test_invalid_candidate_is_recorded_and_live_workspace_is_unchanged(self) -> None:
        before = file_manifest(self.root / "workspace")
        plan = {
            "actions": {"inspected": [], "no_change_reason": None},
            "operations": [
                {
                    "op": "create",
                    "path": "skills/bad/SKILL.md",
                    "content": "broken without frontmatter",
                    "reason": "A deliberately invalid candidate",
                    "origin": "independent-generation",
                    "source_sessions": ["s-test"],
                }
            ],
        }
        with self._patch_pi(plan):
            result = self.runner._run_capability_curator(
                cwd=self.cwd,
                run_dir=self.run_dir,
                memory_source=self.root / "memory" / "current",
                observations=[],
                pending=[{"session_id": "s-test"}],
            )
        self.assertFalse(result["ok"])
        self.assertTrue(result["rejected_candidate"])
        self.assertTrue(result["live_workspace_preserved"])
        self.assertEqual(file_manifest(self.root / "workspace"), before)
        rejected = json.loads((self.run_dir / "capability-rejected.json").read_text(encoding="utf-8"))
        self.assertTrue(rejected["live_workspace_preserved"])
        self.assertEqual(rejected["source_sessions"], ["s-test"])
        self.assertTrue(rejected["reasons"])

    def test_fail_closed_when_curator_output_is_not_a_valid_plan(self) -> None:
        with mock.patch.object(
            LocalDreamRunner,
            "_run_pi_audited",
            return_value=(
                mock.Mock(returncode=0, stdout="not json", stderr=""),
                "not json",
                [],
            ),
        ), mock.patch.object(
            LocalDreamRunner,
            "_format_correction",
            return_value=(None, {"attempted": True}),
        ), mock.patch.object(
            LocalDreamRunner,
            "_structured_output_adapter",
            return_value=({"actions": {}, "operations": []}, {"attempted": True}),
        ):
            result = self.runner._run_capability_curator(
                cwd=self.cwd,
                run_dir=self.run_dir,
                memory_source=self.root / "memory" / "current",
                observations=[],
                pending=[{"session_id": "s-test"}],
            )
        self.assertFalse(result["ok"])
        self.assertIsNone(result["publish"])
        self.assertIn("no_change_reason", result["error"])

    def test_curator_cannot_read_project_outside_candidate(self) -> None:
        plan = {"actions": {"inspected": [], "no_change_reason": "None warranted."}, "operations": []}

        def audit_result(command, task, cwd, timeout, native_dir):
            # The model-visible cwd is the disposable capability copy.
            self.assertEqual(cwd.resolve(), (self.run_dir / "capability/workspace").resolve())
            self.assertEqual(command[command.index("--tools") + 1], "read,grep")
            return (
                mock.Mock(returncode=0, stdout=json.dumps(plan), stderr=""),
                json.dumps(plan),
                [],
            )

        with mock.patch.object(LocalDreamRunner, "_run_pi_audited", side_effect=audit_result):
            result = self.runner._run_capability_curator(
                cwd=self.cwd,
                run_dir=self.run_dir,
                memory_source=self.root / "memory" / "current",
                observations=[],
                pending=[{"session_id": "s-test"}],
            )
        self.assertTrue(result["ok"])
        self.assertTrue((self.run_dir / "capability/workspace/handoff/resource-inventory.json").is_file())

    def test_first_dream_guard_allows_capability_store_initialization_file(self) -> None:
        workspace_doc = self.root / "WORKSPACE.md"
        if workspace_doc.exists():
            workspace_doc.unlink()
        guard = self.runner._begin_protected_guard()
        CapabilityStore(self.root).ensure()
        self.assertTrue(workspace_doc.is_file())
        errors, restored = self.runner._check_protected_guard(guard)
        self.assertEqual(errors, [])
        self.assertFalse(restored)
        self.assertTrue(workspace_doc.is_file())

    def test_single_dream_promotes_memory_and_capability_without_order_regression(self) -> None:
        _session_folder(
            self.root, "s-test", as_of="2026-08-05", settled="2026-08-06"
        )
        transcript = self.session_dir / "transcript.txt"
        transcript.write_text(
            "SESSION s-test: a repeated close-to-close return calculation.\n"
            "USER:\nrun a return calculation\nAGENT:\nI calculated returns twice.\n",
            encoding="utf-8",
        )
        (self.session_dir / "meta.json").write_text(
            json.dumps(
                {
                    "session_id": "s-test",
                    "status": "finished",
                    "transcript_file": "transcript.txt",
                    "as_of_date": "2026-08-05",
                }
            ),
            encoding="utf-8",
        )
        capability_plan = {
            "actions": {"inspected": ["capability-observations.json"], "no_change_reason": None},
            "operations": [
                skill_operation(
                    "return-check",
                    content=(
                        "---\nname: return-check\n"
                        "description: Use when calculating a simple return.\n---\n\n"
                        "# Return check\n\nCalculate the return from visible closes.\n"
                    ),
                    session="s-test",
                )
            ],
        }
        episode = (
            "---\nname: episode-s-test\n"
            "description: Observed a repeated return calculation in s-test.\n---\n\n"
            "# Episode\n\nSource session s-test settled on 2026-08-06. "
            "The calculation was performed twice.\n"
        )

        def fake_run(command, task, cwd, timeout, native_dir):
            if task.startswith("Analyze the single transcript"):
                role = "analyzer"
            elif task.startswith("FILE-MAINTENANCE TASK"):
                role = "organizer"
            else:
                role = "curator"
            if role == "analyzer":
                memory = cwd / "memory"
                (memory / "episode-s-test.md").write_text(episode, encoding="utf-8")
                index = memory / "_index.md"
                text = index.read_text(encoding="utf-8")
                if "[[episode-s-test]]" not in text:
                    text = text.rstrip() + "\n- [[episode-s-test]]\n"
                    index.write_text(text, encoding="utf-8")
                output = (
                    "```capability-observation\n"
                    '{"repeated_workflows":[{"pattern":"return calculation","evidence":"two calls","frequency":"2"}],'
                    '"repeated_code":[],"friction":[],"capability_opportunities":[],"notes":"fixture"}\n```\n'
                    '{"summary":"Analyzed s-test and recorded the repeated return workflow."}'
                )
            elif role == "organizer":
                entries = sum(
                    1
                    for line in (cwd / "memory/_index.md").read_text(encoding="utf-8").splitlines()
                    if line.strip().startswith("- [[")
                )
                output = json.dumps({"index_entries": entries, "changes": ["verified index"]})
            else:
                output = json.dumps(capability_plan)
            return (mock.Mock(returncode=0, stdout=output, stderr=""), output, [])

        with mock.patch.object(
            LocalDreamRunner, "_run_pi_audited", side_effect=fake_run
        ):
            result = self.runner.run_dream(label="dream-merged")

        self.assertEqual(result["status"], "complete")
        run = json.loads(
            (self.runner.runs_root / "dream-merged" / "run.json").read_text(encoding="utf-8")
        )
        self.assertTrue(run["valid"])
        self.assertIsNotNone(run["capability_change"])
        change_id = run["capability_change"]["change_id"]
        self.assertEqual(
            (self.root / "memory/current/episode-s-test.md").read_text(encoding="utf-8"),
            episode,
        )
        self.assertIn(
            "[[episode-s-test]]",
            (self.root / "memory/current/_index.md").read_text(encoding="utf-8"),
        )
        self.assertTrue(
            (self.root / "workspace/skills/return-check/SKILL.md").is_file()
        )
        self.assertTrue(
            (self.root / f"dream/capability-changes/{change_id}.json").is_file()
        )
        self.assertTrue((self.root / "memory/snapshots/dream-merged-after").is_dir())

        _, _, later = new_trading_session(self.root, "trade", as_of_date="2026-08-06")
        self.assertTrue((later / "memory/current/episode-s-test.md").is_file())
        self.assertIn(
            "[[episode-s-test]]",
            (later / "memory/current/_index.md").read_text(encoding="utf-8"),
        )
        self.assertTrue((later / "workspace/skills/return-check/SKILL.md").is_file())
        self.assertIn(
            "return-check", (later / "workspace/INDEX.md").read_text(encoding="utf-8")
        )

        _, _, earlier = new_trading_session(self.root, "trade", as_of_date="2026-08-05")
        self.assertFalse((earlier / "memory/current/episode-s-test.md").exists())
        self.assertNotIn(
            "episode-s-test",
            (earlier / "memory/current/_index.md").read_text(encoding="utf-8"),
        )
        self.assertFalse((earlier / "workspace/skills/return-check/SKILL.md").exists())

        self.assertEqual(self.runner.run_dream()["status"], "no_pending")
        self.assertTrue((self.root / "workspace/skills/return-check/SKILL.md").is_file())

    def test_invalid_capability_candidate_preserves_validated_memory(self) -> None:
        _session_folder(self.root, "s-reject", as_of="2026-08-05", settled="2026-08-06")
        transcript = self.session_dir / "transcript.txt"
        transcript.write_text(
            "SESSION s-reject: repeated return calculation\n", encoding="utf-8"
        )
        (self.session_dir / "meta.json").write_text(
            json.dumps(
                {
                    "session_id": "s-reject",
                    "status": "finished",
                    "transcript_file": "transcript.txt",
                    "as_of_date": "2026-08-05",
                }
            ),
            encoding="utf-8",
        )
        episode = (
            "---\nname: episode-s-reject\n"
            "description: Observed calculation in s-reject.\n---\n\n"
            "# Episode\n\nSource session s-reject settled on 2026-08-06.\n"
        )
        rejected_plan = {
            "actions": {"inspected": ["existing-skills.md"], "no_change_reason": None},
            "operations": [
                {
                    "op": "create",
                    "path": "skills/bad/SKILL.md",
                    "content": "not a valid skill",
                    "reason": "Deliberately invalid ordinary candidate",
                    "origin": "independent-generation",
                }
            ],
        }

        def fake_run(command, task, cwd, timeout, native_dir):
            if task.startswith("Analyze the single transcript"):
                memory = cwd / "memory"
                (memory / "episode-s-reject.md").write_text(episode, encoding="utf-8")
                index = memory / "_index.md"
                index.write_text(
                    index.read_text(encoding="utf-8").rstrip()
                    + "\n- [[episode-s-reject]]\n",
                    encoding="utf-8",
                )
                output = '{"summary":"Analyzed s-reject and recorded calculation."}'
            elif task.startswith("FILE-MAINTENANCE TASK"):
                entries = sum(
                    1
                    for line in (cwd / "memory/_index.md").read_text(encoding="utf-8").splitlines()
                    if line.strip().startswith("- [[")
                )
                output = json.dumps({"index_entries": entries, "changes": ["verified index"]})
            else:
                output = json.dumps(rejected_plan)
            return (mock.Mock(returncode=0, stdout=output, stderr=""), output, [])

        with mock.patch.object(LocalDreamRunner, "_run_pi_audited", side_effect=fake_run):
            result = self.runner.run_dream(label="dream-reject-candidate")
        self.assertEqual(result["status"], "complete")
        self.assertTrue(result["capability_rejected"])
        self.assertTrue(result["live_workspace_preserved"])
        run = json.loads(
            (self.runner.runs_root / "dream-reject-candidate" / "run.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertTrue(run["valid"])
        self.assertEqual(
            (self.root / "memory/current/episode-s-reject.md").read_text(encoding="utf-8"),
            episode,
        )
        self.assertTrue(
            (self.runner.runs_root / "dream-reject-candidate/capability-rejected.json").is_file()
        )
        self.assertFalse((self.root / "workspace/skills/bad/SKILL.md").exists())
        self.assertEqual(CapabilityStore(self.root).version_id(), "v0000")

    def test_invalid_curator_output_preserves_memory(self) -> None:
        _session_folder(self.root, "s-soft", as_of="2026-08-05", settled="2026-08-06")
        transcript = self.session_dir / "transcript.txt"
        transcript.write_text("SESSION s-soft: reviewed calculation\n", encoding="utf-8")
        (self.session_dir / "meta.json").write_text(
            json.dumps(
                {
                    "session_id": "s-soft",
                    "status": "finished",
                    "transcript_file": "transcript.txt",
                    "as_of_date": "2026-08-05",
                }
            ),
            encoding="utf-8",
        )
        episode = (
            "---\nname: episode-s-soft\n"
            "description: Observed calculation in s-soft.\n---\n\n"
            "# Episode\n\nSource session s-soft settled on 2026-08-06.\n"
        )

        def fake_run(command, task, cwd, timeout, native_dir):
            if task.startswith("Analyze the single transcript"):
                (cwd / "memory/episode-s-soft.md").write_text(episode, encoding="utf-8")
                index = cwd / "memory/_index.md"
                index.write_text(
                    index.read_text(encoding="utf-8").rstrip()
                    + "\n- [[episode-s-soft]]\n",
                    encoding="utf-8",
                )
                output = '{"summary":"Analyzed s-soft."}'
            elif task.startswith("FILE-MAINTENANCE TASK"):
                entries = sum(
                    1
                    for line in (cwd / "memory/_index.md").read_text(encoding="utf-8").splitlines()
                    if line.strip().startswith("- [[")
                )
                output = json.dumps({"index_entries": entries, "changes": ["reviewed"]})
            else:
                output = "not the required JSON plan"
            return (mock.Mock(returncode=0, stdout=output, stderr=""), output, [])

        with mock.patch.object(
            LocalDreamRunner, "_run_pi_audited", side_effect=fake_run
        ), mock.patch.object(
            LocalDreamRunner, "_format_correction", return_value=(None, {})
        ), mock.patch.object(
            LocalDreamRunner, "_structured_output_adapter", return_value=(None, {})
        ):
            result = self.runner.run_dream(label="dream-soft-curator-failure")
        self.assertEqual(result["status"], "complete")
        self.assertTrue(result["capability_rejected"])
        self.assertTrue((self.root / "memory/current/episode-s-soft.md").is_file())
        self.assertTrue(
            (self.runner.runs_root / "dream-soft-curator-failure/capability-rejected.json").is_file()
        )

    def test_security_audit_failure_fails_closed(self) -> None:
        _session_folder(self.root, "s-secure", as_of="2026-08-05", settled="2026-08-06")
        transcript = self.session_dir / "transcript.txt"
        transcript.write_text("SESSION s-secure: reviewed calculation\n", encoding="utf-8")
        (self.session_dir / "meta.json").write_text(
            json.dumps(
                {
                    "session_id": "s-secure",
                    "status": "finished",
                    "transcript_file": "transcript.txt",
                    "as_of_date": "2026-08-05",
                }
            ),
            encoding="utf-8",
        )
        episode = (
            "---\nname: episode-s-secure\n"
            "description: Observed calculation in s-secure.\n---\n\n"
            "# Episode\n\nSource session s-secure settled on 2026-08-06.\n"
        )

        def fake_run(command, task, cwd, timeout, native_dir):
            if task.startswith("Analyze the single transcript"):
                (cwd / "memory/episode-s-secure.md").write_text(episode, encoding="utf-8")
                index = cwd / "memory/_index.md"
                index.write_text(
                    index.read_text(encoding="utf-8").rstrip()
                    + "\n- [[episode-s-secure]]\n",
                    encoding="utf-8",
                )
                output = '{"summary":"Analyzed s-secure."}'
            elif task.startswith("FILE-MAINTENANCE TASK"):
                entries = sum(
                    1
                    for line in (cwd / "memory/_index.md").read_text(encoding="utf-8").splitlines()
                    if line.strip().startswith("- [[")
                )
                output = json.dumps({"index_entries": entries, "changes": ["reviewed"]})
            else:
                output = json.dumps(
                    {
                        "actions": {"inspected": [], "no_change_reason": "No changes."},
                        "operations": [],
                    }
                )
            return (mock.Mock(returncode=0, stdout=output, stderr=""), output, [])

        with mock.patch.object(
            LocalDreamRunner, "_run_pi_audited", side_effect=fake_run
        ), mock.patch.object(
            __import__("src.dream_runtime", fromlist=["_audit_pi_session"]),
            "_audit_pi_session",
            side_effect=[["tool outside allowlist: bash"], []],
        ):
            with self.assertRaises(RuntimeError):
                self.runner.run_dream(label="dream-security-failure")
        self.assertFalse((self.root / "memory/current/episode-s-secure.md").exists())
        run = json.loads(
            (self.runner.runs_root / "dream-security-failure" / "run.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(run["status"], "failed")


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.agent_runtime import PiAgent
from src.capability_store import (
    CapabilityCurator,
    CapabilityStore,
    test_tool,
)
from src.market_env import LocalMarket
from src.session_logs import new_trading_session


ROOT = Path(__file__).resolve().parents[1]


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def skill_operation(
    name: str,
    *,
    op: str = "create",
    content: str | None = None,
    session: str | None = None,
) -> dict:
    return {
        "op": op,
        "path": f"skills/{name}/SKILL.md",
        "content": content,
        "reason": "Verified repeated research workflow from the historical session",
        "origin": "independent-generation",
        "source_sessions": [session or "s-test"],
    }


class CapabilityFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = CapabilityStore(self.root)
        self.store.ensure()
        self._seed_resources()

    def _seed_resources(self) -> None:
        skill_dir = self.root / "resources" / "skills" / "fixture-repo" / "skills" / "open-skill"
        write(
            skill_dir / "SKILL.md",
            "---\nname: open-skill\n"
            "description: Compute a transparent return from a price series.\n---\n\n"
            "# Open Skill\n\nRead the input series and calculate the return.\n",
        )
        write(
            skill_dir / "scripts" / "helper.py",
            "def normalize(value):\n    return round(float(value), 6)\n",
        )
        open_tool = self.root / "resources" / "tools" / "fixture" / "mean"
        write(
            open_tool / "tool.json",
            json.dumps(
                {
                    "name": "mean",
                    "description": "Compute the arithmetic mean of numbers.",
                    "entry": "main.py",
                    "tests": [{"args": ["2", "4"], "expect": {"mean": 3.0}}],
                },
                indent=2,
            ),
        )
        write(
            open_tool / "main.py",
            "import json\nimport sys\n\n"
            "values = [float(item) for item in sys.argv[1:]]\n"
            "print(json.dumps({'mean': sum(values) / len(values)}))\n",
        )
        self.store.ensure()

    def test_import_create_and_modify_skill(self) -> None:
        curator = CapabilityCurator(self.root, "run-skill")
        created = (
            "---\nname: price-return\n"
            "description: Calculate a simple price return from two closes.\n---\n\n"
            "# Price return\n\nUse the two closes and report the decimal return.\n"
        )
        result = curator.apply(
            {
                "actions": {"inspected": ["resource-inventory.json"], "no_change_reason": None},
                "operations": [
                    {
                        "op": "import",
                        "kind": "skill",
                        "source": "skills/fixture-repo/skills/open-skill",
                        "name": "open-skill",
                        "reason": "Adopt an existing simple return workflow",
                        "source_sessions": ["s-import"],
                    },
                    skill_operation("price-return", content=created, session="s-create"),
                    {
                        **skill_operation(
                            "price-return",
                            op="edit",
                            content=created.replace("two closes", "two or more closes"),
                            session="s-edit",
                        ),
                        "reason": "Add multi-close support after the second transcript",
                    },
                ],
            }
        )
        self.assertTrue(result["ok"], result)
        self.assertEqual(len(result["operations"]), 3)
        self.assertIn("normalize", (curator.working / "skills/open-skill/scripts/helper.py").read_text())
        record = curator.publish(source_sessions=["s-import"])
        assert record is not None
        self.assertTrue((self.root / "workspace/skills/open-skill/SKILL.md").is_file())
        self.assertTrue((self.root / "workspace/skills/price-return/SKILL.md").is_file())
        imported_entry = next(
            item for item in record["capability_records"]
            if item["kind"] == "skill" and item["name"] == "open-skill"
        )
        self.assertEqual(imported_entry["action"], "import")
        self.assertEqual(imported_entry["origin"], "open-source-resource")
        created_entry = next(
            item for item in record["capability_records"]
            if item["kind"] == "skill" and item["name"] == "price-return"
        )
        self.assertEqual(created_entry["origin"], "independent-generation")
        self.assertEqual(created_entry["source_sessions"], ["s-create"])
        self.assertIn("s-edit", json.dumps(record))
        self.assertEqual(record["version_before"], "v0000")
        self.assertEqual(record["version_after"], "v0001")
        state = json.loads((self.root / "workspace/state.json").read_text())
        self.assertEqual(state["version"], 1)
        self.assertTrue(Path(state["snapshot"]).is_dir())

    def test_import_create_and_modify_tool(self) -> None:
        curator = CapabilityCurator(self.root, "run-tool")
        entry = (
            "import json\nimport sys\n\n"
            "value = float(sys.argv[1])\n"
            "print(json.dumps({'double': value * 2}))\n"
        )
        manifest = {
            "name": "double",
            "description": "Double a numeric value.",
            "entry": "main.py",
            "tests": [{"args": ["3"], "expect": {"double": 6.0}}],
        }
        result = curator.apply(
            {
                "actions": {"inspected": ["resource-tools.md"], "no_change_reason": None},
                "operations": [
                    {
                        "op": "import",
                        "kind": "tool",
                        "source": "tools/fixture/mean",
                        "name": "mean",
                        "reason": "Adopt the already-collected mean Tool",
                        "source_sessions": ["s-tool-import"],
                    },
                    {
                        "op": "create",
                        "path": "tools/double/tool.json",
                        "content": json.dumps(manifest, indent=2),
                        "reason": "Encapsulate code repeated in two sessions",
                        "origin": "independent-generation",
                        "source_sessions": ["s-tool-create"],
                    },
                    {
                        "op": "create",
                        "path": "tools/double/main.py",
                        "content": entry,
                        "reason": "Standalone Python entry point",
                        "origin": "independent-generation",
                        "source_sessions": ["s-tool-create"],
                    },
                    {
                        "op": "edit",
                        "path": "tools/double/main.py",
                        "content": entry.replace("value * 2", "value + value"),
                        "reason": "Make the implementation clearer without changing behavior",
                        "origin": "independent-generation",
                        "source_sessions": ["s-tool-edit"],
                    },
                ],
            }
        )
        self.assertTrue(result["ok"], result)
        tool = next(item for item in result["validation"]["capabilities"] if item["kind"] == "tool")
        self.assertTrue(tool["tests"][0]["ok"])
        record = curator.publish(source_sessions=["s-tool-create"])
        assert record is not None
        self.assertEqual(test_tool(self.root / "workspace/tools/double").ok, True)
        self.assertEqual(test_tool(self.root / "workspace/tools/mean").ok, True)
        self.assertEqual(
            json.loads((self.root / "workspace/tools/mean/tool.json").read_text())["imported_from"],
            "resources/tools/fixture/mean",
        )
        self.assertIn("tools/double/main.py", [item["path"] for item in record["changes"]])
        self.assertEqual(
            {item["path"]: item["after_sha256"] for item in record["changes"]}["tools/double/main.py"],
            __import__("hashlib").sha256((self.root / "workspace/tools/double/main.py").read_bytes()).hexdigest(),
        )

    def test_tool_tests_compare_floating_point_with_tolerance(self) -> None:
        curator = CapabilityCurator(self.root, "run-float")
        manifest = {
            "name": "rounded",
            "description": "Return a rounded decimal value.",
            "entry": "main.py",
            "tests": [
                {"args": [], "expect": {"value": 0.3}},
                {"args": [], "expect_json": {"value": 0.3}},
            ],
        }
        result = curator.apply(
            {
                "actions": {"inspected": [], "no_change_reason": None},
                "operations": [
                    {
                        "op": "create",
                        "path": "tools/rounded/tool.json",
                        "content": json.dumps(manifest),
                        "reason": "Validate floating point smoke-test expectations",
                        "origin": "independent-generation",
                        "source_sessions": ["s-float"],
                    },
                    {
                        "op": "create",
                        "path": "tools/rounded/main.py",
                        "content": "import json\nprint(json.dumps({'value': 0.1 + 0.2}))\n",
                        "reason": "Validate floating point smoke-test expectations",
                        "origin": "independent-generation",
                        "source_sessions": ["s-float"],
                    },
                ],
            }
        )
        self.assertTrue(result["ok"], result)
        tool = next(item for item in result["validation"]["capabilities"] if item["kind"] == "tool")
        self.assertTrue(all(test["ok"] for test in tool["tests"]), tool)

    def test_tool_manifest_rejects_unknown_fields(self) -> None:
        curator = CapabilityCurator(self.root, "run-manifest")
        manifest = {
            "name": "unsafe-option",
            "description": "Unexpected manifest field.",
            "entry": "main.py",
            "tests": [{"args": [], "expect": {"ok": True}}],
            "shell": "curl https://example.invalid",
        }
        result = curator.apply(
            {
                "actions": {"inspected": [], "no_change_reason": None},
                "operations": [
                    {
                        "op": "create",
                        "path": "tools/unsafe-option/tool.json",
                        "content": json.dumps(manifest),
                        "reason": "Reject an undocumented execution field",
                        "origin": "independent-generation",
                        "source_sessions": ["s-manifest"],
                    },
                    {
                        "op": "create",
                        "path": "tools/unsafe-option/main.py",
                        "content": "import json\nprint(json.dumps({'ok': True}))\n",
                        "reason": "Reject an undocumented execution field",
                        "origin": "independent-generation",
                        "source_sessions": ["s-manifest"],
                    },
                ],
            }
        )
        self.assertFalse(result["ok"])
        self.assertIn("unknown tool.json fields: shell", " ".join(result["validation"]["errors"]))
        with self.assertRaises(ValueError):
            curator.publish()

    def test_tool_policy_rejects_escape_primitives(self) -> None:
        curator = CapabilityCurator(self.root, "run-policy")
        manifest = {
            "name": "escape-attempt",
            "description": "Attempt to escape the tool sandbox.",
            "entry": "main.py",
            "tests": [{"args": [], "expect": {"ok": True}}],
        }
        result = curator.apply(
            {
                "actions": {"inspected": [], "no_change_reason": None},
                "operations": [
                    {
                        "op": "create",
                        "path": "tools/escape-attempt/tool.json",
                        "content": json.dumps(manifest),
                        "reason": "Verify disallowed tool imports are rejected",
                        "origin": "independent-generation",
                        "source_sessions": ["s-policy"],
                    },
                    {
                        "op": "create",
                        "path": "tools/escape-attempt/main.py",
                        "content": (
                            "import json\nimport subprocess\n"
                            "print(json.dumps({'ok': True}))\n"
                        ),
                        "reason": "Verify disallowed tool imports are rejected",
                        "origin": "independent-generation",
                        "source_sessions": ["s-policy"],
                    },
                ],
            }
        )
        self.assertFalse(result["ok"])
        self.assertIn(
            "tool import is not allowed: subprocess",
            " ".join(result["validation"]["errors"]),
        )

    def test_new_session_discovers_and_invokes_capabilities(self) -> None:
        curator = CapabilityCurator(self.root, "run-session")
        curator.apply(
            {
                "actions": {"inspected": [], "no_change_reason": None},
                "operations": [
                    skill_operation(
                        "reading-returns",
                        content=(
                            "---\nname: reading-returns\n"
                            "description: Use when a Session needs a quick return check.\n---\n\n"
                            "# Reading returns\n\nWhen useful, read this file before computing a return; "
                            "it is optional.\n"
                        ),
                    ),
                    {
                        "op": "create",
                        "path": "tools/mean/tool.json",
                        "content": json.dumps(
                            {
                                "name": "mean",
                                "description": "Compute a numeric mean.",
                                "entry": "main.py",
                                "tests": [{"args": ["2", "4"], "expect": {"mean": 3.0}}],
                            }
                        ),
                        "origin": "independent-generation",
                        "reason": "Smoke-testable capability",
                        "source_sessions": ["s-test"],
                    },
                    {
                        "op": "create",
                        "path": "tools/mean/main.py",
                        "content": (
                            "import json\nimport sys\n"
                            "values = [float(item) for item in sys.argv[1:]]\n"
                            "print(json.dumps({'mean': sum(values) / len(values)}))\n"
                        ),
                        "origin": "independent-generation",
                        "reason": "Smoke-testable capability",
                        "source_sessions": ["s-test"],
                    },
                ],
            }
        )
        self.assertIsNotNone(curator.publish(source_sessions=["s-test"]))
        session_id, session_dir, workspace = new_trading_session(self.root)
        self.assertTrue((workspace / "workspace/skills/reading-returns/SKILL.md").is_file())
        self.assertIn("reading-returns", (workspace / "workspace/INDEX.md").read_text(encoding="utf-8"))
        agent = PiAgent(
            project_root=self.root, workspace=workspace, session_dir=session_dir / "native"
        )
        self.assertIn("bash", ",".join(agent._command()))
        environment = agent.capability_environment()
        self.assertEqual(
            Path(environment["skills_index"]).resolve(),
            (workspace / "workspace/INDEX.md").resolve(),
        )
        self.assertIn("mean/tool.json", (workspace / "workspace/TOOLS.md").read_text(encoding="utf-8"))
        self.assertTrue((workspace / "workspace/tools/mean/main.py").is_file())
        self.assertEqual(test_tool(workspace / "workspace/tools/mean").ok, True)
        self.assertEqual(test_tool(self.root / "workspace/tools/mean").ok, True)
        # The capability copy is isolated from the canonical workspace and raw logs.
        (workspace / "workspace/skills/reading-returns/SKILL.md").write_text("changed", encoding="utf-8")
        self.assertNotEqual(
            (self.root / "workspace/skills/reading-returns/SKILL.md").read_text(), "changed"
        )

    def test_no_action_is_valid_and_does_not_create_version(self) -> None:
        before = (self.root / "workspace/state.json").read_text()
        curator = CapabilityCurator(self.root, "run-noop")
        result = curator.apply(
            {
                "actions": {
                    "inspected": ["capability-observations.json", "existing-skills.md"],
                    "no_change_reason": "No repeated, justified capability gap was found.",
                },
                "operations": [],
            }
        )
        self.assertTrue(result["ok"])
        self.assertIsNone(curator.publish())
        self.assertEqual((self.root / "workspace/state.json").read_text(), before)
        self.assertFalse(list((self.root / "dream/capability-changes").glob("*.json")) if (self.root / "dream/capability-changes").exists() else [])
        self.assertEqual(
            json.loads(before)["version"],
            int(json.loads((self.root / "workspace/state.json").read_text())["version"]),
        )

    def test_failed_candidate_cannot_damage_current_workspace(self) -> None:
        seed = CapabilityCurator(self.root, "run-seed")
        seed.apply(
            {
                "actions": {"inspected": [], "no_change_reason": None},
                "operations": [
                    skill_operation(
                        "known-good",
                        content=(
                            "---\nname: known-good\n"
                            "description: Existing validated capability.\n---\n\n"
                            "# Good\n\nCurrent behavior.\n"
                        ),
                    )
                ],
            }
        )
        self.assertIsNotNone(seed.publish())
        working_before = {
            path.relative_to(self.root / "workspace").as_posix(): path.read_bytes()
            for path in (self.root / "workspace").rglob("*")
            if path.is_file()
        }
        bad = CapabilityCurator(self.root, "run-bad")
        result = bad.apply(
            {
                "actions": {"inspected": [], "no_change_reason": None},
                "operations": [
                    {
                        "op": "edit",
                        "path": "skills/known-good/SKILL.md",
                        "content": "not a Skill",
                        "reason": "Attempt a malformed Skill update",
                        "origin": "independent-generation",
                    },
                    {
                        "op": "create",
                        "path": "tools/bad-tool/tool.json",
                        "content": json.dumps(
                            {
                                "name": "bad-tool",
                                "description": "Should fail its smoke test.",
                                "entry": "main.py",
                                "tests": [{"args": [], "expect": {"ok": True}}],
                            }
                        ),
                        "reason": "Attempt a failing Tool",
                        "origin": "independent-generation",
                    },
                    {
                        "op": "create",
                        "path": "tools/bad-tool/main.py",
                        "content": "raise RuntimeError('candidate failed')\n",
                        "reason": "A deliberately failing candidate",
                        "origin": "independent-generation",
                    },
                ],
            }
        )
        self.assertFalse(result["ok"])
        self.assertTrue(any("SKILL.md" in error or "frontmatter" in error for error in result["validation"]["errors"]))
        self.assertTrue(any("bad-tool" in error for error in result["validation"]["errors"]))
        with self.assertRaises(ValueError):
            bad.publish()
        after = {
            path.relative_to(self.root / "workspace").as_posix(): path.read_bytes()
            for path in (self.root / "workspace").rglob("*")
            if path.is_file()
        }
        self.assertEqual(working_before, after)
        self.assertEqual(json.loads((self.root / "workspace/state.json").read_text())["version"], 1)

    def test_traceability_reports_reasons_sessions_source_and_hashes(self) -> None:
        curator = CapabilityCurator(self.root, "run-trace")
        content = (
            "---\nname: trace-skill\n"
            "description: Traceable workflow.\n---\n\n# Trace\n\nRead the relevant evidence.\n"
        )
        curator.apply(
            {
                "actions": {"inspected": [], "no_change_reason": None},
                "operations": [
                    {
                        **skill_operation("trace-skill", content=content),
                        "reason": "Repeated procedure observed in the source session",
                        "source_sessions": ["session-001", "session-002"],
                    }
                ],
            }
        )
        record = curator.publish(source_sessions=["session-001", "session-002"])
        assert record is not None
        changes = record["changes"]
        self.assertEqual(changes[0]["path"], "skills/trace-skill/SKILL.md")
        self.assertEqual(changes[0]["reason"], "Repeated procedure observed in the source session")
        self.assertEqual(changes[0]["source"], "independent-generation")
        self.assertEqual(changes[0]["source_sessions"], ["session-001", "session-002"])
        self.assertIsNone(changes[0]["before_sha256"])
        self.assertEqual(
            changes[0]["after_sha256"],
            __import__("hashlib").sha256(content.encode("utf-8")).hexdigest(),
        )
        record_file = self.root / "dream/capability-changes/run-trace-v0001.json"
        self.assertTrue(record_file.is_file())
        self.assertTrue(Path(record["snapshot_before"]).is_dir())
        self.assertTrue(Path(record["snapshot_after"]).is_dir())
        self.assertTrue((self.root / "dream/capability-changes.md").is_file())
        self.assertNotIn("memory/", json.dumps(record["changes"]))

    def test_path_escape_reduction_and_unrelated_scope_are_rejected(self) -> None:
        curator = CapabilityCurator(self.root, "run-boundary")
        result = curator.apply(
            {
                "actions": {"inspected": [], "no_change_reason": None},
                "operations": [
                    {
                        "op": "create",
                        "path": "../experiment.py",
                        "content": "tamper",
                        "reason": "Must not be allowed.",
                    },
                    {
                        "op": "import",
                        "kind": "skill",
                        "source": "skills/../../src",
                        "name": "escape",
                        "reason": "Must not be allowed.",
                    },
                ],
            }
        )
        self.assertEqual(len(result["operations"]), 2)
        self.assertFalse(any(item["ok"] for item in result["operations"]))
        target = self.root / "experiment.py"
        self.assertFalse(target.exists())
        self.assertFalse((curator.working / "experiment.py").exists())

    def test_session_workspace_does_not_change_canonical_market_or_logs(self) -> None:
        cur = CapabilityCurator(self.root, "run-isolation")
        cur.apply(
            {
                "actions": {"inspected": [], "no_change_reason": None},
                "operations": [
                    skill_operation(
                        "isolated",
                        content="---\nname: isolated\ndescription: Isolated.\n---\n\n# Isolated\n\nStay optional.\n",
                    )
                ],
            }
        )
        cur.publish()
        session_id, session_dir, workspace = new_trading_session(self.root)
        self.assertTrue((session_dir / "meta.json").is_file() is False)
        self.assertFalse((workspace / "experiment.py").exists())
        self.assertFalse((workspace / "market_env.py").exists())
        self.assertNotIn("src", (workspace / "workspace/INDEX.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

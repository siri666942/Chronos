from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agent_runtime import PiAgent  # noqa: E402
from src.capability_store import CapabilityCurator  # noqa: E402
from src.memory_store import ensure_memory  # noqa: E402
from src.session_logs import events_from_pi_event_stream, new_trading_session  # noqa: E402


def main() -> int:
    provider = os.environ.get("HACKFLOWS_PI_PROVIDER") or "magpie"
    model = os.environ.get("HACKFLOWS_PI_MODEL") or "ksxc/deepseek-v4.1-flash-1214"
    output_root = ROOT / "results" / "capability-iteration-validation"
    output_root.mkdir(parents=True, exist_ok=True)
    project = output_root / "session-project-5"
    if project.exists():
        raise SystemExit(f"validation project already exists: {project}")
    project.mkdir(parents=True)
    ensure_memory(project)
    curator = CapabilityCurator(project, "session-validation")
    content = (
        "---\nname: return-check\n"
        "description: Use when a Session needs to calculate a simple close-to-close return.\n---\n\n"
        "# Close-to-close return\n\nWhen useful, calculate `(later_close / earlier_close) - 1` "
        "with the workspace Tool `price-return`. The capability is optional; the decision "
        "must still follow the supplied market evidence and position rules.\n"
    )
    manifest = {
        "name": "price-return",
        "description": "Calculate a decimal close-to-close return from two prices.",
        "entry": "main.py",
        "tests": [{"args": ["100", "110"], "expect_json": {"return": 0.1}}],
    }
    code = (
        "import json\nimport sys\n\n"
        "earlier = float(sys.argv[1])\n"
        "later = float(sys.argv[2])\n"
        "print(json.dumps({'return': round(later / earlier - 1.0, 6)}))\n"
    )
    result = curator.apply(
        {
            "actions": {"inspected": [], "no_change_reason": None},
            "operations": [
                {
                    "op": "create",
                    "path": "skills/return-check/SKILL.md",
                    "content": content,
                    "reason": "Validation fixture for on-demand Skill loading",
                    "origin": "independent-generation",
                    "source_sessions": ["validation-session"],
                },
                {
                    "op": "create",
                    "path": "tools/price-return/tool.json",
                    "content": json.dumps(manifest, indent=2),
                    "reason": "Validation fixture for shell Tool invocation",
                    "origin": "independent-generation",
                    "source_sessions": ["validation-session"],
                },
                {
                    "op": "create",
                    "path": "tools/price-return/main.py",
                    "content": code,
                    "reason": "Validation fixture for shell Tool invocation",
                    "origin": "independent-generation",
                    "source_sessions": ["validation-session"],
                },
            ],
        }
    )
    if not result["ok"]:
        raise SystemExit(json.dumps(result, ensure_ascii=False))
    record = curator.publish(source_sessions=["validation-session"])
    session_id, session_dir, workspace = new_trading_session(project)
    agent = PiAgent(
        provider=provider,
        model=model,
        timeout=240,
        cwd=workspace,
        project_root=project,
        workspace=workspace,
        session_dir=session_dir,
    )
    payload = {
        "task": "decide",
        "instruction": (
            "This is a capability-reuse validation, not a trading experiment. FIRST read "
            "memory/current/_index.md, then inspect workspace/INDEX.md and workspace/TOOLS.md. "
            "If the listed Skill or Tool is relevant, read it on demand and decide whether to use it. "
            "For this validation, use the listed Python Tool through your existing shell by "
            "running it with arguments 100 and 105 and reading its JSON output. Return JSON with "
            'target_position set to 0.0 and reason containing the computed return (as a string) '
            "and whether you used the Tool."
        ),
        "as_of_date": "2026-08-05",
        "symbol": "VALIDATION",
        "account": {"portfolio_value": 10000.0, "position": 0.0},
        "visible_history": [
            {"date": "2026-08-05", "close": 100.0},
            {"date": "2026-08-06", "close": 105.0},
        ],
        "session_id": session_id,
    }
    agent_result = agent.decide(json.dumps(payload, ensure_ascii=False))
    event_path = session_dir / "pi-events.jsonl"
    events = events_from_pi_event_stream(event_path) if event_path.is_file() else []
    tool_uses = [
        {"name": event.get("name"), "input": event.get("input")}
        for event in events
        if event.get("type") == "agent.tool_use"
    ]
    reads = [
        str(item.get("input", {}))
        for item in tool_uses
        if item.get("name") == "read"
    ]
    calls = [
        str(item.get("input", {}))
        for item in tool_uses
        if item.get("name") in {"bash", "powershell"}
    ]
    evidence = {
        "session_id": session_id,
        "backend": "pi",
        "model": model,
        "capability_change": record.get("change_id") if record else None,
        "exit_code": agent_result.exit_code,
        "parsed": agent_result.parsed,
        "raw_output": agent_result.raw_output,
        "tool_calls": tool_uses,
        "read_skill_index": any("workspace/INDEX.md" in item or "workspace\\INDEX.md" in item for item in reads),
        "read_tools_index": any("workspace/TOOLS.md" in item or "workspace\\TOOLS.md" in item for item in reads),
        "invoked_tool": any("price-return" in item for item in calls),
        "session_dir": str(session_dir),
        "event_file": str(event_path),
    }
    (output_root / "pi-session-evidence.json").write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({key: evidence[key] for key in ("session_id", "exit_code", "read_skill_index", "read_tools_index", "invoked_tool", "parsed")}, ensure_ascii=False, indent=2))
    return 0 if evidence["invoked_tool"] and isinstance(agent_result.parsed.get("reason"), str) else 2


if __name__ == "__main__":
    raise SystemExit(main())

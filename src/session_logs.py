from __future__ import annotations

import json
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_session_id(prefix: str = "trade") -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    return f"{prefix}-{stamp}-{uuid.uuid4().hex[:8]}"


def native_log_for(session_dir: str | Path) -> Path | None:
    session_dir = Path(session_dir)
    candidates = sorted(session_dir.glob("*.jsonl"))
    return candidates[0] if len(candidates) == 1 else None


def compact_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


_TEXT_LABEL = re.compile(
    r"(SESSION |NOTE ABOUT THIS FILE:|=== |USER:|AGENT:|TOOL CALL |TOOL RESULT \(|THREAD MESSAGE |EVENT )"
)


def _one_line(value: Any) -> str:
    return " ".join(str(value).split())


def _escape_body(text: str) -> str:
    return "\n".join(
        " " + line if _TEXT_LABEL.match(line) else line for line in (text.splitlines() or [""])
    )


def text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        content = [content]
    if not isinstance(content, list):
        return "" if content is None else compact_json(content)
    parts: list[str] = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict):
            kind = block.get("type", "text")
            if kind == "text" and isinstance(block.get("text"), str):
                parts.append(block["text"])
            elif kind not in ("thinking", "reasoning"):
                parts.append(compact_json(block))
    return "\n".join(parts)


def events_from_pi_jsonl(path: str | Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for raw_line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        if not raw_line.strip():
            continue
        try:
            record = json.loads(raw_line)
        except json.JSONDecodeError:
            continue
        if record.get("type") == "custom":
            if record.get("customType") == "program.execution_result" and isinstance(record.get("data"), dict):
                events.append({"type": "program.execution_result", "payload": record["data"]})
            continue
        if record.get("type") != "message":
            continue
        message = record.get("message") or {}
        role = message.get("role")
        content = message.get("content")
        if role == "system":
            continue
        if role == "user":
            events.append(
                {"type": "user.message", "content": [{"type": "text", "text": text_from_content(content)}]}
            )
        elif role == "assistant":
            blocks = content if isinstance(content, list) else [{"type": "text", "text": str(content or "")}]
            for block in blocks:
                if not isinstance(block, dict):
                    continue
                kind = block.get("type")
                if kind == "text" and block.get("text"):
                    events.append(
                        {"type": "agent.message", "content": [{"type": "text", "text": block["text"]}]}
                    )
                elif kind == "toolCall":
                    events.append(
                        {
                            "type": "agent.tool_use",
                            "id": block.get("id"),
                            "name": block.get("name"),
                            "input": block.get("arguments", block.get("input", {})),
                        }
                    )
                elif kind == "text":
                    continue
        elif role == "toolResult":
            events.append(
                {
                    "type": "agent.tool_result",
                    "tool_name": message.get("toolName"),
                    "tool_use_id": message.get("toolCallId"),
                    "is_error": bool(message.get("isError")),
                    "content": [{"type": "text", "text": text_from_content(content)}],
                }
            )
    return events


def events_from_pi_event_stream(path: str | Path) -> list[dict[str, Any]]:
    """Convert Pi's ``--mode json`` stdout stream to local session events.

    The stream is the program-side record of what the model actually did. Pi's
    on-disk session file is optional and in print mode can be flushed late (or
    not at all when the process exits quickly), so a transaction must not depend
    on that file for its tool trace.
    """
    events: list[dict[str, Any]] = []
    seen_tools: set[str] = set()
    pending_tool_calls: dict[int, dict[str, Any]] = {}
    for raw_line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        if not raw_line.strip():
            continue
        try:
            record = json.loads(raw_line)
        except json.JSONDecodeError:
            continue
        kind = record.get("type")
        if kind == "message_update":
            update = record.get("assistantMessageEvent") or {}
            update_type = update.get("type")
            content_index = update.get("contentIndex")
            if update_type == "toolcall_start" and isinstance(content_index, int):
                pending_tool_calls[content_index] = {
                    "id": update.get("id"),
                    "name": update.get("toolName"),
                    "arguments": "",
                }
            elif update_type == "toolcall_delta" and isinstance(content_index, int):
                pending_tool_calls.setdefault(content_index, {})["arguments"] = (
                    str(pending_tool_calls.setdefault(content_index, {}).get("arguments", ""))
                    + str(update.get("delta") or "")
                )
            elif update_type == "toolcall_end" and isinstance(content_index, int):
                block = update.get("toolCall") or pending_tool_calls.get(content_index) or {}
                tool_id = str(block.get("id") or "")
                if tool_id and tool_id in seen_tools:
                    continue
                if tool_id:
                    seen_tools.add(tool_id)
                events.append(
                    {
                        "type": "agent.tool_use",
                        "id": block.get("id"),
                        "name": block.get("name"),
                        "input": block.get("arguments", block.get("input", {})),
                    }
                )
            continue
        if kind != "message_end":
            continue
        message = record.get("message") or {}
        role = message.get("role")
        content = message.get("content")
        if role == "user":
            events.append(
                {"type": "user.message", "content": [{"type": "text", "text": text_from_content(content)}]}
            )
        elif role == "assistant":
            blocks = content if isinstance(content, list) else [{"type": "text", "text": str(content or "")}]
            for block in blocks:
                if not isinstance(block, dict):
                    continue
                block_type = block.get("type")
                if block_type == "text" and block.get("text"):
                    events.append(
                        {"type": "agent.message", "content": [{"type": "text", "text": block["text"]}]}
                    )
                elif block_type == "toolCall":
                    tool_id = str(block.get("id") or "")
                    if tool_id and tool_id in seen_tools:
                        continue
                    if tool_id:
                        seen_tools.add(tool_id)
                    events.append(
                        {
                            "type": "agent.tool_use",
                            "id": block.get("id"),
                            "name": block.get("name"),
                            "input": block.get("arguments", block.get("input", {})),
                        }
                    )
        elif role == "toolResult":
            events.append(
                {
                    "type": "agent.tool_result",
                    "tool_name": message.get("toolName"),
                    "tool_use_id": message.get("toolCallId"),
                    "is_error": bool(message.get("isError")),
                    "content": [{"type": "text", "text": text_from_content(content)}],
                }
            )
    return events


def final_assistant_text(events: Iterable[dict[str, Any]]) -> str:
    last = ""
    for event in events:
        if event.get("type") == "agent.message":
            last = text_from_content(event.get("content"))
    return last


def render_transcript(
    *,
    session_id: str,
    title: str,
    agent_name: str,
    created_at: str,
    model: str | None,
    events: Iterable[dict[str, Any]],
    notes: Iterable[str] = (),
) -> str:
    about = (
        "agent "
        + _one_line(agent_name)
        + "; created "
        + _one_line(created_at)
        + f"; session dir sessions/trading/{_one_line(session_id)}"
    )
    if model:
        about += f"; model {_one_line(model)}"
    out = [f"SESSION {_one_line(session_id)}: {_one_line(title)} ({about})", "=== primary thread: research agent ==="]
    inserts = [f"NOTE ABOUT THIS FILE: {_one_line(note)}" for note in notes]
    if inserts:
        out = [out[0], *inserts, out[1]]
    tool_names: dict[str, str] = {}
    for event in events:
        kind = str(event.get("type") or "")
        if kind == "user.message":
            out.append("USER:\n" + _escape_body(text_from_content(event.get("content"))))
        elif kind == "agent.message":
            out.append("AGENT:\n" + _escape_body(text_from_content(event.get("content"))))
        elif kind == "agent.tool_use":
            name = str(event.get("name") or "unknown tool")
            if event.get("id") is not None:
                tool_names[str(event["id"])] = name
            fields = event.get("input")
            if isinstance(fields, dict):
                body = "\n".join(
                    f"{key}:\n{value}"
                    if isinstance(value, str) and "\n" in value
                    else f"{key}: {value if isinstance(value, str) else compact_json(value)}"
                    for key, value in fields.items()
                )
            else:
                body = compact_json(fields)
            out.append(f"TOOL CALL {name}:\n{_escape_body(body)}")
        elif kind == "agent.tool_result":
            ref = event.get("tool_use_id")
            name = event.get("tool_name") or (tool_names.get(str(ref), "unknown tool") if ref else "unknown tool")
            flag = " [error]" if event.get("is_error") else ""
            out.append(f"TOOL RESULT ({name}){flag}:\n" + _escape_body(text_from_content(event.get("content"))))
        else:
            rest = {key: value for key, value in event.items() if key not in ("type", "id")}
            out.append(f"EVENT {kind}: {compact_json(rest)}")
    return "\n\n".join(out) + "\n"


def new_trading_session(
    root: str | Path,
    prefix: str = "trade",
    *,
    as_of_date: str | None = None,
    include_memory: bool = True,
) -> tuple[str, Path, Path]:
    """Create one isolated Session workspace.

    ``include_memory=False`` materializes no persistent memory at all (used by
    ``--dream-mode off``).  Otherwise only memory visible at ``as_of_date`` is
    copied; see :mod:`src.memory_timeline`.
    """
    project_root = Path(root).resolve()
    session_id = new_session_id(prefix)
    session_dir = project_root / "sessions" / "trading" / session_id
    workspace = session_dir / "workspace"
    workspace.mkdir(parents=True, exist_ok=False)
    if include_memory:
        from .memory_timeline import materialize_visible

        materialize_visible(project_root, workspace, as_of_date)
    else:
        from .memory_timeline import empty_workspace_memory

        empty_workspace_memory(workspace)
    capability_store = project_root / "workspace"
    if capability_store.is_dir():
        from .capability_store import CapabilityStore

        source, _ = CapabilityStore(project_root).visible_for_sessions(
            as_of_date,
        )
        if source is not None and source.is_dir():
            shutil.copytree(
                source,
                workspace / "workspace",
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns(
                    ".git", "__pycache__", "*.pyc", ".pytest_cache", "provenance.json"
                ),
            )
        elif as_of_date is not None:
            workspace_capabilities = workspace / "workspace"
            if workspace_capabilities.exists():
                shutil.rmtree(workspace_capabilities)
    return session_id, session_dir, workspace


def _move_pi_logs_to_raw(session_dir: Path) -> Path | None:
    candidates = sorted(
        path for path in session_dir.iterdir() if path.is_file() and path.suffix.lower() == ".jsonl" and path.name != "raw.jsonl"
    )
    if not candidates:
        return None
    source = candidates[0]
    target = session_dir / "raw.jsonl"
    if target.exists():
        target.unlink()
    source.replace(target)
    return target


def native_trading_log(session_dir: str | Path) -> Path | None:
    """Find the one native Pi session file without matching a synthetic raw file."""
    folder = Path(session_dir)
    candidates = sorted(
        path
        for path in folder.glob("*.jsonl")
        if path.is_file() and path.name != "raw.jsonl"
    )
    return candidates[0] if len(candidates) == 1 else None


def program_result_event(
    *,
    decision: dict[str, Any],
    before: dict[str, Any],
    after: dict[str, Any],
    execution: dict[str, Any],
    backend: str,
    fallback_reason: str | None = None,
    source: str | None = None,
) -> dict[str, Any]:
    payload = {
        "decision": decision,
        "before": before,
        "after": after,
        "execution": execution,
                    "actual_decision_backend": backend,
    }
    if fallback_reason:
        payload["fallback_reason"] = fallback_reason
    if source:
        payload["source"] = source
    return {"type": "program.execution_result", "payload": payload}


def register_session(
    root: str | Path,
    session_id: str,
    *,
    title: str,
    agent_name: str,
    created_at: str | None,
    model: str | None,
    events: list[dict[str, Any]],
    meta: dict[str, Any],
    notes: Iterable[str] = (),
) -> dict[str, Any]:
    project_root = Path(root).resolve()
    session_dir = project_root / "sessions" / "trading" / session_id
    session_dir.mkdir(parents=True, exist_ok=True)
    raw = _move_pi_logs_to_raw(session_dir)
    if raw is None and not any(event.get("type") == "agent.tool_use" for event in events):
        raw = session_dir / "raw.jsonl"
        _write_synthetic_raw(raw, events)
    elif raw is not None and not any(event.get("type") == "agent.tool_use" for event in events):
        # A native Pi file is preferable, but a file-only run with no tool
        # events still needs the stable, documented raw format consumed by
        # Dream. Rendered events below drive the transcript either way.
        pass
    stamp = created_at or utc_now()
    transcript = render_transcript(
        session_id=session_id,
        title=title,
        agent_name=agent_name,
        created_at=stamp,
        model=model,
        events=events,
        notes=notes,
    )
    (session_dir / "transcript.txt").write_text(transcript, encoding="utf-8")
    frozen = {
        **meta,
        "session_id": session_id,
        "status": "finished",
        "created_at": stamp,
        "finished_at": utc_now(),
        "backend": meta.get("backend", agent_name),
        "native_session_file": raw.name if raw is not None else None,
        "transcript_file": "transcript.txt",
    }
    (session_dir / "meta.json").write_text(json.dumps(frozen, ensure_ascii=False, indent=2), encoding="utf-8")
    return frozen


def raw_session_events(session_dir: str | Path) -> list[dict[str, Any]]:
    raw = Path(session_dir) / "raw.jsonl"
    return events_from_pi_jsonl(raw) if raw.is_file() else []


def append_native_result(session_dir: str | Path, result_event: dict[str, Any]) -> None:
    raw = Path(session_dir) / "raw.jsonl"
    if not raw.is_file():
        return
    _append_custom_raw(raw, result_event)


def _append_custom_raw(raw: Path, result_event: dict[str, Any]) -> None:
    record = {
        "type": "custom",
        "id": f"program-result-{uuid.uuid4().hex[:10]}",
        "parentId": None,
        "timestamp": utc_now(),
        "customType": "program.execution_result",
        "data": result_event["payload"],
    }
    with raw.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def _write_synthetic_raw(path: Path, events: list[dict[str, Any]]) -> None:
    records: list[dict[str, Any]] = []
    for event in events:
        kind = event.get("type")
        if kind == "user.message":
            records.append(
                {"type": "message", "message": {"role": "user", "content": text_from_content(event.get("content"))}}
            )
        elif kind == "agent.message":
            records.append(
                {
                    "type": "message",
                    "message": {"role": "assistant", "content": [{"type": "text", "text": text_from_content(event.get("content"))}]},
                }
            )
        elif kind == "agent.tool_use":
            records.append(
                {
                    "type": "message",
                    "message": {
                        "role": "assistant",
                        "content": [
                            {
                                "type": "toolCall",
                                "id": event.get("id"),
                                "name": event.get("name"),
                                "arguments": event.get("input", {}),
                            }
                        ],
                    },
                }
            )
        elif kind == "agent.tool_result":
            records.append(
                {
                    "type": "message",
                    "message": {
                        "role": "toolResult",
                        "toolCallId": event.get("tool_use_id"),
                        "toolName": event.get("tool_name"),
                        "content": [{"type": "text", "text": text_from_content(event.get("content"))}],
                        "isError": bool(event.get("is_error")),
                    },
                }
            )
        elif kind == "program.execution_result":
            records.append(
                {
                    "type": "custom",
                    "customType": "program.execution_result",
                    "data": event.get("payload", {}),
                    "timestamp": utc_now(),
                }
            )
    path.write_text(
        "\n".join(json.dumps(record, ensure_ascii=False) for record in records) + "\n",
        encoding="utf-8",
    )


def append_transcript_result(session_dir: str | Path, result_event: dict[str, Any]) -> None:
    path = Path(session_dir) / "transcript.txt"
    if path.is_file():
        with path.open("a", encoding="utf-8") as handle:
            handle.write("\n\nEVENT program.execution_result: " + compact_json(result_event["payload"]) + "\n")

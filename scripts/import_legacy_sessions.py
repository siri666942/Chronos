from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.memory_store import ensure_memory  # noqa: E402
from src.session_logs import program_result_event, register_session, utc_now  # noqa: E402


def _one_line(value: object) -> str:
    return " ".join(str(value).split())


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Import selected original single-file MVP episodes as frozen local sessions"
    )
    parser.add_argument("--root", default=str(ROOT))
    parser.add_argument("--episodes-file", default="results/pi-run/episodes.jsonl")
    parser.add_argument("--episodes", default="1,2", help="comma-separated 1-based episode numbers")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    episodes_path = Path(args.episodes_file).resolve()
    if not episodes_path.is_absolute():
        episodes_path = (root / args.episodes_file).resolve()
    selected = {int(part.strip()) for part in args.episodes.split(",") if part.strip()}
    if not selected or any(number < 1 for number in selected):
        raise SystemExit("--episodes must contain positive comma-separated episode numbers")
    records = [
        json.loads(line)
        for line in episodes_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    ensure_memory(root)
    imported: list[dict[str, str]] = []
    for episode_number in sorted(selected):
        matches = [record for record in records if int(record["episode"]) == episode_number]
        if len(matches) != 1:
            raise ValueError(f"expected exactly one episode {episode_number}, found {len(matches)}")
        episode = matches[0]
        canonical_id = f"legacy-pi-episode-{episode_number:03d}"
        session_dir = root / "sessions" / "trading" / canonical_id
        if (session_dir / "meta.json").exists():
            imported.append(
                {
                    "canonical_session_id": canonical_id,
                    "original_session_id": str(episode.get("session_id", "")),
                    "status": "already_imported",
                }
            )
            continue
        if episode.get("backend") != "pi":
            raise ValueError(f"episode {episode_number} is not a true Pi episode: {episode.get('backend')!r}")
        session_dir.mkdir(parents=True, exist_ok=False)
        (session_dir / "workspace").mkdir()
        original_session_id = str(episode.get("session_id", ""))
        source_description = (
            f"{episodes_path} episode {episode_number}; original session {original_session_id}; "
            "recorded by the earlier single-file-memory MVP"
        )
        events = [
            {"type": "user.message", "content": [{"type": "text", "text": json.dumps(episode["input"], ensure_ascii=False)}]},
            {"type": "agent.message", "content": [{"type": "text", "text": str(episode["raw_output"])}]},
            program_result_event(
                decision=episode["decision"],
                before=episode["before"],
                after=episode["after"],
                execution=episode["execution"],
                backend=str(episode["backend"]),
                fallback_reason=episode.get("fallback_reason"),
                source=source_description,
            ),
        ]
        notes = [
            f"Imported from original true-Pi single-file-memory log {episodes_path.name}, episode "
            f"{episode_number}, original session {original_session_id}. This is not a native Pi tool "
            "session and no tool trace is fabricated. USER input, AGENT raw output and the program "
            "execution event are preserved. The historical prompt embedded the old memory.md text, "
            "before the current memory/ Markdown directory workflow existed. The canonical local "
            f"source session id for this Dream input is {canonical_id}; the original id is retained "
            "as provenance.",
        ]
        register_session(
            root,
            canonical_id,
            title=f"{episode['input']['symbol']} imported legacy decision #{episode_number:03d} on {episode['before']['date']}",
            agent_name="legacy-imported-real-pi",
            created_at=str(episode.get("timestamp") or utc_now()),
            model=json.loads(
                (episodes_path.parent / "metadata.json").read_text(encoding="utf-8")
            ).get("model", "ksxc/deepseek-v4.1-flash-1214"),
            events=events,
            notes=notes,
            meta={
                "kind": "trading_decision_imported_legacy",
                "episode": episode_number,
                "source_log": str(episodes_path),
                "source_result_dir": str(episodes_path.parent),
                "original_session_id": original_session_id,
                "symbol": episode["input"]["symbol"],
                "as_of_date": episode["before"]["date"],
                "backend": episode["backend"],
                "actual_decision_backend": episode["backend"],
                "live_compilation": False,
                "imported_from_original_log": True,
                "memory_mode": "legacy single memory.md embedded in historical prompt",
            },
        )
        imported.append(
            {
                "canonical_session_id": canonical_id,
                "original_session_id": original_session_id,
                "status": "imported",
            }
        )
    print(json.dumps({"source": str(episodes_path), "sessions": imported}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

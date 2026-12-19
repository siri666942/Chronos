"""Simulation-time visibility for persistent research memory.

The trading loop historically copied ``memory/current`` wholesale into every
Session workspace, so replaying an experiment from an earlier date exposed
memory that contains later settlement results.  This module keeps a small
program-owned ledger next to the memory store:

* each finished Dream run records the simulated date at which its memory
  becomes knowable -- the latest settlement date (``after.date``) among the
  sessions it distilled, never earlier than anything already recorded;
* a trading Session copies only memory that is visible at its own
  ``as_of_date``;
* ``--dream-mode off`` copies no persistent memory at all.

The Dream workflow itself is untouched: it still reads and writes the
canonical ``memory/current``.  The ledger only governs what a Session may
copy.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any, Iterable

from .memory_store import current_dir, initial_index, initial_trading_rules, memory_files

LEDGER_NAME = "visibility.json"
PROTOCOL = "research-protocol.md"
INDEX = "_index.md"


def ledger_path(project_root: str | Path) -> Path:
    return Path(project_root).resolve() / "memory" / LEDGER_NAME


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _read(folder: Path, name: str) -> str | None:
    path = folder / name
    if not name or not path.is_file():
        return None
    try:
        return (
            path.read_text(encoding="utf-8", errors="replace")
            .replace("\r\n", "\n")
            .replace("\r", "\n")
        )
    except OSError:
        return None


def _baseline_index() -> str:
    """`_index.md` exactly as `ensure_memory` creates it before any Dream."""
    text = initial_index().rstrip() + (
        "\n\n## Execution protocol\n\n"
        "**Domain: Execution protocol (priors, not learned from sessions)**\n\n"
        "- [[research-protocol]] \u2014 Baseline evidence and position-sizing rules established before experiments.\n"
    )
    return text


def _folder_hashes(folder: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in memory_files(folder):
        rel = path.relative_to(folder).as_posix()
        text = _read(folder, rel)
        if text is not None:
            result[rel] = _sha(text)
    return result


def _blueprint() -> dict[str, Any]:
    """Memory visible before any Dream has completed (domain priors only)."""
    return {
        "effective_date": None,
        "dream_run": None,
        "files": {
            PROTOCOL: _sha(initial_trading_rules()),
            INDEX: _sha(_baseline_index()),
        },
    }


def _load(project_root: str | Path) -> dict[str, Any] | None:
    path = ledger_path(project_root)
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(value, dict) or not isinstance(value.get("entries"), list):
        return None
    return value


def _save(project_root: str | Path, value: dict[str, Any]) -> None:
    path = ledger_path(project_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def _latest(entries: list[dict[str, Any]]) -> str | None:
    dates = [entry["effective_date"] for entry in entries if entry.get("effective_date")]
    return max(dates) if dates else None


def _add_entry(
    entries: list[dict[str, Any]],
    *,
    date: str,
    files: dict[str, str],
    run: str | None,
) -> None:
    """Append one dated view; dates never go backwards."""
    previous = _latest(entries)
    if previous is not None and date < previous:
        date = previous
    for entry in entries:
        if entry.get("effective_date") == date and entry.get("files") == files:
            return
    entries.append({"effective_date": date, "dream_run": run, "files": files})


def session_known_date(session_dir: str | Path) -> str | None:
    """When a Session's evidence became knowable: its settlement date.

    A decision made at the close of day D settles at the next bar's close,
    recorded as ``after.date`` in the program execution result.  Memory built
    from that Session may therefore carry that settlement only from that date
    onward.  Fall back to the decision date when no settlement is recorded.
    """
    folder = Path(session_dir)
    meta_date: str | None = None
    meta_path = folder / "meta.json"
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            meta = {}
        if meta.get("as_of_date"):
            meta_date = str(meta["as_of_date"])
    raw = folder / "raw.jsonl"
    if raw.is_file():
        for line in raw.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("customType") != "program.execution_result":
                continue
            after = (record.get("data") or {}).get("after") or {}
            if after.get("date"):
                return str(after["date"])
    return meta_date


def _bootstrap(project_root: str | Path) -> dict[str, Any]:
    """Rebuild the ledger from existing completed Dream runs.

    The run record names the pending sessions it distilled and points at the
    surviving after-snapshot of the memory it promoted, so the effective date
    and exact file hashes can be recovered without trusting file mtimes.
    """
    root = Path(project_root).resolve()
    entries: list[dict[str, Any]] = [_blueprint()]
    runs_root = root / "dream" / "runs"
    collected: list[tuple[str, dict[str, Any], dict[str, str]]] = []
    if runs_root.is_dir():
        for folder in sorted(runs_root.iterdir()):
            run_path = folder / "run.json"
            if not folder.is_dir() or not run_path.is_file():
                continue
            try:
                run = json.loads(run_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if run.get("status") != "complete" or not run.get("valid"):
                continue
            snapshot = run.get("memory_after_snapshot")
            if not snapshot:
                continue
            snapshot_dir = Path(snapshot)
            if not snapshot_dir.is_dir():
                snapshot_dir = root / "memory" / "snapshots" / (
                    str(run.get("label") or folder.name) + "-after"
                )
            if not snapshot_dir.is_dir():
                continue
            dates = [
                date
                for sid in run.get("pending_sessions") or []
                for date in [session_known_date(root / "sessions" / "trading" / str(sid))]
                if date
            ]
            if not dates:
                continue
            finished = str(
                run.get("finished_at") or run.get("started_at") or folder.name
            )
            collected.append(
                (
                    finished,
                    {"label": run.get("label") or folder.name, "dates": dates},
                    _folder_hashes(snapshot_dir),
                )
            )
    for _, payload, files in sorted(collected, key=lambda item: item[0]):
        _add_entry(entries, date=max(payload["dates"]), files=files, run=payload["label"])
    return {"version": 1, "entries": entries}


def _ensure_ledgers(project_root: str | Path) -> dict[str, Any]:
    stored = _load(project_root)
    derived = _bootstrap(project_root)
    if stored is None:
        _save(project_root, derived)
        return derived
    merged = _merge_entries(derived["entries"], stored.get("entries") or [])
    if merged != stored.get("entries"):
        stored = {"version": 1, "entries": merged}
        _save(project_root, stored)
    return stored


def _merge_entries(
    derived: list[dict[str, Any]],
    stored: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Combine Dream-derived entries with recorded ones, ordered by date.

    Sorting is stable: entries with the same effective date stay in their
    real completion order, so the most recently promoted version wins at a
    date boundary.  Sorting them by filename hashes would make visibility
    depend on unrelated path names.
    """
    candidates: list[dict[str, Any]] = []
    seen: set[tuple[Any, tuple[tuple[str, str], ...]]] = set()
    for entry in [*derived, *stored]:
        key = (
            entry.get("effective_date"),
            tuple(sorted((entry.get("files") or {}).items())),
        )
        if key in seen:
            continue
        seen.add(key)
        candidates.append(entry)
    blueprint = [entry for entry in candidates if entry.get("effective_date") is None]
    dated = [entry for entry in candidates if entry.get("effective_date") is not None]
    dated.sort(key=lambda entry: str(entry["effective_date"]))
    result = list(blueprint)
    for entry in dated:
        result.append(
            {
                "effective_date": str(entry["effective_date"]),
                "dream_run": entry.get("dream_run"),
                "files": entry.get("files") or {},
            }
        )
    return result


def effective_date(project_root: str | Path) -> str | None:
    """Latest simulated date any finished Dream memory is visible from."""
    return _latest(_ensure_ledgers(project_root)["entries"])


def visible_effective_date(project_root: str | Path, as_of_date: str | None) -> str | None:
    """Latest Dream effective date visible at ``as_of_date`` (never future)."""
    if as_of_date is None:
        return effective_date(project_root)
    cutoff = str(as_of_date)
    dates: list[str] = []
    for entry in _ensure_ledgers(project_root)["entries"]:
        effective = entry.get("effective_date")
        if effective is None or cutoff is None or (cutoff is not None and effective > cutoff):
            continue
        dates.append(effective)
    return max(dates) if dates else None


def record_dream(
    project_root: str | Path,
    *,
    session_dates: Iterable[str | None],
    run: str | None = None,
) -> dict[str, Any]:
    """Record newly promoted memory as knowable from its latest settlement.

    Called by the program after a Dream promotion.  The date is clamped to
    the current ledger head so a replay from an earlier date can never make
    newly written files (whose inputs may include already-recorded memory)
    visible retroactively.
    """
    dates = sorted(str(date) for date in session_dates if date)
    data = _ensure_ledgers(project_root)
    if not dates:
        return data
    _add_entry(
        data["entries"],
        date=dates[-1],
        files=_folder_hashes(current_dir(project_root)),
        run=run,
    )
    _save(project_root, data)
    return data


def visible_files(project_root: str | Path, as_of_date: str | None) -> dict[str, str]:
    """Names and hashes of memory files visible at `as_of_date`."""
    cutoff = str(as_of_date) if as_of_date is not None else None
    result: dict[str, str] = {}
    for entry in _ensure_ledgers(project_root)["entries"]:
        effective = entry.get("effective_date")
        if cutoff is not None and effective is not None and effective > cutoff:
            break
        result.update(entry.get("files") or {})
    return result


def _snapshot_dir(project_root: str | Path, entry: dict[str, Any]) -> Path | None:
    run = entry.get("dream_run")
    if not run:
        return None
    folder = Path(project_root).resolve() / "memory" / "snapshots" / f"{run}-after"
    return folder if folder.is_dir() else None


def _visible_text(
    project_root: str | Path,
    name: str,
    *,
    visible: dict[str, str],
) -> str | None:
    """Content of a visible file at its recorded version.

    Current files are preferred when their hash still matches the ledger;
    otherwise the after-snapshot of the Dream run that made the version
    visible is used.  A version that can no longer be recovered is withheld
    rather than replaced with newer content.
    """
    expected = visible.get(name)
    if expected is None:
        return None
    if name == INDEX and expected == _blueprint()["files"][INDEX]:
        return _baseline_index()
    if name == PROTOCOL and expected == _blueprint()["files"][PROTOCOL]:
        return initial_trading_rules()
    current = current_dir(project_root)
    text = _read(current, name)
    if text is not None and _sha(text) == expected:
        return text
    root = Path(project_root).resolve()
    for entry in reversed(_ensure_ledgers(root)["entries"]):
        if (entry.get("files") or {}).get(name) != expected:
            continue
        snapshot = _snapshot_dir(root, entry)
        if snapshot is None:
            break
        text = _read(snapshot, name)
        if text is not None and _sha(text) == expected:
            return text
        break
    return None


def visible_file_text(
    project_root: str | Path,
    name: str,
    *,
    visible: dict[str, str] | None = None,
    as_of_date: str | None = None,
) -> str | None:
    """Public accessor for a memory file as it was visible at a date."""
    if visible is None:
        visible = visible_files(project_root, as_of_date)
    return _visible_text(project_root, name, visible=visible)


def _filtered_index(index_text: str, visible_names: set[str]) -> str:
    """Drop catalog lines linking memory files not visible at this date."""

    def target_name(target: str) -> str:
        raw = target.strip()
        if "/" in raw:
            raw = raw.rsplit("/", 1)[-1]
        return raw[:-3] if raw.endswith(".md") else raw

    lines = index_text.splitlines()
    allowed = {target_name(name) for name in visible_names}
    kept: list[str] = []
    for line in lines:
        links = [target_name(target) for target in re.findall(r"\[\[([^\]]+)\]\]", line)]
        if links and any(target not in allowed for target in links):
            continue
        kept.append(line)
    text = "\n".join(kept).rstrip() + "\n"
    if len(kept) < len(lines) and not any("[[research-protocol]]" in line for line in kept):
        text += "\n\n## Execution protocol\n\n- [[research-protocol]]\n"
    return text


def visible_index(project_root: str | Path, as_of_date: str | None) -> str:
    """The filtered `_index.md` a Session at `as_of_date` would see."""
    visible = visible_files(project_root, as_of_date)
    names: set[str] = set()
    for name in visible:
        if name != INDEX and _visible_text(project_root, name, visible=visible) is not None:
            names.add(name)
    index_text = _visible_text(project_root, INDEX, visible=visible)
    if index_text is not None:
        return _filtered_index(index_text, names | {INDEX})
    text = "# Research memory\n\n"
    if PROTOCOL in names:
        text += "- [[research-protocol]]\n"
    text += "\nOnly memory visible at this simulation date is shown.\n"
    return text


def materialize_visible(
    project_root: str | Path,
    workspace: Path,
    as_of_date: str | None,
) -> dict[str, Any]:
    """Populate ``workspace/memory/current`` with only date-visible memory."""
    current = current_dir(project_root)
    visible = visible_files(project_root, as_of_date)
    destination = workspace / "memory" / "current"
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True, exist_ok=True)
    written: dict[str, str] = {}
    for name in sorted(visible):
        if name == INDEX:
            continue
        text = _visible_text(project_root, name, visible=visible)
        if text is None:
            continue
        target = destination / name
        try:
            target.relative_to(destination)
        except ValueError:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        written[name] = visible[name]
    index_text = visible_index(project_root, as_of_date)
    (destination / INDEX).write_text(index_text, encoding="utf-8")
    written[INDEX] = _sha(index_text)
    return {
        "as_of_date": as_of_date,
        "effective_date": visible_effective_date(project_root, as_of_date),
        "files": sorted(written),
    }


def empty_workspace_memory(workspace: Path) -> None:
    """Remove every persistent memory copy for ``--dream-mode off``."""
    destination = workspace / "memory"
    if destination.exists():
        shutil.rmtree(destination)

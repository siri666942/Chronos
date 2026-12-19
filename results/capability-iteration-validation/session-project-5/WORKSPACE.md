# Agent capability workspace

This directory is Dream's mutable working environment. Canonical state lives under `workspace/skills/` and `workspace/tools/`; `workspace/INDEX.md` and `workspace/TOOLS.md` are generated indexes consumed by trading Sessions.

The `resources/` tree is only a read-only source pool. The immutable published versions are under `versions/capabilities/`; each change record is under `dream/capability-changes/` and summarized in `dream/capability-changes.md`.

Only Dream's capability stage can publish here. It validates candidates in a disposable copy, runs each Tool's smoke tests in an isolated temporary directory, then atomically promotes the candidate. A failed candidate leaves the current workspace unchanged.

Trading Sessions receive a copy of this directory under `workspace/workspace/` and may read the indexes on demand and optionally run Python Tools using the normal shell capability. Capabilities are helpers, not instructions with higher priority than the experiment, settlement, timestamps, logs, or evaluation.

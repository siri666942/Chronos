from __future__ import annotations

import os
import shutil
import tomllib
from pathlib import Path
from typing import Any


def _load(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    with path.open("rb") as handle:
        value = tomllib.load(handle)
    return value if isinstance(value, dict) else {}


def load_config(
    project_root: str | Path,
    config_path: str | Path | None = None,
) -> dict[str, Any]:
    """Load optional local TOML defaults; explicit CLI values override these."""
    root = Path(project_root).resolve()
    selected = (
        Path(config_path).resolve()
        if config_path
        else Path(os.environ["HACKFLOWS_CONFIG"]).resolve()
        if os.environ.get("HACKFLOWS_CONFIG")
        else root / "config" / "pi.toml"
    )
    return _load(selected)


def setting(
    config: dict[str, Any],
    key: str,
    *,
    env: str | None = None,
    default: Any = None,
) -> Any:
    """Read an environment/config value, with environment taking precedence."""
    if env and os.environ.get(env) not in (None, ""):
        return os.environ[env]
    values: list[Any] = []
    for section in (config.get("pi") or {}, config):
        if isinstance(section, dict) and section.get(key) is not None:
            values.append(section[key])
    if values:
        return values[0]
    return default


def pi_command(config: dict[str, Any], *, node: str = "node") -> list[str]:
    """Build the external Pi launcher command without a machine-specific path."""
    raw = str(
        setting(config, "launcher", env="HACKFLOWS_PI_LAUNCHER")
        or shutil.which("pi")
        or "pi"
    )
    suffix = Path(raw).suffix.lower()
    if suffix in {".js", ".mjs", ".cjs"}:
        return [str(setting(config, "node", env="HACKFLOWS_NODE", default=node)), raw]
    return [raw]

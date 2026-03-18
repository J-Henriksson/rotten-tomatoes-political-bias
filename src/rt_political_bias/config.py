from __future__ import annotations

from pathlib import Path
import tomllib


def load_config(path: str | Path) -> dict:
    config_path = Path(path)
    with config_path.open("rb") as handle:
        return tomllib.load(handle)


def resolve_path(config_path: str | Path, value: str) -> Path:
    base = Path(config_path).resolve().parent.parent
    return (base / value).resolve()

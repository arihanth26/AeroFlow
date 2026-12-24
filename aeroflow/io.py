"""Paths, configuration and atomic writes."""
from __future__ import annotations

import json
import os
from pathlib import Path

import yaml


def load_config(path: str | Path) -> dict:
    return yaml.safe_load(Path(path).read_text())


def store_dir() -> Path:
    """Large data lives outside Git. Override with AEROFLOW_DATA (cluster scratch)."""
    p = Path(os.environ.get("AEROFLOW_DATA", "data_store"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def atomic_bytes(path: Path, blob: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    tmp.write_bytes(blob)
    os.replace(tmp, path)


def write_json(path: Path, obj) -> None:
    atomic_bytes(Path(path), json.dumps(obj, indent=2, default=_default).encode())


def read_json(path: Path):
    return json.loads(Path(path).read_text())


def _default(o):
    if hasattr(o, "item") and getattr(o, "ndim", 0) == 0:
        return o.item()
    if hasattr(o, "tolist"):
        return o.tolist()
    return str(o)

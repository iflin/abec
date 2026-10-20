"""讀取 pipeline 設定，並把路徑解析成絕對路徑。"""

from __future__ import annotations

import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PIPELINE = REPO / "pipeline"


def load() -> dict:
    cfg = tomllib.loads((PIPELINE / "config.toml").read_text(encoding="utf-8"))
    local = PIPELINE / "config.local.toml"
    if local.exists():
        override = tomllib.loads(local.read_text(encoding="utf-8"))
        for section, values in override.items():
            cfg.setdefault(section, {}).update(values)
    return cfg


def path(rel: str) -> Path:
    p = Path(rel)
    return p if p.is_absolute() else (REPO / p).resolve()

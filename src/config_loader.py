"""Load config.yaml and expose settings."""
import os
from pathlib import Path
from typing import Any

import yaml


def _find_config() -> Path:
    base = Path(__file__).resolve().parent.parent
    for p in (base / "config.yaml", base / "config.yml", Path("config.yaml"), Path("config.yml")):
        if p.exists():
            return p
    return base / "config.yaml"


def load_config() -> dict[str, Any]:
    path = _find_config()
    if not path.exists():
        return _default_config()
    with open(path) as f:
        return yaml.safe_load(f) or _default_config()


def _default_config() -> dict[str, Any]:
    return {
        "ollama": {"model": "llama3.2", "base_url": "http://localhost:11434"},
        "vpn": {"regions": ["US", "UK", "DE"], "config_dir": None},
        "amadeus": {"use_test_api": True},
    }


def get_ollama_settings() -> tuple[str, str]:
    cfg = load_config()
    o = cfg.get("ollama") or {}
    return (
        o.get("model") or "llama3.2",
        o.get("base_url") or "http://localhost:11434",
    )


def get_vpn_regions() -> list[str]:
    cfg = load_config()
    v = cfg.get("vpn") or {}
    return v.get("regions") or ["US", "UK", "DE"]


def get_vpn_config_dir() -> str | None:
    cfg = load_config()
    v = cfg.get("vpn") or {}
    return v.get("config_dir")


def get_amadeus_use_test() -> bool:
    cfg = load_config()
    a = cfg.get("amadeus") or {}
    return a.get("use_test_api", True)

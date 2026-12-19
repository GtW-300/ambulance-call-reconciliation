import json
from typing import Any
from src.core.resource_paths import resource_path

CONFIG_PATH = resource_path("config", "settings.json")

def load_config() -> dict[str, Any]:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"Configuration file not found: {CONFIG_PATH}")
    with CONFIG_PATH.open("r", encoding="utf-8-sig") as f:
        return json.load(f)

def get_municipalities() -> list[str]:
    return load_config()["reporting"]["approved_municipalities"]

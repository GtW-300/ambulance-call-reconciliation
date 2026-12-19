import json
from pathlib import Path
from typing import Any

from src.core.resource_paths import resource_path

CONFIG_PATH = resource_path("config", "settings.json")


def load_config() -> dict[str, Any]:
    """Load application settings from bundled application resources."""
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"Configuration file not found: {CONFIG_PATH}")

    with CONFIG_PATH.open("r", encoding="utf-8-sig") as config_file:
        return json.load(config_file)


def get_municipalities() -> list[str]:
    """Return the approved municipality list."""
    return load_config()["reporting"]["approved_municipalities"]


if __name__ == "__main__":
    settings = load_config()
    print(f"Application: {settings['application']['name']}")
    print(f"Version: {settings['application']['version']}")
    print(f"Approved municipalities: {len(get_municipalities())}")

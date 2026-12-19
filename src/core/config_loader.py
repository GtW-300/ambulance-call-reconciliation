import json
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = PROJECT_ROOT / "config" / "settings.json"


def load_config() -> dict[str, Any]:
    """Load application settings from the project configuration file."""
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(
            f"Configuration file not found: {CONFIG_PATH}"
        )

    with CONFIG_PATH.open("r", encoding="utf-8-sig") as config_file:
        return json.load(config_file)


def get_municipalities() -> list[str]:
    """Return the approved municipality list."""
    config = load_config()
    return config["reporting"]["approved_municipalities"]


if __name__ == "__main__":
    settings = load_config()
    municipalities = get_municipalities()

    print(f"Application: {settings['application']['name']}")
    print(f"Version: {settings['application']['version']}")
    print(f"Approved municipalities: {len(municipalities)}")

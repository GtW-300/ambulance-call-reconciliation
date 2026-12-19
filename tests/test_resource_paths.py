from pathlib import Path

from src.core.resource_paths import resource_path, resource_root
from src.core.config_loader import load_config


def test_resource_root_exists():
    assert resource_root().exists()


def test_config_resource_resolves():
    assert resource_path("config", "settings.json").is_file()


def test_bundled_config_loads():
    config = load_config()
    assert config["application"]["name"] == "Ambulance Call Reconciliation"
    assert len(config["reporting"]["approved_municipalities"]) == 25

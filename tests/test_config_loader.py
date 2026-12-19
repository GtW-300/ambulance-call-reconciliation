from src.core.config_loader import load_config, get_municipalities


def test_config_loads():
    config = load_config()
    assert config["application"]["name"] == "Ambulance Call Reconciliation"


def test_config_is_offline():
    config = load_config()
    assert config["application"]["offline_mode"] is True


def test_municipality_count():
    municipalities = get_municipalities()
    assert len(municipalities) == 25


def test_municipality_names_are_unique():
    municipalities = get_municipalities()
    assert len(municipalities) == len(set(municipalities))


def test_approved_municipality():
    municipalities = get_municipalities()
    assert "West Chester" in municipalities

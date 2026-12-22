import geopandas as gpd
import pytest
from shapely.geometry import Point

from src.processors import address_verifier


@pytest.fixture
def mock_address_reference(monkeypatch):
    data = gpd.GeoDataFrame(
        {
            "FULL_ADDRESS": [
                "123 MAIN ST",
                "456 OAK RD",
                "789 ELM AVE",
            ],
            "MUNI_NAME_FULL": [
                "West Goshen Township",
                "West Chester Borough",
                "East Bradford Township",
            ],
            "COUNTY": ["Chester", "Chester", "Chester"],
            "STATE": ["PA", "PA", "PA"],
            "ADDR_STATUS": ["Current", "Current", "Current"],
        },
        geometry=[
            Point(-75.6, 39.9),
            Point(-75.7, 39.9),
            Point(-75.8, 39.9),
        ],
        crs="EPSG:4326",
    )

    data["NORMALIZED_ADDRESS"] = data["FULL_ADDRESS"].apply(
        address_verifier.normalize_address
    )

    data["REPORTING_MUNICIPALITY"] = [
        "West Goshen",
        "West Chester",
        "East Bradford",
    ]

    monkeypatch.setattr(
        address_verifier,
        "load_address_reference",
        lambda: data,
    )


def test_normalize_street_suffix():
    assert address_verifier.normalize_address(
        "123 Main Street"
    ) == "123 MAIN ST"


def test_normalize_punctuation_and_spacing():
    assert address_verifier.normalize_address(
        " 123  Main St. "
    ) == "123 MAIN ST"


def test_normalize_road_suffix():
    assert address_verifier.normalize_address(
        "456 Oak Road"
    ) == "456 OAK RD"


def test_exact_address_match(mock_address_reference):
    result = address_verifier.verify_address("123 Main Street")

    assert result["municipality"] == "West Goshen"
    assert result["status"] == "ADDRESS MATCHED"
    assert result["active_alert_address"] == "123 Main Street"


def test_address_not_found(mock_address_reference):
    result = address_verifier.verify_address("999 UNKNOWN ROAD")

    assert result["municipality"] is None
    assert result["status"] == "NO COUNTY ADDRESS MATCH - MANUAL REVIEW"


def test_missing_address():
    result = address_verifier.verify_address("")

    assert result["municipality"] is None
    assert result["status"] == "MISSING ADDRESS"


def test_active_alert_address_is_preserved(mock_address_reference):
    original = "123 Main Street."

    result = address_verifier.verify_address(original)

    assert result["active_alert_address"] == original


def test_city_of_coatesville_uses_its_reporting_name(tmp_path, monkeypatch):
    import geopandas as gpd
    from shapely.geometry import Point

    from src.processors import address_verifier

    path = tmp_path / "addresses.geojson"
    gpd.GeoDataFrame({
        "FULL_ADDRESS": ["1 MAIN ST", "1 MAIN ST"],
        "MUNI_NAME_FULL": ["City of Coatesville", "City Of Coatesville"],
        "COUNTY": ["Chester"] * 2,
        "STATE": ["PA"] * 2,
        "ADDR_STATUS": ["Current"] * 2,
    }, geometry=[Point(-75.8, 39.98)] * 2, crs="EPSG:4326").to_file(path)
    monkeypatch.setattr(address_verifier, "GIS_FILE", path)

    result = address_verifier.verify_address("1 Main Street")

    assert result["municipality"] == "Coatesville"
    assert result["status"] == "ADDRESS MATCHED"


def test_county_street_abbreviations_match_full_names():
    from src.processors.address_verifier import normalize_address

    for full, county in (
        ("Lane", "LA"), ("Avenue", "AV"), ("Pike", "PK"), ("Way", "WY"),
        ("Circle", "CI"), ("Boulevard", "BL"), ("Highway", "HW"),
        ("Terrace", "TC"), ("Trail", "TR"), ("Parkway", "PW"),
    ):
        assert normalize_address(f"1 Test {full}") == (
            normalize_address(f"1 TEST {county}")
        )

import geopandas as gpd
import pytest
from shapely.geometry import box

from src.core import municipality_verifier


@pytest.fixture
def synthetic_boundaries():
    return gpd.GeoDataFrame(
        {
            "REPORTING_MUNICIPALITY": [
                "West Chester",
                "West Goshen",
                "Honey Brook",
                "Honey Brook",
                "Coatesville",
            ]
        },
        geometry=[
            box(-75.0, 39.9, -74.9, 40.0),
            box(-74.9, 39.9, -74.8, 40.0),
            box(-75.2, 40.0, -75.1, 40.1),
            box(-75.4, 40.0, -75.3, 40.1),
            box(-75.6, 39.9, -75.5, 40.0),
        ],
        crs="EPSG:4326",
    )


@pytest.fixture
def mock_verifier(monkeypatch, synthetic_boundaries):
    monkeypatch.setattr(
        municipality_verifier,
        "load_municipality_boundaries",
        lambda: synthetic_boundaries,
    )

    monkeypatch.setattr(
        municipality_verifier,
        "load_config",
        lambda: {
            "reporting": {
                "approved_municipalities": [
                    "West Chester",
                    "West Goshen",
                ]
            }
        },
    )


def test_normalize_municipality_names():
    assert municipality_verifier.normalize_municipality_name(
        "West Chester Borough"
    ) == "West Chester"

    assert municipality_verifier.normalize_municipality_name(
        "West Goshen Township"
    ) == "West Goshen"

    assert municipality_verifier.normalize_municipality_name(
        "City of Coatesville"
    ) == "Coatesville"


def test_verified_coordinate_match(mock_verifier):
    result = municipality_verifier.verify_coordinates(39.95, -74.95)

    assert result == {
        "municipality": "West Chester",
        "status": "VERIFIED BY COORDINATES",
    }


def test_second_municipality_match(mock_verifier):
    result = municipality_verifier.verify_coordinates(39.95, -74.85)

    assert result["municipality"] == "West Goshen"
    assert result["status"] == "VERIFIED BY COORDINATES"


def test_same_municipality_multiple_features_is_not_ambiguous(
    mock_verifier,
):
    result = municipality_verifier.verify_coordinates(40.05, -75.15)

    assert result["municipality"] == "Honey Brook"
    assert result["status"] == "OUTSIDE APPROVED SERVICE AREA"


def test_missing_coordinates():
    result = municipality_verifier.verify_coordinates(None, None)

    assert result["municipality"] is None
    assert result["status"] == "MISSING COORDINATES"


@pytest.mark.parametrize(
    "latitude,longitude",
    [
        ("not-a-number", -75.0),
        (91, -75.0),
        (40.0, 181),
        (0, 0),
    ],
)
def test_invalid_coordinates(latitude, longitude):
    result = municipality_verifier.verify_coordinates(
        latitude, longitude
    )

    assert result["municipality"] is None
    assert result["status"] == "INVALID COORDINATES"


def test_outside_chester_county(mock_verifier):
    result = municipality_verifier.verify_coordinates(39.0, -75.0)

    assert result["municipality"] is None
    assert result["status"] == "OUTSIDE AVAILABLE COUNTY BOUNDARIES"


def test_boundary_between_two_municipalities_is_ambiguous(
    mock_verifier,
):
    result = municipality_verifier.verify_coordinates(39.95, -74.9)

    assert result["municipality"] is None
    assert result["status"] == "AMBIGUOUS BOUNDARY MATCH"


def test_preloaded_boundaries_are_reused(monkeypatch):
    import geopandas as gpd
    from shapely.geometry import Polygon

    boundaries = gpd.GeoDataFrame(
        {
            "REPORTING_MUNICIPALITY": ["West Goshen"],
        },
        geometry=[
            Polygon([
                (-75.7, 39.9),
                (-75.6, 39.9),
                (-75.6, 40.0),
                (-75.7, 40.0),
            ])
        ],
        crs="EPSG:4326",
    )

    def unexpected_reload():
        raise AssertionError("Boundaries should not be reloaded")

    monkeypatch.setattr(
        "src.core.municipality_verifier.load_municipality_boundaries",
        unexpected_reload,
    )

    result = __import__('src.core.municipality_verifier', fromlist=['verify_coordinates']).verify_coordinates(
        39.95,
        -75.65,
        boundaries=boundaries,
    )

    assert result["municipality"] == "West Goshen"
    assert result["status"] == "VERIFIED BY COORDINATES"



import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Polygon, Point

from src.core import geographic_verification


@pytest.fixture
def mock_gis(monkeypatch):
    boundaries = gpd.GeoDataFrame(
        {"REPORTING_MUNICIPALITY": ["West Goshen"]},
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

    addresses = gpd.GeoDataFrame(
        {
            "FULL_ADDRESS": ["123 MAIN ST"],
            "NORMALIZED_ADDRESS": ["123 MAIN ST"],
            "REPORTING_MUNICIPALITY": ["West Goshen"],
        },
        geometry=[Point(-75.65, 39.95)],
        crs="EPSG:4326",
    )

    monkeypatch.setattr(
        geographic_verification,
        "load_municipality_boundaries",
        lambda: boundaries,
    )
    monkeypatch.setattr(
        geographic_verification,
        "load_address_reference",
        lambda: addresses,
    )

    return boundaries, addresses


def make_call():
    return pd.DataFrame([{
        "Active Alert Match": "MATCHED",
        "Active Alert Address": "123 Main Street",
        "Active Alert Latitude": "39.95",
        "Active Alert Longitude": "-75.65",
    }])


def test_matching_address_and_coordinates_are_verified(mock_gis):
    result = geographic_verification.verify_call_geography(make_call())

    assert result.iloc[0]["Verified Municipality"] == "West Goshen"
    assert result.iloc[0]["Geographic Verification"] == "VERIFIED"


def test_address_coordinate_disagreement_requires_review(mock_gis):
    _, addresses = mock_gis
    addresses.loc[0, "REPORTING_MUNICIPALITY"] = "West Chester"

    result = geographic_verification.verify_call_geography(make_call())

    assert result.iloc[0]["Geographic Verification"] == (
        "ADDRESS COORDINATE DISCREPANCY - MANUAL REVIEW"
    )


def test_unmatched_active_alert_requires_review(mock_gis):
    call = make_call()
    call.loc[0, "Active Alert Match"] = "NO ACTIVE ALERT MATCH"

    result = geographic_verification.verify_call_geography(call)

    assert result.iloc[0]["Geographic Verification"] == (
        "MANUAL REVIEW - ACTIVE ALERT MATCH REQUIRED"
    )


def test_missing_address_requires_review(mock_gis):
    call = make_call()
    call.loc[0, "Active Alert Address"] = ""

    result = geographic_verification.verify_call_geography(call)

    assert result.iloc[0]["Geographic Verification"] == (
        "MANUAL REVIEW - ADDRESS VERIFICATION"
    )


def test_chadds_ford_requires_manual_review(mock_gis):
    boundaries, addresses = mock_gis

    boundaries.loc[0, "REPORTING_MUNICIPALITY"] = "Chadds Ford"
    addresses.loc[0, "REPORTING_MUNICIPALITY"] = "Chadds Ford"

    result = geographic_verification.verify_call_geography(make_call())

    assert result.iloc[0]["Geographic Verification"] == (
        "MANUAL MUNICIPALITY REVIEW"
    )


def test_original_active_alert_address_is_preserved(mock_gis):
    call = make_call()
    original = call.loc[0, "Active Alert Address"]

    result = geographic_verification.verify_call_geography(call)

    assert result.iloc[0]["Active Alert Address"] == original

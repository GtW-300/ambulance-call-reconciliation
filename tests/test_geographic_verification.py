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


def test_coordinates_win_when_the_address_disagrees(mock_gis):
    _, addresses = mock_gis
    addresses.loc[0, "REPORTING_MUNICIPALITY"] = "West Chester"

    result = geographic_verification.verify_call_geography(make_call())

    assert result.iloc[0]["Geographic Verification"] == "VERIFIED"
    assert result.iloc[0]["Verified Municipality"] == "West Goshen"
    assert "West Chester" in result.iloc[0]["Location Review Note"]


@pytest.mark.parametrize("match_status", [
    "MASTER RECORD",
    "MISSING F26 - MANUAL REVIEW",
    "DUPLICATE ACTIVE ALERT - MANUAL REVIEW",
])
def test_f26_status_does_not_affect_geography(mock_gis, match_status):
    call = make_call()
    call.loc[0, "Active Alert Match"] = match_status

    result = geographic_verification.verify_call_geography(call)

    assert result.iloc[0]["Geographic Verification"] == (
        "VERIFIED"
    )


def test_coordinates_are_enough_without_an_address(mock_gis):
    call = make_call()
    call.loc[0, "Active Alert Address"] = ""

    result = geographic_verification.verify_call_geography(call)

    assert result.iloc[0]["Geographic Verification"] == "VERIFIED"
    assert result.iloc[0]["Municipality Source"] == "Active Alert coordinates"
    assert result.iloc[0]["Location Review Note"] == ""


def test_chadds_ford_requires_manual_review(mock_gis):
    boundaries, addresses = mock_gis

    boundaries.loc[0, "REPORTING_MUNICIPALITY"] = "Chadds Ford"
    addresses.loc[0, "REPORTING_MUNICIPALITY"] = "Chadds Ford"

    result = geographic_verification.verify_call_geography(make_call())

    assert result.iloc[0]["Geographic Verification"] == (
        "MANUAL MUNICIPALITY REVIEW"
    )


def test_outside_statuses_are_kept_for_the_outside_sheet(mock_gis):
    boundaries, _ = mock_gis
    call = make_call()

    boundaries.loc[0, "REPORTING_MUNICIPALITY"] = "Unapproved Place"
    result = geographic_verification.verify_call_geography(call)
    assert result.iloc[0]["Geographic Verification"] == (
        "OUTSIDE APPROVED SERVICE AREA"
    )

    call.loc[0, "Active Alert Latitude"] = "41.0"
    result = geographic_verification.verify_call_geography(call)
    assert result.iloc[0]["Geographic Verification"] == (
        "OUTSIDE AVAILABLE COUNTY BOUNDARIES"
    )
    assert result.iloc[0]["Verified Municipality"] is None


@pytest.mark.parametrize("blank", ["", "  ", None, float("nan")])
def test_blank_coordinates_are_reported_as_missing(mock_gis, blank):
    call = make_call()
    call["Active Alert Latitude"] = pd.Series([blank], dtype=object)

    result = geographic_verification.verify_call_geography(call)

    assert result.iloc[0]["Coordinate Verification"] == "MISSING COORDINATES"
    assert result.iloc[0]["Verified Municipality"] == "West Goshen"
    assert result.iloc[0]["Municipality Source"] == "Active Alert address"
    assert result.iloc[0]["Location Review Note"]

    call.loc[0, "Active Alert Address"] = "unknown"
    result = geographic_verification.verify_call_geography(call)

    assert result.iloc[0]["Verified Municipality"] is None
    assert result.iloc[0]["Geographic Verification"] == (
        "MANUAL REVIEW - LOCATION UNKNOWN"
    )


@pytest.mark.parametrize("municipality", ["Chadds Ford", "Unapproved Place"])
def test_address_fallback_respects_municipality_rules(mock_gis, municipality):
    _, addresses = mock_gis
    addresses.loc[0, "REPORTING_MUNICIPALITY"] = municipality
    call = make_call()
    call.loc[0, "Active Alert Latitude"] = "0"
    call.loc[0, "Active Alert Longitude"] = "0"

    result = geographic_verification.verify_call_geography(call)

    assert result.iloc[0]["Geographic Verification"] != "VERIFIED"


def test_unconfirmed_call_near_a_line_is_counted_with_a_note(mock_gis):
    call = make_call()
    call.loc[0, "Active Alert Latitude"] = "39.90005"

    confirmed = geographic_verification.verify_call_geography(call)
    call.loc[0, "Active Alert Address"] = "unknown"
    unconfirmed = geographic_verification.verify_call_geography(call)

    assert confirmed.iloc[0]["Location Review Note"] == ""
    assert unconfirmed.iloc[0]["Geographic Verification"] == "VERIFIED"
    assert "municipal line" in unconfirmed.iloc[0]["Location Review Note"]


def test_original_active_alert_address_is_preserved(mock_gis):
    call = make_call()
    original = call.loc[0, "Active Alert Address"]

    result = geographic_verification.verify_call_geography(call)

    assert result.iloc[0]["Active Alert Address"] == original


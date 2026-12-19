import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Polygon, Point

from src.core import pipeline


@pytest.fixture
def mock_gis():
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

    return boundaries, addresses


@pytest.fixture
def source_data():
    call_log = pd.DataFrame([{
        "Incident Number": "1001",
        "Incident Location": "123 Main Street",
        "Dispatch Date": "2026-01-15",
    }])

    active_alert = pd.DataFrame([{
        "cad_code": "1001",
        "address": "123 Main Street",
        "city": "West Chester",
        "state": "PA",
        "lat": "39.95",
        "lon": "-75.65",
    }])

    ops_report = pd.DataFrame([{
        "EMS Response Number - eResponse.04": "1001",
        "Covering Other EMS Agency": "",
    }])

    return call_log, active_alert, ops_report


def test_pipeline_reconciles_and_verifies_geography(
    mock_gis,
    source_data,
):
    boundaries, addresses = mock_gis
    call_log, active_alert, ops_report = source_data

    result = pipeline.process_ambulance_records(
        call_log,
        active_alert,
        ops_report,
        boundaries=boundaries,
        address_reference=addresses,
    )

    calls = result["reconciled_calls"]

    assert len(calls) == 1
    assert calls.iloc[0]["Fnumber"] == "1001"
    assert calls.iloc[0]["Active Alert Match"] == "MATCHED"
    assert calls.iloc[0]["Ops Report Match"] == "MATCHED"
    assert calls.iloc[0]["Verified Municipality"] == "West Goshen"
    assert calls.iloc[0]["Geographic Verification"] == "VERIFIED"


def test_pipeline_preserves_unmatched_call(
    mock_gis,
    source_data,
):
    boundaries, addresses = mock_gis
    call_log, active_alert, ops_report = source_data

    call_log.loc[0, "Incident Number"] = "9999"

    result = pipeline.process_ambulance_records(
        call_log,
        active_alert,
        ops_report,
        boundaries=boundaries,
        address_reference=addresses,
    )

    calls = result["reconciled_calls"]

    assert len(calls) == 1
    assert calls.iloc[0]["Fnumber"] == "9999"
    assert calls.iloc[0]["Active Alert Match"] == "NO ACTIVE ALERT MATCH"
    assert calls.iloc[0]["Geographic Verification"] == (
        "MANUAL REVIEW - ACTIVE ALERT MATCH REQUIRED"
    )


def test_pipeline_preserves_duplicate_call_rows(
    mock_gis,
    source_data,
):
    boundaries, addresses = mock_gis
    call_log, active_alert, ops_report = source_data

    call_log = pd.concat([call_log, call_log], ignore_index=True)

    result = pipeline.process_ambulance_records(
        call_log,
        active_alert,
        ops_report,
        boundaries=boundaries,
        address_reference=addresses,
    )

    calls = result["reconciled_calls"]

    assert len(calls) == 2
    assert calls["Call Log Duplicate"].all()
def test_pipeline_does_not_override_ops_fnumber_mismatch(
    mock_gis,
    source_data,
):
    boundaries, addresses = mock_gis
    call_log, active_alert, ops_report = source_data

    ops_report.loc[0, "EMS Response Number - eResponse.04"] = "9999"
    ops_report.loc[0, "Covering Other EMS Agency"] = "Example EMS"

    result = pipeline.process_ambulance_records(
        call_log,
        active_alert,
        ops_report,
        boundaries=boundaries,
        address_reference=addresses,
    )

    call = result["reconciled_calls"].iloc[0]

    assert call["Active Alert Match"] == "MATCHED"
    assert call["Ops Report Match"] == "UNKNOWN - MANUAL REVIEW"
    assert call["Covering Agency"] == ""
    assert call["Geographic Verification"] == "VERIFIED"

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, Polygon

from src.core import pipeline


def make_gis():
    boundaries = gpd.GeoDataFrame(
        {
            "REPORTING_MUNICIPALITY": ["West Goshen"],
        },
        geometry=[
            Polygon([
                (-75.70, 39.90),
                (-75.60, 39.90),
                (-75.60, 40.00),
                (-75.70, 40.00),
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


def make_sources():
    call_log = pd.DataFrame([
        {
            "Incident Number": "9999",
            "Incident Location": "WRONG CALL LOG ADDRESS",
            "Dispatch Date": "2025-01-01",
        }
    ])

    active_alert = pd.DataFrame([
        {
            "cad_code": "1001",
            "address": "123 Main Street",
            "city": "West Chester",
            "state": "PA",
            "lat": "39.95",
            "lon": "-75.65",
            "received": "2026-01-15 10:30:00",
        }
    ])

    ops_report = pd.DataFrame([
        {
            "EMS Response Number - eResponse.04": "1001",
            "Covering Other EMS Agency": "",
            "Unit Notified by Dispatch Date/Time - eTimes.03":
                "2026-01-15 10:25:00",
        }
    ])

    return call_log, active_alert, ops_report


def run_pipeline(call_log, active_alert, ops_report):
    boundaries, addresses = make_gis()

    return pipeline.process_ambulance_records(
        call_log,
        active_alert,
        ops_report,
        boundaries=boundaries,
        address_reference=addresses,
    )


def test_pipeline_uses_active_alert_as_master():
    call_log, active_alert, ops_report = make_sources()

    result = run_pipeline(call_log, active_alert, ops_report)
    calls = result["reconciled_calls"]

    assert len(calls) == 1
    assert calls.iloc[0]["Fnumber"] == "1001"
    assert calls.iloc[0]["Active Alert Match"] == "MASTER RECORD"
    assert calls.iloc[0]["Ops Report Match"] == "MATCHED"
    assert calls.iloc[0]["Active Alert Address"] == "123 Main Street"
    assert calls.iloc[0]["Verified Municipality"] == "West Goshen"
    assert calls.iloc[0]["Geographic Verification"] == "VERIFIED"


def test_call_log_changes_do_not_change_master_records():
    call_log, active_alert, ops_report = make_sources()

    first = run_pipeline(call_log, active_alert, ops_report)
    call_log["Incident Number"] = "8888"
    call_log["Incident Location"] = "DIFFERENT ADDRESS"
    call_log["Dispatch Date"] = "2030-12-31"

    second = run_pipeline(call_log, active_alert, ops_report)

    first_call = first["reconciled_calls"].iloc[0]
    second_call = second["reconciled_calls"].iloc[0]

    assert first_call["Fnumber"] == second_call["Fnumber"] == "1001"
    assert (
        first_call["Active Alert Address"]
        == second_call["Active Alert Address"]
        == "123 Main Street"
    )
    assert first_call["Dispatch Date"] == second_call["Dispatch Date"]


def test_duplicate_call_log_rows_do_not_duplicate_master_records():
    call_log, active_alert, ops_report = make_sources()
    call_log = pd.concat([call_log, call_log], ignore_index=True)

    result = run_pipeline(call_log, active_alert, ops_report)

    assert len(result["reconciled_calls"]) == 1


def test_ops_f26_mismatch_does_not_override_active_alert():
    call_log, active_alert, ops_report = make_sources()

    ops_report.loc[
        0, "EMS Response Number - eResponse.04"
    ] = "9999"
    ops_report.loc[
        0, "Covering Other EMS Agency"
    ] = "Example EMS"

    result = run_pipeline(call_log, active_alert, ops_report)
    call = result["reconciled_calls"].iloc[0]

    assert call["Fnumber"] == "1001"
    assert call["Ops Report Match"] == "UNKNOWN - MANUAL REVIEW"
    assert call["Covering Agency"] == ""
    assert call["Geographic Verification"] == "VERIFIED"


def test_active_alert_duplicate_does_not_block_geographic_check():
    call_log, active_alert, ops_report = make_sources()

    active_alert = pd.concat(
        [active_alert, active_alert],
        ignore_index=True,
    )

    result = run_pipeline(call_log, active_alert, ops_report)
    calls = result["reconciled_calls"]

    assert len(calls) == 2
    assert calls["Active Alert Duplicate"].all()
    assert (calls["Geographic Verification"] == "VERIFIED").all()


def test_active_alert_f26_is_not_replaced_by_call_log_number():
    call_log, active_alert, ops_report = make_sources()

    call_log.loc[0, "Incident Number"] = "7777"

    result = run_pipeline(call_log, active_alert, ops_report)

    assert result["reconciled_calls"].iloc[0]["Fnumber"] == "1001"

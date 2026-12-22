
import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point, Polygon

from src.core.application_service import (
    calculate_source_hash,
    process_import,
)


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
def source_data(tmp_path):
    call_log = pd.DataFrame([{
        "Incident Number": "1001",
        "Incident Location": "123 Main Street",
        "Dispatch Date": "2026-01-15",
    }])

    active_alert = pd.DataFrame([{
        "cad_code": "1001",
        "received": "2026-01-15 10:30:00",
        "address": "123 Main Street",
        "city": "West Chester",
        "state": "PA",
        "lat": "39.95",
        "lon": "-75.65",
    }])

    ops_report = pd.DataFrame([{
        "EMS Response Number - eResponse.04": "1001",
        "Unit Notified by Dispatch Date/Time - eTimes.03": "2026-01-15 10:25:00",
        "Covering Other EMS Agency": "",
    }])

    source_files = {}

    for role in ("call_log", "active_alert", "ops_report"):
        path = tmp_path / f"{role}.csv"
        path.write_text(
            f"synthetic test file for {role}",
            encoding="utf-8",
        )
        source_files[role] = path

    return call_log, active_alert, ops_report, source_files


def test_source_hash_changes_when_file_changes(tmp_path):
    source_files = {}

    for role in ("call_log", "active_alert", "ops_report"):
        path = tmp_path / f"{role}.csv"
        path.write_text(f"original {role}", encoding="utf-8")
        source_files[role] = path

    original_hash = calculate_source_hash(source_files)

    source_files["ops_report"].write_text(
        "corrected ops report",
        encoding="utf-8",
    )

    corrected_hash = calculate_source_hash(source_files)

    assert original_hash != corrected_hash


def test_process_import_generates_report_and_saves_history(
    tmp_path,
    mock_gis,
    source_data,
):
    boundaries, addresses = mock_gis
    call_log, active_alert, ops_report, source_files = source_data

    database = tmp_path / "history.db"
    output = tmp_path / "report.xlsx"

    result = process_import(
        call_log=call_log,
        active_alert=active_alert,
        ops_report=ops_report,
        source_files=source_files,
        output_path=output,
        database_path=database,
        boundaries=boundaries,
        address_reference=addresses,
    )

    assert output.exists()
    assert result["batch_id"] == 1
    assert len(result["reconciled_calls"]) == 1
    assert result["reconciled_calls"].iloc[0][
        "Geographic Verification"
    ] == "VERIFIED"

    assert result["summary"].iloc[0]["Monthly Calls"] == 1
    assert "exception_records" in result
    assert result["exception_records"].empty

    from src.database.history import get_historical_calls

    history = get_historical_calls(database)

    assert len(history) == 1
    assert history.iloc[0]["Fnumber"] == "1001"


def test_duplicate_import_is_rejected_before_report_overwrite(
    tmp_path,
    mock_gis,
    source_data,
):
    boundaries, addresses = mock_gis
    call_log, active_alert, ops_report, source_files = source_data

    database = tmp_path / "history.db"
    output = tmp_path / "report.xlsx"

    process_import(
        call_log=call_log,
        active_alert=active_alert,
        ops_report=ops_report,
        source_files=source_files,
        output_path=output,
        database_path=database,
        boundaries=boundaries,
        address_reference=addresses,
    )

    # Put a marker in the report path to detect accidental overwriting.
    output.write_text("existing report must be preserved", encoding="utf-8")

    with pytest.raises(ValueError, match="already been imported"):
        process_import(
            call_log=call_log,
            active_alert=active_alert,
            ops_report=ops_report,
            source_files=source_files,
            output_path=output,
            database_path=database,
            boundaries=boundaries,
            address_reference=addresses,
        )

    assert output.read_text(encoding="utf-8") == (
        "existing report must be preserved"
    )


def test_process_import_rejects_missing_source_file(
    tmp_path,
    source_data,
):
    _, _, _, source_files = source_data

    source_files["ops_report"] = tmp_path / "missing.csv"

    with pytest.raises(FileNotFoundError):
        calculate_source_hash(source_files)



def test_date_recovery_requires_approval_handler(
    tmp_path,
    mock_gis,
    source_data,
):
    boundaries, addresses = mock_gis
    call_log, active_alert, ops_report, source_files = source_data
    active_alert = active_alert.copy()
    active_alert.loc[0, "received"] = "unknown date"
    ops_report = ops_report.copy()
    ops_report.loc[0, "Unit Notified by Dispatch Date/Time - eTimes.03"] = ""

    with pytest.raises(ValueError, match="require review"):
        process_import(
            call_log=call_log,
            active_alert=active_alert,
            ops_report=ops_report,
            source_files=source_files,
            output_path=tmp_path / "report.xlsx",
            database_path=tmp_path / "history.db",
            boundaries=boundaries,
            address_reference=addresses,
        )


def test_date_recovery_cancellation_stops_import(
    tmp_path,
    mock_gis,
    source_data,
):
    from src.core.application_service import DateReviewCancelled

    boundaries, addresses = mock_gis
    call_log, active_alert, ops_report, source_files = source_data
    active_alert = active_alert.copy()
    active_alert.loc[0, "received"] = "unknown date"
    ops_report = ops_report.copy()
    ops_report.loc[0, "Unit Notified by Dispatch Date/Time - eTimes.03"] = ""

    with pytest.raises(DateReviewCancelled):
        process_import(
            call_log=call_log,
            active_alert=active_alert,
            ops_report=ops_report,
            source_files=source_files,
            output_path=tmp_path / "report.xlsx",
            database_path=tmp_path / "history.db",
            boundaries=boundaries,
            address_reference=addresses,
            date_review_callback=lambda records: None,
        )

    assert not (tmp_path / "report.xlsx").exists()


def test_date_recovery_approved_value_is_used(
    tmp_path,
    mock_gis,
    source_data,
):
    from src.database.history import get_historical_calls

    boundaries, addresses = mock_gis
    call_log, active_alert, ops_report, source_files = source_data
    active_alert = active_alert.copy()
    active_alert.loc[0, "received"] = "unknown date"
    ops_report = ops_report.copy()
    ops_report.loc[0, "Unit Notified by Dispatch Date/Time - eTimes.03"] = ""

    result = process_import(
        call_log=call_log,
        active_alert=active_alert,
        ops_report=ops_report,
        source_files=source_files,
        output_path=tmp_path / "report.xlsx",
        database_path=tmp_path / "history.db",
        boundaries=boundaries,
        address_reference=addresses,
        date_review_callback=lambda records: {
            2: "2026-01-15"
        },
    )

    assert result["reconciled_calls"].iloc[0]["Dispatch Date"] == "2026-01-15"
    assert (
        result["reconciled_calls"].iloc[0]["Original Active Alert Received"]
        == "unknown date"
    )
    assert (
        result["reconciled_calls"].iloc[0]["Dispatch Date Source"]
        == "MANUAL REVIEW APPROVAL"
    )
    assert (
        result["reconciled_calls"].iloc[0]["Date Recovery Status"]
        == "MANUALLY CORRECTED"
    )
    assert (
        result["reconciled_calls"].iloc[0]["Date Recovery Status"]
        == "MANUALLY CORRECTED"
    )

    history = get_historical_calls(tmp_path / "history.db")
    assert history.iloc[0]["Dispatch Date"] == "2026-01-15"
    assert history.iloc[0]["Original Dispatch Date"] == "unknown date"


def test_overlapping_import_is_not_counted_twice(
    tmp_path, mock_gis, source_data
):
    boundaries, addresses = mock_gis
    call_log, active_alert, ops_report, source_files = source_data
    two_patients = pd.concat([ops_report] * 2, ignore_index=True)
    results = []

    for ops in (ops_report, two_patients):
        source_files["ops_report"].write_text(str(len(ops)), encoding="utf-8")
        results.append(process_import(
            call_log=call_log,
            active_alert=active_alert,
            ops_report=ops,
            source_files=source_files,
            output_path=tmp_path / "report.xlsx",
            database_path=tmp_path / "history.db",
            boundaries=boundaries,
            address_reference=addresses,
        ))

    assert [r["replaced_count"] for r in results] == [0, 1]
    # The newer import has two patients, and the older copy no longer counts.
    assert [r["summary"]["YTD Calls"].iloc[-1] for r in results] == [1, 2]


@pytest.mark.parametrize("decision", [{2: "West Goshen"}, {}, None])
def test_location_review_controls_the_total(
    tmp_path, mock_gis, source_data, monkeypatch, decision
):
    from src.core.application_service import DateReviewCancelled

    monkeypatch.setattr(
        "src.core.ollama_assistant.load_ai_settings",
        lambda: {"enabled": False},
    )
    boundaries, addresses = mock_gis
    call_log, active_alert, ops_report, source_files = source_data
    active_alert = active_alert.assign(lat="", lon="", address="123 Mian St")

    def run():
        return process_import(
            call_log=call_log,
            active_alert=active_alert,
            ops_report=ops_report,
            source_files=source_files,
            output_path=tmp_path / "report.xlsx",
            database_path=tmp_path / "history.db",
            boundaries=boundaries,
            address_reference=addresses,
            location_review_callback=lambda records: decision,
        )

    if decision is None:
        with pytest.raises(DateReviewCancelled):
            run()
        assert not (tmp_path / "report.xlsx").exists()
    else:
        assert run()["summary"]["Monthly Calls"].sum() == len(decision)

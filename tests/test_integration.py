"""Workbook files through to report and history, using synthetic data only."""

import geopandas as gpd
import pandas as pd
import pytest
from openpyxl import load_workbook
from shapely.geometry import Point, box

from src.core.application_service import process_import
from src.database.history import get_historical_calls
from src.processors.active_alert_processor import load_active_alert
from src.processors.call_log_processor import load_call_log
from src.processors.ops_report_processor import load_ops_report

OPS_F26 = "EMS Response Number - eResponse.04"
OPS_DATE = "Unit Notified by Dispatch Date/Time - eTimes.03"
OPS_AGENCY = "Covering Other EMS Agency"
INSIDE = ("39.95", "-75.65")
OUTSIDE = ("41.00", "-75.65")

# cad_code, received, coordinates. The first entry is worksheet row 2.
ALERTS = [
    ("00101", "10/01/2026 01:26:29 EDT", INSIDE),
    ("00102", "11/01/2026 01:26:29 EST", INSIDE),
    ("00103", "", INSIDE),
    ("", "10/02/2026 08:00:00 EDT", INSIDE),
    ("00104", "10/03/2026 08:00:00 EDT", INSIDE),
    ("00104", "bad date", INSIDE),
    ("00105", "10/04/2026 08:00:00 EDT", INSIDE),
    ("", "", INSIDE),
    ("00106", "10/05/2026 08:00:00 EDT", OUTSIDE),
]
OPS = [
    ("00101", "2026-09-30 23:59:00", "Example EMS"),
    ("00103", "2026-10-06 09:00:00", ""),
    ("00104", "2026-10-07 09:00:00", "Not Attached EMS"),
    ("00105", "2026-10-04 08:00:00", "Agency A"),
    ("00105", "2026-10-04 08:00:00", "Agency B"),
    ("101", "2026-10-08 09:00:00", "Ops Only EMS"),
]


def import_files(folder, review, call_log_number="00101"):
    folder.mkdir()
    files = {
        "call_log": folder / "calls.xlsx",
        "active_alert": folder / "alerts.xlsx",
        "ops_report": folder / "ops.csv",
    }
    pd.DataFrame([{
        "Incident Number": call_log_number,
        "Incident Location": "WRONG ADDRESS",
        "Dispatch Date": "1999-01-01",
    }]).to_excel(files["call_log"], sheet_name="Responses", index=False)
    pd.DataFrame([{
        "cad_code": f26, "received": received, "address": "123 Main Street",
        "city": "West Chester", "state": "PA", "lat": lat, "lon": lon,
    } for f26, received, (lat, lon) in ALERTS]).to_excel(
        files["active_alert"], sheet_name="Worksheet", index=False
    )
    pd.DataFrame(OPS, columns=[OPS_F26, OPS_DATE, OPS_AGENCY]).to_csv(
        files["ops_report"], index=False
    )

    return process_import(
        call_log=load_call_log(files["call_log"]),
        active_alert=load_active_alert(files["active_alert"]),
        ops_report=load_ops_report(files["ops_report"]),
        source_files=files,
        output_path=folder / "report.xlsx",
        database_path=folder / "history.db",
        boundaries=gpd.GeoDataFrame(
            {"REPORTING_MUNICIPALITY": ["West Goshen"]},
            geometry=[box(-75.7, 39.9, -75.6, 40.0)], crs="EPSG:4326",
        ),
        address_reference=gpd.GeoDataFrame({
            "FULL_ADDRESS": ["123 MAIN ST"],
            "NORMALIZED_ADDRESS": ["123 MAIN ST"],
            "REPORTING_MUNICIPALITY": ["West Goshen"],
        }, geometry=[Point(-75.65, 39.95)], crs="EPSG:4326"),
        date_review_callback=review,
    )


@pytest.fixture
def imported(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "src.core.date_recovery.load_ai_settings", lambda: {"enabled": False}
    )
    seen = []

    def review(records):
        seen.append(records)
        return {7: "2026-10-09"}  # Row 9 is deliberately left unresolved.

    result = import_files(tmp_path / "import", review)
    return result, seen[0], tmp_path / "import"


def test_only_unusable_dates_reach_review_with_their_own_rows(imported):
    _, review, _ = imported

    assert review["Source Row"].tolist() == [7, 9]
    assert review["Original Date"].tolist() == ["bad date", ""]


def test_dates_sources_and_rows(imported):
    calls = imported[0]["reconciled_calls"].set_index("Source Row")

    assert calls.index.tolist() == list(range(2, 11))
    assert calls["Fnumber"].tolist() == [alert[0] for alert in ALERTS]
    assert calls["Dispatch Date"].tolist() == [
        "2026-10-01", "2026-11-01", "2026-10-06", "2026-10-02", "2026-10-03",
        "2026-10-09", "2026-10-04", "", "2026-10-05",
    ]
    assert calls.loc[2, "Dispatch Date Source"] == "Active Alert received"
    assert calls.loc[4, "Dispatch Date Source"] == "Ops Report eTimes.03"
    assert calls.loc[7, "Dispatch Date Source"] == "MANUAL REVIEW APPROVAL"
    assert calls.loc[9, "Dispatch Date Source"] == "Date review required"
    # The other row sharing F26 00104 keeps its own date.
    assert calls.loc[6, "Date Recovery Status"] == "SOURCE DATE AVAILABLE"
    assert calls.loc[2, "Covering Agency"] == "Example EMS"
    assert calls.loc[[6, 7, 8], "Covering Agency"].eq("").all()


def test_official_totals_exclude_pending_and_unverified(imported):
    summary = imported[0]["summary"]

    # Nine rows, less one with no date and one outside the county,
    # plus the second patient on F26 00105.
    assert summary["Monthly Calls"].sum() == 8


def test_report_shows_every_record_and_exception(imported):
    result, _, folder = imported
    sheets = pd.read_excel(
        folder / "report.xlsx", sheet_name=None, dtype=str,
        keep_default_na=False,
    )

    master = sheets["All Active Alert Records"]
    assert master["Source Row"].tolist() == [str(n) for n in range(2, 11)]
    assert master["Original Active Alert Received"].tolist() == [
        alert[1] for alert in ALERTS
    ]
    assert master["Dispatch Date"].tolist() == (
        result["reconciled_calls"]["Dispatch Date"].tolist()
    )
    assert sheets["Outside Service Area"]["Fnumber"].tolist() == ["00106"]

    exceptions = sheets["Exceptions"]

    def rows(kind):
        return exceptions[exceptions["Exception Type"] == kind]

    assert rows("DATE REVIEW REQUIRED")["Source Row"].tolist() == ["9"]
    assert rows("MISSING ACTIVE ALERT F26")["Source Row"].tolist() == ["5", "9"]
    assert len(rows("DUPLICATE ACTIVE ALERT SOURCE ROW")) == 2
    assert len(rows("DUPLICATE OPS REPORT SOURCE ROW")) == 2
    unmatched = rows("UNMATCHED OPS REPORT RECORD")
    assert unmatched["Fnumber"].tolist() == ["101"]
    assert unmatched["Covering Agency"].tolist() == ["Ops Only EMS"]


def test_history_round_trip_is_complete(imported):
    result, _, folder = imported
    calls = result["reconciled_calls"]
    history = get_historical_calls(folder / "history.db")
    history = history.sort_values("Source Row").reset_index(drop=True)

    assert set(calls.columns) <= set(history.columns)
    for column in calls.columns:
        saved = history[column].astype(object).where(history[column].notna())
        expected = calls[column].astype(object).where(calls[column].notna())
        assert saved.tolist() == expected.tolist() or (
            saved.fillna("").tolist() == expected.fillna("").tolist()
        ), column


def test_call_log_content_does_not_change_results(imported, tmp_path):
    other = import_files(
        tmp_path / "other", lambda records: {7: "2026-10-09"}, "99999"
    )

    pd.testing.assert_frame_equal(
        imported[0]["reconciled_calls"], other["reconciled_calls"]
    )
    pd.testing.assert_frame_equal(imported[0]["summary"], other["summary"])


def test_invalid_reviewed_date_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "src.core.date_recovery.load_ai_settings", lambda: {"enabled": False}
    )

    with pytest.raises(ValueError, match="row 7"):
        import_files(tmp_path / "bad", lambda records: {7: "10/09/2026"})

    assert not (tmp_path / "bad" / "report.xlsx").exists()


def test_blank_interior_worksheet_rows_do_not_shift_source_rows(tmp_path):
    path = tmp_path / "alerts.xlsx"
    pd.DataFrame([{
        "cad_code": "00101", "received": "10/01/2026 01:26:29 EDT",
        "address": "A", "city": "", "state": "", "lat": "", "lon": "",
    }]).to_excel(path, sheet_name="Worksheet", index=False)
    workbook = load_workbook(path)
    workbook["Worksheet"]["A4"] = "00102"
    workbook.save(path)

    assert load_active_alert(path)["cad_code"].tolist() == ["00101", "", "00102"]

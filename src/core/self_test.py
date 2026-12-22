"""Check a packaged build end to end using synthetic data only."""

import json
import tempfile
import traceback
from pathlib import Path

import pandas as pd


def _check_import(folder: Path) -> str:
    from src.core.application_service import process_import
    from src.database.history import get_historical_calls
    from src.processors.active_alert_processor import load_active_alert
    from src.processors.call_log_processor import load_call_log
    from src.processors.ops_report_processor import load_ops_report

    files = {
        "call_log": folder / "calls.xlsx",
        "active_alert": folder / "alerts.xlsx",
        "ops_report": folder / "ops.csv",
    }
    pd.DataFrame([{
        "Incident Number": "T1", "Incident Location": "TEST",
        "Dispatch Date": "2026-10-01",
    }]).to_excel(files["call_log"], sheet_name="Responses", index=False)
    pd.DataFrame([{
        "cad_code": "T1", "received": "10/01/2026 01:26:29 EDT",
        "address": "1 TEST ONLY ST", "city": "TEST", "state": "PA",
        "lat": "39.9607", "lon": "-75.6055",
    }]).to_excel(files["active_alert"], sheet_name="Worksheet", index=False)
    pd.DataFrame([{
        "EMS Response Number - eResponse.04": "T1",
        "Unit Notified by Dispatch Date/Time - eTimes.03": "",
        "Covering Other EMS Agency": "",
    }]).to_csv(files["ops_report"], index=False)

    result = process_import(
        call_log=load_call_log(files["call_log"]),
        active_alert=load_active_alert(files["active_alert"]),
        ops_report=load_ops_report(files["ops_report"]),
        source_files=files,
        output_path=folder / "report.xlsx",
        database_path=folder / "history.db",
    )
    call = result["reconciled_calls"].iloc[0]

    assert call["Dispatch Date"] == "2026-10-01"
    assert call["Coordinate Verification"] == "VERIFIED BY COORDINATES"
    assert result["report_path"].exists()
    assert len(get_historical_calls(folder / "history.db")) == 1

    return f"municipality {call['Verified Municipality']}"


def _check_ai() -> str:
    from src.core.date_recovery import analyze_dispatch_dates
    from src.core.ollama_runtime import find_ai_problem, stop_bundled_ollama

    try:
        problem = find_ai_problem()
        assert problem is None, problem

        review = analyze_dispatch_dates(
            pd.DataFrame({"Dispatch Date": ["Oct 1st 2026 1:26am"]})
        )["review_records"]
        suggestion = review.iloc[0]["AI Suggested Date"]
        assert suggestion == "2026-10-01", f"suggested {suggestion!r}"
    finally:
        stop_bundled_ollama()

    return "suggestion correct"


def _check_window(folder: Path) -> str:
    from src.ui.main_window import REVIEW_PAGE, AmbulanceReconciliationApp

    app = AmbulanceReconciliationApp(folder / "history.db")
    app.withdraw()
    app.show_page(REVIEW_PAGE)
    app.update()
    app.destroy()

    return "window built"


def run_self_test(output_path) -> int:
    """Write the outcome of each check as JSON and return an exit code."""
    results = {}

    with tempfile.TemporaryDirectory() as folder:
        for name, check in (
            ("import", lambda: _check_import(Path(folder))),
            ("window", lambda: _check_window(Path(folder))),
            ("ai", _check_ai),
        ):
            try:
                results[name] = {"passed": True, "detail": check()}
            except Exception:
                results[name] = {
                    "passed": False, "detail": traceback.format_exc()
                }

    Path(output_path).write_text(json.dumps(results, indent=2), "utf-8")

    return 0 if all(item["passed"] for item in results.values()) else 1

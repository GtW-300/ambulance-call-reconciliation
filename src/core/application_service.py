
import hashlib
from pathlib import Path

import geopandas as gpd
import pandas as pd

from src.core.pipeline import process_ambulance_records
from src.database.history import (
    get_historical_calls,
    save_import,
    has_imported_source,
)
from src.reports.report_generator import (
    generate_municipality_summary,
    generate_exception_summary,
    generate_exception_records,
)
from src.reports.excel_report import generate_excel_report


REQUIRED_SOURCE_FILES = {
    "call_log",
    "active_alert",
    "ops_report",
}


def calculate_source_hash(source_files: dict[str, str | Path]) -> str:
    """Calculate one SHA-256 fingerprint for the three uploaded files."""

    if set(source_files) != REQUIRED_SOURCE_FILES:
        raise ValueError(
            "Provide exactly these source files: "
            "call_log, active_alert, ops_report."
        )

    digest = hashlib.sha256()

    for role in sorted(REQUIRED_SOURCE_FILES):
        path = Path(source_files[role])

        if not path.is_file():
            raise FileNotFoundError(
                f"Source file not found for {role}: {path}"
            )

        digest.update(role.encode("utf-8"))
        digest.update(b"\0")

        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)

        digest.update(b"\0")

    return digest.hexdigest()


def process_import(
    call_log: pd.DataFrame,
    active_alert: pd.DataFrame,
    ops_report: pd.DataFrame,
    source_files: dict[str, str | Path],
    output_path: str | Path,
    database_path: str | Path | None = None,
    boundaries: gpd.GeoDataFrame | None = None,
    address_reference: gpd.GeoDataFrame | None = None,
) -> dict:
    """
    Process one three-file import and generate its historical report.

    Duplicate imports are rejected before processing or report creation.
    The report is generated before the current calls are saved.
    """

    source_hash = calculate_source_hash(source_files)

    if has_imported_source(source_hash, database_path):
        raise ValueError(
            "These three source files have already been imported. "
            "No new report was generated."
        )

    results = process_ambulance_records(
        call_log=call_log,
        active_alert=active_alert,
        ops_report=ops_report,
        boundaries=boundaries,
        address_reference=address_reference,
    )

    calls = results["reconciled_calls"]

    if calls.empty:
        raise ValueError("The reconciliation produced no call records.")

    historical_calls = get_historical_calls(database_path)

    summary = generate_municipality_summary(
        calls=calls,
        historical_calls=historical_calls,
    )

    exceptions = generate_exception_summary(calls)
    exception_records = generate_exception_records(calls, results)

    report_path = generate_excel_report(
        calls=calls,
        summary=summary,
        exceptions=exceptions,
        output_path=output_path,
        exception_records=exception_records,
    )

    batch_id = save_import(
        calls=calls,
        source_hash=source_hash,
        database_path=database_path,
    )

    return {
        **results,
        "summary": summary,
        "exceptions": exceptions,
        "exception_records": exception_records,
        "report_path": report_path,
        "batch_id": batch_id,
        "source_hash": source_hash,
    }

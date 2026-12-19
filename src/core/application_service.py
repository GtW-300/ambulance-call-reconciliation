
import hashlib
from pathlib import Path

import geopandas as gpd
import pandas as pd

from src.core.pipeline import process_ambulance_records
from src.database.history import (
    get_historical_calls,
    save_import,
)
from src.reports.report_generator import (
    generate_municipality_summary,
    generate_exception_summary,
)
from src.reports.excel_report import generate_excel_report


REQUIRED_SOURCE_FILES = {
    "call_log",
    "active_alert",
    "ops_report",
}


def calculate_source_hash(source_files: dict[str, str | Path]) -> str:
    """
    Calculate one SHA-256 fingerprint for the three uploaded source files.

    File contents and their roles are included, so changing any source
    file produces a different import fingerprint.
    """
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

    The report is generated before the current import is saved, preventing
    the current calls from being counted twice in YTD calculations.

    Returns the reconciliation results, reporting tables, output path,
    and database import batch ID.
    """

    source_hash = calculate_source_hash(source_files)

    # Reconcile Fnumbers and verify geography.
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

    # Retrieve previously saved calls.
    historical_calls = get_historical_calls(database_path)

    # Calculate monthly and YTD figures using history plus this import.
    summary = generate_municipality_summary(
        calls=calls,
        historical_calls=historical_calls,
    )

    exceptions = generate_exception_summary(calls)

    # Generate the report before saving the current import.
    report_path = generate_excel_report(
        calls=calls,
        summary=summary,
        exceptions=exceptions,
        output_path=output_path,
    )

    # Save the current import after successful report generation.
    batch_id = save_import(
        calls=calls,
        source_hash=source_hash,
        database_path=database_path,
    )

    return {
        **results,
        "summary": summary,
        "exceptions": exceptions,
        "report_path": report_path,
        "batch_id": batch_id,
        "source_hash": source_hash,
    }

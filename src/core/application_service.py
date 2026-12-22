import hashlib
from pathlib import Path

import geopandas as gpd
import pandas as pd

from src.core.pipeline import process_ambulance_records
from src.core.date_recovery import analyze_dispatch_dates, _validate_ai_date
from src.core.location_review import (
    AI_COLUMNS,
    apply_location_review,
    build_location_review,
)
from src.core.municipality_verifier import load_municipality_boundaries
from src.core.reviews import (
    carry_over_reviews,
    items_from_calls,
    load_items,
)
from src.core.source_dates import is_blank
from src.processors.address_verifier import load_address_reference
from src.database.history import (
    find_replaced_calls,
    get_latest_batch,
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


# Raise this when counting rules change, so the same files can be imported
# again. The new import then replaces the one made under the old rules.
RULES_VERSION = 2


class DateReviewCancelled(Exception):
    """Raised when the user cancels the date or location review."""


REQUIRED_SOURCE_FILES = {
    "call_log",
    "active_alert",
    "ops_report",
}


def calculate_source_hash(source_files: dict[str, str | Path]) -> str:
    """Fingerprint the three uploaded files and the counting rules."""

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

    return f"{digest.hexdigest()}:{RULES_VERSION}"


def create_updated_report(
    output_path: str | Path,
    database_path: str | Path | None = None,
) -> dict:
    """Create the newest import's report again with all saved reviews."""
    latest = get_latest_batch(database_path)

    if latest is None:
        raise ValueError("Import the source files before creating a report.")

    batch_id, source_exceptions = latest
    saved = get_historical_calls(database_path)
    calls = saved[saved["_Import Batch ID"] == batch_id].sort_values(
        "Source Row", ignore_index=True
    )
    calls = calls[[name for name in calls if not name.startswith("_")]]

    summary = generate_municipality_summary(saved)
    exceptions = generate_exception_summary(calls)
    exception_records = pd.concat(
        [generate_exception_records(calls), source_exceptions],
        ignore_index=True,
    )
    report_path = generate_excel_report(
        calls=calls,
        summary=summary,
        exceptions=exceptions,
        output_path=output_path,
        exception_records=exception_records,
        review_items=load_items(database_path),
    )

    return {
        "calls": calls,
        "summary": summary,
        "exceptions": exceptions,
        "exception_records": exception_records,
        "report_path": report_path,
    }


def process_import(
    call_log: pd.DataFrame,
    active_alert: pd.DataFrame,
    ops_report: pd.DataFrame,
    source_files: dict[str, str | Path],
    output_path: str | Path,
    database_path: str | Path | None = None,
    boundaries: gpd.GeoDataFrame | None = None,
    address_reference: gpd.GeoDataFrame | None = None,
    date_review_callback=None,
    location_review_callback=None,
) -> dict:
    """
    Process one three-file import.

    Active Alert is the master population. Reconciliation assigns dates
    from Active Alert received, with a unique Ops Report fallback.
    Call Log dates are never used.

    Any remaining missing or invalid master dates require human review.
    The reviewer may leave a date blank. That record is still reported and
    saved, stays flagged for review, and is excluded from official totals.

    Calls that neither coordinates nor address can place go to
    location_review_callback, which returns municipalities by Source Row.
    """

    source_hash = calculate_source_hash(source_files)

    if has_imported_source(source_hash, database_path):
        raise ValueError(
            "These three source files have already been imported. "
            "No new report was generated."
        )

    if boundaries is None:
        boundaries = load_municipality_boundaries()

    if address_reference is None:
        address_reference = load_address_reference()

    # Reconcile first. This establishes the master records and applies
    # the approved Active Alert -> Ops Report date-source priority.
    results = process_ambulance_records(
        call_log=call_log,
        active_alert=active_alert,
        ops_report=ops_report,
        boundaries=boundaries,
        address_reference=address_reference,
    )

    calls = results["reconciled_calls"].copy(deep=True)

    if calls.empty:
        raise ValueError("The reconciliation produced no call records.")

    # Date recovery applies only to reconciled Active Alert master records.
    # Call Log dates are deliberately not inspected.
    date_analysis = analyze_dispatch_dates(calls)
    date_review_records = date_analysis["review_records"]

    for column in (
        "Original Dispatch Date",
        "AI Suggested Date",
        "Date Review Reason",
    ):
        if column not in calls.columns:
            calls[column] = ""

    calls["Original Dispatch Date"] = calls["Dispatch Date"].copy()

    missing_original_date = calls["Original Dispatch Date"].map(is_blank)
    calls.loc[missing_original_date, "Original Dispatch Date"] = calls.loc[
        missing_original_date, "Original Active Alert Received"
    ]

    if not date_review_records.empty:
        if date_review_callback is None:
            raise ValueError(
                f"{len(date_review_records)} Active Alert master record(s) "
                "have no usable date and require review."
            )

        approved_dates = date_review_callback(
            date_review_records.copy(deep=True)
        )

        if approved_dates is None:
            raise DateReviewCancelled(
                "Date review was cancelled. No report or history was created."
            )

        if not isinstance(approved_dates, dict):
            raise ValueError(
                "Date review must return a dictionary of approved dates."
            )

        for _, review in date_review_records.iterrows():
            row_number = int(review["Source Row"])
            entered_date = approved_dates.get(row_number)

            # F26 can be blank or duplicated, so only Source Row is used.
            target = calls["Source Row"].eq(row_number)

            calls.loc[target, "Date Review Reason"] = review["Issue"]
            calls.loc[target, "AI Suggested Date"] = review[
                "AI Suggested Date"
            ]

            if is_blank(entered_date):
                continue

            approved_date = _validate_ai_date(entered_date)

            if approved_date is None:
                raise ValueError(
                    "Date review has an invalid date for "
                    f"Active Alert row {row_number}. Use YYYY-MM-DD."
                )

            calls.loc[target, "Dispatch Date"] = approved_date
            calls.loc[target, "Dispatch Date Source"] = (
                "MANUAL REVIEW APPROVAL"
            )
            calls.loc[target, "Date Recovery Status"] = "MANUALLY CORRECTED"

    for column in AI_COLUMNS:
        calls[column] = ""

    if location_review_callback is not None:
        location_review = build_location_review(calls, address_reference)

        if not location_review.empty:
            decisions = location_review_callback(
                location_review.copy(deep=True)
            )

            if decisions is None:
                raise DateReviewCancelled(
                    "Location review was cancelled. "
                    "No report or history was created."
                )

            apply_location_review(calls, location_review, decisions)

    historical_calls = get_historical_calls(database_path)
    replaced_count = 0
    kept_calls = set()

    # The newest import replaces earlier copies so no call counts twice.
    if not historical_calls.empty:
        replaced = find_replaced_calls(
            historical_calls, calls, source_hash
        )
        replaced_count = int(replaced.sum())
        historical_calls = historical_calls[~replaced]
        kept_calls = set(historical_calls["_Database Call ID"])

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
        review_items=[
            item for item in load_items(database_path)
            if item["call_id"] in kept_calls
        ] + items_from_calls(calls),
    )

    batch_id = save_import(
        calls=calls,
        source_hash=source_hash,
        database_path=database_path,
        source_exceptions=generate_exception_records(
            calls.iloc[:0], results
        ),
    )

    results["reconciled_calls"] = calls

    # Earlier decisions on unchanged calls still stand, so show their effect.
    if carry_over_reviews(batch_id, database_path):
        updated = create_updated_report(output_path, database_path)
        results["reconciled_calls"] = updated["calls"]
        summary = updated["summary"]
        exceptions = updated["exceptions"]
        exception_records = updated["exception_records"]

    return {
        **results,
        "summary": summary,
        "exceptions": exceptions,
        "exception_records": exception_records,
        "report_path": report_path,
        "batch_id": batch_id,
        "replaced_count": replaced_count,
        "source_hash": source_hash,
        "date_review_records": date_review_records,
    }

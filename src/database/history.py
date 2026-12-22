
import json
import sqlite3
from pathlib import Path

import pandas as pd

from src.core.source_dates import pending_date_review


DATABASE_DIRECTORY = (
    Path.home()
    / "AppData"
    / "Local"
    / "AmbulanceCallReconciliation"
)
DATABASE_FILE = DATABASE_DIRECTORY / "history.db"

REQUIRED_COLUMNS = {
    "Fnumber",
    "Dispatch Date",
    "Active Alert Address",
    "Verified Municipality",
    "Geographic Verification",
    "Covering Agency",
    "Ops Report Match",
}


def get_connection(database_path=None):
    """Open a SQLite connection and enable foreign keys."""
    path = Path(database_path) if database_path else DATABASE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def initialize_database(database_path=None):
    """Create the historical database tables if they do not exist."""
    with get_connection(database_path) as connection:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS import_batches (
                batch_id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_hash TEXT NOT NULL UNIQUE,
                imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                call_count INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS calls (
                call_id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_id INTEGER NOT NULL,
                source_row INTEGER NOT NULL,
                fnumber TEXT,
                dispatch_date TEXT,
                original_record TEXT NOT NULL,
                FOREIGN KEY (batch_id)
                    REFERENCES import_batches(batch_id)
                    ON DELETE CASCADE,
                UNIQUE(batch_id, source_row)
            );

            CREATE INDEX IF NOT EXISTS idx_calls_dispatch_date
                ON calls(dispatch_date);

            CREATE INDEX IF NOT EXISTS idx_calls_fnumber
                ON calls(fnumber);
        """)


def validate_calls(calls):
    """Check that the processed calls contain required fields."""
    missing = REQUIRED_COLUMNS - set(calls.columns)

    if missing:
        raise ValueError(
            f"Calls are missing database columns: {sorted(missing)}"
        )

    if calls.empty:
        raise ValueError("Cannot import an empty call dataset.")

    dates = pd.to_datetime(calls["Dispatch Date"], errors="coerce", format="mixed")

    # Records flagged for date review are kept, but never with a bad date.
    if (dates.isna() & ~pending_date_review(calls)).any():
        raise ValueError(
            "Every imported call must have a valid Dispatch Date."
        )


def _insert_calls(connection, calls, batch_id):
    """Insert call records while preserving their complete source data."""
    for source_row, (_, call) in enumerate(calls.iterrows(), start=1):
        original_record = json.dumps(
            call.to_dict(),
            default=str,
            ensure_ascii=False,
        )

        connection.execute(
            """
            INSERT INTO calls (
                batch_id,
                source_row,
                fnumber,
                dispatch_date,
                original_record
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                batch_id,
                source_row,
                str(call.get("Fnumber", "")),
                str(call["Dispatch Date"]),
                original_record,
            ),
        )


def save_import(
    calls: pd.DataFrame,
    source_hash: str,
    database_path=None,
) -> int:
    """
    Save one complete three-file processing batch.

    A batch may contain calls from multiple reporting months.
    Every reconciled Active Alert master record is preserved, including
    duplicate Fnumbers, records awaiting date review, and all audit fields.
    """
    validate_calls(calls)
    initialize_database(database_path)

    with get_connection(database_path) as connection:
        existing = connection.execute(
            "SELECT batch_id FROM import_batches WHERE source_hash = ?",
            (source_hash,),
        ).fetchone()

        if existing:
            raise ValueError(
                "This source file combination has already been imported."
            )

        cursor = connection.execute(
            """
            INSERT INTO import_batches (source_hash, call_count)
            VALUES (?, ?)
            """,
            (source_hash, len(calls)),
        )

        batch_id = cursor.lastrowid
        _insert_calls(connection, calls, batch_id)

    return batch_id


def get_historical_calls(database_path=None) -> pd.DataFrame:
    """
    Retrieve all saved calls using their original reporting column names.

    Import metadata is included for audit purposes.
    """
    initialize_database(database_path)

    with get_connection(database_path) as connection:
        rows = connection.execute(
            """
            SELECT
                c.original_record,
                c.call_id,
                b.batch_id,
                b.source_hash,
                b.imported_at
            FROM calls c
            JOIN import_batches b ON c.batch_id = b.batch_id
            ORDER BY c.dispatch_date, c.call_id
            """
        ).fetchall()

    records = []

    for original_record, call_id, batch_id, source_hash, imported_at in rows:
        record = json.loads(original_record)
        record["_Database Call ID"] = call_id
        record["_Import Batch ID"] = batch_id
        record["_Source Hash"] = source_hash
        record["_Imported At"] = imported_at
        records.append(record)

    return pd.DataFrame(records)


def replace_reporting_month(
    calls: pd.DataFrame,
    reporting_month: str,
    source_hash: str,
    database_path=None,
) -> int:
    """
    Replace calls for one calendar month without affecting other months.

    The replacement is transactional. Calls belonging to other months
    remain in the database, even if they came from the same import batch.
    """
    validate_calls(calls)

    dates = pd.to_datetime(calls["Dispatch Date"], errors="coerce", format="mixed")
    call_months = dates.dt.to_period("M").astype(str)

    if not call_months.eq(reporting_month).all():
        raise ValueError(
            "Replacement data must contain calls from the specified month only."
        )

    initialize_database(database_path)

    with get_connection(database_path) as connection:
        existing = connection.execute(
            "SELECT batch_id FROM import_batches WHERE source_hash = ?",
            (source_hash,),
        ).fetchone()

        if existing:
            raise ValueError(
                "This source file combination has already been imported."
            )

        # Remove only calls from the month being corrected.
        connection.execute(
            """
            DELETE FROM calls
            WHERE substr(dispatch_date, 1, 7) = ?
            """,
            (reporting_month,),
        )

        # Remove import batches that no longer contain any calls.
        connection.execute(
            """
            DELETE FROM import_batches
            WHERE NOT EXISTS (
                SELECT 1
                FROM calls
                WHERE calls.batch_id = import_batches.batch_id
            )
            """
        )

        cursor = connection.execute(
            """
            INSERT INTO import_batches (source_hash, call_count)
            VALUES (?, ?)
            """,
            (source_hash, len(calls)),
        )

        batch_id = cursor.lastrowid
        _insert_calls(connection, calls, batch_id)

    return batch_id


def has_imported_source(source_hash: str, database_path=None) -> bool:
    """Check whether this three-file combination was already imported."""
    initialize_database(database_path)

    with get_connection(database_path) as connection:
        existing = connection.execute(
            "SELECT 1 FROM import_batches WHERE source_hash = ?",
            (source_hash,),
        ).fetchone()

    return existing is not None

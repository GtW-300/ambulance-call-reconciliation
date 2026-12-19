import json
import sqlite3
from pathlib import Path

import pandas as pd


DATABASE_DIRECTORY = Path.home() / "AppData" / "Local" / "AmbulanceCallReconciliation"
DATABASE_FILE = DATABASE_DIRECTORY / "history.db"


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
                reporting_month TEXT NOT NULL,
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
                address TEXT,
                municipality TEXT,
                geographic_status TEXT,
                covering_agency TEXT,
                ops_match_status TEXT,
                original_record TEXT,
                FOREIGN KEY (batch_id)
                    REFERENCES import_batches(batch_id)
                    ON DELETE CASCADE,
                UNIQUE(batch_id, source_row)
            );

            CREATE INDEX IF NOT EXISTS idx_calls_dispatch_date
                ON calls(dispatch_date);

            CREATE INDEX IF NOT EXISTS idx_calls_municipality
                ON calls(municipality);

            CREATE INDEX IF NOT EXISTS idx_batches_reporting_month
                ON import_batches(reporting_month);
        """)


def save_import(
    calls: pd.DataFrame,
    reporting_month: str,
    source_hash: str,
    database_path=None,
) -> int:
    """
    Save a processed batch of calls.

    Duplicate Fnumbers are retained because each source row receives
    its own record. Reusing a source hash is rejected.
    """

    initialize_database(database_path)

    required_columns = {
        "Fnumber",
        "Dispatch Date",
        "Active Alert Address",
        "Verified Municipality",
        "Geographic Verification",
        "Covering Agency",
        "Ops Report Match",
    }

    missing = required_columns - set(calls.columns)

    if missing:
        raise ValueError(
            f"Calls are missing database columns: {sorted(missing)}"
        )

    with get_connection(database_path) as connection:
        existing = connection.execute(
            "SELECT batch_id FROM import_batches WHERE source_hash = ?",
            (source_hash,),
        ).fetchone()

        if existing:
            raise ValueError("This source file has already been imported.")

        cursor = connection.execute(
            """
            INSERT INTO import_batches (
                reporting_month,
                source_hash,
                call_count
            )
            VALUES (?, ?, ?)
            """,
            (reporting_month, source_hash, len(calls)),
        )

        batch_id = cursor.lastrowid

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
                    address,
                    municipality,
                    geographic_status,
                    covering_agency,
                    ops_match_status,
                    original_record
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    batch_id,
                    source_row,
                    call.get("Fnumber"),
                    str(call.get("Dispatch Date", "")),
                    call.get("Active Alert Address"),
                    call.get("Verified Municipality"),
                    call.get("Geographic Verification"),
                    call.get("Covering Agency"),
                    call.get("Ops Report Match"),
                    original_record,
                ),
            )

    return batch_id


def get_historical_calls(database_path=None) -> pd.DataFrame:
    """Retrieve all previously imported call records."""

    initialize_database(database_path)

    with get_connection(database_path) as connection:
        return pd.read_sql_query(
            """
            SELECT
                c.*,
                b.reporting_month,
                b.imported_at
            FROM calls c
            JOIN import_batches b ON c.batch_id = b.batch_id
            ORDER BY c.dispatch_date, c.call_id
            """,
            connection,
        )


def replace_reporting_month(
    calls: pd.DataFrame,
    reporting_month: str,
    source_hash: str,
    database_path=None,
) -> int:
    """
    Replace all imported batches for one reporting month.

    The replacement is transactional. Other reporting months remain
    untouched. Duplicate Fnumbers within the replacement are retained.
    """

    initialize_database(database_path)

    with get_connection(database_path) as connection:
        connection.execute(
            "DELETE FROM import_batches WHERE reporting_month = ?",
            (reporting_month,),
        )

        existing = connection.execute(
            "SELECT batch_id FROM import_batches WHERE source_hash = ?",
            (source_hash,),
        ).fetchone()

        if existing:
            raise ValueError("This source file has already been imported.")

        # Save the replacement using the existing transaction.
        cursor = connection.execute(
            """
            INSERT INTO import_batches (
                reporting_month,
                source_hash,
                call_count
            )
            VALUES (?, ?, ?)
            """,
            (reporting_month, source_hash, len(calls)),
        )

        batch_id = cursor.lastrowid

        required_columns = {
            "Fnumber",
            "Dispatch Date",
            "Active Alert Address",
            "Verified Municipality",
            "Geographic Verification",
            "Covering Agency",
            "Ops Report Match",
        }

        missing = required_columns - set(calls.columns)

        if missing:
            raise ValueError(
                f"Calls are missing database columns: {sorted(missing)}"
            )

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
                    address,
                    municipality,
                    geographic_status,
                    covering_agency,
                    ops_match_status,
                    original_record
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    batch_id,
                    source_row,
                    call.get("Fnumber"),
                    str(call.get("Dispatch Date", "")),
                    call.get("Active Alert Address"),
                    call.get("Verified Municipality"),
                    call.get("Geographic Verification"),
                    call.get("Covering Agency"),
                    call.get("Ops Report Match"),
                    original_record,
                ),
            )

    return batch_id

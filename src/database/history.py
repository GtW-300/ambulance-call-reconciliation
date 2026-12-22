
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

from src.core.source_dates import is_blank, pending_date_review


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


@contextmanager
def get_connection(database_path=None):
    """Open a connection, commit or roll back the work, and always close it."""
    path = Path(database_path) if database_path else DATABASE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(path)

    try:
        connection.execute("PRAGMA foreign_keys = ON")

        with connection:
            yield connection
    finally:
        connection.close()


def find_replaced_calls(history, calls, source_hash=""):
    """
    Mark saved calls that the calls being imported replace.

    A call is the same when its F26 matches exactly. If either copy has no
    F26, the received text and address must both match instead. Calls are only
    compared with earlier imports, so repeats within one file are all kept.

    An import of the same files under older rules is replaced completely.
    The part of source_hash before the colon identifies the files.
    """
    files = source_hash.partition(":")[0]

    def f26(call):
        value = call.get("Fnumber")
        return "" if is_blank(value) else str(value).strip()

    def alert_details(call):
        details = (
            call.get("Original Active Alert Received"),
            call.get("Active Alert Address"),
        )
        if any(is_blank(value) for value in details):
            return None
        return tuple(str(value).strip() for value in details)

    numbers = set()
    details_by_f26 = {}

    for call in calls.to_dict("records"):
        numbers.add(f26(call))
        details_by_f26.setdefault(alert_details(call), set()).add(f26(call))

    numbers.discard("")
    details_by_f26.pop(None, None)

    def is_replaced(call):
        saved_files = str(call.get("_Source Hash") or "").partition(":")[0]

        if files and saved_files == files:
            return True

        number = f26(call)

        if number and number in numbers:
            return True

        matches = details_by_f26.get(alert_details(call), set())
        return bool(matches) if not number else "" in matches

    return pd.Series(
        [is_replaced(call) for call in history.to_dict("records")],
        index=history.index,
        dtype=bool,
    )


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

            CREATE TABLE IF NOT EXISTS reviews (
                call_id INTEGER NOT NULL
                    REFERENCES calls(call_id) ON DELETE CASCADE,
                kind TEXT NOT NULL,
                value TEXT,
                reviewer TEXT NOT NULL,
                reviewed_at TEXT NOT NULL,
                reason TEXT NOT NULL,
                previous_values TEXT NOT NULL,
                PRIMARY KEY (call_id, kind)
            );
        """)

        batch_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(import_batches)")
        }

        if "source_exceptions" not in batch_columns:
            connection.execute(
                "ALTER TABLE import_batches ADD COLUMN source_exceptions TEXT"
            )

        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(calls)")
        }

        if "replaced_by_batch" not in columns:
            connection.execute(
                "ALTER TABLE calls ADD COLUMN replaced_by_batch INTEGER"
            )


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
    source_exceptions: pd.DataFrame | None = None,
) -> int:
    """
    Save one complete three-file processing batch.

    A batch may contain calls from multiple reporting months.
    Every reconciled Active Alert master record is preserved, including
    duplicate Fnumbers, records awaiting date review, and all audit fields.

    source_exceptions keeps exceptions that belong to no call, such as
    unmatched Ops records, so the report can be created again later.

    Earlier copies of the same calls are marked as replaced, not deleted.
    """
    validate_calls(calls)
    history = get_historical_calls(database_path)
    replaced_ids = (
        [] if history.empty
        else history.loc[
            find_replaced_calls(history, calls, source_hash),
            "_Database Call ID",
        ].tolist()
    )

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

        if source_exceptions is not None:
            connection.execute(
                "UPDATE import_batches SET source_exceptions = ? "
                "WHERE batch_id = ?",
                (
                    json.dumps(
                        source_exceptions.to_dict("records"),
                        default=str, ensure_ascii=False,
                    ),
                    batch_id,
                ),
            )

        connection.executemany(
            "UPDATE calls SET replaced_by_batch = ? WHERE call_id = ?",
            [(batch_id, int(call_id)) for call_id in replaced_ids],
        )
        _insert_calls(connection, calls, batch_id)

    return batch_id


def get_historical_calls(database_path=None) -> pd.DataFrame:
    """
    Retrieve current saved calls using their original reporting column names.

    Calls replaced by a later import stay in the database but are left out.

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
            WHERE c.replaced_by_batch IS NULL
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


def get_latest_batch(database_path=None):
    """Return the newest import's ID and source exceptions, or None."""
    initialize_database(database_path)

    with get_connection(database_path) as connection:
        row = connection.execute(
            "SELECT batch_id, source_exceptions FROM import_batches "
            "ORDER BY batch_id DESC LIMIT 1"
        ).fetchone()

    if row is None:
        return None

    return row[0], pd.DataFrame(json.loads(row[1] or "[]"))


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

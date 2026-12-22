"""Review items, decisions, and progress, saved with the import history."""

import json
from datetime import datetime

import pandas as pd

from src.core.config_loader import get_municipalities
from src.core.location_review import MANUAL_SOURCE, REVIEW_STATUSES
from src.core.municipality_verifier import OUTSIDE_AREA_STATUSES
from src.core.source_dates import (
    DATE_REVIEW_STATUS,
    is_blank,
    normalize_source_date,
)
from src.database.history import get_connection, initialize_database

DATE = "Missing date"
LOCATION = "Municipality needed"
LOCATION_CHECK = "Location check"
OUTSIDE = "Outside service area"
MISSING_F26 = "Missing F26"

# Calls of the first two kinds are left out of official totals until decided.
KINDS = (DATE, LOCATION, LOCATION_CHECK, OUTSIDE, MISSING_F26)
UNCOUNTED_KINDS = (DATE, LOCATION)


def find_kinds(record: dict) -> list[str]:
    """List the reviews one call needs."""
    status = record.get("Geographic Verification")
    kinds = []

    if record.get("Date Recovery Status") == DATE_REVIEW_STATUS:
        kinds.append(DATE)

    if status in REVIEW_STATUSES:
        kinds.append(LOCATION)
    elif status in OUTSIDE_AREA_STATUSES:
        kinds.append(OUTSIDE)
    elif (
        not is_blank(record.get("Location Review Note"))
        and record.get("Municipality Source") != MANUAL_SOURCE
    ):
        kinds.append(LOCATION_CHECK)

    if is_blank(record.get("Fnumber")):
        kinds.append(MISSING_F26)

    return kinds


def explain(kind: str, record: dict) -> str:
    """Say why a call needs this review."""
    if kind == DATE:
        return (
            "Neither Active Alert nor a unique Ops Report match has a usable "
            "date. This call is not in official totals until it has one."
        )
    if kind == LOCATION:
        if record.get("Verified Municipality") == "Chadds Ford":
            return (
                "Chadds Ford calls are confirmed by hand. This call is not in "
                "official totals until you confirm it."
            )
        return (
            "Neither the coordinates nor the address could place this call. "
            "It is not in official totals until it has a municipality."
        )
    if kind == LOCATION_CHECK:
        return str(record.get("Location Review Note") or "")
    if kind == OUTSIDE:
        return (
            "The coordinates are outside the approved municipalities. This "
            "call is not in official totals."
        )
    return (
        "Active Alert has no F26 for this call, so Ops Report details could "
        "not be matched. The call is still counted if its location is known."
    )


def _changes(kind: str, value, record: dict) -> dict:
    """Return the fields a decision changes, or raise if it is not valid."""
    if kind == DATE:
        if is_blank(value) or normalize_source_date(value) != value:
            raise ValueError("Enter the date as YYYY-MM-DD.")

        return {
            "Dispatch Date": value,
            "Dispatch Date Source": "MANUAL REVIEW APPROVAL",
            "Date Recovery Status": "MANUALLY CORRECTED",
        }

    if kind not in (LOCATION, LOCATION_CHECK):
        return {}

    if kind == LOCATION_CHECK and value == record.get("Verified Municipality"):
        return {"Location Review Note": ""}

    if value not in get_municipalities():
        raise ValueError("Choose an approved municipality.")

    return {
        "Verified Municipality": value,
        "Geographic Verification": "VERIFIED",
        "Municipality Source": MANUAL_SOURCE,
        "Location Review Note": "",
    }


def _read_record(connection, call_id) -> dict:
    row = connection.execute(
        "SELECT original_record FROM calls WHERE call_id = ?", (call_id,)
    ).fetchone()

    if row is None:
        raise ValueError("This call is no longer in the history.")

    return json.loads(row[0])


def _write_record(connection, call_id, record) -> None:
    connection.execute(
        "UPDATE calls SET original_record = ?, dispatch_date = ? "
        "WHERE call_id = ?",
        (
            json.dumps(record, default=str, ensure_ascii=False),
            str(record["Dispatch Date"]),
            call_id,
        ),
    )


def _apply(connection, call_id, kind, value, reviewer, reviewed_at) -> None:
    record = _read_record(connection, call_id)

    if kind not in find_kinds(record):
        raise ValueError("This item no longer needs that review.")

    changes = _changes(kind, value, record)
    previous = {field: record.get(field) for field in changes}

    connection.execute(
        "INSERT INTO reviews (call_id, kind, value, reviewer, reviewed_at, "
        "reason, previous_values) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            call_id, kind, value, reviewer, reviewed_at,
            explain(kind, record), json.dumps(previous, default=str),
        ),
    )
    _write_record(connection, call_id, {**record, **changes})


def save_review(call_id, kind, value, reviewer, database_path=None) -> None:
    """Save one decision and apply it to the call."""
    reviewer = str(reviewer or "").strip()

    if not reviewer:
        raise ValueError("Enter the reviewer's name.")

    with get_connection(database_path) as connection:
        _apply(
            connection, call_id, kind, value, reviewer,
            datetime.now().strftime("%Y-%m-%d %H:%M"),
        )


def reopen_review(call_id, kind, database_path=None) -> None:
    """Undo one decision and restore what the call held before it."""
    with get_connection(database_path) as connection:
        row = connection.execute(
            "SELECT previous_values FROM reviews "
            "WHERE call_id = ? AND kind = ?",
            (call_id, kind),
        ).fetchone()

        if row is None:
            raise ValueError("This item has not been reviewed.")

        record = _read_record(connection, call_id)
        _write_record(connection, call_id, {**record, **json.loads(row[0])})
        connection.execute(
            "DELETE FROM reviews WHERE call_id = ? AND kind = ?",
            (call_id, kind),
        )


def carry_over_reviews(batch_id, database_path=None) -> int:
    """
    Copy decisions to a newer import when the source call has not changed.

    The F26, received text, address, and coordinates must all be identical
    and must identify one call. Anything else is reviewed again.
    """
    def key(record):
        return tuple(str(record.get(field)) for field in (
            "Fnumber", "Original Active Alert Received",
            "Active Alert Address", "Active Alert Latitude",
            "Active Alert Longitude",
        ))

    carried = 0

    with get_connection(database_path) as connection:
        reviews = connection.execute(
            "SELECT c.original_record, r.kind, r.value, r.reviewer, "
            "r.reviewed_at FROM reviews r JOIN calls c USING (call_id) "
            "WHERE c.replaced_by_batch = ?",
            (batch_id,),
        ).fetchall()

        if not reviews:
            return 0

        new_calls = {}

        for call_id, record in connection.execute(
            "SELECT call_id, original_record FROM calls WHERE batch_id = ?",
            (batch_id,),
        ).fetchall():
            record = json.loads(record)
            new_calls.setdefault(key(record), []).append(call_id)

        for record, kind, value, reviewer, reviewed_at in reviews:
            matches = new_calls.get(key(json.loads(record)), [])

            if len(matches) != 1:
                continue

            if kind not in find_kinds(_read_record(connection, matches[0])):
                continue

            _apply(connection, matches[0], kind, value, reviewer, reviewed_at)
            carried += 1

    return carried


def _item(call_id, kind, record, review=None) -> dict:
    value, reviewer, reviewed_at, reason = review or ("", "", "", "")
    date = record.get("Dispatch Date")

    return {
        "call_id": call_id,
        "kind": kind,
        "record": record,
        "reviewed": review is not None,
        "value": value or "",
        "reviewer": reviewer,
        "reviewed_at": reviewed_at,
        "reason": reason or explain(kind, record),
        "month": "No date" if is_blank(date) else str(date)[:7],
    }


def items_from_calls(calls: pd.DataFrame) -> list[dict]:
    """List the open items for calls that have not been saved yet."""
    return [
        _item(None, kind, record)
        for record in calls.to_dict("records")
        for kind in find_kinds(record)
    ]


def load_items(database_path=None, call_id=None) -> list[dict]:
    """
    List every open and finished item for the current saved calls.

    With call_id, list only that call's items.
    """
    initialize_database(database_path)
    only = "" if call_id is None else " AND call_id = ?"
    values = () if call_id is None else (call_id,)

    with get_connection(database_path) as connection:
        calls = connection.execute(
            "SELECT call_id, original_record FROM calls "
            f"WHERE replaced_by_batch IS NULL{only} "
            "ORDER BY dispatch_date, call_id",
            values,
        ).fetchall()
        reviews = {
            (row[0], row[1]): row[2:]
            for row in connection.execute(
                "SELECT call_id, kind, value, reviewer, reviewed_at, reason "
                f"FROM reviews WHERE 1 = 1{only}",
                values,
            )
        }

    items = []

    for call_id, record in calls:
        record = json.loads(record)
        kinds = set(find_kinds(record))
        kinds.update(kind for kind in KINDS if (call_id, kind) in reviews)
        items.extend(
            _item(call_id, kind, record, reviews.get((call_id, kind)))
            for kind in KINDS if kind in kinds
        )

    return sort_items(items)


def sort_items(items: list[dict]) -> list[dict]:
    """Put the kinds in order, and each kind in date order."""
    return sorted(items, key=lambda item: (
        KINDS.index(item["kind"]),
        str(item["record"].get("Dispatch Date") or ""),
        item["call_id"],
    ))


def tally(items: list[dict]) -> pd.DataFrame:
    """Count finished and remaining items by kind, with a total row."""
    rows = []

    for kind in KINDS:
        matching = [item for item in items if item["kind"] == kind]
        done = sum(item["reviewed"] for item in matching)
        rows.append((kind, len(matching), done, len(matching) - done))

    rows.append((
        "Total", *(sum(row[column] for row in rows) for column in (1, 2, 3))
    ))

    return pd.DataFrame(
        rows, columns=["Review Type", "Items", "Reviewed", "Remaining"]
    )


def items_table(items: list[dict]) -> pd.DataFrame:
    """Flatten items for the Excel report."""
    return pd.DataFrame([{
        "Status": "Reviewed" if item["reviewed"] else "Needs review",
        "Review Type": item["kind"],
        "Fnumber": item["record"].get("Fnumber", ""),
        "Source Row": item["record"].get("Source Row", ""),
        "Address": item["record"].get("Active Alert Address", ""),
        "Dispatch Date": item["record"].get("Dispatch Date", ""),
        "Municipality": item["record"].get("Verified Municipality", ""),
        "Reason": item["reason"],
        "Decision": (
            (item["value"] or "Checked") if item["reviewed"] else ""
        ),
        "Reviewed By": item["reviewer"],
        "Reviewed At": item["reviewed_at"],
    } for item in items], columns=[
        "Status", "Review Type", "Fnumber", "Source Row", "Address",
        "Dispatch Date", "Municipality", "Reason", "Decision",
        "Reviewed By", "Reviewed At",
    ])

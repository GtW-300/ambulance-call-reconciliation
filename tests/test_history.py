
import pandas as pd
import pytest

from src.database.history import (
    initialize_database,
    save_import,
    get_historical_calls,
    replace_reporting_month,
)


def sample_calls():
    return pd.DataFrame([
        {
            "Fnumber": "1001",
            "Dispatch Date": "2026-01-05",
            "Active Alert Address": "123 Main St",
            "Verified Municipality": "West Chester",
            "Geographic Verification": "VERIFIED",
            "Covering Agency": "",
            "Ops Report Match": "MATCH",
            "Dispatch Date Source": "Active Alert received",
            "Original Active Alert Received": "2026-01-05 10:30:00",
            "Original Ops Dispatch Date": "2026-01-05 10:25:00",
            "Original Dispatch Date": "2026-01-05",
            "Date Recovery Status": "SOURCE DATE AVAILABLE",
        },
        {
            "Fnumber": "1001",
            "Dispatch Date": "2026-01-06",
            "Active Alert Address": "123 Main St",
            "Verified Municipality": "West Chester",
            "Geographic Verification": "VERIFIED",
            "Covering Agency": "",
            "Ops Report Match": "MATCH",
            "Dispatch Date Source": "MANUAL REVIEW APPROVAL",
            "Original Active Alert Received": "invalid source date",
            "Original Ops Dispatch Date": "",
            "Original Dispatch Date": "invalid source date",
            "Date Recovery Status": "MANUALLY CORRECTED",
        },
    ])


def test_initialize_database(tmp_path):
    database = tmp_path / "test.db"

    initialize_database(database)

    assert database.exists()


def test_save_and_retrieve_calls(tmp_path):
    database = tmp_path / "test.db"

    save_import(sample_calls(), "hash-january", database)

    history = get_historical_calls(database)

    assert len(history) == 2
    assert history["Fnumber"].tolist() == ["1001", "1001"]
    assert history["Verified Municipality"].tolist() == [
        "West Chester",
        "West Chester",
    ]


def test_duplicate_import_is_rejected(tmp_path):
    database = tmp_path / "test.db"

    save_import(sample_calls(), "same-hash", database)

    with pytest.raises(ValueError):
        save_import(sample_calls(), "same-hash", database)


def test_duplicate_fnumbers_are_preserved(tmp_path):
    database = tmp_path / "test.db"

    save_import(sample_calls(), "duplicate-test", database)

    history = get_historical_calls(database)

    assert history["Fnumber"].value_counts()["1001"] == 2


def test_one_import_can_contain_multiple_months(tmp_path):
    database = tmp_path / "test.db"

    calls = sample_calls()
    february = calls.iloc[:1].copy()
    february["Fnumber"] = "2001"
    february["Dispatch Date"] = "2026-02-10"

    combined = pd.concat([calls, february], ignore_index=True)

    save_import(combined, "multi-month-hash", database)

    history = get_historical_calls(database)

    months = pd.to_datetime(history["Dispatch Date"]).dt.strftime("%Y-%m")

    assert months.value_counts().to_dict() == {
        "2026-01": 2,
        "2026-02": 1,
    }


def test_replace_month_preserves_other_months(tmp_path):
    database = tmp_path / "test.db"

    january = sample_calls()

    february = january.iloc[:1].copy()
    february["Fnumber"] = "2001"
    february["Dispatch Date"] = "2026-02-10"

    combined = pd.concat([january, february], ignore_index=True)

    save_import(combined, "original-batch", database)

    corrected_january = january.iloc[:1].copy()

    replace_reporting_month(
        corrected_january,
        "2026-01",
        "corrected-january",
        database,
    )

    history = get_historical_calls(database)

    assert len(history) == 2
    assert set(history["Fnumber"]) == {"1001", "2001"}

    months = pd.to_datetime(history["Dispatch Date"]).dt.strftime("%Y-%m")

    assert months.value_counts().to_dict() == {
        "2026-01": 1,
        "2026-02": 1,
    }


def test_replacement_rejects_wrong_month(tmp_path):
    database = tmp_path / "test.db"

    with pytest.raises(ValueError):
        replace_reporting_month(
            sample_calls(),
            "2026-02",
            "wrong-month-hash",
            database,
        )


def test_invalid_dates_are_rejected(tmp_path):
    database = tmp_path / "test.db"

    calls = sample_calls()
    calls.loc[0, "Dispatch Date"] = "not-a-date"

    with pytest.raises(ValueError, match="valid Dispatch Date"):
        save_import(calls, "invalid-date-hash", database)



def test_mixed_date_formats_can_be_saved(tmp_path):
    database = tmp_path / "mixed-dates.db"
    calls = sample_calls()

    calls.loc[0, "Dispatch Date"] = "1/5/2026"
    calls.loc[1, "Dispatch Date"] = "2026-01-06"

    save_import(calls, "mixed-date-hash", database)

    history = get_historical_calls(database)

    assert len(history) == 2
    parsed = pd.to_datetime(history["Dispatch Date"], format="mixed")
    assert parsed.dt.to_period("M").astype(str).tolist() == [
        "2026-01",
        "2026-01",
    ]

def test_date_audit_fields_survive_history_round_trip(tmp_path):
    database = tmp_path / "audit-history.db"
    calls = sample_calls()

    save_import(calls, "audit-round-trip", database)
    history = get_historical_calls(database)

    assert history.loc[0, "Dispatch Date Source"] == "Active Alert received"
    assert (
        history.loc[0, "Original Active Alert Received"]
        == "2026-01-05 10:30:00"
    )
    assert (
        history.loc[0, "Original Ops Dispatch Date"]
        == "2026-01-05 10:25:00"
    )
    assert history.loc[1, "Dispatch Date Source"] == "MANUAL REVIEW APPROVAL"
    assert (
        history.loc[1, "Original Active Alert Received"]
        == "invalid source date"
    )
    assert history.loc[1, "Date Recovery Status"] == "MANUALLY CORRECTED"



def make_import(*rows):
    calls = pd.concat([sample_calls().iloc[:1]] * len(rows), ignore_index=True)
    calls["Fnumber"] = [row[0] for row in rows]
    calls["Original Active Alert Received"] = [row[1] for row in rows]
    calls["Active Alert Address"] = [row[2] for row in rows]
    return calls


def test_newer_import_replaces_older_copies_only(tmp_path):
    import sqlite3

    database = tmp_path / "test.db"
    save_import(make_import(
        ("F1", "r1", "old"), ("F1", "r2", "old"), ("F2", "r3", "only old"),
    ), "first", database)
    # Both entries sharing F1 in the newer import must stay.
    save_import(make_import(
        ("F1", "r1", "new"), ("F1", "r2", "new"), ("01", "r4", "new"),
    ), "second", database)

    history = get_historical_calls(database)
    assert sorted(history["Active Alert Address"]) == [
        "new", "new", "new", "only old",
    ]

    connection = sqlite3.connect(database)
    marks = connection.execute(
        "SELECT replaced_by_batch FROM calls ORDER BY call_id"
    ).fetchall()
    connection.close()
    assert [mark[0] for mark in marks] == [2, 2, None, None, None, None]


@pytest.mark.parametrize(("old", "new", "kept"), [
    (("", "r1", "A"), ("", "r1", "A"), 1),
    (("", "r1", "A"), ("F1", "r1", "A"), 1),
    (("F1", "r1", "A"), ("", "r1", "A"), 1),
    (("F1", "r1", "A"), ("F2", "r1", "A"), 2),
    (("", "r1", "A"), ("", "r1", "B"), 2),
    (("", "", "A"), ("", "", "A"), 2),
    (("0101", "r1", "A"), ("101", "r2", "A"), 2),
])
def test_calls_without_f26_need_received_and_address(tmp_path, old, new, kept):
    database = tmp_path / "test.db"
    save_import(make_import(old), "first", database)
    save_import(make_import(new), "second", database)

    assert len(get_historical_calls(database)) == kept


def test_existing_database_is_upgraded(tmp_path):
    import sqlite3

    database = tmp_path / "old.db"
    save_import(sample_calls(), "first", database)
    connection = sqlite3.connect(database)
    connection.execute("ALTER TABLE calls DROP COLUMN replaced_by_batch")
    connection.commit()
    connection.close()

    assert len(get_historical_calls(database)) == 2


def test_database_is_closed_and_failed_saves_leave_nothing(
    tmp_path, monkeypatch
):
    from src.database import history

    database = tmp_path / "test.db"

    def fail(*args):
        raise RuntimeError("disk problem")

    monkeypatch.setattr(history, "_insert_calls", fail)

    with pytest.raises(RuntimeError):
        save_import(sample_calls(), "first", database)

    assert not history.has_imported_source("first", database)
    # Windows refuses to delete a file that is still open.
    database.unlink()

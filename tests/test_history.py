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
        },
        {
            "Fnumber": "1001",
            "Dispatch Date": "2026-01-06",
            "Active Alert Address": "123 Main St",
            "Verified Municipality": "West Chester",
            "Geographic Verification": "VERIFIED",
            "Covering Agency": "",
            "Ops Report Match": "MATCH",
        },
    ])


def test_initialize_database(tmp_path):
    database = tmp_path / "test.db"

    initialize_database(database)

    assert database.exists()


def test_save_and_retrieve_calls(tmp_path):
    database = tmp_path / "test.db"

    save_import(
        sample_calls(),
        "2026-01",
        "hash-january",
        database,
    )

    history = get_historical_calls(database)

    assert len(history) == 2
    assert history["fnumber"].tolist() == ["1001", "1001"]


def test_duplicate_import_is_rejected(tmp_path):
    database = tmp_path / "test.db"

    save_import(sample_calls(), "2026-01", "same-hash", database)

    with pytest.raises(ValueError):
        save_import(sample_calls(), "2026-01", "same-hash", database)


def test_replace_reporting_month(tmp_path):
    database = tmp_path / "test.db"

    save_import(sample_calls(), "2026-01", "original-hash", database)

    corrected_calls = sample_calls().iloc[:1].copy()

    replace_reporting_month(
        corrected_calls,
        "2026-01",
        "corrected-hash",
        database,
    )

    history = get_historical_calls(database)

    assert len(history) == 1
    assert history.iloc[0]["fnumber"] == "1001"


def test_duplicate_fnumbers_are_preserved(tmp_path):
    database = tmp_path / "test.db"

    save_import(sample_calls(), "2026-01", "duplicate-test", database)

    history = get_historical_calls(database)

    assert history["fnumber"].value_counts()["1001"] == 2
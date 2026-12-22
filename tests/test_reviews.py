import pandas as pd
import pytest

from src.core import reviews
from src.core.application_service import create_updated_report, process_import
from src.database.history import get_historical_calls
from tests.test_application_service import mock_gis  # noqa: F401

INSIDE = ("39.95", "-75.65")


@pytest.fixture
def run_import(tmp_path, mock_gis, monkeypatch):  # noqa: F811
    monkeypatch.setattr(
        "src.core.ollama_assistant.load_ai_settings",
        lambda: {"enabled": False},
    )
    monkeypatch.setattr(
        "src.core.date_recovery.load_ai_settings", lambda: {"enabled": False}
    )
    boundaries, addresses = mock_gis

    def run(rows, name):
        files = {}
        for role in ("call_log", "active_alert", "ops_report"):
            files[role] = tmp_path / f"{name}_{role}"
            files[role].write_text(name, encoding="utf-8")

        return process_import(
            call_log=pd.DataFrame(),
            active_alert=pd.DataFrame([{
                "cad_code": f26, "received": received, "address": address,
                "city": "", "state": "PA", "lat": lat, "lon": lon,
            } for f26, received, address, (lat, lon) in rows]),
            ops_report=pd.DataFrame([{
                "EMS Response Number - eResponse.04": "OPSONLY",
                "Covering Other EMS Agency": "",
                "Unit Notified by Dispatch Date/Time - eTimes.03": "",
            }]),
            source_files=files,
            output_path=tmp_path / f"{name}.xlsx",
            database_path=tmp_path / "history.db",
            boundaries=boundaries,
            address_reference=addresses,
            date_review_callback=lambda records: {},
            location_review_callback=lambda records: {},
        )

    return run


ROWS = [
    ("F1", "10/01/2026 08:00:00 EDT", "123 Main St", INSIDE),
    ("F2", "", "123 Main St", INSIDE),
    ("F3", "10/02/2026 08:00:00 EDT", "", ("", "")),
    ("", "10/03/2026 08:00:00 EDT", "123 Main St", ("41", "-75.65")),
    ("F5", "10/04/2026 08:00:00 EDT", "", ("39.90005", "-75.65")),
]


def find(items, kind):
    return next(item for item in items if item["kind"] == kind)


def test_every_kind_is_listed_and_counted(run_import, tmp_path):
    run_import(ROWS, "first")
    items = reviews.load_items(tmp_path / "history.db")

    assert [item["kind"] for item in items] == list(reviews.KINDS)
    assert reviews.tally(items).iloc[-1].tolist() == ["Total", 5, 0, 5]


def test_reviews_change_totals_and_can_be_reopened(run_import, tmp_path):
    database = tmp_path / "history.db"
    result = run_import(ROWS, "first")
    assert result["summary"]["Monthly Calls"].sum() == 2
    before = get_historical_calls(database)

    items = reviews.load_items(database)
    decisions = {
        reviews.DATE: "2026-10-05",
        reviews.LOCATION: "West Goshen",
        reviews.LOCATION_CHECK: "West Goshen",
        reviews.OUTSIDE: None,
        reviews.MISSING_F26: None,
    }
    for kind, value in decisions.items():
        reviews.save_review(
            find(items, kind)["call_id"], kind, value, "Pat", database
        )

    items = reviews.load_items(database)
    assert reviews.tally(items).iloc[-1].tolist() == ["Total", 5, 5, 0]

    updated = create_updated_report(tmp_path / "updated.xlsx", database)
    assert updated["summary"]["Monthly Calls"].sum() == 4
    sheets = pd.read_excel(tmp_path / "updated.xlsx", sheet_name=None)
    assert sheets["Review Progress"].iloc[-1]["Remaining"] == 0
    assert set(sheets["Review Items"]["Reviewed By"]) == {"Pat"}
    assert sheets["All Active Alert Records"]["Source Row"].tolist() == [
        2, 3, 4, 5, 6,
    ]
    # Exceptions that belong to no call survive in the new report.
    assert "UNMATCHED OPS REPORT RECORD" in set(
        sheets["Exceptions"]["Exception Type"]
    )

    for kind in decisions:
        reviews.reopen_review(find(items, kind)["call_id"], kind, database)

    pd.testing.assert_frame_equal(get_historical_calls(database), before)


@pytest.mark.parametrize(("kind", "value"), [
    (reviews.DATE, ""), (reviews.DATE, "10/05/2026"),
    (reviews.DATE, "2026-02-30"), (reviews.LOCATION, None),
    (reviews.LOCATION, "Somewhere Else"),
])
def test_invalid_decisions_change_nothing(run_import, tmp_path, kind, value):
    database = tmp_path / "history.db"
    run_import(ROWS, "first")
    item = find(reviews.load_items(database), kind)

    with pytest.raises(ValueError):
        reviews.save_review(item["call_id"], kind, value, "Pat", database)

    assert not find(reviews.load_items(database), kind)["reviewed"]


def test_reviewer_is_required_and_items_are_reviewed_once(
    run_import, tmp_path
):
    database = tmp_path / "history.db"
    run_import(ROWS, "first")
    call_id = find(reviews.load_items(database), reviews.DATE)["call_id"]

    with pytest.raises(ValueError, match="name"):
        reviews.save_review(
            call_id, reviews.DATE, "2026-10-05", " ", database
        )

    reviews.save_review(call_id, reviews.DATE, "2026-10-05", "Pat", database)
    with pytest.raises(ValueError, match="no longer"):
        reviews.save_review(
            call_id, reviews.DATE, "2026-10-06", "Pat", database
        )


def test_newer_import_keeps_reviews_of_unchanged_calls(run_import, tmp_path):
    database = tmp_path / "history.db"
    run_import(ROWS, "first")
    items = reviews.load_items(database)
    for kind, value in (
        (reviews.DATE, "2026-10-05"), (reviews.LOCATION, "West Goshen"),
    ):
        reviews.save_review(
            find(items, kind)["call_id"], kind, value, "Pat", database
        )

    # F3 gains an address, so its municipality must be reviewed again.
    changed = list(ROWS)
    changed[2] = ("F3", ROWS[2][1], "9 Other Rd", ("", ""))
    result = run_import(changed, "second")

    items = reviews.load_items(database)
    assert find(items, reviews.DATE)["reviewed"]
    assert find(items, reviews.DATE)["reviewer"] == "Pat"
    assert not find(items, reviews.LOCATION)["reviewed"]
    assert result["summary"]["Monthly Calls"].sum() == 3


def test_same_files_can_be_imported_again_after_a_rules_change(
    run_import, tmp_path, monkeypatch
):
    database = tmp_path / "history.db"
    # Neither F26 nor received text, so only the files identify this call.
    rows = [*ROWS, ("", "", "", ("", ""))]
    monkeypatch.setattr("src.core.application_service.RULES_VERSION", 1)
    run_import(rows, "first")

    with pytest.raises(ValueError, match="already been imported"):
        run_import(rows, "first")

    monkeypatch.setattr("src.core.application_service.RULES_VERSION", 2)
    assert run_import(rows, "first")["replaced_count"] == len(rows)
    assert len(get_historical_calls(database)) == len(rows)

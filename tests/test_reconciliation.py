import pandas as pd

from src.core.reconciliation import reconcile_records


def make_call_log(rows=None):
    rows = rows or []
    return pd.DataFrame(
        rows,
        columns=["Incident Number", "Incident Location", "Dispatch Date"],
    )


def make_active_alert(rows=None):
    rows = rows or []
    return pd.DataFrame(
        rows,
        columns=[
            "cad_code", "address", "city", "state",
            "lat", "lon", "received",
        ],
    )


def make_ops_report(rows=None):
    rows = rows or []
    return pd.DataFrame(
        rows,
        columns=[
            "EMS Response Number - eResponse.04",
            "Covering Other EMS Agency",
            "Unit Notified by Dispatch Date/Time - eTimes.03",
        ],
    )


def test_active_alert_is_master_record_source():
    result = reconcile_records(
        make_call_log([("99999", "Wrong Address", "2026-01-01")]),
        make_active_alert([
            ("00123", "10 Main St", "West Chester", "PA",
             "39.9600", "-75.6050", "2026-01-15T10:30:00")
        ]),
        make_ops_report([
            ("00123", "Example EMS", "2026-01-14T09:00:00")
        ]),
    )

    calls = result["reconciled_calls"]

    assert len(calls) == 1
    assert calls.iloc[0]["Fnumber"] == "00123"
    assert calls.iloc[0]["Active Alert Address"] == "10 Main St"
    assert calls.iloc[0]["Dispatch Date"] == "2026-01-15"
    assert calls.iloc[0]["Dispatch Date Source"] == "Active Alert received"
    assert calls.iloc[0]["Covering Agency"] == "Example EMS"


def test_call_log_does_not_affect_master_records():
    active = make_active_alert([
        ("00123", "10 Main St", "West Chester", "PA",
         "39.9600", "-75.6050", "2026-01-15")
    ])
    ops = make_ops_report([
        ("00123", "", "2026-01-14")
    ])

    empty_log = reconcile_records(make_call_log(), active, ops)
    unrelated_log = reconcile_records(
        make_call_log([
            ("99999", "Unrelated Address", "1999-01-01"),
            ("00123", "Different Address", "2000-01-01"),
        ]),
        active,
        ops,
    )

    pd.testing.assert_frame_equal(
        empty_log["reconciled_calls"],
        unrelated_log["reconciled_calls"],
    )


def test_all_active_alert_records_are_preserved():
    active = make_active_alert([
        ("00123", "10 Main St", "West Chester", "PA",
         "39.9600", "-75.6050", "2026-01-15"),
        ("00124", "20 Oak Rd", "West Chester", "PA",
         "39.9601", "-75.6051", "2026-01-16"),
    ])

    result = reconcile_records(
        make_call_log(),
        active,
        make_ops_report(),
    )

    assert len(result["reconciled_calls"]) == 2
    assert result["reconciled_calls"]["Fnumber"].tolist() == [
        "00123", "00124"
    ]


def test_received_date_takes_priority_over_ops_date():
    result = reconcile_records(
        make_call_log(),
        make_active_alert([
            ("00123", "10 Main St", "West Chester", "PA",
             "39.9600", "-75.6050", "2026-02-10T12:00:00")
        ]),
        make_ops_report([
            ("00123", "", "2026-02-09T11:00:00")
        ]),
    )

    row = result["reconciled_calls"].iloc[0]

    assert row["Dispatch Date"] == "2026-02-10"
    assert row["Dispatch Date Source"] == "Active Alert received"


def test_ops_date_is_used_when_received_is_missing():
    result = reconcile_records(
        make_call_log(),
        make_active_alert([
            ("00123", "10 Main St", "West Chester", "PA",
             "39.9600", "-75.6050", None)
        ]),
        make_ops_report([
            ("00123", "", "2026-02-09T11:00:00")
        ]),
    )

    row = result["reconciled_calls"].iloc[0]

    assert row["Dispatch Date"] == "2026-02-09"
    assert row["Dispatch Date Source"] == "Ops Report eTimes.03"


def test_missing_both_dates_requires_review():
    result = reconcile_records(
        make_call_log(),
        make_active_alert([
            ("00123", "10 Main St", "West Chester", "PA",
             "39.9600", "-75.6050", None)
        ]),
        make_ops_report([
            ("00123", "", None)
        ]),
    )

    row = result["reconciled_calls"].iloc[0]

    assert row["Dispatch Date"] == ""
    assert row["Date Recovery Status"] == "DATE REVIEW REQUIRED"


def test_invalid_received_date_uses_valid_ops_fallback():
    result = reconcile_records(
        make_call_log(),
        make_active_alert([
            ("00123", "10 Main St", "West Chester", "PA",
             "39.9600", "-75.6050", "not-a-date")
        ]),
        make_ops_report([
            ("00123", "", "2026-02-09T11:00:00")
        ]),
    )

    row = result["reconciled_calls"].iloc[0]

    assert row["Dispatch Date"] == "2026-02-09"
    assert row["Dispatch Date Source"] == "Ops Report eTimes.03"


def test_ops_data_requires_unique_f26_match():
    result = reconcile_records(
        make_call_log(),
        make_active_alert([
            ("00123", "10 Main St", "West Chester", "PA",
             "39.9600", "-75.6050", None)
        ]),
        make_ops_report([
            ("00123", "Agency A", "2026-02-09"),
            ("00123", "Agency B", "2026-02-10"),
        ]),
    )

    row = result["reconciled_calls"].iloc[0]

    assert bool(row["Ops Report Duplicate"]) is True
    assert row["Covering Agency"] == ""
    assert row["Dispatch Date"] == ""


def test_duplicate_active_alert_records_are_preserved():
    result = reconcile_records(
        make_call_log(),
        make_active_alert([
            ("00123", "10 Main St", "West Chester", "PA",
             "39.9600", "-75.6050", "2026-02-09"),
            ("00123", "12 Main St", "West Chester", "PA",
             "39.9601", "-75.6051", "2026-02-10"),
        ]),
        make_ops_report([
            ("00123", "Example EMS", "2026-02-09")
        ]),
    )

    calls = result["reconciled_calls"]

    assert len(calls) == 2
    assert calls["Active Alert Duplicate"].all()
    assert (calls["Ops Report Match"] == "UNKNOWN - MANUAL REVIEW").all()
    assert len(result["duplicate_active_alert"]) == 2


def test_ops_without_active_alert_match_is_flagged():
    result = reconcile_records(
        make_call_log(),
        make_active_alert([
            ("00123", "10 Main St", "West Chester", "PA",
             "39.9600", "-75.6050", "2026-02-09")
        ]),
        make_ops_report([
            ("00999", "Example EMS", "2026-02-09")
        ]),
    )

    assert len(result["unmatched_ops_report"]) == 1
    assert (
        result["unmatched_ops_report"].iloc[0]["Review Reason"]
        == "NO ACTIVE ALERT F26 MATCH"
    )


def test_blank_active_alert_f26_is_preserved_and_flagged():
    result = reconcile_records(
        make_call_log(),
        make_active_alert([
            ("", "10 Main St", "West Chester", "PA",
             "39.9600", "-75.6050", "2026-02-09")
        ]),
        make_ops_report(),
    )

    assert len(result["reconciled_calls"]) == 1
    assert result["reconciled_calls"].iloc[0]["Fnumber"] == ""
    assert len(result["unmatched_active_alert"]) == 1


def test_f26_values_are_not_converted():
    result = reconcile_records(
        make_call_log(),
        make_active_alert([
            ("00123", "10 Main St", "West Chester", "PA",
             "39.9600", "-75.6050", "2026-02-09")
        ]),
        make_ops_report([
            ("123", "Example EMS", "2026-02-09")
        ]),
    )

    row = result["reconciled_calls"].iloc[0]

    assert row["Fnumber"] == "00123"
    assert row["Ops Report Match"] == "UNKNOWN - MANUAL REVIEW"
    assert row["Covering Agency"] == ""



def alert_row(f26, received, address="10 Main St"):
    return (f26, address, "West Chester", "PA", "39.96", "-75.605", received)


def test_eastern_timestamps_are_primary_dates_and_preserved_exactly():
    received = ["10/01/2026 01:26:29 EDT", " 11/01/2026 01:26:29 EST "]
    calls = reconcile_records(
        make_call_log(),
        make_active_alert([
            alert_row("00123", received[0]), alert_row("00124", received[1]),
        ]),
        make_ops_report([("00123", "", "2026-09-30 23:59:00")]),
    )["reconciled_calls"]

    assert calls["Dispatch Date"].tolist() == ["2026-10-01", "2026-11-01"]
    assert (calls["Dispatch Date Source"] == "Active Alert received").all()
    assert calls["Original Active Alert Received"].tolist() == received
    assert calls.loc[0, "Original Ops Dispatch Date"] == "2026-09-30 23:59:00"


def test_unusable_dates_are_labelled_for_review():
    row = reconcile_records(
        make_call_log([("00123", "10 Main St", "2026-02-09")]),
        make_active_alert([alert_row("00123", "garbage")]),
        make_ops_report([("00123", "", "also garbage")]),
    )["reconciled_calls"].iloc[0]

    assert row["Dispatch Date"] == ""
    assert row["Dispatch Date Source"] == "Date review required"
    assert row["Date Recovery Status"] == "DATE REVIEW REQUIRED"
    assert row["Original Active Alert Received"] == "garbage"
    assert row["Original Ops Dispatch Date"] == "also garbage"


def test_ops_date_is_not_used_for_duplicate_or_missing_active_alert_f26():
    calls = reconcile_records(
        make_call_log(),
        make_active_alert([
            alert_row("00123", None), alert_row("00123", None),
            alert_row(None, None),
        ]),
        make_ops_report([
            ("00123", "Example EMS", "2026-02-09"),
            ("", "Blank EMS", "2026-02-09"),
        ]),
    )["reconciled_calls"]

    assert (calls["Dispatch Date"] == "").all()
    assert (calls["Covering Agency"] == "").all()


def test_duplicates_in_both_sources_are_flagged_separately():
    calls = reconcile_records(
        make_call_log(),
        make_active_alert([
            alert_row("00123", None), alert_row("00123", None),
        ]),
        make_ops_report([("00123", "A", None), ("00123", "B", None)]),
    )["reconciled_calls"]

    assert calls["Active Alert Duplicate"].all()
    assert calls["Ops Report Duplicate"].all()


def test_whitespace_is_trimmed_without_converting_identifiers():
    calls = reconcile_records(
        make_call_log(),
        make_active_alert([alert_row("  00123 ", "2026-02-09")]),
        make_ops_report([("00123  ", "Example EMS", "2026-02-09")]),
    )["reconciled_calls"]

    assert calls.loc[0, "Fnumber"] == "00123"
    assert calls.loc[0, "cad_code"] == "  00123 "
    assert calls.loc[0, "Covering Agency"] == "Example EMS"


def test_source_rows_are_stable_for_blank_and_duplicate_f26():
    result = reconcile_records(
        make_call_log(),
        make_active_alert([
            alert_row("00123", "2026-02-09", "A"),
            alert_row("", "2026-02-09", "B"),
            alert_row("00123", "2026-02-09", "C"),
            alert_row(None, "2026-02-09", "D"),
        ]),
        make_ops_report(),
    )
    calls = result["reconciled_calls"]

    assert calls["Source Row"].tolist() == [2, 3, 4, 5]
    assert calls["Active Alert Address"].tolist() == ["A", "B", "C", "D"]
    assert result["duplicate_active_alert"]["Source Row"].tolist() == [2, 4]
    assert result["unmatched_active_alert"]["Source Row"].tolist() == [3, 5]


def test_each_ops_patient_entry_counts_as_a_call():
    calls = reconcile_records(
        make_call_log(),
        make_active_alert([
            alert_row("00101", "2026-02-09"),
            alert_row("00102", "2026-02-09"),
            alert_row("00103", "2026-02-09"),
            alert_row("", "2026-02-09"),
            alert_row("00104", "2026-02-09"),
            alert_row("00104", "2026-02-09"),
        ]),
        make_ops_report([
            ("00102", "", None), ("00102", "", None),
            ("00103", "", None),
            ("", "", None), ("", "", None),
            ("00104", "", None), ("00104", "", None),
        ]),
    )["reconciled_calls"]

    assert calls["Call Count"].tolist() == [1, 2, 1, 1, 1, 1]

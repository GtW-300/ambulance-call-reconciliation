import pandas as pd

from src.core.reconciliation import reconcile_records


def make_call_log(records):
    return pd.DataFrame(records, columns=[
        "Incident Number",
        "Incident Location",
        "Dispatch Date",
    ])


def make_active_alert(records):
    return pd.DataFrame(records, columns=[
        "cad_code",
        "address",
        "city",
        "state",
        "lat",
        "lon",
    ])


def make_ops_report(records):
    return pd.DataFrame(records, columns=[
        "EMS Response Number - eResponse.04",
        "Covering Other EMS Agency",
    ])


def test_matching_records():
    call_log = make_call_log([
        ("00123", "10 Main Street", "2026-01-01"),
    ])
    active_alert = make_active_alert([
        ("00123", "10 Main St", "West Chester", "PA", "39.9600", "-75.6050"),
    ])
    ops_report = make_ops_report([
        ("00123", "Example EMS"),
    ])

    result = reconcile_records(call_log, active_alert, ops_report)
    row = result["reconciled_calls"].iloc[0]

    assert row["Active Alert Match"] == "MATCHED"
    assert row["Active Alert Address"] == "10 Main St"
    assert row["Ops Report Match"] == "MATCHED"
    assert row["Covering Agency"] == "Example EMS"


def test_unmatched_call_log_record_is_retained():
    call_log = make_call_log([
        ("00999", "50 Unknown Road", "2026-01-01"),
    ])
    active_alert = make_active_alert([])
    ops_report = make_ops_report([])

    result = reconcile_records(call_log, active_alert, ops_report)

    assert len(result["reconciled_calls"]) == 1
    assert (
        result["reconciled_calls"].iloc[0]["Active Alert Match"]
        == "NO ACTIVE ALERT MATCH"
    )


def test_missing_ops_match_is_unknown():
    call_log = make_call_log([
        ("00123", "10 Main Street", "2026-01-01"),
    ])
    active_alert = make_active_alert([
        ("00123", "10 Main St", "West Chester", "PA", "39.9600", "-75.6050"),
    ])
    ops_report = make_ops_report([])

    result = reconcile_records(call_log, active_alert, ops_report)
    row = result["reconciled_calls"].iloc[0]

    assert row["Ops Report Match"] == "UNKNOWN - MANUAL REVIEW"
    assert row["Covering Agency"] == ""


def test_duplicate_call_log_records_are_retained():
    call_log = make_call_log([
        ("00123", "10 Main Street", "2026-01-01"),
        ("00123", "10 Main Street", "2026-01-02"),
    ])
    active_alert = make_active_alert([
        ("00123", "10 Main St", "West Chester", "PA", "39.9600", "-75.6050"),
    ])
    ops_report = make_ops_report([
        ("00123", ""),
    ])

    result = reconcile_records(call_log, active_alert, ops_report)

    assert len(result["reconciled_calls"]) == 2
    assert result["reconciled_calls"]["Call Log Duplicate"].all()
    assert len(result["duplicate_call_log"]) == 2


def test_duplicate_active_alert_records_are_flagged():
    call_log = make_call_log([
        ("00123", "10 Main Street", "2026-01-01"),
    ])
    active_alert = make_active_alert([
        ("00123", "10 Main St", "West Chester", "PA", "39.9600", "-75.6050"),
        ("00123", "12 Main St", "West Chester", "PA", "39.9601", "-75.6051"),
    ])
    ops_report = make_ops_report([])

    result = reconcile_records(call_log, active_alert, ops_report)
    row = result["reconciled_calls"].iloc[0]

    assert bool(row["Active Alert Duplicate"]) is True
    assert "DUPLICATE ACTIVE ALERT" in row["Active Alert Match"]
    assert len(result["duplicate_active_alert"]) == 2


def test_duplicate_ops_records_are_flagged():
    call_log = make_call_log([
        ("00123", "10 Main Street", "2026-01-01"),
    ])
    active_alert = make_active_alert([
        ("00123", "10 Main St", "West Chester", "PA", "39.9600", "-75.6050"),
    ])
    ops_report = make_ops_report([
        ("00123", "Example EMS"),
        ("00123", "Another EMS"),
    ])

    result = reconcile_records(call_log, active_alert, ops_report)
    row = result["reconciled_calls"].iloc[0]

    assert bool(row["Ops Report Duplicate"]) is True
    assert "DUPLICATE OPS REPORT" in row["Ops Report Match"]
    assert len(result["duplicate_ops_report"]) == 2


def test_active_alert_records_missing_from_call_log():
    call_log = make_call_log([])
    active_alert = make_active_alert([
        ("00123", "10 Main St", "West Chester", "PA", "39.9600", "-75.6050"),
    ])
    ops_report = make_ops_report([])

    result = reconcile_records(call_log, active_alert, ops_report)

    assert len(result["unmatched_active_alert"]) == 1
    assert result["unmatched_active_alert"].iloc[0]["cad_code"] == "00123"


def test_ops_agency_is_not_assigned_without_active_alert_match():
    call_log = make_call_log([
        ("00123", "10 Main Street", "2026-01-01"),
    ])
    active_alert = make_active_alert([])
    ops_report = make_ops_report([
        ("00123", "Example EMS"),
    ])

    result = reconcile_records(call_log, active_alert, ops_report)
    row = result["reconciled_calls"].iloc[0]

    assert row["Active Alert Match"] == "NO ACTIVE ALERT MATCH"
    assert row["Ops Report Match"] == "UNKNOWN - MANUAL REVIEW"
    assert row["Covering Agency"] == ""
    assert len(result["unmatched_ops_report"]) == 1


def test_ops_fnumber_without_active_alert_is_separately_flagged():
    call_log = make_call_log([])
    active_alert = make_active_alert([
        ("00123", "10 Main St", "West Chester", "PA", "39.9600", "-75.6050"),
    ])
    ops_report = make_ops_report([
        ("00999", "Example EMS"),
    ])

    result = reconcile_records(call_log, active_alert, ops_report)

    assert len(result["unmatched_ops_report"]) == 1
    assert (
        result["unmatched_ops_report"].iloc[0]["Review Reason"]
        == "NO ACTIVE ALERT FNUMBER MATCH"
    )


def test_blank_call_log_fnumber_is_flagged_not_counted_as_duplicate():
    call_log = make_call_log([
        ("", "10 Main Street", "2026-01-01"),
        ("", "20 Oak Road", "2026-01-02"),
    ])
    active_alert = make_active_alert([])
    ops_report = make_ops_report([])

    result = reconcile_records(call_log, active_alert, ops_report)
    calls = result["reconciled_calls"]

    assert len(calls) == 2
    assert calls["Call Log Fnumber Status"].eq(
        "MISSING FNUMBER - MANUAL REVIEW"
    ).all()
    assert not calls["Call Log Duplicate"].any()
    assert not calls["Active Alert Duplicate"].any()


def test_blank_ops_fnumber_is_flagged():
    call_log = make_call_log([])
    active_alert = make_active_alert([])
    ops_report = make_ops_report([
        ("", "Example EMS"),
    ])

    result = reconcile_records(call_log, active_alert, ops_report)

    assert len(result["unmatched_ops_report"]) == 1
    assert (
        result["unmatched_ops_report"].iloc[0]["Review Reason"]
        == "MISSING OPS FNUMBER"
    )


def test_duplicate_active_alert_prevents_ops_agency_assignment():
    call_log = make_call_log([
        ("00123", "10 Main Street", "2026-01-01"),
    ])
    active_alert = make_active_alert([
        ("00123", "10 Main St", "West Chester", "PA", "39.9600", "-75.6050"),
        ("00123", "12 Main St", "West Chester", "PA", "39.9601", "-75.6051"),
    ])
    ops_report = make_ops_report([
        ("00123", "Example EMS"),
    ])

    result = reconcile_records(call_log, active_alert, ops_report)
    row = result["reconciled_calls"].iloc[0]

    assert bool(row["Active Alert Duplicate"]) is True
    assert row["Ops Report Match"] == "UNKNOWN - MANUAL REVIEW"
    assert row["Covering Agency"] == ""


def test_duplicate_call_rows_remain_separate_after_reconciliation():
    call_log = make_call_log([
        ("00123", "10 Main Street", "2026-01-01"),
        ("00123", "10 Main Street", "2026-01-02"),
        ("00123", "10 Main Street", "2026-01-03"),
    ])
    active_alert = make_active_alert([
        ("00123", "10 Main St", "West Chester", "PA", "39.9600", "-75.6050"),
    ])
    ops_report = make_ops_report([
        ("00123", ""),
    ])

    result = reconcile_records(call_log, active_alert, ops_report)

    assert len(result["reconciled_calls"]) == 3
    assert len(result["duplicate_call_log"]) == 3



import pandas as pd

from src.reports.report_generator import (
    generate_municipality_summary,
    generate_exception_summary,
)


def make_calls():
    return pd.DataFrame([
        {
            "Verified Municipality": "West Goshen",
            "Geographic Verification": "VERIFIED",
            "Dispatch Date": "2026-01-05",
            "Covering Agency": "",
        },
        {
            "Verified Municipality": "West Goshen",
            "Geographic Verification": "VERIFIED",
            "Dispatch Date": "2026-01-10",
            "Covering Agency": "Example EMS",
        },
        {
            "Verified Municipality": "West Chester",
            "Geographic Verification": "VERIFIED",
            "Dispatch Date": "2026-01-15",
            "Covering Agency": "",
        },
        {
            "Verified Municipality": "West Goshen",
            "Geographic Verification": "VERIFIED",
            "Dispatch Date": "2026-02-05",
            "Covering Agency": "",
        },
        {
            "Verified Municipality": None,
            "Geographic Verification": "MANUAL REVIEW - ADDRESS VERIFICATION",
            "Dispatch Date": "2026-02-10",
            "Covering Agency": "",
        },
    ])


def test_monthly_municipality_counts():
    summary = generate_municipality_summary(make_calls())

    january = summary[
        (summary["Municipality"] == "West Goshen")
        & (summary["Reporting Month"] == "2026-01")
    ].iloc[0]

    assert january["Monthly Calls"] == 2


def test_percentage_of_verified_calls():
    summary = generate_municipality_summary(make_calls())

    january = summary[
        summary["Reporting Month"] == "2026-01"
    ]

    west_goshen = january[
        january["Municipality"] == "West Goshen"
    ].iloc[0]

    assert west_goshen["Percentage of Verified Calls"] == 66.66666666666666


def test_covering_calls_counted():
    summary = generate_municipality_summary(make_calls())

    january = summary[
        (summary["Municipality"] == "West Goshen")
        & (summary["Reporting Month"] == "2026-01")
    ].iloc[0]

    assert january["Covering Calls"] == 1


def test_ytd_counts_accumulate():
    summary = generate_municipality_summary(make_calls())

    february = summary[
        (summary["Municipality"] == "West Goshen")
        & (summary["Reporting Month"] == "2026-02")
    ].iloc[0]

    assert february["YTD Calls"] == 3


def test_unverified_calls_excluded_from_official_totals():
    summary = generate_municipality_summary(make_calls())

    assert summary["Monthly Calls"].sum() == 4


def test_ytd_resets_for_new_calendar_year():
    calls = pd.DataFrame([
        {
            "Verified Municipality": "West Goshen",
            "Geographic Verification": "VERIFIED",
            "Dispatch Date": "2026-12-15",
            "Covering Agency": "",
        },
        {
            "Verified Municipality": "West Goshen",
            "Geographic Verification": "VERIFIED",
            "Dispatch Date": "2027-01-05",
            "Covering Agency": "",
        },
    ])

    summary = generate_municipality_summary(calls)

    january_2027 = summary[
        summary["Reporting Month"] == "2027-01"
    ].iloc[0]

    assert january_2027["YTD Calls"] == 1


def test_exception_summary():
    summary = generate_exception_summary(make_calls())

    manual_review = summary[
        summary["Geographic Verification"]
        == "MANUAL REVIEW - ADDRESS VERIFICATION"
    ].iloc[0]

    assert manual_review["Call Count"] == 1

def test_detailed_exception_register_ignores_obsolete_call_log_checks():
    from src.reports.report_generator import generate_exception_records

    calls = pd.DataFrame([
        {
            "Fnumber": "1001",
            "Active Alert Address": "123 MAIN ST",
            "Dispatch Date": "2026-01-05",
            "Active Alert Match": "MASTER RECORD",
            "Call Log Duplicate": True,
            "Active Alert Duplicate": False,
            "Ops Report Match": "MATCHED",
            "Geographic Verification": "VERIFIED",
            "Covering Agency": "",
        },
        {
            "Fnumber": "1002",
            "Active Alert Address": "456 OAK RD",
            "Dispatch Date": "2026-01-06",
            "Active Alert Match": "MASTER RECORD",
            "Call Log Duplicate": False,
            "Active Alert Duplicate": False,
            "Ops Report Match": "UNKNOWN - MANUAL REVIEW",
            "Geographic Verification": "MANUAL REVIEW - ADDRESS VERIFICATION",
            "Covering Agency": "",
        },
    ])

    exceptions = generate_exception_records(calls)
    types = set(exceptions["Exception Type"])

    # Call Log matching and duplicate status are not reconciliation exceptions.
    assert "DUPLICATE CALL LOG FNUMBER" not in types
    assert "ACTIVE ALERT MATCH FAILURE" not in types

    # Actual Ops Report and geographic issues remain reportable.
    assert "OPS REPORT MATCH FAILURE" in types
    assert "GEOGRAPHIC REVIEW" in types

    assert "1001" not in exceptions["Fnumber"].values
    assert "1002" in exceptions["Fnumber"].values


def test_detailed_exception_register_includes_unmatched_source_rows():
    from src.reports.report_generator import generate_exception_records

    calls = pd.DataFrame([
        {
            "Fnumber": "1001",
            "Active Alert Match": "MATCHED",
            "Call Log Duplicate": False,
            "Active Alert Duplicate": False,
            "Ops Report Match": "MATCHED",
            "Geographic Verification": "VERIFIED",
            "Covering Agency": "",
        }
    ])

    results = {
        "unmatched_active_alert": pd.DataFrame([
            {"cad_code": "2001", "address": "10 MAIN ST",
             "Review Reason": "NO CALL LOG MATCH"}
        ]),
        "unmatched_ops_report": pd.DataFrame([
            {"EMS Response Number - eResponse.04": "3001",
             "Covering Other EMS Agency": "Example EMS",
             "Review Reason": "NO ACTIVE ALERT FNUMBER MATCH"}
        ]),
        "duplicate_active_alert": pd.DataFrame(),
        "duplicate_ops_report": pd.DataFrame(),
    }

    exceptions = generate_exception_records(calls, results)

    assert "UNMATCHED ACTIVE ALERT RECORD" in exceptions["Exception Type"].values
    assert "UNMATCHED OPS REPORT RECORD" in exceptions["Exception Type"].values
    assert "2001" in exceptions["Fnumber"].values
    assert "3001" in exceptions["Fnumber"].values


def test_detailed_exception_register_empty_when_everything_is_verified():
    from src.reports.report_generator import generate_exception_records

    calls = pd.DataFrame([
        {
            "Fnumber": "1001",
            "Active Alert Match": "MATCHED",
            "Call Log Duplicate": False,
            "Active Alert Duplicate": False,
            "Ops Report Match": "MATCHED",
            "Geographic Verification": "VERIFIED",
            "Covering Agency": "",
        }
    ])

    exceptions = generate_exception_records(calls)

    assert exceptions.empty
    assert "Exception Type" in exceptions.columns



def test_mixed_date_formats_are_included_in_monthly_totals():
    calls = make_calls()
    calls.loc[0, "Dispatch Date"] = "1/5/2026"
    calls.loc[1, "Dispatch Date"] = "2026-01-10"

    summary = generate_municipality_summary(calls)

    january = summary[
        (summary["Municipality"] == "West Goshen")
        & (summary["Reporting Month"] == "2026-01")
    ].iloc[0]

    assert january["Monthly Calls"] == 2


def test_invalid_dispatch_date_stops_official_reporting():
    import pytest

    calls = make_calls()
    calls.loc[0, "Dispatch Date"] = "not-a-date"

    with pytest.raises(ValueError, match="invalid Dispatch Date"):
        generate_municipality_summary(calls)


def test_two_patients_count_as_two_calls():
    calls = make_calls()
    calls["Call Count"] = [1, 2, 1, None, 5]

    summary = generate_municipality_summary(calls)
    row = summary[
        (summary["Municipality"] == "West Goshen")
        & (summary["Reporting Month"] == "2026-01")
    ].iloc[0]

    assert row["Monthly Calls"] == 3
    assert row["Covering Calls"] == 2
    assert row["Percentage of Verified Calls"] == 75
    # The unverified record's count of 5 stays out of the totals.
    assert summary["Monthly Calls"].sum() == 5

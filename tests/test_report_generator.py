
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

from datetime import datetime

import pandas as pd
import pytest

from src.core.source_dates import normalize_source_date


@pytest.mark.parametrize(("value", "expected"), [
    # Active Alert exports.
    ("10/01/2026 01:26:29 EDT", "2026-10-01"),
    ("11/01/2026 01:26:29 EST", "2026-11-01"),
    # Whitespace, case, and time variations.
    ("  10/01/2026   01:26:29   EDT  ", "2026-10-01"),
    ("10/01/2026\u00a001:26:29\tedt", "2026-10-01"),
    ("10/01/2026 01:26:29EDT", "2026-10-01"),
    ("10/1/2026 1:26 AM EDT", "2026-10-01"),
    ("10/01/2026 11:59:59PM", "2026-10-01"),
    ("10/01/2026 01:26:29", "2026-10-01"),
    ("10/01/2026", "2026-10-01"),
    ("1/5/26 10:25", "2026-01-05"),
    # Ops Report and ISO exports.
    ("2026-10-01 01:26:29", "2026-10-01"),
    ("2026-10-01T01:26:29", "2026-10-01"),
    ("2026-10-01T01:26:29.123456-04:00", "2026-10-01"),
    ("January 17, 2026", "2026-01-17"),
    # Native Excel and pandas values.
    (datetime(2026, 10, 1, 1, 26), "2026-10-01"),
    (pd.Timestamp("2026-10-01 23:59", tz="America/New_York"), "2026-10-01"),
    ("02/29/2028 12:00:00 EST", "2028-02-29"),
])
def test_supported_dates(value, expected):
    assert normalize_source_date(value) == expected


@pytest.mark.parametrize("value", [
    None, float("nan"), pd.NaT, pd.NA, "", "   ",
    "not-a-date", "unknown date", "EDT", "01:26:29 EDT",
    "13/01/2026 01:26:29 EDT",
    "02/30/2026 01:26:29 EDT",
    "10/01/2026 25:00:00 EDT",
    "10/01/2026 01:26:29 EDT extra",
    "call 10/01/2026",
    "46296.06",
    "01/01/1900 00:00:00",
])
def test_blank_and_invalid_values_are_not_dates(value):
    assert normalize_source_date(value) is None


@pytest.mark.parametrize("value", [
    "10/01/2026 01:26:29 PDT",
    "10/01/2026 01:26:29 UTC",
    "10/01/2026 01:26:29 XYZ",
    "2026-10-01T01:26:29Z",
    "2026-10-01T01:26:29+00:00",
])
def test_unexpected_time_zones_require_review(value):
    assert normalize_source_date(value) is None


@pytest.mark.parametrize(("value", "expected"), [
    # Clocks go back on 1 November 2026: 01:30 happens twice.
    ("10/31/2026 23:59:59 EDT", "2026-10-31"),
    ("11/01/2026 00:00:00 EDT", "2026-11-01"),
    ("11/01/2026 01:30:00 EDT", "2026-11-01"),
    ("11/01/2026 01:30:00 EST", "2026-11-01"),
    ("11/01/2026 23:59:59 EST", "2026-11-01"),
    # Clocks go forward on 8 March 2026.
    ("03/08/2026 01:59:59 EST", "2026-03-08"),
    ("03/08/2026 03:00:00 EDT", "2026-03-08"),
    ("12/31/2026 23:59:59 EST", "2026-12-31"),
])
def test_displayed_calendar_date_never_shifts(value, expected):
    assert normalize_source_date(value) == expected

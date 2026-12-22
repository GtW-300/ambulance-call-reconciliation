"""Strict parsing of the date text supplied by the source systems.

The application reports on the calendar date displayed by the source system.
Nothing here converts between time zones, so a date can never shift.
"""

import re
from datetime import date, datetime
from typing import Any

import pandas as pd


ACTIVE_ALERT_DATE_SOURCE = "Active Alert received"
OPS_DATE_SOURCE = "Ops Report eTimes.03"
DATE_REVIEW_SOURCE = "Date review required"
DATE_REVIEW_STATUS = "DATE REVIEW REQUIRED"

# Labels that mean "Eastern local time". Any other zone would make the
# displayed date a different local date in some cases, so it goes to review.
_EASTERN_LABEL = re.compile(r"(?<=[\dMm])\s*(?:EDT|EST)$", re.IGNORECASE)
_EASTERN_OFFSET = re.compile(r"(?<=:\d\d)\s*-0[45]:?00$")
_FRACTION = re.compile(r"(?<=:\d\d)\.\d+")
_MERIDIEM = re.compile(r"(?<=\d)\s*([AP])\.?M\.?$", re.IGNORECASE)

# Slash and dash dates are month first, as both source systems export them.
_DATE_FORMATS = (
    "%m/%d/%Y",
    "%Y-%m-%d",
    "%m-%d-%Y",
    "%Y/%m/%d",
    "%m/%d/%y",
    "%B %d, %Y",
    "%b %d, %Y",
)
_TIME_FORMATS = (
    "",
    " %H:%M:%S",
    " %H:%M",
    " %I:%M:%S %p",
    " %I:%M %p",
)
_FORMATS = tuple(d + t for d in _DATE_FORMATS for t in _TIME_FORMATS)

# Earlier years are system placeholders such as 01/01/1900.
_EARLIEST_YEAR = 2000


def is_blank(value: Any) -> bool:
    """Report whether a source cell holds no value."""
    return value is None or bool(pd.isna(value)) or not str(value).strip()


def pending_date_review(calls: pd.DataFrame) -> pd.Series:
    """Mark records with no date that are explicitly flagged for review."""
    if "Date Recovery Status" not in calls.columns:
        return pd.Series(False, index=calls.index)

    return (
        calls["Date Recovery Status"].eq(DATE_REVIEW_STATUS).fillna(False)
        & calls["Dispatch Date"].map(is_blank)
    ).astype(bool)


def normalize_source_date(value: Any) -> str | None:
    """
    Return the displayed calendar date as YYYY-MM-DD, or None if unusable.

    The supplied value is never modified. Unrecognized text, impossible
    dates, and unexpected time zones return None so they reach review.
    """
    if is_blank(value):
        return None

    if isinstance(value, (datetime, date)):
        parsed = value
    else:
        parsed = _parse_text(str(value))

    if parsed is None or parsed.year < _EARLIEST_YEAR:
        return None

    return f"{parsed.year:04d}-{parsed.month:02d}-{parsed.day:02d}"


def _parse_text(value: str) -> datetime | None:
    text = " ".join(value.split())
    text = re.sub(r"(?<=\d)T(?=\d)", " ", text)
    text = _FRACTION.sub("", text)
    text = _EASTERN_LABEL.sub("", text)
    text = _EASTERN_OFFSET.sub("", text)
    text = _MERIDIEM.sub(lambda match: f" {match.group(1)}M", text)

    for date_format in _FORMATS:
        try:
            return datetime.strptime(text, date_format)
        except ValueError:
            continue

    return None

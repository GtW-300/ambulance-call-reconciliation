import json
import re
from datetime import datetime
from typing import Any

import pandas as pd

from src.core.ollama_assistant import get_local_client, load_ai_settings
from src.core.source_dates import is_blank, normalize_source_date


DATE_COLUMN = "Dispatch Date"

# Separate month, day, and year fields stop the model from swapping them.
# Each date is its own request because the small local model returns nothing
# useful for lists. The limit keeps a damaged workbook from delaying review.
MAX_AI_RECORDS = 50

AI_INSTRUCTIONS = (
    "You read dispatch dates typed in unusual formats. Copy the calendar date "
    "that is written in the text as month, day, and year numbers. In a numeric "
    "date the first number is the month and the second is the day. Ignore the time of day and any time zone label; "
    "never convert the time. If the text does not contain a complete date, "
    "return null for all three. Never guess.\n"
    "Examples:\n"
    "'07/04/2025 13:05:00 EDTT' is month 7, day 4, year 2025.\n"
    "'Mon 7 July 2025 0815 hrs' is month 7, day 7, year 2025.\n"
    "'pending' is null."
)

# Constraining the reply stops the model from echoing the request.
AI_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "reason": {"type": "string"},
        "month": {"type": ["integer", "null"]},
        "day": {"type": ["integer", "null"]},
        "year": {"type": ["integer", "null"]},
    },
    "required": ["reason", "month", "day", "year"],
}


def _parse_date(value: Any):
    """Parse a date locally without changing the original source value."""
    normalized = normalize_source_date(value)
    return pd.Timestamp(normalized) if normalized else pd.NaT


def _is_ambiguous_numeric_date(value: Any) -> bool:
    """Detect numeric dates that have two different valid interpretations."""
    if not isinstance(value, str):
        return False

    value = value.strip()

    if not re.fullmatch(r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}", value):
        return False

    month_first = pd.to_datetime(
        value, errors="coerce", format="mixed", dayfirst=False
    )
    day_first = pd.to_datetime(
        value, errors="coerce", format="mixed", dayfirst=True
    )

    if pd.isna(month_first) or pd.isna(day_first):
        return False

    return month_first.date() != day_first.date()


def _validate_ai_date(value: Any):
    """Accept only an exact, valid YYYY-MM-DD date from Ollama."""
    if not isinstance(value, str):
        return None

    try:
        parsed = datetime.strptime(value.strip(), "%Y-%m-%d")
        return parsed.strftime("%Y-%m-%d")
    except ValueError:
        return None


def _is_supported_by_text(suggested_date, original: str) -> bool:
    """Reject a suggestion that does not restate the date in the source text."""
    if suggested_date is None:
        return False

    parsed = datetime.strptime(suggested_date, "%Y-%m-%d")
    numeric = re.search(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4}|\d{2})\b", original)

    # Source systems write numeric dates month first.
    if numeric and not re.search(r"\d{4}[/-]\d{1,2}[/-]\d", original):
        month, day, year = (int(part) for part in numeric.groups())
        return (parsed.month, parsed.day, parsed.year % 100) == (
            month, day, year % 100
        )

    numbers = {int(number) for number in re.findall(r"\d+", original)}

    has_month = (
        parsed.month in numbers
        or parsed.strftime("%b").lower() in original.lower()
    )

    return has_month and parsed.day in numbers and bool(
        {parsed.year, parsed.year % 100} & numbers
    )


def _request_ai_suggestions(records, client=None):
    """Ask local Ollama to interpret only flagged date values."""
    if not records:
        return {}

    settings = load_ai_settings()

    if not settings.get("enabled", False):
        return {}

    if client is None:
        client = get_local_client()

    model = settings.get("model", "llama3.2:3b")
    suggestions = {}

    for record in records[:MAX_AI_RECORDS]:
        original = record["original_date"]

        try:
            response = client.chat(
                model=model,
                messages=[
                    {"role": "system", "content": AI_INSTRUCTIONS},
                    {"role": "user", "content": f"Text: '{original}'"},
                ],
                format=AI_RESPONSE_SCHEMA,
                options={"temperature": 0},
            )
            result = json.loads(response.message.content)
            suggested = _validate_ai_date(
                f"{result['year']:04d}-{result['month']:02d}-"
                f"{result['day']:02d}"
            )
        except Exception:
            # AI failure must never prevent the original data being preserved.
            continue

        if _is_supported_by_text(suggested, original):
            suggestions[record["row"]] = {
                "suggested_date": suggested,
                "reason": str(result.get("reason", ""))[:500],
            }

    return suggestions


def analyze_dispatch_dates(
    calls: pd.DataFrame,
    client=None,
) -> dict:
    """
    Identify invalid or ambiguous dispatch dates and request AI suggestions.

    Original source values are never modified.
    AI suggestions are never automatically applied.

    Review records are identified by Source Row, never by F26, and show
    the original source text rather than the empty normalized date.
    """
    if DATE_COLUMN not in calls.columns:
        raise ValueError(
            f"Calls are missing the required {DATE_COLUMN} column."
        )

    parsed_dates = calls[DATE_COLUMN].apply(_parse_date)
    flagged = []
    review_records = []

    for position, (index, original) in enumerate(
        calls[DATE_COLUMN].items()
    ):
        call = calls.iloc[position]

        if is_blank(original):
            original = call.get("Original Active Alert Received", original)

        if is_blank(original):
            status = "MISSING DATE"
            original = ""
        elif _is_ambiguous_numeric_date(original):
            status = "AMBIGUOUS DATE"
        elif pd.isna(parsed_dates.iloc[position]):
            status = "UNPARSEABLE DATE"
        else:
            continue

        row_number = int(call.get("Source Row", position + 2))

        # AI may only interpret text that exists. It never sees blank dates,
        # and it cannot settle a numeric date with two valid readings.
        if status == "UNPARSEABLE DATE":
            flagged.append({
                "row": row_number,
                "original_date": str(original),
                "status": status,
            })

        def context(column):
            value = call.get(column, "")
            return "" if is_blank(value) else str(value)

        review_records.append({
            "Source Row": row_number,
            "Fnumber": context("Fnumber"),
            "Address": context("Active Alert Address"),
            "Original Date": str(original),
            "Original Ops Date": context("Original Ops Dispatch Date"),
            "Ops Match Detail": context("Ops Match Detail"),
            "Issue": status,
            "AI Suggested Date": "",
            "AI Explanation": "",
            "Review Status": "NOT REVIEWED",
        })

    suggestions = (
        _request_ai_suggestions(flagged, client=client)
        if flagged else {}
    )

    for record in review_records:
        suggestion = suggestions.get(record["Source Row"], {})

        record["AI Suggested Date"] = suggestion.get(
            "suggested_date"
        ) or ""

        record["AI Explanation"] = suggestion.get("reason", "")

    return {
        "parsed_dates": parsed_dates,
        "review_records": pd.DataFrame(review_records),
        "has_blocking_issues": bool(review_records),
        "flagged_count": len(review_records),
    }


import json
import re
from datetime import datetime
from typing import Any

import pandas as pd

from src.core.ollama_assistant import get_local_client, load_ai_settings
from src.core.source_dates import is_blank, normalize_source_date


DATE_COLUMN = "Dispatch Date"
MAX_AI_BATCH_SIZE = 20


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
    """Reject a suggestion whose day or year is absent from the source text."""
    if suggested_date is None:
        return False

    parsed = datetime.strptime(suggested_date, "%Y-%m-%d")
    numbers = {int(number) for number in re.findall(r"\d+", original)}

    return parsed.day in numbers and bool(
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

    for start in range(0, len(records), MAX_AI_BATCH_SIZE):
        batch = records[start:start + MAX_AI_BATCH_SIZE]

        prompt = {
            "records": batch,
            "instructions": [
                "Interpret the supplied dispatch date values cautiously.",
                "Return dates only when the original text clearly supports one date.",
                "Do not invent missing dates.",
                "Do not infer dates from row order or incident numbers.",
                "Do not resolve ambiguous numeric dates such as 03/04/2026.",
                "Do not interpret relative dates such as yesterday without a reference date.",
                "Return null when the date is ambiguous or unsupported.",
                "Use YYYY-MM-DD for a supported date.",
                "Preserve the supplied row number in every result.",
            ],
            "required_response": {
                "results": [
                    {
                        "row": 1,
                        "normalized_date": "YYYY-MM-DD or null",
                        "reason": "Brief explanation",
                    }
                ]
            },
        }

        try:
            response = client.chat(
                model=model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a cautious data-quality assistant. "
                            "You must not guess dates. Return valid JSON only."
                        ),
                    },
                    {
                        "role": "user",
                        "content": json.dumps(prompt),
                    },
                ],
                format="json",
                options={"temperature": 0},
            )

            result = json.loads(response.message.content)

            if not isinstance(result, dict):
                continue

            returned = result.get("results", [])

            if not isinstance(returned, list):
                continue

            allowed_rows = {
                item["row"]: item["original_date"] for item in batch
            }

            for item in returned:
                if not isinstance(item, dict):
                    continue

                row_number = item.get("row")

                if row_number not in allowed_rows:
                    continue

                suggested = _validate_ai_date(item.get("normalized_date"))

                if not _is_supported_by_text(
                    suggested, allowed_rows[row_number]
                ):
                    continue

                suggestions[row_number] = {
                    "suggested_date": suggested,
                    "reason": str(item.get("reason", ""))[:500],
                }

        except Exception:
            # AI failure must never prevent the original data being preserved.
            continue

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


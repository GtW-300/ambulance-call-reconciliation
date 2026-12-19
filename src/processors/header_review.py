import json

import pandas as pd

from src.processors.header_mapper import (
    HEADER_ALIASES,
    map_headers,
    normalize_header,
)
from src.processors.ai_header_mapper import suggest_header_mapping


def map_headers_with_ai_review(dataframe, source, required_fields):
    """
    Apply deterministic header mappings first.
    If required fields remain missing, request AI suggestions.
    AI suggestions are never automatically applied.
    """
    result = map_headers(dataframe, source)

    missing = [
        field for field in required_fields
        if field not in result.columns
    ]

    result.attrs["ai_header_suggestions"] = []

    if not missing:
        return result

    aliases = HEADER_ALIASES[source]

    recognized = set()

    for canonical, variations in aliases.items():
        recognized.add(normalize_header(canonical))
        recognized.update(normalize_header(value) for value in variations)

    original_headers = result.attrs.get(
        "original_headers",
        list(dataframe.columns)
    )

    unknown_headers = [
        header for header in original_headers
        if normalize_header(header) not in recognized
    ]

    if unknown_headers:
        try:
            ai_result = suggest_header_mapping(
                headers=unknown_headers,
                canonical_fields=missing,
                source=source,
            )

            result.attrs["ai_header_suggestions"] = (
                ai_result.get("suggestions", [])
            )
            result.attrs["ai_header_status"] = ai_result.get(
                "status",
                "AI UNAVAILABLE - MANUAL REVIEW"
            )

        except Exception:
            result.attrs["ai_header_status"] = (
                "AI UNAVAILABLE - MANUAL REVIEW"
            )

    return result


def format_header_error(source, missing, dataframe):
    """Create a useful error including unapproved AI suggestions."""
    message = (
        f"{source} is missing required columns: {', '.join(missing)}."
    )

    suggestions = dataframe.attrs.get("ai_header_suggestions", [])

    if suggestions:
        message += "\n\nAI suggestions - MANUAL REVIEW REQUIRED:"

        for suggestion in suggestions:
            message += (
                f"\n  '{suggestion['original_header']}' "
                f"may correspond to '{suggestion['canonical_field']}'"
                f" — {suggestion.get('reason', '')}"
            )

        message += (
            "\n\nNo AI suggestions were applied. "
            "Correct the source spreadsheet and import it again."
        )

    else:
        status = dataframe.attrs.get("ai_header_status")

        if status:
            message += f"\nAI header review status: {status}"

        message += (
            "\nCorrect the source headers and import the file again."
        )

    return message

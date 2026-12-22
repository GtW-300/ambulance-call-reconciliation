"""Prepare and apply manual review of calls with no confirmed municipality."""

from difflib import SequenceMatcher

import pandas as pd

from src.core.config_loader import get_municipalities
from src.core.geographic_verification import LOCATION_UNKNOWN
from src.core.ollama_assistant import (
    extract_house_number,
    suggest_address_matches,
)
from src.core.source_dates import is_blank
from src.processors.address_verifier import STREET_SUFFIXES, normalize_address

REVIEW_STATUSES = (LOCATION_UNKNOWN, "MANUAL MUNICIPALITY REVIEW")
AI_COLUMNS = (
    "AI Suggested Address",
    "AI Suggested Municipality",
    "AI Explanation",
)
MANUAL_SOURCE = "Manual review"

# Each suggestion is one local AI request, so a damaged workbook is limited.
MAX_AI_RECORDS = 50
MAX_CANDIDATES = 8
MIN_SIMILARITY = 0.6


def _street_name(normalized: str) -> str:
    """Drop the house number and street type, which match by coincidence."""
    words = normalized.split()[1:]

    if len(words) > 1 and words[-1] in STREET_SUFFIXES.values():
        words = words[:-1]

    return " ".join(words)


def find_candidates(address, address_reference) -> dict[str, str]:
    """
    Return similar county addresses, best first, with their municipalities.

    Only addresses with the same house number are considered, and only the
    street names are compared.
    """
    normalized = normalize_address(address)
    number = extract_house_number(normalized)

    if number is None:
        return {}

    known = address_reference["NORMALIZED_ADDRESS"]
    same_number = address_reference[known.str.startswith(f"{number} ")]
    scored = []

    for row in same_number[
        ["NORMALIZED_ADDRESS", "REPORTING_MUNICIPALITY"]
    ].drop_duplicates().itertuples(index=False):
        score = SequenceMatcher(
            None, _street_name(normalized), _street_name(row[0])
        ).ratio()

        if score >= MIN_SIMILARITY:
            scored.append((score, f"{row[0]}, {row[1]}", row[1]))

    scored.sort(key=lambda item: (-item[0], item[1]))

    return {label: town for _, label, town in scored[:MAX_CANDIDATES]}


def build_location_review(calls, address_reference, client=None):
    """List the calls to review, with a local AI suggestion where possible."""
    approved = get_municipalities()
    pending = calls[calls["Geographic Verification"].isin(REVIEW_STATUSES)]
    records = []
    requests = 0

    for _, call in pending.iterrows():
        status = call["Geographic Verification"]
        address = call["Active Alert Address"]
        record = {
            "Source Row": int(call["Source Row"]),
            "Fnumber": call["Fnumber"],
            "Address": "" if is_blank(address) else str(address),
            "City": (
                "" if is_blank(call["Active Alert City"])
                else str(call["Active Alert City"])
            ),
            "Issue": status,
            "Coordinate Municipality": call["Verified Municipality"] or "",
            "Coordinate Verification": call["Coordinate Verification"],
            "Address Verification": call["Address Verification"],
            "AI Suggested Address": "",
            "AI Suggested Municipality": "",
            "AI Explanation": "",
        }

        if status == LOCATION_UNKNOWN and requests < MAX_AI_RECORDS:
            candidates = find_candidates(record["Address"], address_reference)

            if candidates:
                requests += 1
                result = suggest_address_matches(
                    record["Address"], list(candidates), client=client,
                    city=record["City"],
                )

                for label in result["suggestions"][:1]:
                    record["AI Suggested Address"] = label
                    record["AI Explanation"] = result["reason"]

                    if candidates[label] in approved:
                        record["AI Suggested Municipality"] = candidates[label]

        records.append(record)

    return pd.DataFrame(records)


def apply_location_review(calls, review, decisions) -> None:
    """Record the reviewer's municipalities. Unanswered calls stay flagged."""
    approved = get_municipalities()

    for _, record in review.iterrows():
        row_number = record["Source Row"]
        target = calls["Source Row"].eq(row_number)
        municipality = decisions.get(row_number)

        for column in AI_COLUMNS:
            calls.loc[target, column] = record[column]

        if is_blank(municipality):
            continue

        if municipality not in approved:
            raise ValueError(
                f"Location review for Active Alert row {row_number} has an "
                f"unapproved municipality: {municipality}."
            )

        calls.loc[target, "Verified Municipality"] = municipality
        calls.loc[target, "Geographic Verification"] = "VERIFIED"
        calls.loc[target, "Municipality Source"] = MANUAL_SOURCE
        calls.loc[target, "Location Review Note"] = (
            f"Municipality chosen by a reviewer. Was: {record['Issue']}."
        )

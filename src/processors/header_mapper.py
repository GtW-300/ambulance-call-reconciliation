import re
import pandas as pd


HEADER_ALIASES = {
    "call_log": {
        "Incident Number": [
            "Incident #",
            "Incident No",
            "Incident Number",
            "FNumber",
            "F Number",
            "Call Number",
        ],
        "Incident Location": [
            "Address",
            "Location",
            "Incident Address",
            "Call Location",
        ],
        "Dispatch Date": [
            "Call Date",
            "Date Dispatched",
            "Dispatch Date",
            "Date of Dispatch",
        ],
    },
    "active_alert": {
        "cad_code": [
            "CAD Code",
            "CAD Number",
            "Incident Number",
            "Call Number",
            "FNumber",
            "F Number",
        ],
        "received": [
            "Received Date",
            "Date Received",
            "Received Date/Time",
        ],
        "address": [
            "Incident Address",
            "Street Address",
            "Location",
        ],
        "city": [
            "Municipality",
            "Town",
        ],
        "state": [
            "State Code",
        ],
        "lat": [
            "Latitude",
        ],
        "lon": [
            "Longitude",
            "Long",
        ],
    },
    "ops_report": {
        "Covering Other EMS Agency": [
            "Covering Agency",
            "Other EMS Agency",
            "Covering EMS Agency",
        ],
    },
}


def normalize_header(header):
    """Normalize a header for comparison without changing source data."""
    return re.sub(r"[^A-Z0-9]", "", str(header).upper())


def map_headers(dataframe, source):
    """
    Map recognized header variations to canonical column names.

    Original source headers are recorded in dataframe.attrs.
    The Ops Report Fnumber field is deliberately never remapped.
    """

    if source not in HEADER_ALIASES:
        raise ValueError(f"Unknown source type: {source}")

    result = dataframe.copy()
    original_columns = list(result.columns)
    mapping = {}

    aliases = HEADER_ALIASES[source]

    for canonical, variations in aliases.items():
        accepted = {
            normalize_header(canonical),
            *[normalize_header(value) for value in variations],
        }

        matches = [
            column for column in original_columns
            if normalize_header(column) in accepted
        ]

        if len(matches) > 1:
            raise ValueError(
                f"Ambiguous headers for '{canonical}': {matches}"
            )

        if len(matches) == 1:
            original = matches[0]

            if original != canonical:
                mapping[original] = canonical

    # The Ops Report Fnumber must match its exact configured header.
    if source == "ops_report":
        required_fnumber = "EMS Response Number - eResponse.04"

        if required_fnumber not in original_columns:
            raise ValueError(
                "Ops Report must contain the exact Fnumber column: "
                + required_fnumber
            )

    result = result.rename(columns=mapping)
    result.attrs["original_headers"] = original_columns
    result.attrs["header_mapping"] = mapping

    return result

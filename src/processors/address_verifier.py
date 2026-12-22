import re
import geopandas as gpd
from src.core.municipality_verifier import normalize_municipality_name
from src.core.resource_paths import resource_path
from pathlib import Path


GIS_FILE = resource_path("gis_data", "site_address_points.geojson")

STREET_SUFFIXES = {
    "STREET": "ST",
    "ROAD": "RD",
    "AVENUE": "AVE",
    "DRIVE": "DR",
    "LANE": "LN",
    "COURT": "CT",
    "CIRCLE": "CIR",
    "BOULEVARD": "BLVD",
    "HIGHWAY": "HWY",
    "TURNPIKE": "TPKE",
    "TRAIL": "TRL",
    "PIKE": "PIKE",
    "PLACE": "PL",
    "TERRACE": "TER",
    "PARKWAY": "PKWY",
    "WAY": "WAY",
    "SQUARE": "SQ",
    "RUN": "RN",
    "ALLEY": "AL",
    # Short forms used by the county address points.
    "AV": "AVE",
    "BL": "BLVD",
    "CI": "CIR",
    "HW": "HWY",
    "LA": "LN",
    "PK": "PIKE",
    "PW": "PKWY",
    "TC": "TER",
    "TR": "TRL",
    "WY": "WAY",
}


def normalize_address(address: str) -> str:
    """Normalize common address formatting differences."""

    if not isinstance(address, str) or not address.strip():
        return ""

    normalized = address.upper().strip()
    normalized = re.sub(r"[.,#]", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized)

    words = normalized.split()

    words = [
        STREET_SUFFIXES.get(word, word)
        for word in words
    ]

    return " ".join(words)


def load_address_reference() -> gpd.GeoDataFrame:
    """Load current Chester County address points."""

    if not GIS_FILE.exists():
        raise FileNotFoundError(
            f"Address reference file not found: {GIS_FILE}"
        )

    addresses = gpd.read_file(GIS_FILE)

    required_columns = {
        "FULL_ADDRESS",
        "MUNI_NAME_FULL",
        "COUNTY",
        "STATE",
        "ADDR_STATUS",
    }

    missing = required_columns - set(addresses.columns)

    if missing:
        raise ValueError(
            f"Address reference is missing columns: {sorted(missing)}"
        )

    addresses = addresses[
        (addresses["COUNTY"].str.strip().str.casefold() == "chester")
        & (addresses["STATE"].str.strip().str.casefold() == "pa")
        & (addresses["ADDR_STATUS"].str.strip().str.casefold() == "current")
    ].copy()

    addresses["NORMALIZED_ADDRESS"] = (
        addresses["FULL_ADDRESS"].apply(normalize_address)
    )

    addresses["REPORTING_MUNICIPALITY"] = (
        addresses["MUNI_NAME_FULL"].apply(normalize_municipality_name)
    )

    return addresses


def verify_address(
    active_alert_address: str,
    address_reference: gpd.GeoDataFrame | None = None,
) -> dict:
    """
    Compare an Active Alert address against county address points.

    Active Alert remains the authoritative address.
    County data is used only as an independent reference.
    """

    if not isinstance(active_alert_address, str) or not active_alert_address.strip():
        return {
            "active_alert_address": active_alert_address,
            "matched_reference_address": None,
            "municipality": None,
            "status": "MISSING ADDRESS",
        }

    normalized = normalize_address(active_alert_address)

    if address_reference is None:
        address_reference = load_address_reference()

    addresses = address_reference

    matches = addresses[
        addresses["NORMALIZED_ADDRESS"] == normalized
    ]

    if matches.empty:
        return {
            "active_alert_address": active_alert_address,
            "matched_reference_address": None,
            "municipality": None,
            "status": "NO COUNTY ADDRESS MATCH - MANUAL REVIEW",
        }

    municipalities = matches["REPORTING_MUNICIPALITY"].unique().tolist()

    if len(municipalities) != 1:
        return {
            "active_alert_address": active_alert_address,
            "matched_reference_address": None,
            "municipality": None,
            "status": "AMBIGUOUS ADDRESS MATCH - MANUAL REVIEW",
        }

    return {
        "active_alert_address": active_alert_address,
        "matched_reference_address": matches.iloc[0]["FULL_ADDRESS"],
        "municipality": municipalities[0],
        "status": "ADDRESS MATCHED",
    }


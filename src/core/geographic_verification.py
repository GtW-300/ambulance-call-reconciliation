import pandas as pd
import geopandas as gpd

from src.core.municipality_verifier import (
    OUTSIDE_AREA_STATUSES,
    load_municipality_boundaries,
    verify_coordinates,
)
from src.processors.address_verifier import (
    load_address_reference,
    verify_address,
)


def verify_call_geography(
    reconciled_calls: pd.DataFrame,
    boundaries: gpd.GeoDataFrame | None = None,
    address_reference: gpd.GeoDataFrame | None = None,
) -> pd.DataFrame:
    """
    Verify each Active Alert master record using its own coordinates
    and an independent offline address-point reference.

    F26 matching status does not determine geographic eligibility.
    """

    result = reconciled_calls.copy()

    required_columns = {
        "Active Alert Address",
        "Active Alert Latitude",
        "Active Alert Longitude",
    }

    missing = required_columns - set(result.columns)

    if missing:
        raise ValueError(
            f"Reconciled calls are missing columns: {sorted(missing)}"
        )

    if boundaries is None:
        boundaries = load_municipality_boundaries()

    if address_reference is None:
        address_reference = load_address_reference()

    municipalities = []
    coordinate_statuses = []
    address_municipalities = []
    address_statuses = []
    verification_statuses = []

    for _, call in result.iterrows():
        coordinate_result = verify_coordinates(
            call["Active Alert Latitude"],
            call["Active Alert Longitude"],
            boundaries=boundaries,
        )

        address_result = verify_address(
            call["Active Alert Address"],
            address_reference,
        )

        coordinate_municipality = coordinate_result["municipality"]
        address_municipality = address_result["municipality"]

        coordinate_status = coordinate_result["status"]
        address_status = address_result["status"]

        if coordinate_status == "MANUAL MUNICIPALITY REVIEW":
            final_status = "MANUAL MUNICIPALITY REVIEW"

        elif coordinate_status in OUTSIDE_AREA_STATUSES:
            final_status = coordinate_status

        elif coordinate_status != "VERIFIED BY COORDINATES":
            final_status = "MANUAL REVIEW - COORDINATE VERIFICATION"

        elif address_status != "ADDRESS MATCHED":
            final_status = "MANUAL REVIEW - ADDRESS VERIFICATION"

        elif coordinate_municipality != address_municipality:
            final_status = "ADDRESS COORDINATE DISCREPANCY - MANUAL REVIEW"

        else:
            final_status = "VERIFIED"

        municipalities.append(coordinate_municipality)
        coordinate_statuses.append(coordinate_status)
        address_municipalities.append(address_municipality)
        address_statuses.append(address_status)
        verification_statuses.append(final_status)

    result["Verified Municipality"] = municipalities
    result["Coordinate Verification"] = coordinate_statuses
    result["Address Municipality"] = address_municipalities
    result["Address Verification"] = address_statuses
    result["Geographic Verification"] = verification_statuses

    return result

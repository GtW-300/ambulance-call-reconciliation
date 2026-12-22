import pandas as pd
import geopandas as gpd

from src.core.config_loader import get_municipalities
from src.core.municipality_verifier import (
    MANUAL_REVIEW_MUNICIPALITIES,
    OUTSIDE_AREA_STATUSES,
    load_municipality_boundaries,
    verify_coordinates,
)
from src.processors.address_verifier import (
    load_address_reference,
    verify_address,
)


LOCATION_UNKNOWN = "MANUAL REVIEW - LOCATION UNKNOWN"

# About 30 feet. A small coordinate error could cross the line here.
NEAR_LINE_METERS = 10

UNPLACED_STATUSES = (
    "MISSING COORDINATES",
    "INVALID COORDINATES",
    "AMBIGUOUS BOUNDARY MATCH",
)


def _near_municipal_line(calls, boundaries) -> list[bool]:
    """Report which calls lie within NEAR_LINE_METERS of a municipal line."""
    longitudes = pd.to_numeric(calls["Active Alert Longitude"], "coerce")
    latitudes = pd.to_numeric(calls["Active Alert Latitude"], "coerce")

    # UTM zone 18N covers the service area and measures in meters.
    usable = (longitudes.abs().le(180) & latitudes.abs().le(90)).to_numpy()
    points = gpd.GeoSeries(
        gpd.points_from_xy(longitudes[usable], latitudes[usable]),
        crs="EPSG:4326",
    ).to_crs("EPSG:26918")
    lines = boundaries.to_crs("EPSG:26918").boundary.union_all()

    near_line = usable.copy()
    near_line[usable] = (points.distance(lines) < NEAR_LINE_METERS).to_numpy()

    return near_line.tolist()


def verify_call_geography(
    reconciled_calls: pd.DataFrame,
    boundaries: gpd.GeoDataFrame | None = None,
    address_reference: gpd.GeoDataFrame | None = None,
) -> pd.DataFrame:
    """
    Find each Active Alert record's municipality from its own coordinates.

    The address decides only when the coordinates cannot place the call.
    Otherwise it is a cross-check: a call it does not support is still
    counted, with a note asking for a review.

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
    sources = []
    notes = []
    near_line = _near_municipal_line(result, boundaries)
    address_approved = (
        set(get_municipalities()) - MANUAL_REVIEW_MUNICIPALITIES
    )

    for position, (_, call) in enumerate(result.iterrows()):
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

        municipality = coordinate_municipality
        source = "Active Alert coordinates" if municipality else ""
        note = ""

        if coordinate_status == "VERIFIED BY COORDINATES":
            final_status = "VERIFIED"

            if address_municipality not in (None, coordinate_municipality):
                note = (
                    f"The address is listed in {address_municipality}. "
                    "Counted by its coordinates."
                )
            elif address_municipality is None and near_line[position]:
                note = (
                    f"Within {NEAR_LINE_METERS} meters of a municipal line, "
                    "and the address does not confirm the municipality."
                )

        elif (
            coordinate_status in UNPLACED_STATUSES
            and address_municipality in address_approved
        ):
            final_status = "VERIFIED"
            municipality = address_municipality
            source = "Active Alert address"
            note = "The coordinates are unusable. Counted by its address."

        elif coordinate_status in {
            "MANUAL MUNICIPALITY REVIEW", *OUTSIDE_AREA_STATUSES,
        }:
            final_status = coordinate_status

        else:
            final_status = LOCATION_UNKNOWN

        sources.append(source)
        notes.append(note)
        municipalities.append(municipality)
        coordinate_statuses.append(coordinate_status)
        address_municipalities.append(address_municipality)
        address_statuses.append(address_status)
        verification_statuses.append(final_status)

    result["Verified Municipality"] = municipalities
    result["Municipality Source"] = sources
    result["Location Review Note"] = notes
    result["Coordinate Verification"] = coordinate_statuses
    result["Address Municipality"] = address_municipalities
    result["Address Verification"] = address_statuses
    result["Geographic Verification"] = verification_statuses

    return result

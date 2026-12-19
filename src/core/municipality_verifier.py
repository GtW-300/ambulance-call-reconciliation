from pathlib import Path

import geopandas as gpd
from shapely.geometry import Point

from src.core.config_loader import load_config


GIS_FILE = (
    Path(__file__).resolve().parents[2]
    / "gis_data"
    / "municipal_boundaries.geojson"
)


# Maps official GIS names to the application's reporting names.
MUNICIPALITY_NAME_MAP = {
    "West Chester Borough": "West Chester",
    "City of Coatesville": "Coatesville",
    "Birmingham Township": "Birmingham",
}


def normalize_municipality_name(name: str) -> str:
    """Convert an official GIS municipality name to its reporting name."""

    if name in MUNICIPALITY_NAME_MAP:
        return MUNICIPALITY_NAME_MAP[name]

    for suffix in (" Township", " Borough"):
        if name.endswith(suffix):
            return name[:-len(suffix)]

    return name


def load_municipality_boundaries() -> gpd.GeoDataFrame:
    """Load Chester County municipal boundaries."""

    if not GIS_FILE.exists():
        raise FileNotFoundError(
            f"Municipal boundary file not found: {GIS_FILE}"
        )

    boundaries = gpd.read_file(GIS_FILE)

    chester_county = boundaries[
        (boundaries["COUNTY_NAME"].str.strip() == "Chester")
        & (boundaries["STATE_NAME"].str.strip() == "Pennsylvania")
    ].copy()

    if chester_county.empty:
        raise ValueError(
            "No Chester County municipal boundaries were found."
        )

    if chester_county.crs is None:
        raise ValueError(
            "Municipal boundary data has no coordinate reference system."
        )

    chester_county["REPORTING_MUNICIPALITY"] = (
        chester_county["MUNI_NAME_FULL"].apply(
            normalize_municipality_name
        )
    )

    return chester_county


def verify_coordinates(
    latitude,
    longitude,
) -> dict:
    """
    Identify the municipality containing a coordinate pair.

    Coordinates are checked against actual municipal boundaries.
    Unmatched, invalid, or ambiguous results are not verified.
    """

    if latitude is None or longitude is None:
        return {
            "municipality": None,
            "status": "MISSING COORDINATES",
        }

    try:
        latitude = float(latitude)
        longitude = float(longitude)
    except (TypeError, ValueError):
        return {
            "municipality": None,
            "status": "INVALID COORDINATES",
        }

    if not (-90 <= latitude <= 90):
        return {
            "municipality": None,
            "status": "INVALID COORDINATES",
        }

    if not (-180 <= longitude <= 180):
        return {
            "municipality": None,
            "status": "INVALID COORDINATES",
        }

    if latitude == 0 and longitude == 0:
        return {
            "municipality": None,
            "status": "INVALID COORDINATES",
        }

    boundaries = load_municipality_boundaries()

    point = Point(longitude, latitude)

    matches = boundaries[
        boundaries.geometry.intersects(point)
    ]

    if len(matches) == 0:
        return {
            "municipality": None,
            "status": "OUTSIDE CHESTER COUNTY",
        }

    municipalities = matches[
        "REPORTING_MUNICIPALITY"
    ].unique().tolist()

    if len(municipalities) != 1:
        return {
            "municipality": None,
            "status": "AMBIGUOUS BOUNDARY MATCH",
        }

    municipality = municipalities[0]

    approved = load_config()["reporting"][
        "approved_municipalities"
    ]

    if municipality not in approved:
        return {
            "municipality": municipality,
            "status": "OUTSIDE APPROVED SERVICE AREA",
        }

    return {
        "municipality": municipality,
        "status": "VERIFIED BY COORDINATES",
    }


if __name__ == "__main__":
    boundaries = load_municipality_boundaries()

    print(
        "Chester County boundaries loaded:",
        len(boundaries),
    )

    print(
        "Municipalities:",
        boundaries["REPORTING_MUNICIPALITY"].nunique(),
    )

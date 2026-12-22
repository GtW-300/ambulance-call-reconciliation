from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

from src.core.config_loader import load_config
from src.core.resource_paths import resource_path
from src.core.source_dates import is_blank

GIS_DIRECTORY = resource_path("gis_data")

CHESTER_GIS_FILE = GIS_DIRECTORY / "municipal_boundaries.geojson"
DELAWARE_GIS_FILE = GIS_DIRECTORY / "delaware_municipal_boundaries.geojson"

MANUAL_REVIEW_MUNICIPALITIES = {"Chadds Ford"}

OUTSIDE_AREA_STATUSES = (
    "OUTSIDE APPROVED SERVICE AREA",
    "OUTSIDE AVAILABLE COUNTY BOUNDARIES",
)

MUNICIPALITY_NAME_MAP = {
    "west chester borough": "West Chester",
    "city of coatesville": "Coatesville",
    "birmingham township": "Birmingham",
    "chadds ford township": "Chadds Ford",
}


def normalize_municipality_name(name: str) -> str:
    """Convert an official GIS name to the application's reporting name."""

    if not isinstance(name, str):
        return name

    cleaned_name = name.strip()

    if cleaned_name.casefold() in MUNICIPALITY_NAME_MAP:
        return MUNICIPALITY_NAME_MAP[cleaned_name.casefold()]

    for suffix in (" Township", " Borough"):
        if cleaned_name.casefold().endswith(suffix.casefold()):
            return cleaned_name[:-len(suffix)]

    return cleaned_name


def load_municipality_boundaries() -> gpd.GeoDataFrame:
    """Load Chester and Delaware County municipal boundaries."""

    if not CHESTER_GIS_FILE.exists():
        raise FileNotFoundError(
            f"Chester County boundary file not found: {CHESTER_GIS_FILE}"
        )

    if not DELAWARE_GIS_FILE.exists():
        raise FileNotFoundError(
            f"Delaware County boundary file not found: {DELAWARE_GIS_FILE}"
        )

    chester = gpd.read_file(CHESTER_GIS_FILE)
    delaware = gpd.read_file(DELAWARE_GIS_FILE)

    chester = chester[
        (chester["COUNTY_NAME"].str.strip() == "Chester")
        & (chester["STATE_NAME"].str.strip() == "Pennsylvania")
    ].copy()

    if chester.empty:
        raise ValueError("No Chester County boundaries were found.")

    if delaware.empty:
        raise ValueError("No Delaware County boundaries were found.")

    if chester.crs is None or delaware.crs is None:
        raise ValueError("A municipal boundary dataset has no CRS.")

    chester = chester.to_crs("EPSG:4326")
    delaware = delaware.to_crs("EPSG:4326")

    chester["REPORTING_MUNICIPALITY"] = (
        chester["MUNI_NAME_FULL"].apply(normalize_municipality_name)
    )
    chester["SOURCE_COUNTY"] = "Chester"

    delaware["REPORTING_MUNICIPALITY"] = (
        delaware["Name"].apply(normalize_municipality_name)
    )
    delaware["SOURCE_COUNTY"] = "Delaware"

    combined = gpd.GeoDataFrame(
        pd.concat([chester, delaware], ignore_index=True),
        geometry="geometry",
        crs="EPSG:4326",
    )

    return combined


def verify_coordinates(
    latitude,
    longitude,
    boundaries: gpd.GeoDataFrame | None = None,
) -> dict:
    """Identify the municipality containing a coordinate pair."""

    if is_blank(latitude) or is_blank(longitude):
        return {"municipality": None, "status": "MISSING COORDINATES"}

    try:
        latitude = float(latitude)
        longitude = float(longitude)
    except (TypeError, ValueError):
        return {"municipality": None, "status": "INVALID COORDINATES"}

    if not (-90 <= latitude <= 90):
        return {"municipality": None, "status": "INVALID COORDINATES"}

    if not (-180 <= longitude <= 180):
        return {"municipality": None, "status": "INVALID COORDINATES"}

    if latitude == 0 and longitude == 0:
        return {"municipality": None, "status": "INVALID COORDINATES"}

    if boundaries is None:
        boundaries = load_municipality_boundaries()

    point = Point(longitude, latitude)
    matches = boundaries[boundaries.geometry.intersects(point)]

    if matches.empty:
        return {
            "municipality": None,
            "status": "OUTSIDE AVAILABLE COUNTY BOUNDARIES",
        }

    municipalities = matches["REPORTING_MUNICIPALITY"].unique().tolist()

    if len(municipalities) != 1:
        return {"municipality": None, "status": "AMBIGUOUS BOUNDARY MATCH"}

    municipality = municipalities[0]
    approved = load_config()["reporting"]["approved_municipalities"]

    if municipality not in approved:
        return {
            "municipality": municipality,
            "status": "OUTSIDE APPROVED SERVICE AREA",
        }

    if municipality in MANUAL_REVIEW_MUNICIPALITIES:
        return {
            "municipality": municipality,
            "status": "MANUAL MUNICIPALITY REVIEW",
        }

    return {
        "municipality": municipality,
        "status": "VERIFIED BY COORDINATES",
    }


if __name__ == "__main__":
    boundaries = load_municipality_boundaries()

    print("Combined municipal boundary features:", len(boundaries))
    print(
        "Reporting municipalities:",
        boundaries["REPORTING_MUNICIPALITY"].nunique(),
    )
    print(
        "Chadds Ford features:",
        len(boundaries[
            boundaries["REPORTING_MUNICIPALITY"] == "Chadds Ford"
        ]),
    )


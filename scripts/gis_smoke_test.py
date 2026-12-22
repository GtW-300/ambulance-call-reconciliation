import sys
from pathlib import Path
import geopandas as gpd
import pyogrio

print("GIS runtime loaded")
print("GDAL:", pyogrio.__gdal_version__)
print("Drivers:", len(pyogrio.list_drivers()))

root = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
gis = root / "gis_data" / "municipal_boundaries.geojson"

if not gis.exists():
    raise FileNotFoundError(f"GIS boundary file missing: {gis}")

frame = gpd.read_file(gis, rows=2)
print("Boundary file read successfully")
print("Rows:", len(frame))
print("CRS:", frame.crs)
print("Columns:", list(frame.columns))
print("GIS SMOKE TEST PASSED")

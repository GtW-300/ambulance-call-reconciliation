# Ambulance Call Reconciliation

An offline-first Windows desktop application for reconciling ambulance call records, verifying municipality assignments, and generating monthly and year-to-date reports.

## Features
- Three-source import: Call Log Excel, Active Alert Excel, and Ops Report CSV.
- Active Alert as the master incident list and the authoritative source of dates, addresses, and coordinates.
- Exact F26 matching to supplement records from the Ops Report, with duplicate detection.
- Offline geographic verification using local GIS data.
- Local Ollama AI assistance that suggests header mappings and readings of unclear dates, and matches for misspelled addresses. Suggestions are never applied automatically.
- Review Center with a progress tally: missing dates, unplaced calls, and location checks, saved with the reviewer's name.
- Exception reporting and manual-review safeguards.
- Local SQLite historical records and year-to-date reporting.
- Excel reports and a native CustomTkinter Windows interface.

## Report Contents
- Municipality Summary: monthly calls, percentages, covering calls, and YTD totals.
- Verified Call Records: incident number, address, municipality, and dispatch date.
- Review Progress and Review Items: the tally and every saved decision.
- Exceptions: dates needing review, missing or duplicate F26 values, unmatched Ops records, and geographic discrepancies.
- Outside Service Area: municipality and agency details.
- All Active Alert Records: every source row in its original order, with audit fields.

See [docs/business-rules.md](docs/business-rules.md) for the reconciliation, date, and verification rules.

## Technology
Python 3.12, CustomTkinter, Pandas, OpenPyXL, GeoPandas, Shapely, SQLite, Ollama, Pytest, PyInstaller, and Inno Setup.

## Development Setup
Windows 11 and Python 3.12 are recommended.

```powershell
git clone https://github.com/GtW-300/ambulance-call-reconciliation.git
cd ambulance-call-reconciliation
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m src.main
```

The GIS files listed under Offline Operation must be in `gis_data/`.

## Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Tests use synthetic data only and do not need the GIS files or Ollama. `tests/test_integration.py` covers the whole path from workbook files to the report and history.

## Windows Build
`scripts\build_windows.ps1` runs the tests, builds the application with PyInstaller, runs its self-test, and packages it with Inno Setup. It stops if the installer reaches 2 GiB, the limit for a file in a GitHub release. The build needs `gis_data/`, `packaging/ollama/runtime`, and `packaging/ollama/models`, and produces about 2 GB. `scripts\gis_smoke_test.py` checks that the GIS libraries can read the boundary file.

## Offline Operation
Reconciliation needs no internet access. These files are not in the repository:

- `gis_data/municipal_boundaries.geojson`
- `gis_data/delaware_municipal_boundaries.geojson`
- `gis_data/site_address_points.geojson`

An import stops with the missing file's name if one is absent. AI requests go only to Ollama on this computer, even if `OLLAMA_HOST` names another one. If Ollama or its model is missing, the application says so at startup and works without suggestions. It never downloads a model.

## Privacy
Operational records, local databases, generated reports, GIS datasets, and local model files are excluded from the public repository. Processing is designed to run locally without cloud AI services. Use synthetic data for development and demonstrations.

## Project Status
Version 1.2.0 | Windows desktop | Offline-first architecture

## License
No open-source license has been assigned. All rights remain with the project owner.

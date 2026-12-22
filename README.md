# Ambulance Call Reconciliation

An offline-first Windows desktop application for reconciling ambulance call records, verifying municipality assignments, and generating monthly and year-to-date reports.

## Features
- Three-source import: Call Log Excel, Active Alert Excel, and Ops Report CSV. The Call Log is required but does not affect the results.
- Active Alert as the master incident list. Every row is kept, and it is the source of addresses, coordinates, and dates. A unique Ops Report match supplies the date only when Active Alert has no usable one.
- Exact F26 matching to supplement records from the Ops Report, with duplicate detection. Two patients in one accident count as two calls.
- Offline municipality assignment. The Active Alert coordinates decide, and the address is used only when they cannot.
- Local Ollama AI suggestions for unclear dates, misspelled addresses, and unrecognized column headers. Suggestions are never applied automatically.
- Review Center for everything that needs a person: missing dates, calls without a municipality, location checks, calls outside the service area, and missing F26 values. A tally shows the progress.
- Saved review decisions with the reviewer's name and time. Any decision can be reopened.
- Local SQLite history for year-to-date totals. When imports overlap, the newest copy of each call replaces the earlier one, so nothing is counted twice.
- Excel reports and a native Windows interface that adapts to the window size.

## Using the Application
1. On **Import files**, select the three source files and choose **Process Files and Generate Report**. The import does not stop for decisions. Calls without a date or municipality are saved but left out of official totals.
2. Open the **Review Center**, enter your name, and work through the list. The name is typed in, not verified.
3. Choose **Create updated report** for a new workbook that includes the saved decisions. Earlier workbooks are not changed.

Reports are saved in `Documents\Ambulance Call Reconciliation Reports`. The history is saved in `%LOCALAPPDATA%\AmbulanceCallReconciliation\history.db`. It holds every import and review decision, so include it in backups.

## Report Contents
- Municipality Summary: monthly calls, percentages, covering calls, and year-to-date totals.
- Verified Call Records: F26, address, municipality and how it was decided, call count, and dispatch date.
- Exceptions: dates needing review, missing or duplicate F26 values, calls without a unique Ops Report match, unmatched Ops records, and geographic reviews.
- Outside Service Area: calls outside the approved municipalities or the available county maps.
- All Active Alert Records: every source row in its original order, with audit fields.
- Review Progress: the tally by review type.
- Review Items: every open and finished review, with the decision, reviewer, and time.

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

Tests use synthetic data only and do not need the GIS files or Ollama. The Review Center window tests are skipped without a display. `tests/test_integration.py` covers the whole path from workbook files to the report and history.

## Windows Build
`scripts\build_windows.ps1` installs the build requirements, runs the tests, builds the application with PyInstaller, runs its self-test, and packages it with Inno Setup. It stops if the installer reaches 2 GiB, the limit for a file in a GitHub release. The build needs Inno Setup, `gis_data/`, `packaging/ollama/runtime`, and `packaging/ollama/models`, and produces about 2 GB. `scripts\gis_smoke_test.py` checks that the GIS libraries can read the boundary file.

## Offline Operation
Reconciliation needs no internet access. These files are not in the repository:

- `gis_data/municipal_boundaries.geojson`
- `gis_data/delaware_municipal_boundaries.geojson`
- `gis_data/site_address_points.geojson`

An import stops with the missing file's name if one is absent. AI requests go only to Ollama on this computer, even if `OLLAMA_HOST` names another one. The installer includes Ollama and its model. When run from source, the application can use an Ollama already running on the computer. If Ollama or its model is missing, the application says so at startup and works without suggestions. It never downloads a model.

## Privacy
Operational records, local databases, generated reports, GIS datasets, and local model files are excluded from the public repository. Processing runs locally without cloud AI services. Reports and the history database contain incident details and are not encrypted by the application, so store and share them accordingly. Use synthetic data for development and demonstrations.

## Project Status
Version 1.2.0 | Windows desktop | Offline-first architecture

## License
No open-source license has been assigned. All rights remain with the project owner.

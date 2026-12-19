# Ambulance Call Reconciliation

An offline-first Windows desktop application for reconciling ambulance call records, verifying municipality assignments, and generating monthly and year-to-date reports.

## Features
- Three-source import: Call Log Excel, Active Alert Excel, and Ops Report CSV.
- Exact incident-number reconciliation and duplicate detection.
- Active Alert as the authoritative address and coordinate source.
- Offline geographic verification using local GIS data.
- Local Ollama AI assistance for header mapping and address review.
- Exception reporting and manual-review safeguards.
- Local SQLite historical records and year-to-date reporting.
- Excel reports and a native CustomTkinter Windows interface.

## Report Contents
- Municipality Summary: monthly calls, percentages, covering calls, and YTD totals.
- Verified Call Records: incident number, address, municipality, and dispatch date.
- Exceptions: duplicates, unmatched records, and discrepancies.
- Outside Service Area / Covering Calls: municipality and agency details.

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
py -3.12 -m src.main
```

## Tests
Run the automated test suite with `py -3.12 -m pytest -q`. The full test suite and targeted reporting/history tests have passed.

## Privacy and Offline Operation
Operational records, local databases, generated reports, GIS datasets, and local model files are excluded from the public repository. Processing is designed to run locally without cloud AI services. Use synthetic data for development and demonstrations.

## Project Status
Version 1.0.0 | Windows desktop | Offline-first architecture

## License
No open-source license has been assigned. All rights remain with the project owner.

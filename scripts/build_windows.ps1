$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

py -3.12 -m pip install -r requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }

py -3.12 -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed; build stopped." }

Remove-Item build, dist -Recurse -Force -ErrorAction SilentlyContinue

py -3.12 -m PyInstaller `
  --noconfirm --clean --onedir --windowed `
  --name GFAC_Ambulance_Reconciliation `
  --icon assets/gfac_app.ico `
  --add-data "config;config" `
  --add-data "assets;assets" `
  --add-data "gis_data;gis_data" `
  --add-data "packaging/ollama;ollama" `
  --collect-all customtkinter `
  --collect-all geopandas `
  --collect-all shapely `
  --collect-all pyproj `
  --collect-all fiona `
  --collect-all ollama `
  src/main.py

if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

Write-Host "`nApplication build completed."
Write-Host "Output: dist\GFAC_Ambulance_Reconciliation"

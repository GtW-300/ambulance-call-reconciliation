$ErrorActionPreference = "Stop"

$required = @(
    "config\settings.json",
    "gis_data\municipal_boundaries.geojson",
    "gis_data\delaware_municipal_boundaries.geojson",
    "gis_data\site_address_points.geojson",
    "assets\gfac_logo.png",
    "assets\gfac_app.ico"
)

foreach ($file in $required) {
    if (!(Test-Path $file)) {
        throw "Required packaging resource missing: $file"
    }
}

Write-Host "Installing build dependencies..." -ForegroundColor Cyan
python -m pip install -r requirements-build.txt

if ($LASTEXITCODE -ne 0) { throw "Build dependency installation failed." }

Write-Host "Running regression tests..." -ForegroundColor Cyan
python -m pytest -q

if ($LASTEXITCODE -ne 0) { throw "Tests failed. Build stopped." }

Write-Host "Building Windows desktop application..." -ForegroundColor Cyan

python -m PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --windowed `
    --name GFAC_Ambulance_Reconciliation `
    --icon assets\gfac_app.ico `
    --add-data "config;config" `
    --add-data "gis_data;gis_data" `
    --add-data "assets;assets" `
    --collect-all customtkinter `
    --collect-all geopandas `
    --collect-all shapely `
    --collect-all pyproj `
    --collect-all fiona `
    src\main.py

if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

Write-Host ""
Write-Host "Application build complete:" -ForegroundColor Green
Write-Host "dist\GFAC_Ambulance_Reconciliation\GFAC_Ambulance_Reconciliation.exe"


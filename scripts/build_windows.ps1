$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

$Python = Join-Path (Get-Location) ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "Project .venv not found. Activate or create it first." }

& $Python -m pip install -r requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }

& $Python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed; build stopped." }

$SitePackages = & $Python -c "import sysconfig; print(sysconfig.get_paths()['purelib'])"
$PyogrioLibs = Join-Path $SitePackages "pyogrio.libs"
if (-not (Test-Path $PyogrioLibs)) { throw "Pyogrio GDAL libraries not found: $PyogrioLibs" }
if (-not (Get-ChildItem $PyogrioLibs -Filter "*.dll" -File)) { throw "No GDAL DLLs found in pyogrio.libs." }

Remove-Item build, dist -Recurse -Force -ErrorAction SilentlyContinue

& $Python -m PyInstaller `
  --noconfirm --clean --onedir --windowed `
  --name GFAC_Ambulance_Reconciliation `
  --icon assets/gfac_app.ico `
  --add-data "config;config" `
  --add-data "assets;assets" `
  --add-data "gis_data;gis_data" `
  --add-data "packaging/ollama;ollama" `
  --add-binary "$PyogrioLibs;pyogrio.libs" `
  --collect-all customtkinter `
  --collect-all geopandas `
  --collect-all pyogrio `
  --collect-all shapely `
  --collect-all pyproj `
  --collect-all ollama `
  src/main.py

if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

Write-Host "`nApplication build completed." -ForegroundColor Green
Write-Host "Python: $Python"
Write-Host "GDAL libraries bundled from: $PyogrioLibs"
Write-Host "Output: dist\GFAC_Ambulance_Reconciliation"


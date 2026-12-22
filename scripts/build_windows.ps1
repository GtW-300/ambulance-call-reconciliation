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

# Exercise the packaged application, including its bundled GIS and AI files.
$SelfTest = Join-Path (Get-Location) "build\self_test.json"
$App = "dist\GFAC_Ambulance_Reconciliation\GFAC_Ambulance_Reconciliation.exe"
$Run = Start-Process $App -ArgumentList "--self-test", "`"$SelfTest`"" -Wait -PassThru
if (Test-Path $SelfTest) { Get-Content $SelfTest }
if ($Run.ExitCode -ne 0) { throw "The packaged application failed its self-test." }

$Iscc = @(
  "$env:ProgramFiles\Inno Setup 7\ISCC.exe",
  "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) { throw "Inno Setup was not found." }

& $Iscc /Qp installer.iss
if ($LASTEXITCODE -ne 0) { throw "Installer build failed." }

# GitHub requires each release file to be under 2 GiB.
$Installer = Get-ChildItem installer_output -Filter *.exe | Sort-Object LastWriteTime | Select-Object -Last 1
Write-Host "Installer: $($Installer.FullName) ($($Installer.Length) bytes)"
if ($Installer.Length -ge 2GB) { throw "The installer is too large for a GitHub release." }

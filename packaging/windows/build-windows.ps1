<#
.SYNOPSIS
  End-to-end Windows build script for JNP AI Item Numbering System.
  Outputs Inno Setup installer slices (Setup.exe + Setup-1.bin ...) under dist-installer\.
#>
param(
    [switch]$SkipDownload,
    [switch]$SkipInstaller
)
$ErrorActionPreference = "Stop"

$Root = (Resolve-Path "$PSScriptRoot\..\..").Path
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$Stage = Join-Path $Root "build-stage\JNP-ItemNumbering"

if (-not $SkipDownload) {
    & "$PSScriptRoot\download-assets.ps1"
}

Write-Host "`n[1/4] Building React frontend..." -ForegroundColor Cyan
Push-Location $Frontend
npm ci
npm run build
Pop-Location

Write-Host "`n[2/4] Building Python backend EXE via PyInstaller (--onedir)..." -ForegroundColor Cyan
Push-Location $Backend
uv sync --extra windows-build --python 3.12
uv run pyinstaller --noconfirm --clean "$PSScriptRoot\JNP-ItemNumbering.spec"
Pop-Location

Write-Host "`n[3/4] Assembling portable payload..." -ForegroundColor Cyan
if (Test-Path $Stage) { Remove-Item -Recurse -Force $Stage }
New-Item -ItemType Directory -Force -Path $Stage | Out-Null
Copy-Item -Recurse -Force (Join-Path $Backend "dist\JNP-ItemNumbering\*") $Stage
Copy-Item -Recurse -Force (Join-Path $Frontend "dist") (Join-Path $Stage "ui")
Copy-Item -Recurse -Force (Join-Path $Root "runtime") (Join-Path $Stage "runtime")
Copy-Item -Recurse -Force (Join-Path $Root "models") (Join-Path $Stage "models")
New-Item -ItemType Directory -Force -Path (Join-Path $Stage "data\images\orig"), (Join-Path $Stage "data\images\thumbs"), (Join-Path $Stage "data\backups"), (Join-Path $Stage "data\logs") | Out-Null
if (Test-Path (Join-Path $Root "data\items.db")) {
    Copy-Item -Force (Join-Path $Root "data\items.db") (Join-Path $Stage "data\items.db")
}
Copy-Item -Force (Join-Path $Root "docs\JNP_Master_Item_Classification_and_Part_Numbering_System.md") $Stage

if (-not $SkipInstaller) {
    Write-Host "`n[4/4] Compiling Inno Setup Setup.exe (DiskSpanning=yes)..." -ForegroundColor Cyan
    $Iscc = (Get-Command iscc.exe -ErrorAction SilentlyContinue)?.Source
    if (-not $Iscc) {
        $Iscc = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    }
    if (-not (Test-Path $Iscc)) {
        throw "Inno Setup 6 (ISCC.exe) not found. Install Inno Setup 6 or run with -SkipInstaller."
    }
    & $Iscc "$PSScriptRoot\installer.iss"
    Copy-Item -Force "$PSScriptRoot\HOW_TO_INSTALL.txt" (Join-Path $Root "dist-installer\HOW_TO_INSTALL.txt")
    Write-Host "`nInstaller ready in: $Root\dist-installer\ (share ALL files together!)" -ForegroundColor Green
} else {
    Write-Host "`nPortable app ready in: $Stage" -ForegroundColor Green
}

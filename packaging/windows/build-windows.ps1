<#
.SYNOPSIS
  End-to-end Windows build script for JNP AI Item Numbering System.
  Outputs Inno Setup installer slices (Setup.exe + Setup-1.bin ...) under dist-installer\.
  Compatible with both PowerShell 5.1 (Windows 10/11 built-in) and PowerShell 7+.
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

$VerText = Get-Content (Join-Path $Backend "app\version.py") -Raw
$AppVer = if ($VerText -match 'APP_VERSION\s*=\s*"([^"]+)"') { $Matches[1] } else { "0.0.0" }
$ModVer = if ($VerText -match 'MODELS_VERSION\s*=\s*(\d+)') { [int]$Matches[1] } else { 1 }
@{ version = $AppVer; models_version = $ModVer; built_at = (Get-Date).ToUniversalTime().ToString("o") } |
    ConvertTo-Json | Set-Content -Path (Join-Path $Stage "version.json") -Encoding UTF8

$StageData = Join-Path $Stage "data"
New-Item -ItemType Directory -Force -Path `
    (Join-Path $StageData "images\orig"), `
    (Join-Path $StageData "images\thumbs"), `
    (Join-Path $StageData "backups"), `
    (Join-Path $StageData "logs") | Out-Null

$LocalDb = Join-Path $Root "data\items.db"
if (Test-Path $LocalDb) {
    Copy-Item -Force $LocalDb (Join-Path $StageData "items.db")
} else {
    Set-Content -Path (Join-Path $StageData "README.txt") -Value "User data directory (items.db, images, backups, logs). Preserved across app upgrades." -Encoding UTF8
}

# Internal SOP manual is gitignored; include only when present locally
$SopPath = Join-Path $Root "docs\JNP_Master_Item_Classification_and_Part_Numbering_System.md"
if (Test-Path $SopPath) {
    Copy-Item -Force $SopPath $Stage
}

if (-not $SkipInstaller) {
    Write-Host "`n[4/4] Compiling Inno Setup Setup.exe (DiskSpanning=yes, 1.9 GB slices)..." -ForegroundColor Cyan
    $IsccCmd = Get-Command iscc.exe -ErrorAction SilentlyContinue
    if ($IsccCmd) {
        $Iscc = $IsccCmd.Source
    } else {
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

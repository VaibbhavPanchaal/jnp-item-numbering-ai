@echo off
title JNP AI Item Numbering - Windows Installer Builder
echo.
echo ================================================================
echo   JNP AI Item Numbering - One-Click Installer Builder (Windows)
echo ================================================================
echo.
echo Checking required tools on this build PC...

where node >nul 2>&1 || (
  echo [MISSING] Node.js is not installed.
  echo           Download LTS from: https://nodejs.org
  pause
  exit /b 1
)
where uv >nul 2>&1 || (
  echo [MISSING] uv (Python manager) is not installed.
  echo           Install in PowerShell: irm https://astral.sh/uv/install.ps1 ^| iex
  pause
  exit /b 1
)
if not exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" (
  where iscc.exe >nul 2>&1 || (
    echo [MISSING] Inno Setup 6 is not installed.
    echo           Download from: https://jrsoftware.org/isdl.php
    pause
    exit /b 1
  )
)

echo [OK] All build tools found.
echo.
echo This will download the offline AI models (~3.5 GB, one-time) and build
echo your easy Setup.exe installer inside dist-installer\.
echo.
pause

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build-windows.ps1"
if errorlevel 1 (
  echo.
  echo [FAILED] Build stopped with an error. See message above.
  pause
  exit /b 1
)

echo.
echo [DONE] Your installer is ready inside dist-installer\
echo Share ALL files in dist-installer\ together (Setup.exe + .bin + HOW_TO_INSTALL.txt).
explorer "%~dp0..\..\dist-installer"
pause

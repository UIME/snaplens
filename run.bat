@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python not found in PATH.
  echo Install Python 3.11+ from https://www.python.org/downloads/
  echo IMPORTANT: tick "Add Python to PATH" in the installer.
  pause
  exit /b 1
)

if not exist .venv (
  echo Creating virtual environment...
  python -m venv .venv
  if errorlevel 1 (
    echo [ERROR] Failed to create venv. Make sure Python 3.11+ is installed.
    pause
    exit /b 1
  )
)

call .venv\Scripts\activate.bat

if exist .venv\.deps_installed (
  python -c "import os,sys; sys.exit(0 if os.path.getmtime('requirements.txt') <= os.path.getmtime('.venv/.deps_installed') else 1)" >nul 2>nul
  if errorlevel 1 (
    echo requirements.txt changed, reinstalling dependencies...
    del .venv\.deps_installed
  )
)

if not exist .venv\.deps_installed (
  echo Installing dependencies, this may take a few minutes on first run...
  python -m pip install --upgrade pip
  if errorlevel 1 goto :install_failed
  python -m pip install -r requirements.txt
  if errorlevel 1 goto :install_failed

  echo.
  echo Checking for an installed Google Chrome...
  for /f "delims=" %%i in ('python -m app._bootstrap_check 2^>nul') do set CHROME_PATH=%%i

  if defined CHROME_PATH (
    echo Found Chrome: %CHROME_PATH%
    echo Skipping Chromium download ^(saves ~150 MB^).
  ) else (
    echo Chrome not found. Snaplens needs a Chromium browser for URL captures.
    set /p CHROME_DL_CHOICE="Download Chromium (~150 MB) now? [Y/n]: "
    if /i "!CHROME_DL_CHOICE!" == "n" (
      echo Skipping Chromium download. URL capture modes will fail until Chrome is installed.
    ) else (
      echo Installing Chromium for Playwright...
      python -m playwright install chromium
      if errorlevel 1 goto :install_failed
    )
  )
  type nul > .venv\.deps_installed
)

python -m app.main %*
exit /b %errorlevel%

:install_failed
echo [ERROR] Dependency installation failed. See the output above.
pause
exit /b 1

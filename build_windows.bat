@echo off
setlocal
echo ==========================================================
echo  Student Card Data Entry Automator - Windows EXE Builder
echo ==========================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python 3.10+ is not installed or not in PATH.
    pause
    exit /b 1
)

if not exist ".venv" (
    echo [1/4] Creating virtual environment...
    python -m venv .venv
)

call .venv\Scripts\activate.bat

echo [2/4] Installing dependencies...
python -m pip install --upgrade pip
pip install -r requirements.txt

echo [3/4] Installing Playwright Chromium browser (optional fallback if Chrome/Edge missing)...
python -m playwright install chromium

echo [4/4] Building Windows application via PyInstaller...
pyinstaller --noconfirm --clean StudentCardAutomator.spec

echo.
echo ==========================================================
echo  DONE! Your Windows app is inside:
echo    dist\StudentCardAutomator\StudentCardAutomator.exe
echo ==========================================================
pause

@echo off
REM Builds dist\OdooDoctor-<version>.exe. Run on Windows with Python installed.
REM Before a new release, bump __version__ in doctor\__init__.py (e.g. 20.0.0 becomes 20.0.1).
cd /d "%~dp0"
python -m pip install --upgrade pyinstaller || exit /b 1
python -m PyInstaller --noconfirm --clean OdooDoctor.spec || exit /b 1
echo.
echo Done. Share the exe in the dist folder with students.
dir /b dist\OdooDoctor-*.exe

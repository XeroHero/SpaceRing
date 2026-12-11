@echo off
rem Double-click to start SpaceRing. Drag a folder onto this file to scan it straight away.
cd /d "%~dp0"
python -c "import send2trash" 2>nul || python -m pip install --quiet send2trash
python -m spacering %*

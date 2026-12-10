@echo off
rem Builds a standalone dist\SpaceRing.exe that runs without Python installed.
cd /d "%~dp0"
python -m pip install --quiet pyinstaller send2trash
python -m PyInstaller --onefile --name SpaceRing --add-data "spacering\static;spacering\static" spacering\__main__.py

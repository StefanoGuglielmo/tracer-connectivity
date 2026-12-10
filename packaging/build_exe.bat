@echo off
rem Builds the standalone program in dist\TracerConnectivity.
rem Run it from the Anaconda Prompt with the app's environment active.
cd /d "%~dp0\.."
python -m pip install "pyinstaller==6.22.3"
python -m PyInstaller --noconfirm packaging\tracer_connectivity.spec
echo.
echo Program: dist\TracerConnectivity\TracerConnectivity.exe

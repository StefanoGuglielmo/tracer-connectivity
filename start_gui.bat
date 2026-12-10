@echo off
REM Double-click to start Tracer Connectivity (conda environment: allen_connectivity).
cd /d "%~dp0"
set "ENV_NAME=allen_connectivity"
for %%R in ("%USERPROFILE%\anaconda3" "%USERPROFILE%\miniconda3" "%ProgramData%\anaconda3" "%ProgramData%\miniconda3" "%LOCALAPPDATA%\anaconda3") do (
    if exist "%%~R\Scripts\activate.bat" (
        call "%%~R\Scripts\activate.bat" %ENV_NAME%
        goto run
    )
)
echo Could not find Anaconda/Miniconda. Open the Anaconda Prompt and run:
echo     conda activate %ENV_NAME%
echo     python run_gui.py
pause
exit /b 1
:run
python run_gui.py
if errorlevel 1 pause

@echo off
REM ============================================================================
REM  driveLabelPrinter - manualRun.bat
REM  Everyday wrapper: prints one label using the values in label.json.
REM  Any arguments are passed straight through to driveLabelPrinter.py, e.g.:
REM     manualRun.bat                 print a real label and record it
REM     manualRun.bat --test-print    print a test label (no record)
REM     manualRun.bat --no-print      render the PDF only (no print, no record)
REM     manualRun.bat --self-test     run the unit tests
REM ============================================================================
setlocal EnableExtensions

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
cd /d "%ROOT%"

set "VENV_PY=%ROOT%\local\venv\Scripts\python.exe"

if not exist "%VENV_PY%" (
    echo The environment is not set up yet.
    echo Please run setup.bat first.
    pause
    endlocal
    exit /b 1
)

"%VENV_PY%" "%ROOT%\src\driveLabelPrinter.py" %*
set "RC=%ERRORLEVEL%"

if not "%RC%"=="0" (
    echo.
    echo driveLabelPrinter exited with code %RC%. See logs\current.log for details.
    pause
)

endlocal
exit /b %RC%

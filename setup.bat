@echo off
REM ============================================================================
REM  driveLabelPrinter - setup.bat
REM  Run this on a fresh Windows 11 machine to install everything the project
REM  needs, or re-run it any time to repair/update the install. It is a LIVING
REM  file: keep it in sync with project changes (see AGENTS.md).
REM ============================================================================
setlocal EnableExtensions

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
cd /d "%ROOT%"

set "VENV=%ROOT%\local\venv"
set "VENV_PY=%VENV%\Scripts\python.exe"

echo ============================================================
echo  driveLabelPrinter setup
echo ============================================================
echo Project root: %ROOT%
echo.

if not exist "%ROOT%\local" mkdir "%ROOT%\local"
if not exist "%ROOT%\logs" mkdir "%ROOT%\logs"

REM ---------------------------------------------------------------------------
REM  1. Locate (or install) Python 3
REM ---------------------------------------------------------------------------
call :findpy
if defined PYCMD goto :havepy

echo Python 3 was not found. Attempting to install it with winget...
where winget >nul 2>&1
if errorlevel 1 (
    echo.
    echo   winget is not available on this system.
    echo   Please install Python 3 from https://www.python.org/downloads/
    echo   ^(tick "Add python.exe to PATH"^) and then re-run setup.bat
    goto :fail
)
winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements --silent
echo.
call :findpy
if not defined PYCMD (
    echo.
    echo   Python was installed but is not visible in this window yet.
    echo   Close this window, open a NEW terminal, and run setup.bat again.
    goto :fail
)

:havepy
echo Using Python: %PYCMD% %PYPRE%
echo.

REM ---------------------------------------------------------------------------
REM  2. Create the virtual environment
REM ---------------------------------------------------------------------------
if not exist "%VENV_PY%" (
    echo Creating virtual environment in local\venv ...
    "%PYCMD%" %PYPRE% -m venv "%VENV%"
)
if not exist "%VENV_PY%" (
    echo Failed to create the virtual environment.
    goto :fail
)

REM ---------------------------------------------------------------------------
REM  3. Install / update Python dependencies
REM ---------------------------------------------------------------------------
echo Installing Python dependencies ...
"%VENV_PY%" -m pip install --upgrade pip
"%VENV_PY%" -m pip install -r "%ROOT%\src\requirements.txt"
if errorlevel 1 (
    echo pip failed to install dependencies. Check your internet connection and re-run setup.bat
    goto :fail
)
echo.

REM ---------------------------------------------------------------------------
REM  4. Project bootstrap (download SumatraPDF, seed records, verify)
REM ---------------------------------------------------------------------------
echo Running project bootstrap ...
"%VENV_PY%" "%ROOT%\src\bootstrap.py"
echo.

REM ---------------------------------------------------------------------------
REM  5. Printer driver setup (Brother QL-810W, USB)
REM ---------------------------------------------------------------------------
echo ------------------------------------------------------------
echo  Printer driver setup (Brother QL-810W, USB)
echo ------------------------------------------------------------
echo  The Brother driver installer can launch now. During install:
echo    1. Choose the USB connection when asked.
echo    2. If Windows does not finish automatically, open
echo       Settings ^> Bluetooth ^& devices ^> Printers ^& scanners ^>
echo       Add device, and select "Brother QL-810W".
echo    3. Afterwards, open the printer's Printing Preferences and set the
echo       paper size to 0.94" Round and Quality to "prefer quality".
echo.
choice /c YN /m "Launch the Brother driver installer now"
if errorlevel 2 goto :skipdriver
echo Launching installer (this window will wait until it closes) ...
start "" /wait "%ROOT%\src\drivers\bsq16aw140aus.exe"
:skipdriver
echo.

echo ============================================================
echo  Setup complete.
echo  Edit label.json, then run manualRun.bat to print a label.
echo  Test print (no record):  manualRun.bat --test-print
echo  Run unit tests:          manualRun.bat --self-test
echo ============================================================
pause
endlocal
exit /b 0

REM ---------------------------------------------------------------------------
REM  :findpy  -> sets PYCMD (+ PYPRE) to a working Python 3, or leaves unset
REM ---------------------------------------------------------------------------
:findpy
set "PYCMD="
set "PYPRE="
py -3 -c "import sys" >nul 2>&1 && ( set "PYCMD=py" & set "PYPRE=-3" & goto :eof )
python -c "import sys;exit(0 if sys.version_info[0]==3 else 1)" >nul 2>&1 && ( set "PYCMD=python" & set "PYPRE=" & goto :eof )
for /d %%D in ("%LocalAppData%\Programs\Python\Python3*") do if exist "%%D\python.exe" set "PYCMD=%%D\python.exe"
if defined PYCMD goto :eof
for /d %%D in ("%ProgramFiles%\Python3*") do if exist "%%D\python.exe" set "PYCMD=%%D\python.exe"
goto :eof

:fail
echo.
echo Setup did NOT complete. See the messages above.
pause
endlocal
exit /b 1

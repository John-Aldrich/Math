@echo off
pushd "%~dp0"
set PYTHONUTF8=1
echo ============================================
echo  STEP 4 - Analyze: the 4 tables for your paper
echo ============================================
echo.
"runtime\python.exe" "05_code\analyze.py" --list
if errorlevel 1 goto nodata
echo.
echo Type the NUMBER of the record file to analyze (Enter = 1).
set "PICK=1"
set /p "PICK=PICK: "
if not defined PICK set "PICK=1"
echo %PICK%| findstr /r "^[0-9][0-9]*$" >nul || set "PICK=1"
echo.
"runtime\python.exe" "05_code\analyze.py" --pick %PICK% --csv
if errorlevel 1 echo [ERROR] Analyze failed - see the message above.
echo.
echo Tables also saved next to the record file: _summary.md and _groups.csv
echo.
pause
popd
exit /b

:nodata
echo [ERROR] No record file found in 06_results.
echo Run the step-3 batch file first (the one that asks for a key).
echo.
pause
popd
exit /b

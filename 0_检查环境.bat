@echo off
pushd "%~dp0"
set PYTHONUTF8=1
echo ============================================
echo  STEP 0 - Environment check (free, 5 seconds)
echo ============================================
echo.
"runtime\python.exe" "05_code\envcheck.py"
echo.
pause
popd

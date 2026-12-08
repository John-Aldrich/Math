@echo off
pushd "%~dp0"
set PYTHONUTF8=1
echo ============================================
echo  STEP 1 - Build the controlled problem set (free)
echo  D=depth 1..5  x  B=width 1..3  x  5 samples
echo ============================================
echo.
"runtime\python.exe" "05_code\gen_problems.py"
echo.
echo Files now in 04_templates:
dir /b "04_templates\*.csv"
echo.
pause
popd

@echo off
pushd "%~dp0"
set PYTHONUTF8=1
echo ============================================
echo  STEP 5 - Method validation (free)
echo  We invent a TRUE b1, b2, add noise, then check
echo  whether the estimator gets them back.
echo ============================================
echo.
"runtime\python.exe" "05_code\verify_method.py"
echo.
pause
popd

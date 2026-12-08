@echo off
pushd "%~dp0"
set PYTHONUTF8=1
echo ============================================
echo  STEP 2 - Pipeline self-test with FAKE data (free)
echo  The numbers below mean nothing. It only proves
echo  the whole pipeline runs end to end.
echo ============================================
echo.
"runtime\python.exe" "05_code\run_experiment.py" --provider mock --reps 2 --out "06_results\mock_test.csv"
echo.
"runtime\python.exe" "05_code\analyze.py" --in "06_results\mock_test.csv"
echo.
echo The numbers above are FAKE.
pause
popd

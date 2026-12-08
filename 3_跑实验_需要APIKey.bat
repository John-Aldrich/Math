@echo off
pushd "%~dp0"
set PYTHONUTF8=1
echo ============================================
echo  STEP 3 - Real experiment. THIS COSTS MONEY.
echo  About 10-20 RMB is enough for the whole thing.
echo ============================================
echo.
"runtime\python.exe" "05_code\run_experiment.py" --list-banks
echo.
echo Pick one: type the NUMBER shown above (Enter = 1).
echo A file name or part of a name also works.
set "BANK=1"
set /p "BANK=Bank: "
if not defined BANK set "BANK=1"
echo.
echo Get your key at: https://platform.deepseek.com
echo Endpoint: https://api.deepseek.com/v1
echo Model   : deepseek-chat
echo.
echo The key is typed in this window only. It is NOT saved to disk.
set "LLM_API_KEY="
set /p "LLM_API_KEY=PASTE YOUR API KEY HERE and press Enter: "
if not defined LLM_API_KEY goto nokey
set "LLM_BASE_URL=https://api.deepseek.com/v1"
set "LLM_MODEL=deepseek-chat"
echo.
set "REPS=5"
set /p "REPS=Repeats per problem, press Enter for 5: "
echo %REPS%| findstr /r "^[0-9][0-9]*$" >nul || set "REPS=5"
echo.
echo Bank: %BANK%    Repeats: %REPS%
echo Ctrl+C is safe: rerun the same choice to resume.
echo.
"runtime\python.exe" "05_code\run_experiment.py" --provider openai --bank "%BANK%" --reps %REPS% --temperature 0
if errorlevel 1 echo [ERROR] Step 3 stopped early - see the message above. No further calls were made.
echo.
echo Done. Next step: run the step-4 batch file (analyze).
echo.
pause
popd
exit /b

:nokey
echo.
echo No key entered. Nothing was sent, nothing was charged.
pause
popd
exit /b

@echo off
setlocal
set PYTHONUTF8=1
pushd "%~dp0"
runtime\python.exe 05_code\apply_bank_v2.py %*
popd
pause

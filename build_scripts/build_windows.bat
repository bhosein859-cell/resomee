@echo off
setlocal
set PYTHONUTF8=1
cd /d "%~dp0\.."
python -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
rem flet build already uses release mode. --release is not a Flet CLI flag.
flet build windows --python-version 3.13 --yes %*
if errorlevel 1 exit /b 1
echo Output: build\windows -- distribute this entire folder, not only the EXE.

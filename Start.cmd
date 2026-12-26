@echo off
cd /d "%~dp0"
python -X faulthandler studio.py 2>studio-last-run.log
if errorlevel 1 (
  type studio-last-run.log
  echo See studio-last-run.log for details.
  pause
)

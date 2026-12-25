@echo off
cd /d "%~dp0"
echo Installing FraudShield AI dependencies...
py -3 -m venv .venv
if errorlevel 1 (
  echo Could not create virtual environment. Install Python 3.11 or 3.12 and enable the Python launcher.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo Installation failed. Check internet access and Python version.
  pause
  exit /b 1
)
echo Setup complete. Double-click start.bat to launch the local server.
pause

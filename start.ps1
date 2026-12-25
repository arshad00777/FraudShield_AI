Set-Location $PSScriptRoot
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Error "First create the .venv and install requirements.txt."
    exit 1
}
Write-Host "Dashboard: http://127.0.0.1:8000"
& ".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

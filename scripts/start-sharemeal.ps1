$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'

Write-Host 'Preparing ShareMeal backend...' -ForegroundColor Green
if (-not (Test-Path (Join-Path $Backend '.venv'))) {
  py -3 -m venv (Join-Path $Backend '.venv')
}
$Python = Join-Path $Backend '.venv\Scripts\python.exe'
& $Python -m pip install --upgrade pip
& $Python -m pip install -r (Join-Path $Backend 'requirements.txt')

Write-Host 'Preparing ShareMeal frontend...' -ForegroundColor Green
Push-Location $Frontend
try { npm install } finally { Pop-Location }

$BackendCommand = "Set-Location '$Backend'; & '$Python' -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
$FrontendCommand = "Set-Location '$Frontend'; npm run dev -- --host 127.0.0.1"
Start-Process powershell -ArgumentList '-NoExit', '-ExecutionPolicy', 'Bypass', '-Command', $BackendCommand
Start-Process powershell -ArgumentList '-NoExit', '-ExecutionPolicy', 'Bypass', '-Command', $FrontendCommand
Start-Sleep -Seconds 2
Start-Process 'http://localhost:5173'
Write-Host 'ShareMeal is starting. Frontend: http://localhost:5173 | API docs: http://localhost:8000/docs' -ForegroundColor Green

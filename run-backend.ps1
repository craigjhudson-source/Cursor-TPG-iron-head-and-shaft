# Run Tour Proven Club Fitter backend
# Usage: .\run-backend.ps1   (from this folder or project root)
$backend = Join-Path $PSScriptRoot "backend"
Set-Location $backend
if (-not (Test-Path ".venv")) { python -m venv .venv }
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -q
$port = 8001
Write-Host "Backend starting at http://localhost:$port (docs: http://localhost:$port/docs)"
uvicorn app.main:app --reload --port $port

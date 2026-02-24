# Run Tour Proven Club Fitter frontend
# Usage: .\run-frontend.ps1   (from this folder or project root)
$frontend = Join-Path $PSScriptRoot "frontend"
Set-Location $frontend
if (-not (Test-Path "node_modules")) { npm install }
Write-Host "Frontend starting at http://localhost:5173"
npm run dev

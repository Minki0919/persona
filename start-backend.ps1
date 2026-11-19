# 스크립트의 위치를 기준으로 Python 가상환경과 Flask 실행 파일을 찾는다.
$ErrorActionPreference = 'Stop'
$backendPath = Join-Path $PSScriptRoot 'backend'
$pythonPath = Join-Path $backendPath '.venv-windows\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw 'Python environment not found. See docs/RUNNING.md.'
}
Push-Location -LiteralPath $backendPath
try { & $pythonPath 'app.py' } finally { Pop-Location }

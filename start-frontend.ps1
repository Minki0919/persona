# 현재 터미널 위치와 관계없이 frontend에서 Vite를 실행한다.
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath (Join-Path $PSScriptRoot 'frontend')
try { & npm.cmd run dev } finally { Pop-Location }

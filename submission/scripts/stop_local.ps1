$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$taskState = Join-Path $taskRoot '.local/server.json'
if (-not (Test-Path -LiteralPath $taskState)) { Write-Output 'No recorded lab server.'; exit 0 }
$taskInfo = Get-Content -LiteralPath $taskState -Raw -Encoding UTF8 | ConvertFrom-Json
$taskProcess = Get-Process -Id $taskInfo.pid -ErrorAction SilentlyContinue
if (-not $taskProcess) { Write-Output 'Recorded server is already stopped.'; exit 0 }
if ($taskProcess.Path -ne $taskInfo.executable) { throw 'PID now belongs to another executable; refusing to stop it.' }
$taskExpectedRoot = [IO.Path]::GetFullPath((Join-Path $taskRoot '.local/llama.cpp')) + [IO.Path]::DirectorySeparatorChar
if (-not ([IO.Path]::GetFullPath($taskProcess.Path).StartsWith($taskExpectedRoot, [StringComparison]::OrdinalIgnoreCase))) {
    throw 'Recorded executable is outside this lab runtime.'
}
Stop-Process -Id $taskInfo.pid
Write-Output "Stopped lab server PID=$($taskInfo.pid)"

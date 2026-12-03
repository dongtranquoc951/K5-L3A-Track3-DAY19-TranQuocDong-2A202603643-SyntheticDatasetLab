param([int]$Port = 8089, [int]$Threads = 4)
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$taskLocal = Join-Path $taskRoot '.local'
$taskServer = Get-ChildItem -LiteralPath (Join-Path $taskLocal 'llama.cpp') -Filter 'llama-server.exe' -Recurse | Select-Object -First 1
if (-not $taskServer) { throw 'Run python -X utf8 submission/scripts/setup_local.py first.' }
$taskModel = Join-Path $taskLocal 'models/qwen2.5-0.5b-instruct-q4_k_m.gguf'
if (-not (Test-Path -LiteralPath $taskModel)) { throw 'Model is missing. Run setup_local.py.' }
$taskLogDir = Join-Path $taskLocal 'logs'
New-Item -ItemType Directory -Path $taskLogDir -Force | Out-Null
try {
    $taskHealth = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 2
    throw "Port $Port is already serving HTTP. Stop that service or choose another port."
} catch [System.Net.WebException] {
    # Connection refused is expected before startup.
}
$taskArgs = @('--model', ('"' + $taskModel + '"'), '--host', '127.0.0.1', '--port', "$Port",
              '--ctx-size', '4096', '--threads', "$Threads", '--n-gpu-layers', '0',
              '--parallel', '1', '--alias', 'day19-qwen-0.5b')
$taskProcess = Start-Process -FilePath $taskServer.FullName -ArgumentList $taskArgs -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $taskLogDir 'server.stdout.log') `
    -RedirectStandardError (Join-Path $taskLogDir 'server.stderr.log')
@{ pid = $taskProcess.Id; port = $Port; executable = $taskServer.FullName; model = $taskModel; threads = $Threads } |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $taskLocal 'server.json') -Encoding UTF8
for ($taskTry = 0; $taskTry -lt 60; $taskTry++) {
    if ($taskProcess.HasExited) { throw "Server exited. Read $taskLogDir/server.stderr.log" }
    try {
        $taskHealth = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 2
        if ($taskHealth.status -eq 'ok') {
            Write-Output "Ready: http://127.0.0.1:$Port ; PID=$($taskProcess.Id) ; CPU threads=$Threads"
            exit 0
        }
    } catch [System.Net.WebException] {}
    Start-Sleep -Milliseconds 500
}
throw "Server did not become ready. Read $taskLogDir/server.stderr.log"

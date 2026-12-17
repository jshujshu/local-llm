# Start Qdrant, llama-server and the web app, all on 127.0.0.1.
# Run from anywhere: .\scripts\start.ps1   (run setup first: uv run scripts/setup.py)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Test-Path .env)) { throw ".env missing. Run: uv run scripts/setup.py" }
Get-Content .env | Where-Object { $_ -match '^\s*[A-Z_]+=' } | ForEach-Object {
    $k, $v = $_ -split '=', 2
    Set-Item -Path "Env:$($k.Trim())" -Value $v.Trim()
}
foreach ($k in "LLAMA_API_KEY", "QDRANT_API_KEY") {
    if (-not (Get-Item "Env:$k" -ErrorAction SilentlyContinue).Value) { throw "$k is empty in .env" }
}

# --- Qdrant: pinned image digest, loopback port, API key, no extra privileges
$QdrantImage = "qdrant/qdrant:v1.20.3@sha256:688a2aad51c5d5321b475f797ba54d706c712988b80a20d4a56bc70b321f3649"
Write-Host "Starting Qdrant..." -ForegroundColor Cyan
docker rm -f local-llm-qdrant 2>$null | Out-Null
docker run -d --name local-llm-qdrant `
    -p "127.0.0.1:$($env:QDRANT_PORT):6333" `
    -e "QDRANT__SERVICE__API_KEY=$($env:QDRANT_API_KEY)" `
    -e "QDRANT__TELEMETRY_DISABLED=true" `
    --cap-drop ALL --security-opt no-new-privileges `
    -v "${Root}\qdrant_storage:/qdrant/storage" `
    $QdrantImage | Out-Null

# --- llama-server: loopback, API key, built-in web UI off
$Server = Get-ChildItem -Path llama.cpp -Recurse -Filter llama-server.exe | Select-Object -First 1
if (-not $Server) { throw "llama-server.exe not found. Run: uv run scripts/setup.py" }
$ModelFile, $CpuMoe = uv run python -c "import sys; sys.path.insert(0,'src'); from config import LLM_MODELS, DEFAULT_MODEL as d; m=LLM_MODELS[d]; print(m['file']); print(int(m['cpu_moe']))"
$ModelPath = Join-Path $Root "models\$ModelFile"
if (-not (Test-Path $ModelPath)) { throw "Model missing: $ModelPath. Run: uv run scripts/setup.py --model $($env:LLM_MODEL)" }

Write-Host "Starting llama-server ($ModelFile)..." -ForegroundColor Cyan
# llama-server reads LLAMA_API_KEY from the environment (loaded from .env above),
# so the key never appears on the command line or in process lists.
$LlamaArgs = @(
    "-m", $ModelPath,
    "--host", "127.0.0.1", "--port", $env:LLAMA_PORT,
    "-c", $env:LLAMA_CTX_SIZE, "-ngl", $env:LLAMA_GPU_LAYERS,
    "--no-ui", "--no-slots", "--cors-origins", "localhost"
)
# Mixture-of-experts models: keep expert weights in system RAM, the rest on the GPU.
if ($CpuMoe -eq "1") { $LlamaArgs += "--cpu-moe" }
$Llama = Start-Process -FilePath $Server.FullName -ArgumentList $LlamaArgs -PassThru -NoNewWindow `
    -RedirectStandardOutput llama-server.log -RedirectStandardError llama-server.err.log

try {
    Write-Host "Waiting for the model to load..." -ForegroundColor Cyan
    for ($i = 0; $i -lt 120; $i++) {
        try { if ((Invoke-WebRequest "http://127.0.0.1:$($env:LLAMA_PORT)/health" -UseBasicParsing).StatusCode -eq 200) { break } } catch {}
        Start-Sleep -Seconds 1
    }
    Write-Host "Open http://127.0.0.1:$($env:APP_PORT)" -ForegroundColor Green
    uv run uvicorn api:app --app-dir src --host 127.0.0.1 --port $env:APP_PORT
}
finally {
    Stop-Process -Id $Llama.Id -ErrorAction SilentlyContinue
    docker stop local-llm-qdrant | Out-Null
}

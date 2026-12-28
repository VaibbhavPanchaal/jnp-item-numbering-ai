<#
.SYNOPSIS
  Downloads bundled offline runtime & AI models for JNP AI Item Numbering (Windows x64 CPU AVX2).
  Run ONCE on the Windows build PC (or in GitHub Actions windows-latest).
  Target office PCs need ZERO internet afterwards.
#>
param(
    [switch]$FullMmproj  # Use FP16 mmproj (~836 MB) instead of default Q8_0 (~454 MB)
)
$ErrorActionPreference = "Stop"

$Root = Resolve-Path "$PSScriptRoot\..\.."
$RuntimeDir = Join-Path $Root "runtime"
$ModelsDir = Join-Path $Root "models"
New-Item -ItemType Directory -Force -Path $RuntimeDir, $ModelsDir | Out-Null

function Get-FileIfMissing([string]$Url, [string]$OutPath) {
    if (Test-Path $OutPath) {
        Write-Host "SKIP (exists): $OutPath" -ForegroundColor DarkGray
        return
    }
    Write-Host "Downloading: $Url -> $OutPath" -ForegroundColor Cyan
    New-Item -ItemType Directory -Force -Path (Split-Path $OutPath) | Out-Null
    Invoke-WebRequest -Uri $Url -OutFile "$OutPath.part" -UseBasicParsing
    Move-Item -Force "$OutPath.part" $OutPath
}

# 1. llama.cpp Windows x64 CPU AVX2 release (fetch latest tagged Windows CPU zip via GitHub API)
$LlamaExe = Join-Path $RuntimeDir "llama-server.exe"
if (-not (Test-Path $LlamaExe)) {
    Write-Host "Querying latest llama.cpp Windows CPU release..." -ForegroundColor Cyan
    $release = Invoke-RestMethod -Uri "https://api.github.com/repos/ggml-org/llama.cpp/releases/latest" -Headers @{ "User-Agent" = "jnp-builder" }
    $asset = $release.assets | Where-Object { $_.name -match "win-cpu-x64\.zip$" } | Select-Object -First 1
    if (-not $asset) {
        throw "Could not find win-cpu-x64.zip asset in latest llama.cpp release."
    }
    $zipPath = Join-Path $env:TEMP $asset.name
    Get-FileIfMissing $asset.browser_download_url $zipPath
    $extractDir = Join-Path $env:TEMP "llama-extract"
    if (Test-Path $extractDir) { Remove-Item -Recurse -Force $extractDir }
    Expand-Archive -Path $zipPath -DestinationPath $extractDir -Force
    $binDir = (Get-ChildItem -Path $extractDir -Filter "llama-server.exe" -Recurse | Select-Object -First 1).Directory.FullName
    Copy-Item -Force "$binDir\*" $RuntimeDir
    Write-Host "Installed llama-server.exe + DLLs to $RuntimeDir" -ForegroundColor Green
}

# 2. Qwen3-VL-4B-Instruct GGUF (Q4_K_M ~2.5 GB + mmproj Q8_0 ~454 MB / FP16 ~836 MB)
$MmprojFile = if ($FullMmproj) { "mmproj-Qwen3VL-4B-Instruct-F16.gguf" } else { "mmproj-Qwen3VL-4B-Instruct-Q8_0.gguf" }
Get-FileIfMissing "https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF/resolve/main/Qwen3VL-4B-Instruct-Q4_K_M.gguf" (Join-Path $ModelsDir "Qwen3VL-4B-Instruct-Q4_K_M.gguf")
Get-FileIfMissing "https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF/resolve/main/$MmprojFile" (Join-Path $ModelsDir $MmprojFile)

# 3. nomic-embed-text-v1.5 ONNX INT8 (~137 MB) + tokenizer.json
$NomicDir = Join-Path $ModelsDir "nomic-embed-text-v1.5"
Get-FileIfMissing "https://huggingface.co/nomic-ai/nomic-embed-text-v1.5/resolve/main/onnx/model_quantized.onnx" (Join-Path $NomicDir "model_quantized.onnx")
Get-FileIfMissing "https://huggingface.co/nomic-ai/nomic-embed-text-v1.5/resolve/main/tokenizer.json" (Join-Path $NomicDir "tokenizer.json")

# 4. siglip-base-patch16-224 vision tower ONNX INT8 (~96 MB)
$SiglipDir = Join-Path $ModelsDir "siglip-base-patch16-224"
Get-FileIfMissing "https://huggingface.co/Xenova/siglip-base-patch16-224/resolve/main/onnx/vision_model_quantized.onnx" (Join-Path $SiglipDir "vision_model_quantized.onnx")

Write-Host "`nAll offline runtime & AI model assets ready under $RuntimeDir and $ModelsDir." -ForegroundColor Green

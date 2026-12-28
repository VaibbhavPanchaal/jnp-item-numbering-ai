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
$ProgressPreference = "SilentlyContinue"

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
    $PartPath = "$OutPath.part"
    if (Test-Path $PartPath) { Remove-Item -Force $PartPath }

    $CurlCmd = Get-Command curl.exe -ErrorAction SilentlyContinue
    if ($CurlCmd) {
        & $CurlCmd.Source -L --fail --retry 3 --retry-delay 5 -sS -o $PartPath $Url
        if ($LASTEXITCODE -ne 0) {
            if (Test-Path $PartPath) { Remove-Item -Force $PartPath }
            throw "curl download failed ($LASTEXITCODE): $Url"
        }
    } else {
        Invoke-WebRequest -Uri $Url -OutFile $PartPath -UseBasicParsing
    }
    Move-Item -Force $PartPath $OutPath
}

# 1. llama.cpp Windows x64 CPU AVX2 release (scan recent releases; fallback to verified tag b13759)
$LlamaExe = Join-Path $RuntimeDir "llama-server.exe"
if (-not (Test-Path $LlamaExe)) {
    Write-Host "Querying recent llama.cpp Windows CPU releases..." -ForegroundColor Cyan
    $asset = $null
    try {
        $releases = Invoke-RestMethod -Uri "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=15" -Headers @{ "User-Agent" = "jnp-builder" }
        foreach ($rel in $releases) {
            $match = $rel.assets | Where-Object { $_.name -match "win-cpu-x64\.zip$" } | Select-Object -First 1
            if ($match) {
                $asset = $match
                Write-Host "Selected llama.cpp release $($rel.tag_name): $($asset.name)" -ForegroundColor Green
                break
            }
        }
    } catch {
        Write-Host "GitHub API lookup failed ($_); using verified fallback tag b13759." -ForegroundColor Yellow
    }

    if ($asset) {
        $zipPath = Join-Path $env:TEMP $asset.name
        Get-FileIfMissing $asset.browser_download_url $zipPath
    } else {
        $zipPath = Join-Path $env:TEMP "llama-b13759-bin-win-cpu-x64.zip"
        Get-FileIfMissing "https://github.com/ggml-org/llama.cpp/releases/download/b13759/llama-b13759-bin-win-cpu-x64.zip" $zipPath
    }

    $extractDir = Join-Path $env:TEMP "llama-extract"
    if (Test-Path $extractDir) { Remove-Item -Recurse -Force $extractDir }
    Expand-Archive -Path $zipPath -DestinationPath $extractDir -Force
    $binDir = (Get-ChildItem -Path $extractDir -Filter "llama-server.exe" -Recurse | Select-Object -First 1).Directory.FullName
    Copy-Item -Force "$binDir\*" $RuntimeDir
    Write-Host "Installed llama-server.exe + DLLs to $RuntimeDir" -ForegroundColor Green
}

# 2. Qwen3-VL-4B-Instruct GGUF (Q4_K_M ~2.5 GB + mmproj Q8_0 fallback to F16)
Get-FileIfMissing "https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF/resolve/main/Qwen3VL-4B-Instruct-Q4_K_M.gguf" (Join-Path $ModelsDir "Qwen3VL-4B-Instruct-Q4_K_M.gguf")
if ($FullMmproj) {
    Get-FileIfMissing "https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF/resolve/main/mmproj-Qwen3VL-4B-Instruct-F16.gguf" (Join-Path $ModelsDir "mmproj-Qwen3VL-4B-Instruct-F16.gguf")
} else {
    try {
        Get-FileIfMissing "https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF/resolve/main/mmproj-Qwen3VL-4B-Instruct-Q8_0.gguf" (Join-Path $ModelsDir "mmproj-Qwen3VL-4B-Instruct-Q8_0.gguf")
    } catch {
        Write-Host "Q8_0 mmproj unavailable, falling back to F16 mmproj..." -ForegroundColor Yellow
        Get-FileIfMissing "https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF/resolve/main/mmproj-Qwen3VL-4B-Instruct-F16.gguf" (Join-Path $ModelsDir "mmproj-Qwen3VL-4B-Instruct-F16.gguf")
    }
}

# 3. nomic-embed-text-v1.5 ONNX INT8 (~137 MB) + tokenizer.json
$NomicDir = Join-Path $ModelsDir "nomic-embed-text-v1.5"
Get-FileIfMissing "https://huggingface.co/nomic-ai/nomic-embed-text-v1.5/resolve/main/onnx/model_quantized.onnx" (Join-Path $NomicDir "model_quantized.onnx")
Get-FileIfMissing "https://huggingface.co/nomic-ai/nomic-embed-text-v1.5/resolve/main/tokenizer.json" (Join-Path $NomicDir "tokenizer.json")

# 4. siglip-base-patch16-224 vision tower ONNX INT8 (~96 MB)
$SiglipDir = Join-Path $ModelsDir "siglip-base-patch16-224"
Get-FileIfMissing "https://huggingface.co/Xenova/siglip-base-patch16-224/resolve/main/onnx/vision_model_quantized.onnx" (Join-Path $SiglipDir "vision_model_quantized.onnx")

Write-Host "`nAll offline runtime & AI model assets ready under $RuntimeDir and $ModelsDir." -ForegroundColor Green

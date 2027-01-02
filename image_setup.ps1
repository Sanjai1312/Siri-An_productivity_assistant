# Download local Vulkan inference and the selected image checkpoint(s).
param(
    [string]$Destination = "$env:LOCALAPPDATA\NOVA\SiriImage",
    [ValidateSet('quality', 'fast', 'both', 'lightning')][string]$Model = 'quality'
)
$ErrorActionPreference = 'Stop'
function Get-VerifiedImageAsset([string]$Url,[string]$Path,[string]$Hash) {
    if (!(Test-Path -LiteralPath $Path)) {
        $part = "$Path.partial"
        curl.exe -fLsS --retry 3 -o $part $Url
        if ($LASTEXITCODE -ne 0 -or (Get-FileHash -LiteralPath $part -Algorithm SHA256).Hash -ne $Hash) {
            throw "Download failed or unexpected checksum for $Path"
        }
        Move-Item -LiteralPath $part -Destination $Path
    } elseif ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Hash) {
        throw "Unexpected existing file at $Path"
    }
}
New-Item -ItemType Directory -Path $Destination -Force | Out-Null
$root = (Resolve-Path -LiteralPath $Destination).Path
$zip = Join-Path $root 'runtime.zip'
Get-VerifiedImageAsset 'https://github.com/leejet/stable-diffusion.cpp/releases/download/master-1352-400a530/sd-master-400a530-bin-win-vulkan-x64.zip' $zip '8deed846e8ca3d3aff009f64bbde37b23719b9484e8fd091382640bfecce694a'
if ($Model -eq 'lightning') {
    Get-VerifiedImageAsset 'https://huggingface.co/madebyollin/sdxl-vae-fp16-fix/resolve/207b116dae70ace3637169f1ddd2434b91b3a8cd/sdxl_vae.safetensors?download=true' (Join-Path $root 'fixedvae.safetensors') '235745af8d86bf4a4c1b5b4f529868b37019a10f7c0b2e79ad0abca3a22bc6e1'
    Get-VerifiedImageAsset 'https://huggingface.co/mzwing/SDXL-Lightning-GGUF/resolve/4fe21f71b298e088be341bb6545f6a2df950b5ff/sdxl_lightning_4step.q5_0.gguf?download=true' (Join-Path $root 'lightning.gguf') '1d95d05b6b3731745cc742bf2503f4e63c8f4af517b1731b26cf699e61e9185c'
}
if ($Model -in 'quality', 'both') {
    Get-VerifiedImageAsset 'https://huggingface.co/Lykon/DreamShaper/resolve/228d79cb20811466f5c5710aa91f05dabd0b8a14/DreamShaper_8_pruned.safetensors?download=true' (Join-Path $root 'dreamshaper8.safetensors') '879db523c30d3b9017143d56705015e15a2cb5628762c11d086fed9538abd7fd'
}
if ($Model -in 'fast', 'both') {
    Get-VerifiedImageAsset 'https://huggingface.co/Green-Sky/SD-Turbo-GGUF/resolve/19a31586d02d64a73b4419bc193b3ecfaf38e1f0/sd_turbo-f16-q8_0.gguf?download=true' (Join-Path $root 'sd-turbo.gguf') 'd50be7655f0a554cf8041c145d88b210bd5f3c545423119dee62ae08cae51580'
}
if (Get-Process -Name sd-cli -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq (Join-Path $root 'runtime\sd-cli.exe') }) {
    throw 'Wait for image generation to finish, then retry setup.'
}
Expand-Archive -ErrorAction Stop -LiteralPath $zip -DestinationPath (Join-Path $root 'runtime') -Force
if (!(Test-Path -LiteralPath (Join-Path $root 'runtime\sd-cli.exe'))) {throw 'Missing generator executable'}
Write-Output "Verified local assets in $root. For a custom location set image_model_dir to that folder in Settings."

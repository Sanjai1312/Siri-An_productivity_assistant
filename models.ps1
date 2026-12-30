param([switch]$Brain, [switch]$Upgrade3B, [switch]$Upgrade7B, [switch]$Vulkan, [string]$ModelDir)
$ErrorActionPreference="Stop"
$d="$env:LOCALAPPDATA\NOVA"
function Get-NovaAsset($url,$path){
 if (!(Test-Path $path)){
 curl.exe -fsSL --retry 3 $url -o "$path.part"
 if ($LASTEXITCODE){throw "Download failed $path"}
 Move-Item -LiteralPath "$path.part" -Destination $path
 }
}
New-Item -ItemType Directory -Force "$d\tiny"|Out-Null
if (!(Test-Path "$d\vosk-model-small-en-us-0.15\am\final.mdl")){
 Get-NovaAsset https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip "$d\wake.zip"
 if ((Get-FileHash "$d\wake.zip").Hash -ne '30F26242C4EB449F948E42CB302DD7A686CB29A3423A8367F99FF41780942498'){throw 'Wake archive mismatch'}
 & "$d\venv\Scripts\python.exe" -m zipfile -e "$d\wake.zip" $d
}
foreach($file in 'model.bin','config.json','tokenizer.json','vocabulary.txt'){
 Get-NovaAsset "https://huggingface.co/Systran/faster-whisper-tiny/resolve/main/$file" "$d\tiny\$file"
}
if ((Get-FileHash "$d\tiny\model.bin").Hash -ne 'DCB76C6586FC06CBDAC6DD21F14CFD129CC4CDD9DCE19BF4FFA62E59CBE6E6D1'){throw 'Whisper model mismatch'}
if ($Brain){
 Get-NovaAsset https://github.com/ggml-org/llama.cpp/releases/download/b13729/llama-b13729-bin-win-cpu-x64.zip "$d\llama.zip"
 if ((Get-FileHash "$d\llama.zip").Hash -ne '3b6294cce190079e62d8d331557991d0ce88108451f1d34b4b187679eb6e1f4a'){throw 'Invalid llama.cpp archive'}
 if (!(Test-Path "$d\llama\llama-server.exe")){Expand-Archive "$d\llama.zip" "$d\llama" -Force}
 Get-NovaAsset https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf "$d\qwen.gguf"
 if ((Get-FileHash "$d\qwen.gguf").Hash -ne '6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e'){throw 'Qwen model mismatch'}
}

if($Upgrade3B){
 Get-NovaAsset "https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/7dabda4d13d513e3e842b20f0d435c732f172cbe/qwen2.5-3b-instruct-q4_k_m.gguf" "$d\qwen-3b.gguf"
 if ((Get-FileHash "$d\qwen-3b.gguf").Hash -ne '626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d'){throw '3B model hash mismatch'}
}

if ($Upgrade7B) {
 if (!$ModelDir) { $ModelDir = $d }
 New-Item -ItemType Directory -Path $ModelDir -Force | Out-Null
 $revision="bb5d59e06d9551d752d08b292a50eb208b07ab1f"
 $hashes=@(
  "dfce12e3862a5283ccfb88221b48480e58745165de856439950d0f22590580db",
  "539cf93f78e887edea1c04e2d7d8cdaca9d01dae9c9025bcb8accbe29df3d72a"
 )
 foreach ($n in 1,2) {
  $file="qwen2.5-7b-instruct-q4_k_m-0000$n-of-00002.gguf"
  $target=Join-Path $ModelDir $file
  $part="$target.part"
  if (!(Test-Path -LiteralPath $target)) {
   curl.exe -fsSL --retry 4 --connect-timeout 20 -C - "https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF/resolve/$revision/$file" -o $part
   if ($LASTEXITCODE) {throw "Download failed for $file"}
   if ((Get-FileHash -LiteralPath $part).Hash -ne $hashes[$n-1]) {throw "7B part $n checksum mismatch"}
   Move-Item -LiteralPath $part -Destination $target
  } elseif ((Get-FileHash -LiteralPath $target).Hash -ne $hashes[$n-1]) {throw "Existing 7B part $n checksum mismatch"}
  Write-Output "7B part $n verified"
 }
}

if ($Vulkan) {
 $archive=Join-Path $d "llama-vulkan-b13729.zip"
 Get-NovaAsset "https://github.com/ggml-org/llama.cpp/releases/download/b13729/llama-b13729-bin-win-vulkan-x64.zip" $archive
 if ((Get-FileHash -LiteralPath $archive).Hash -ne "7d44fb73f38344cdcf69d92e1617586d34074e32ac7ec53c9c27d924f772edb2") {throw "Invalid Vulkan archive"}
 if (!(Test-Path "$d\llama-vulkan\llama-server.exe")) {Expand-Archive -LiteralPath $archive -DestinationPath "$d\llama-vulkan" -Force}
}

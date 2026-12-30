$ErrorActionPreference='Stop'
$d="$env:LOCALAPPDATA\NOVA"
$hash='CE2C5DB3FB2C438F1D58DE35577C951BC27EA0D41EF74968DE4A480A1A59E39B'
if ((Test-Path "$d\speaker.onnx") -and (Get-FileHash "$d\speaker.onnx").Hash -eq $hash) {return}
curl.exe -fsSL --retry 3 https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/wespeaker_en_voxceleb_resnet34_LM.onnx -o "$d\speaker.tmp"
if ($LASTEXITCODE -or (Get-FileHash "$d\speaker.tmp").Hash -ne $hash){throw 'Voice model download failed verification'}
Move-Item "$d\speaker.tmp" "$d\speaker.onnx" -Force

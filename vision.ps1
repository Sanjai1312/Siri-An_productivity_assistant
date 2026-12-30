$ErrorActionPreference='Stop'
$d="$env:LOCALAPPDATA\NOVA"
foreach($prefix in @('','mmproj-')){
 $file=$prefix+'SmolVLM-500M-Instruct-Q8_0.gguf'
 $hash=if ($prefix){'d1eb8b6b23979205fdf63703ed10f788131a3f812c7b1f72e0119d5d81295150'}else{'9d4612de6a42214499e301494a3ecc2be0abdd9de44e663bda63f1152fad1bf4'}
 if (!(Test-Path "$d\$file")){
  curl.exe -fsSL --retry 3 "https://huggingface.co/ggml-org/SmolVLM-500M-Instruct-GGUF/resolve/main/$file" -o "$d\$file.part"
  if ($LASTEXITCODE -or (Get-FileHash "$d\$file.part").Hash -ne $hash){throw "Download failed or unexpected checksum for $file"}
  Move-Item -LiteralPath "$d\$file.part" -Destination "$d\$file"
 }
 if ((Get-FileHash "$d\$file").Hash -ne $hash){throw "Unexpected checksum for $file"}
}

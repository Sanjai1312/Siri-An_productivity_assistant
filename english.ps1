$ErrorActionPreference='Stop'
$dest="$env:LOCALAPPDATA\NOVA\base.en"
New-Item -ItemType Directory -Force $dest|Out-Null
foreach ($file in 'model.bin','config.json','vocabulary.txt','tokenizer.json'){
 if (!(Test-Path "$dest\$file")){
  curl.exe -fsSL --retry 3 "https://huggingface.co/Systran/faster-whisper-base.en/resolve/main/$file" -o "$dest\$file.part"
  if($LASTEXITCODE){throw "Download error $file"}
  Move-Item -LiteralPath "$dest\$file.part" -Destination "$dest\$file"
 }
}
if ((Get-FileHash "$dest\model.bin").Hash -ne '2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef'){throw 'Invalid English model'}

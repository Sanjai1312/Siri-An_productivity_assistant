param([switch]$SkipBrain, [switch]$TinyASR)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$d="$env:LOCALAPPDATA\NOVA"
$py="$d\venv\Scripts\python.exe"
if (!(Test-Path $py)){
 py -3.11 -m venv "$d\venv"
 if ($LASTEXITCODE){throw "Python 3.11 x64 required"}
}
& $py -m pip install --disable-pip-version-check -r requirements.lock
if ($LASTEXITCODE){throw 'Dependency installation failed'}
& $py -m pip check
if ($LASTEXITCODE){throw 'Dependency mismatch'}
& "$PSScriptRoot\models.ps1" -Brain:(!$SkipBrain)
& "$PSScriptRoot\english.ps1"
& "$PSScriptRoot\speaker.ps1"
if (!$SkipBrain){ & "$PSScriptRoot\vision.ps1" }
if ($TinyASR) {
 & $py install_tinyasr.py
 if ($LASTEXITCODE){throw 'TinyASR installation failed'}
 & $py -c "import store; c=store.settings(); c.update(local_asr='tinyasr',tinyasr_dir=''); store.save(c)"
 if ($LASTEXITCODE){throw 'Cannot enable TinyASR'}
}
& $py check_voice.py
if ($LASTEXITCODE){throw 'Speech diagnostics failed'}
Write-Host 'Ready. Run .\launch.cmd'

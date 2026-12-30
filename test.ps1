param([switch]$Desktop,[switch]$Brain)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$py="$env:LOCALAPPDATA\NOVA\venv\Scripts\python.exe"
& $py test_nova.py
if ($LASTEXITCODE){throw 'Test suite failed'}
& $py check_voice.py
if ($LASTEXITCODE){throw 'Speech test failed'}
if ($Desktop){& $py check_desktop.py
if ($LASTEXITCODE){throw 'Desktop test failed'}}
if ($Brain){& $py check_brain.py
if ($LASTEXITCODE){throw 'Local inference failed'}}
& $py check_orb.py
if ($LASTEXITCODE){throw "Voice overlay test failed"}
& $py main.py --smoke
if ($LASTEXITCODE){throw 'Dashboard test failed'}

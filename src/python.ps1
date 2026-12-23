# Resolve Python consistently in the entry point and all new-image workers.
$ErrorActionPreference='Stop'
if ($env:IMAGE_RESTORATION_PYTHON) {
    return (Resolve-Path -LiteralPath $env:IMAGE_RESTORATION_PYTHON).Path
}
foreach ($file in @("$PSScriptRoot/../.venv/Scripts/python.exe","$PSScriptRoot/../../comfyui/venv/Scripts/python.exe")) {
    if (Test-Path -LiteralPath $file -PathType Leaf) { return (Resolve-Path -LiteralPath $file).Path }
}
return (Get-Command python -CommandType Application | Select-Object -First 1).Source

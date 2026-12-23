#requires -Version 7.0
[CmdletBinding()]
param(
    [string]$OutputDirectory,
    [switch]$BuildOnly
)
$ErrorActionPreference = 'Stop'
$project = [IO.Path]::GetFullPath('../../..', $PSScriptRoot)
if (!$OutputDirectory) {
    $OutputDirectory=Join-Path $project ('runs/V81-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
}
$work = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
$base = Join-Path $project 'data/daniya/base'
$jpg = Join-Path $project 'data/daniya/original.jpg'
$bin = Join-Path $work 'bin'
if ((Test-Path -LiteralPath $work) -or
    ($work.StartsWith($project + '\',[StringComparison]::OrdinalIgnoreCase) -and
     (!$work.StartsWith("$project\runs\",[StringComparison]::OrdinalIgnoreCase) -or
      $work.StartsWith("$project\runs\daniya\",[StringComparison]::OrdinalIgnoreCase)))) {
    throw 'Choose a new output folder under runs or outside ImageRestoration.'
}
function Assert-DaniyaDigest([string]$Path, [string]$Expected) {
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Expected) {
        throw "Daniya SHA-256 mismatch for $Path"
    }
}
if (!$BuildOnly) {
    $python = (Resolve-Path -LiteralPath "$project/../comfyui/venv/Scripts/python.exe").Path
    $reference = Get-Content -LiteralPath "$project/data/daniya/references/input.json" -Raw | ConvertFrom-Json
    $baseline = Get-Content -LiteralPath "$base/verification.json" -Raw | ConvertFrom-Json
    Assert-DaniyaDigest $jpg $reference.jpg_check
    Assert-DaniyaDigest "$base/merged.png" $baseline.v81_sha256
}
$null = New-Item -ItemType Directory -Path $work
& "$PSScriptRoot/build.cmd" $bin
if ($LASTEXITCODE) { throw "V8.1 build failed ($LASTEXITCODE)" }
if ($BuildOnly) {
    Write-Output "Built 8 tools in $bin"
    return
}

# The original C++ programs resolve all intermediate data relative to their working directory.
$line = Join-Path $work 'LineStudy'
$null = New-Item -ItemType Directory -Path "$work/Daniya"
Copy-Item -LiteralPath $jpg -Destination "$work/Daniya/original.jpg"
function Invoke-DaniyaStage([string]$Folder, [string]$Program, [string[]]$Arguments) {
    $path = Join-Path $line $Folder
    [void][IO.Directory]::CreateDirectory($path)
    Push-Location -LiteralPath $path
    try {
        Write-Output "Running $Program $Arguments"
        & (Join-Path $bin "$Program.exe") @Arguments
        if ($LASTEXITCODE) { throw "$Program failed ($LASTEXITCODE)" }
    } finally { Pop-Location }
}
Invoke-DaniyaStage '.' 'LineStudy' @('../Daniya/original.jpg','Daniya')
Invoke-DaniyaStage 'Polish' 'Polish' @('../Daniya','Daniya')
Invoke-DaniyaStage 'Polish/Pressure' 'Pressure' @('../Daniya','Daniya')
Invoke-DaniyaStage 'Glaze' 'Glaze' @('../Daniya/color.png','../Polish/Pressure/Daniya/ink.png','../../Daniya/original.jpg','Final','1.0')
Invoke-DaniyaStage 'Light' 'V5' @('Daniya')
Invoke-DaniyaStage 'Illumination' 'V6' @('Daniya')
# V7 supplies only the comparison panel required by the unmodified V8 renderer.
Invoke-DaniyaStage 'Inlay' 'V7' @('Daniya')
Invoke-DaniyaStage 'Evidence' 'V8' @('Final')
$evidence = Join-Path $line 'Evidence'
Assert-DaniyaDigest "$evidence/Final/merged.png" $baseline.v8_sha256
Invoke-DaniyaStage 'Evidence' 'V8' @('V81','--clean-ring')

# Execute the verifier from src and keep its output with this run.
& $python -E -B -X utf8 "$PSScriptRoot/src/Evidence/verify-ring.py" "$evidence/V81"
if ($LASTEXITCODE) { throw 'Ring checks failed.' }
Assert-DaniyaDigest "$evidence/V81/merged.png" $baseline.v81_sha256
foreach ($name in 'inlay.png','patch-on-V8.png') {
    Assert-DaniyaDigest "$evidence/V81/$name" (Get-FileHash -LiteralPath "$base/$name").Hash
}
Write-Output "Verified V8.1 image and both overlays in $evidence/V81"

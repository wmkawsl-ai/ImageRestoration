param([switch]$FindParts)
$ErrorActionPreference='Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $py=(Resolve-Path -LiteralPath '../../../../comfyui/venv/Scripts/python.exe').Path
    $audit = Join-Path $PSScriptRoot '../../../runs/daniya/audit.json'
    $prior=if (Test-Path -LiteralPath $audit) { (Get-Content -Raw -Encoding utf8 -LiteralPath $audit | ConvertFrom-Json -AsHashtable).sha256 }
    if ($FindParts) {
        & $py -B -X utf8 -u regions.py cpu key bow eye hair
        if ($LASTEXITCODE) {throw 'Base proposals failed'}
        & $py -B -X utf8 -u regions.py cuda leftEye chain leftHair tile00 tile01 tile10 tile11 tile20 tile21 tile30 tile31 tile40 tile41 lowChain
        if ($LASTEXITCODE) {throw 'New proposals failed'}
    }
    foreach ($step in 'select_tiles.py','compose.py','layered.py','gallery.py','verify.py') {
        Write-Output $step
        & $py -B -X utf8 -u $step
        if ($LASTEXITCODE) {throw "Failed $step"}
    }
    $after=(Get-Content -Raw -Encoding utf8 -LiteralPath $audit | ConvertFrom-Json -AsHashtable).sha256
    if ($prior) {
        foreach($item in $prior.Keys) {
            if ($prior[$item] -eq $after[$item]) { Write-Output "MATCH $item" }
            else {Write-Warning "Changed $item"}
        }
    }
} finally { Pop-Location }

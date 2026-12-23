param([ValidateSet('encode','anchor','sample','decode','register')][string]$From='encode',[switch]$Lower)
$ErrorActionPreference='Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $before=$env:PAINT09_LOWER
    $env:PAINT09_LOWER=if($Lower){'1'}else{'0'}
    $prefix=if($Lower){'extra-'}else{''}
    $py=(Resolve-Path -LiteralPath '../../../../comfyui/venv/Scripts/python.exe').Path
    $work = (Resolve-Path -LiteralPath '../../../runs/daniya').Path
    if ($From -eq 'encode') {
      & $py -B -X utf8 settings.py
      if ($LASTEXITCODE) {throw 'Input error'}
    }
    $start=$false
    foreach ($step in 'encode','anchor','sample','decode','register') {
        if ($From -eq $step) { $start=$true }
        if (!$start) { continue }
        Write-Output "$(Get-Date -Format T) $step"
        $log = Join-Path $work "$prefix$step.log"
        & $py -B -X utf8 -u stage.py $step *> $log
        $code=$LASTEXITCODE
        Get-Content -LiteralPath $log -Tail 5
        if ($code -ne 0) {throw "Failed at $step"}
    }
} finally { $env:PAINT09_LOWER=$before; Pop-Location }

#requires -Version 7.0
param(
    [ValidateSet('Help', 'Base', 'RestoreCPU', 'CheckCPU', 'PreparePaint13', 'TrialPaint13', 'PublishPaint13', 'CheckPaint13', 'Verify', 'Replay', 'Restore', 'CheckRun', 'RebuildCanvas', 'PreparePaint10', 'TrialPaint10', 'PublishPaint10', 'CheckPaint10')]
    [string]$Action = 'Help',
    [string]$InputImage,
    [string]$OutputDirectory,
    [switch]$Resume,
    [string]$CandidateJob,
    [string]$TrialHash,
    [string]$ReviewNote
)
$ErrorActionPreference = 'Stop'
$paint = Join-Path $PSScriptRoot 'src/LineJudge/Paint09'
$final = Join-Path $PSScriptRoot 'runs/daniya/Final'
if ($Action -eq 'Help') {
    Write-Output 'Run.ps1 -Action RestoreCPU -InputImage <image> -OutputDirectory .\runs\demo'
    Write-Output 'For GPU restoration and reviewed Paint13 or Paint10 see README.md. Replay and Verify need the historical archive.'
    return
}
$python = & "$PSScriptRoot/src/python.ps1"

if ($Action -match '^(Prepare|Trial|Publish|Check)Paint(10|13)$') {
    $version = $Matches[2]
    if (!$OutputDirectory) { throw 'Supply -OutputDirectory for this review.' }
    $review = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
    $pipeline = Join-Path $PSScriptRoot 'src/LineJudge/Paint10/general/pipeline.py'
    if ($version -eq '13') { $pipeline = Join-Path $PSScriptRoot 'src/LineJudge/Paint13/general.py' }
    if ($Action -ne "PublishPaint$version" -and ($TrialHash -or $ReviewNote)) {throw 'Only publication accepts trial approval.'}
    $reviewArgs = @($Action,$review)
    if ($Action -eq "PreparePaint$version") {
        if ([bool]$CandidateJob -eq [bool]$InputImage) {throw 'Choose -CandidateJob for reuse OR -InputImage for new sampling.'}
        if (Test-Path -LiteralPath $review) {throw "Use a new Paint$version directory."}
        if ($InputImage) {
            $CandidateJob = "$review-sources"
            & $python -E -B -X utf8 $pipeline ValidateNew $review $CandidateJob
            if ($LASTEXITCODE -ne 0) { throw 'Choose separate directories for the new image and review.' }
            & "$PSScriptRoot/src/LineJudge/Restore/job.ps1" -Action Restore -InputImage $InputImage -OutputDirectory $CandidateJob -Resume:$Resume -StopAfterRegions
        } elseif ($Resume) {throw 'CandidateJob reuse is always read-only. Omit -Resume.'}
        $reviewArgs += (Resolve-Path -LiteralPath $CandidateJob).Path
    } elseif ($InputImage -or $CandidateJob -or $Resume) {
        throw 'Review is bound to its source. Only preparation accepts source arguments.'
    }
    if ($Action -eq "PublishPaint$version") {
        if (!$TrialHash -or !$ReviewNote) {throw 'Inspect trial/result.png and supply -TrialHash and -ReviewNote.'}
        $reviewArgs += @($TrialHash,$ReviewNote)
    }
    & $python -E -B -X utf8 -u $pipeline @reviewArgs
    if ($LASTEXITCODE -ne 0) {throw "$Action failed."}
    return
}
if ($CandidateJob -or $TrialHash -or $ReviewNote) {throw 'Unexpected review arguments.'}

if ($Action -in 'Base','RestoreCPU','CheckCPU','Restore','CheckRun','RebuildCanvas') {
    & "$PSScriptRoot/src/LineJudge/Restore/job.ps1" -Action $Action -InputImage $InputImage -OutputDirectory $OutputDirectory -Resume:$Resume
    return
}
if ($InputImage -or $OutputDirectory -or $Resume) { throw 'For new images use -Action Restore.' }

function Test-PaintManifest([string]$Folder) {
    $lines = Get-Content -LiteralPath (Join-Path $Folder 'SHA256SUMS.txt') -Encoding utf8
    if (!$lines) { throw "Empty manifest in $Folder" }
    foreach ($line in $lines) {
        if ($line -notmatch '^([0-9a-f]{64})  (.+)$') { throw "Bad manifest line in $Folder" }
        $expected = $Matches[1]
        $path = [IO.Path]::GetFullPath($Matches[2], $Folder)
        if (!$path.StartsWith($Folder + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
            throw "Path outside $Folder"
        }
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $expected) {
            throw "SHA-256 mismatch for $path"
        }
    }
    Write-Output "OK  $($lines.Count) files in $Folder"
}

Test-PaintManifest $final
if ($Action -eq 'Replay') {
    & (Join-Path $paint 'run.ps1')
    Test-PaintManifest $final
}
& $python -E -B -X utf8 (Join-Path $paint 'verify.py') --check
if ($LASTEXITCODE -ne 0) { throw 'Paint09 verification failed.' }
Write-Output 'OK  StrokeStudy + LineJudge / Daniya Paint09'

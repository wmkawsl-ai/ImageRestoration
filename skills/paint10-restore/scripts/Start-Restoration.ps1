#requires -Version 7.0
[CmdletBinding()]
param(
    [Parameter(Mandatory, Position=0)][string]$InputImage,
    [ValidateSet('Auto','Paint14','Paint13','Paint10','Restore','CPU')][string]$Mode='Auto',
    [string]$CandidateJob,
    [switch]$Fresh,
    [string]$OutputDirectory,
    [string]$ProjectRoot
)
$ErrorActionPreference='Stop'
$src = (Resolve-Path -LiteralPath $InputImage).Path
if (!(Test-Path -LiteralPath $src -PathType Leaf)) { throw 'Expected a source file.' }
if ($CandidateJob -and ($Fresh -or $Mode -in 'CPU','Restore')) { throw 'Only reviewed modes reuse candidates. Omit -Fresh.' }
if (!$ProjectRoot) {
    foreach ($root in @("$PSScriptRoot/../../..",$env:IMAGE_RESTORATION_ROOT,$PWD.Path,"$PWD/ImageRestoration")) {
        if ($root -and (Test-Path -LiteralPath "$root/Run.ps1" -PathType Leaf) -and
                (Test-Path -LiteralPath "$root/src/LineJudge/Paint13/general.py" -PathType Leaf)) {
            $ProjectRoot=$root
            break
        }
    }
}
if (!$ProjectRoot) { throw 'Run inside ImageRestoration or set IMAGE_RESTORATION_ROOT to the repository directory.' }
$project = (Resolve-Path -LiteralPath $ProjectRoot).Path
$run = Join-Path $project 'Run.ps1'
$reviewColor = $Mode -in 'Auto','Paint14'
if ($Mode -eq 'Paint14') { $Mode='Paint13' } # Start with full-color review before checking surfaces.
$sha = (Get-FileHash -Algorithm SHA256 -LiteralPath $src).Hash
if (!$Fresh -and $Mode -in 'Auto','Paint13','Paint10') {
    if ($CandidateJob) {
        $CandidateJob = (Resolve-Path -LiteralPath $CandidateJob).Path
        $meta = Get-Content -Raw -LiteralPath "$CandidateJob/job.json" | ConvertFrom-Json
        if ($meta.source_sha256 -ne $sha) {throw 'CandidateJob belongs to a different image.'}
    } elseif (Test-Path -LiteralPath "$project/runs") {
        $jobs = Get-ChildItem -LiteralPath "$project/runs" -Directory | Sort-Object LastWriteTime -Descending
        foreach ($folder in $jobs) {
            $dir = $folder.FullName
            if (!(Test-Path -LiteralPath "$dir/job.json") -or
                !(Test-Path -LiteralPath "$dir/candidates/register.done.json") -or
                !(Test-Path -LiteralPath "$dir/candidates/input.json")) {continue}
            try { $meta = Get-Content -Raw -LiteralPath "$dir/job.json" | ConvertFrom-Json }
            catch { continue }
            if ($meta.source_sha256 -ne $sha) { continue }
            $info = Get-Content -Raw -LiteralPath "$dir/candidates/input.json" | ConvertFrom-Json -AsHashtable
            $incomplete = $info.xy_square.Keys | Where-Object {
                !(Test-Path -LiteralPath "$dir/candidates/$_/parts.npz") -or
                !(Test-Path -LiteralPath "$dir/candidates/$_/parts.json")
            }
            if (!$incomplete) { $CandidateJob=$dir; break }
        }
    }
}
if ($Mode -eq 'Auto') {
    $Mode='Paint13'
    if (!$CandidateJob) {
        $missing = @(
            'src/ComfyUI/runtime/comfy_extras/nodes_minimax_h3.py',
            'data/models/h3/minimax_h3_image_pruned_w4a8.safetensors',
            'data/models/h3/minimax_h3_image_vae_fp16.safetensors',
            '../comfyui/models/text_encoders/qwen3vl_32b_minimax_h3_int8_convrot.safetensors',
            '../comfyui/models/sams/sam_vit_b_01ec64.pth',
            'data/models/line/chosen.pt'
        ) | Where-Object { !(Test-Path -LiteralPath "$project/$_" -PathType Leaf) }
        if (!$missing) {
            if (Test-Path -LiteralPath "$project/src/python.ps1") { $python = & "$project/src/python.ps1" }
            else { $python = "$project/../comfyui/venv/Scripts/python.exe" }
            & $python -E -B -c 'import torch, torchvision, segment_anything, sys; sys.exit(0 if torch.cuda.is_available() else 1)'
            if ($LASTEXITCODE) { $missing='CUDA or GPU Python dependencies' }
        }
        if ($missing) {
            if ($Fresh) {throw "Fresh sampling unavailable. Missing $missing"}
            Write-Warning "Using V8.1 CPU only. H3 unavailable. Missing $missing"
            $Mode='CPU'
        }
    }
}
if (!$OutputDirectory) {
    $OutputDirectory = Join-Path $project ('runs/{0}-{1}-{2}' -f $Mode,(Get-Date -Format 'yyyyMMdd-HHmmss'),[guid]::NewGuid().ToString('N').Substring(0,6))
}
$work = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
Write-Output "Mode=$Mode Work=$work"
if ($Mode -in 'Paint13','Paint10') {
    if ($CandidateJob) {
        Write-Output "Reusing candidates from $CandidateJob"
        & $run -Action "Prepare$Mode" -CandidateJob $CandidateJob -OutputDirectory $work
    } else {
        & $run -Action "Prepare$Mode" -InputImage $src -OutputDirectory $work
    }
    $record=Get-Content -Raw -LiteralPath "$work/review-input.json" | ConvertFrom-Json
    if ($record.inputs.source -ne $sha) { throw 'Wrong source after preparation.' }
    Write-Output "Review required. Inspect $work/evidence and continue with Trial$Mode, Publish$Mode and Check$Mode."
    if ($reviewColor) {
        Write-Output "Paint14 workflow. Inspect color transitions after Paint13 review. For confirmed artifacts use PreparePaint14 -Paint13Directory `"$work`" -OutputDirectory `"$work-Paint14`"."
    }
} elseif ($Mode -eq 'CPU') {
    & $run -Action RestoreCPU -InputImage $src -OutputDirectory $work
    & $run -Action CheckCPU -OutputDirectory $work
} else {
    & $run -Action Restore -InputImage $src -OutputDirectory $work
    & $run -Action CheckRun -OutputDirectory $work
}

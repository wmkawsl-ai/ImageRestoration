#requires -Version 7.0
param([string]$Action,[string]$InputImage,[string]$OutputDirectory,[switch]$Resume,[switch]$StopAfterRegions)
$ErrorActionPreference = 'Stop'
$project = [IO.Path]::GetFullPath('../../..',$PSScriptRoot)
$python = & "$project/src/python.ps1"
if ($Action -eq 'Restore') {
    $dependencies = @(
        'src/ComfyUI/runtime/comfy_extras/nodes_minimax_h3.py',
        'data/models/h3/minimax_h3_image_pruned_w4a8.safetensors',
        'data/models/h3/minimax_h3_image_vae_fp16.safetensors',
        '../comfyui/models/text_encoders/qwen3vl_32b_minimax_h3_int8_convrot.safetensors',
        '../comfyui/models/sams/sam_vit_b_01ec64.pth',
        'data/models/line/chosen.pt'
    )
    $missing = $dependencies | Where-Object { !(Test-Path -LiteralPath "$project/$_" -PathType Leaf) }
    if ($missing) { throw ("Missing dependencies. See docs/新图修复.md or use -Action Base. " + ($missing -join ', ')) }
}
if ($Action -in 'Restore','Base','RestoreCPU') {
    if (!$InputImage -or !(Test-Path -LiteralPath $InputImage -PathType Leaf)) {throw 'Supply -InputImage with a JPG or PNG path.'}
    $source = (Resolve-Path -LiteralPath $InputImage).Path
} elseif ($Resume -or $InputImage) { throw 'Unexpected input or resume flag for this action.' }
if (!$OutputDirectory) {
    if ($Resume -or $Action -in 'CheckRun','CheckCPU') {throw 'Supply -OutputDirectory for this action.'}
    $OutputDirectory = Join-Path $project ('runs/{0}-{1}' -f $Action,(Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
}
$job = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
if ($job.StartsWith($project + '\',[StringComparison]::OrdinalIgnoreCase) -and
    (!$job.StartsWith("$project\runs\",[StringComparison]::OrdinalIgnoreCase) -or
     $job.StartsWith("$project\runs\daniya\",[StringComparison]::OrdinalIgnoreCase))) {
    throw 'Choose a new folder in runs or outside ImageRestoration. Daniya is reserved.'
}
if ($Action -eq 'RestoreCPU' -and $Resume) {throw 'Use CheckCPU for completed CPU jobs, or start with a fresh directory.'}
if ($Action -eq 'CheckCPU') {
    & $python -E -B -X utf8 "$project/src/LineJudge/Paint13/general.py" CheckCPU $job
    if ($LASTEXITCODE -ne 0) {throw 'CPU output verification failed.'}
    return
}
if ($Resume -or $Action -eq 'CheckRun') {
    if (!(Test-Path -LiteralPath "$job/job.json" -PathType Leaf)) {throw 'No restore job here.'}
} else {
    if (Test-Path -LiteralPath $job) {throw 'Choose a new output directory. Use -Resume only for the same image.'}
    $null = New-Item -Path $job -ItemType Directory
}
Write-Output "Job: $job"
function Invoke-RestoreWorker([string]$Name) {
    Write-Output ("[{0}] {1}" -f (Get-Date -Format HH:mm:ss),$Name)
    & $python -E -B -X utf8 -u "$PSScriptRoot/worker.py" $Name $job $source
    if ($LASTEXITCODE -ne 0) { throw "Stage $Name failed. Job: $job" }
}
if ($Action -eq 'CheckRun') { Invoke-RestoreWorker 'check';return }
if ($Action -eq 'RebuildCanvas') {
    & $python -E -B -X utf8 -u "$project/src/StrokeStudy/Paint07/rebuild.py" $job
    if ($LASTEXITCODE -ne 0) { throw 'Paint07 rebuild failed' }
    return
}
Invoke-RestoreWorker 'input'
if (!(Test-Path -LiteralPath "$job/native.json")) {
    $native=Join-Path $job ('native-' + [guid]::NewGuid().ToString('N').Substring(0,8))
    $bin=Join-Path $native 'bin'
    $null=New-Item -Path $native -ItemType Directory
    & "$project/src/StrokeStudy/V8.1/build.cmd" $bin portable
    if ($LASTEXITCODE) {throw 'Native tool build failed'}
    function Invoke-PlateTool([string]$Name,[string[]]$Params) {
        & "$bin/$Name.exe" @Params
        if ($LASTEXITCODE) {throw "Native step $Name failed"}
    }
    $ref="$job/source.png"
    Invoke-PlateTool 'LineStudy' @($ref,"$native/extract")
    Invoke-PlateTool 'Polish' @("$native/extract","$native/polish",$ref)
    Invoke-PlateTool 'Pressure' @("$native/polish","$native/pressure","$native/extract/color.png",$ref)
    Invoke-PlateTool 'Glaze' @("$native/extract/color.png","$native/pressure/ink.png",$ref,"$native/glaze",'1.0')
    $digests = @{}
    foreach ($name in 'extract/color.png','pressure/ink.png','glaze/color.png','glaze/merged.png') {
        $digests[$name]=(Get-FileHash -LiteralPath "$native/$name").Hash
    }
    @{dir=[IO.Path]::GetFileName($native);files=$digests} | ConvertTo-Json | Set-Content -Encoding utf8 -LiteralPath "$job/native.json"
}
Invoke-RestoreWorker 'base'
if ($Action -eq 'RestoreCPU') {
    & $python -E -B -X utf8 "$project/src/LineJudge/Paint13/general.py" RestoreCPU $job
    if ($LASTEXITCODE -ne 0) {throw 'CPU export failed.'}
    return
}
if ($Action -eq 'Base') {
    Write-Output "Base ready at $job/base/merged.png"
    return
}
foreach ($step in 'windows','encode','anchor','sample','decode','register','regions','canvas','compose','layers','audit','check') {
    Invoke-RestoreWorker $step
    if ($StopAfterRegions -and $step -eq 'regions') {return}
}
Write-Output "Verified $job/result.png and $job/result.psd"

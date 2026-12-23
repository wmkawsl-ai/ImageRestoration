# Paint14 · Color continuity across tiles

[简体中文](../LineJudge/Paint14.md) · **English** · [Project home](../../README.en.md)

Paint14 is the current stable version. When neighboring redraws disagree about lighting on a smooth object, a shadow can end abruptly at a tile seam or a local correction. A reviewer picks the affected surfaces. Paint14 corrects the color layer while preserving the approved Paint13 ink file byte for byte.

## Start from a reviewed image

Follow [Paint13 review](architecture.md#review-a-new-image) through `CheckPaint13`. Keep that work directory and its source job, base, candidates and review files. Paint14 runs on the CPU and needs no additional sampling. For an existing review, set `$work` to its path.

```powershell
$work = '.\runs\example-p13'
$py = & .\src\python.ps1
& $py -E -B -X utf8 .\skills\paint10-restore\scripts\inspect_transitions.py $work
```

Inspect the input, V8.1, stitched draft and approved result at both original and full resolution. The scanner ranks jumps in color relative to V8.1. Use `--box L T R B` to inspect one object. Real creases and intentional highlights may also rank highly. Keep Paint13 if no correction is warranted.

## Mark the surfaces

```powershell
$next = "$work-Paint14"
.\Run.ps1 -Action PreparePaint14 -Paint13Directory $work -OutputDirectory $next
```

Use a new sibling directory. In its `areas.json`, keep the generated `paint13` and `trialHash`. Add one object like this to the `areas` array per affected surface. Replace every example coordinate with your own.

```json
{
  "name": "Sleeve",
  "seed": [44,45],
  "search": [0,0,112,96],
  "view": [22,16,90,80],
  "check": [35,30,65,60],
  "point": [50,46,"x"]
}
```

Use **original image pixels**. Divide 4× canvas coordinates by four. Rectangles use left, top, right and bottom, excluding the last two boundaries.

- Give each surface a unique name and one seed inside a smooth region of V8.1. Leave a margin around the entire object in `search`. Stop and check for leaks if the surface reaches the search boundary. The selected masks must be disjoint.
- Use `view` for the comparison crop. The `check` rectangle limits scoring only. Place `point` inside it, at least six pixels from the image edges. Measure across a vertical band with `x` or across a horizontal band with `y`.
- Add any extra rectangles to the top-level `preserve` array, for example `[[30,24,37,37]]`. Previous protected areas stay locked.

## Compare and export

```powershell
.\Run.ps1 -Action TrialPaint14 -OutputDirectory $next
```

Inspect `trial/compare.png`. From left to right the columns show V8.1, A (Paint13), B (broad color adjustment) and C (multiscale adjustment). Check `trial/mask.png` and `trial/result.png` for lost brushwork, damaged highlights and changes outside the intended surface. Adjust the selection and repeat, or keep Paint13. Only export Paint14 when you approve C.

Set `$seen14` to the exact `trialHash` of the inspected Paint14 trial in `trial/audit.json`. Set `$note14` to your observations.

```powershell
.\Run.ps1 -Action PublishPaint14 -OutputDirectory $next -TrialHash $seen14 -ReviewNote $note14
.\Run.ps1 -Action CheckPaint14 -OutputDirectory $next
```

Open `final/index.html` to compare the images. Keep both working directories for replay. The verifier checks the mask, protected pixels, ink hash, layer composite and all seven PSD layer channels. The export commands only write local files.

## Scope and evidence

The [implementation](../../src/LineJudge/Paint14/continuity.py) grows a connected surface around each seed using V8.1 color and contour cues. It estimates the color difference within the surface using normalized Gaussian filters at 24, 3.8 and 1 output pixels. On faint semitransparent shadows it can adjust the underlying color. It may also reduce intentional variation in a redraw. The reference check covered two forearms in one illustration. Use visual review on other materials. [Offline tests](../../tests/paint14.py) exercise color recovery, protection and boundary rejection.

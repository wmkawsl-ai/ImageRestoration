# Paint10 stroke review

[简体中文](../LineJudge/Paint10通用.md) · **English** · [Project home](../../README.en.md) · [GPU setup](setup.md)

Paint10 starts with the clean 4× ink and color layers. A reviewer inspects the alternatives, traces the changes worth making, and checks a trial render. The scripts validate the decisions and export the result. You can review the images yourself or use the optional [Codex skill in Chinese](../../skills/paint10-restore/SKILL.md). The scripts do not call Codex automatically.

## 1. Prepare the candidates

Run PowerShell 7 from the repository root. Choose **one** of the following starting points and use a fresh review directory.

### Reuse a complete candidate job

Check `source.png` and compare the original file's SHA-256 digest with `source_sha256` in `job.json`. A reusable job must contain `job.json`, `source.png`, `base/`, and the full `candidates/` directory with generation, registration, and segmentation records. A CPU-only `Base` run has no redraws to review.

```powershell
$job = '.\runs\example'
$work = '.\runs\example-review'
.\Run.ps1 -Action PreparePaint10 -CandidateJob $job -OutputDirectory $work
```

This reads the existing job without resampling. If validation fails, check the job directory and missing files before continuing.

### Generate new candidates

Complete [GPU setup](setup.md), then supply the original image. This command creates a sibling directory named `example-review-sources` and stops after segmentation, before automatic blending.

```powershell
$src = 'D:\Art\example.jpg'
$work = '.\runs\example-review'
.\Run.ps1 -Action PreparePaint10 -InputImage $src -OutputDirectory $work
```

If sampling stops before the review directory exists, repeat the command with `-Resume` and the same input. Use `-CandidateJob` without `-Resume` for an existing complete job.

## 2. Review the evidence

Open the JPEG sheets in `$work\evidence`. The top row shows the base and aligned candidates. The bottom row shows the original ink and differences. Cyan marks added lines, red marks removed lines, and orange suggests a shift. Blue and purple indicate lighter and darker areas respectively.

Check the unmarked candidate images as well. Several redraws can agree on the same mistaken detail. For eyes, compare the gaze and expression at the original viewing size before judging individual eyelashes.

## 3. Record decisions

Edit `decisions.txt`. Keep the first line, `@ <binding>`, exactly as generated. Replace `pending` on every `window` line with a specific observation. Add at least one decision for each window, even when rejecting every change. Here is an illustrative excerpt for a single window.

```text
window tile000 Keep the expression marks and restore only the left hair contour.
# ID action window seed width strength x1,y1 x2,y2 ... reason
A01 lock tile000 81723 21 0 120,271 92,257 69,267 71,291 99,305 All three redraws erased the expression mark
A04 copy tile000 56983 15 .81 76,680 100,602 148,502 204,406 248,318 Follow the hair contour without introducing another strand
```

Use unique IDs and the actual window names and seeds from your job. Each path needs at least two distinct integer points inside the window and a written reason.

| Action | Effect | Strength |
|---|---|---|
| `copy` | Transfer ink and color along a path, weighted by the evidence. | Greater than 0, up to 1 |
| `tip` | Use exactly four cubic Bézier control points to taper a stroke. Width is limited to 40 pixels. | Greater than 0, up to 1 |
| `lift` | Soften the previous stroke and restore the underlying color. New ink is limited to 17% of the normal amount. | Greater than 0, up to 1 |
| `skip` | Reject this proposal. Other windows may still edit the same area. | 0 |
| `lock` | Protect the path across all overlapping windows. | 0 |

Coordinates use the top-left corner of the 4× canvas as the origin. Find the window's `[x0, y0, n]` in `review-input.json` under `inputs.boxes`. Convert a point `(u, v)` on the 1024 × 1024 aligned candidate to canvas coordinates with

```text
x = round(x0 + (u + 0.5) * n / 1024 - 0.5)
y = round(y0 + (v + 0.5) * n / 1024 - 0.5)
```

Clamp the point to the window bounds. For actions other than `tip`, width is the nominal brush radius, from 0.25 to the smaller of 160 and the window side length. The feathered edge can reach about 1.48 times that radius. The [renderer](../../src/LineJudge/Paint10/general/strokes.py) processes color and ink separately, blends overlapping sources, and applies tapered tips last.

## 4. Inspect a trial

```powershell
.\Run.ps1 -Action TrialPaint10 -OutputDirectory $work
```

Review `trial/result.png` and `trial/trial.json`. Check the full composition first, then zoom in on eyelids, hair tips, open contours, and overlaps. Revise the decisions and repeat the trial as needed. Each trial replaces the previous preview and starts again from the clean base layers.

## 5. Export and verify

After inspecting the current trial, enter its `trialHash` and your observations. `PublishPaint10` writes the approved result to a local `final/` directory. It does not upload anything.

```powershell
$seenHash = Read-Host 'Enter the trialHash of the image you reviewed'
$note = Read-Host 'What did you check in this trial?'
.\Run.ps1 -Action PublishPaint10 -OutputDirectory $work -TrialHash $seenHash -ReviewNote $note
.\Run.ps1 -Action CheckPaint10 -OutputDirectory $work
```

Changed decisions or a stale hash invalidate approval. Once `final/` exists, you can verify it again or start a separate review in a new directory.

The [verification step](../../src/LineJudge/Paint10/general/execution.py) replays the render, checks that an empty plan reproduces the base, verifies protected pixels, and reads back the PSD's RGB color layer, RGBA ink layer, and composite. It cannot judge whether a change preserves the artist's intent.

Open `final/index.html` to inspect the paths, candidates, and reasons. In `owner.png`, zero means unchanged and positive values identify the primary decision by its position in the list, starting at one. Keep the review folder, trial, and original job together for replay and comparison. You can share the PNG and PSD separately.

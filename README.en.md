# ImageRestoration

[简体中文](README.md) · **English**

Restore illustrations at 4× resolution and keep the line art and color on separate layers. Start with a CPU preview, then use optional GPU redraws to recover details. You can review individual strokes to preserve facial expressions, fine contours, and intentional gaps.

**Stable version · [Paint14 color continuity](docs/en/paint14.md)**

If a shadow stops at a tile boundary, mark the affected surface in the reviewed Paint13 image. Paint14 corrects its color while keeping the ink file unchanged.

[Quick start](#quick-start) · [GPU setup](docs/en/setup.md) · [Stroke review](docs/en/paint10.md) · [How Paint13 works](docs/en/architecture.md)

## Choose a workflow

| Goal | Entry point | What you need |
|---|---|---|
| Preview the enlarged illustration and its layers | `Base` | Windows, PowerShell 7, Python, and MSVC. Runs on the CPU without model downloads. |
| Export a 4× PNG, layered PSD, and comparison page from one image | `RestoreCPU` | The same CPU setup. Exports the V8.1 ink and color layers. |
| Restore an image automatically and export a layered PSD | `Restore` | CUDA, ComfyUI, MiniMax H3, Qwen3-VL, SAM, and the included Pilot15 checkpoint. |
| Decide which lines to add, soften, or protect | [Paint10](docs/en/paint10.md) | An existing candidate job or a configured GPU environment to generate one. Review the drafts and record your decisions. |
| Stitch full-color redraws and correct local mistakes | [Paint13](docs/en/architecture.md#review-a-new-image) | A matching local job or a configured GPU to redraw the input. Codex or a human reviewer selects the drafts. |
| Correct color bands after stitching or local edits | [Paint14](docs/en/paint14.md) | A verified Paint13 review and a seed for each affected surface. No new sampling. |

## Quick start

On Windows, install PowerShell 7, Python 3.10, and Visual Studio 2022 Community with the **Desktop development with C++** workload. Run these commands from the repository root. Replace the input path with your own file and choose a new output directory.

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\Run.ps1 -Action RestoreCPU -InputImage 'D:\Art\example.jpg' -OutputDirectory .\runs\demo
.\Run.ps1 -Action CheckCPU -OutputDirectory .\runs\demo
```

Open `runs/demo/final/index.html` to compare the input and the 4× output. The same folder contains `result.png`, `result.psd`, the transparent `ink.png` and the underlying `color.png`. Use `Base` for a preview at `base/merged.png` without the PSD.

Use a single opaque JPEG or PNG. Each side must be 32 to 7,500 pixels, with at most 5,625,000 pixels in total. Try a small image first. Quadrupling both dimensions produces 16 times as many pixels.

## Start with one image in Codex

Open the repository in Codex, attach your original and ask “Follow `skills/paint10-restore/SKILL.md` to restore this image through final export. Preserve the expression and intentional gaps.” The [skill](skills/paint10-restore/SKILL.md) keeps its original name. By default it looks for a matching input hash, then tries fresh H3 sampling. Without a matching cache or GPU setup, it reports the missing dependencies and exports the CPU version.

```powershell
.\skills\paint10-restore\scripts\Start-Restoration.ps1 -InputImage 'D:\Art\example.jpg'
```

When run alone, the launcher pauses for review in Paint13 and Paint10. Codex can inspect the drafts in the conversation, fill in the review, inspect the trial, export and verify. You can also [review the drafts yourself](docs/en/architecture.md#review-a-new-image). Choose `-Mode Paint14` for the full workflow starting with Paint13 review and a check for color bands, `-Mode Paint13` for full-color review alone, `-Mode Paint10` for stroke review, `-Mode Restore` for automatic GPU restoration or `-Mode CPU` for automatic CPU export. Use `-Fresh` in a review mode to force new sampling.

## How restoration works

The CPU stage extracts strokes in C++, estimates how their width varies with pen pressure, and uses Python to repair small gaps and remove isolated specks. The optional GPU stage redraws overlapping regions several times to produce candidate images.

```mermaid
flowchart TD
  A[Input image] --> B[4x base with separate ink and color layers]
  B --> C[Overlapping tiles and multiple H3 redraws]
  C --> D[Pilot15 line extraction and two-way alignment]
  D --> E[Difference maps and SAM segmentation]
  E --> F[Automatic selection]
  E --> G[Stroke review and protected regions]
  E --> K[Paint13 draft selection and stitching]
  K --> L[Local corrections and visual review]
  L --> M[Check Paint13 and lighting across tiles]
  M -->|Band detected| N[Paint14 surface correction and review]
  M -->|Keep draft| I
  N --> I
  B --> H[Apply selected ink and color]
  F --> H
  G --> H
  H --> I[Composite and verify layers]
  I --> J[PNG, layered PSD, and local comparison page]
```

Paint10 starts from the base layers and applies selected changes from the redraws. Paint13 starts from full-color redraws and corrects omissions or unwanted additions. Both approaches can introduce plausible details that differ from the original. Check expressions and silhouettes at the original size, then zoom in to inspect eyelashes, jewelry, patterns, and seams.

The optional [Codex review skill](skills/paint10-restore/SKILL.md) is written in Chinese. The scripts run locally and do not call Codex. You can follow the [English review guide](docs/en/paint10.md) to record decisions yourself.

## Check the installation

```powershell
.\.venv\Scripts\python.exe -B tests/smoke.py
.\.venv\Scripts\python.exe -B tests/paint14.py
.\.venv\Scripts\python.exe -B src/LineJudge/Paint10/general/test_review.py
```

The first suite checks seam selection and layered PSD export using synthetic data. The second checks Paint14 color correction and mask boundaries. The third checks review decisions and protection across overlapping tiles. Its optional integration test skips automatically unless you set `PAINT10_TEST_JOB` to a complete candidate job.

## License

The project's own code, documentation, and [Pilot15 checkpoint](data/models/line/chosen.pt) are available under the [MIT License](LICENSE). See [Pilot15](docs/en/setup.md#pilot15) for the checksum and limitations.

Original artwork, training images, generated images, cached jobs, third-party weights, and the ComfyUI runtime are excluded. External dependencies retain their own licenses.

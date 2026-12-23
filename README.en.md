# ImageRestoration

[简体中文](README.md) · **English**

Restore illustrations at 4× resolution and keep the line art and color on separate layers. Start with a CPU preview, then use optional GPU redraws to recover details. You can review individual strokes to preserve facial expressions, fine contours, and intentional gaps.

[Quick start](#quick-start) · [GPU setup](docs/en/setup.md) · [Stroke review](docs/en/paint10.md) · [How Paint13 works](docs/en/architecture.md)

## Choose a workflow

| Goal | Entry point | What you need |
|---|---|---|
| Preview the enlarged illustration and its layers | `Base` | Windows, PowerShell 7, Python, and MSVC. Runs on the CPU without model downloads. |
| Restore an image automatically and export a layered PSD | `Restore` | CUDA, ComfyUI, MiniMax H3, Qwen3-VL, SAM, and the included Pilot15 checkpoint. |
| Decide which lines to add, soften, or protect | [Paint10](docs/en/paint10.md) | An existing candidate job or a configured GPU environment to generate one. Review the drafts and record your decisions. |
| Study how full-color redraws are stitched and corrected | [Paint13](src/LineJudge/Paint13/) | Two case studies. Replaying them requires the original images, cached candidates, and review records, which are outside this repository. |

## Quick start

On Windows, install PowerShell 7, Python 3.10, and Visual Studio 2022 Community with the **Desktop development with C++** workload. Run these commands from the repository root. Replace the input path with your own file and choose a new output directory.

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\Run.ps1 -Action Base -InputImage 'D:\Art\example.jpg' -OutputDirectory .\runs\demo
```

Open `runs/demo/base/merged.png` to see the 4× result. The same folder contains `ink.png`, the line art with transparency, and `color.png`, the underlying color layer.

Use a single opaque JPEG or PNG. Each side must be 32 to 7,500 pixels, with at most 5,625,000 pixels in total. Try a small image first. Quadrupling both dimensions produces 16 times as many pixels.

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
  B --> H[Apply selected ink and color]
  F --> H
  G --> H
  H --> I[Composite and verify layers]
  I --> J[PNG, layered PSD, and local comparison page]
```

Paint10 starts from the base layers and applies selected changes from the redraws. The Paint13 experiments start from full-color redraws and correct omissions or unwanted additions. Both approaches can introduce plausible details that differ from the original. Check expressions and silhouettes at the original size, then zoom in to inspect eyelashes, jewelry, patterns, and seams.

The optional [Codex review skill](skills/paint10-restore/SKILL.md) is written in Chinese. The scripts run locally and do not call Codex. You can follow the [English review guide](docs/en/paint10.md) to record decisions yourself.

## Check the installation

```powershell
.\.venv\Scripts\python.exe -B tests/smoke.py
.\.venv\Scripts\python.exe -B src/LineJudge/Paint10/general/test_review.py
```

The first suite checks seam selection and layered PSD export using synthetic data. The second checks review decisions and protection across overlapping tiles. Its optional integration test skips automatically unless you set `PAINT10_TEST_JOB` to a complete candidate job.

## License

The project's own code, documentation, and [Pilot15 checkpoint](data/models/line/chosen.pt) are available under the [MIT License](LICENSE). See [Pilot15](docs/en/setup.md#pilot15) for the checksum and limitations.

Original artwork, training images, generated images, cached jobs, third-party weights, and the ComfyUI runtime are excluded. External dependencies retain their own licenses.

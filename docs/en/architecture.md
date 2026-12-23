# LineJudge, Paint13 and Paint14

[简体中文](../LineJudge/README.md) · **English** · [Project home](../../README.en.md)

The stable [Paint14 workflow](paint14.md) starts with a reviewed Paint13 image. It corrects lighting on selected surfaces with the ink layer locked.

For a new illustration, start with the [CPU base](../../README.en.md#quick-start), [automatic GPU restoration](setup.md), or [Paint10 stroke review](paint10.md). The research scripts for individual illustrations rely on private inputs and decisions that are outside the public repository.

## Source map

| Module | What it does |
|---|---|
| [StrokeStudy](../../src/StrokeStudy/) | Extracts strokes, estimates pen pressure, refines shading, and produces ink and color layers. |
| [Restore](../../src/LineJudge/Restore/) | Validates the input, plans tiles, runs sampling and registration, and selects candidate details automatically. |
| [Paint09](../../src/LineJudge/Paint09/) | Estimates damage, proposes regions with SAM, and exports layered PSDs. The historical `Verify` and `Replay` commands require the archived case files. |
| [Paint10](../../src/LineJudge/Paint10/general/) | Applies reviewed stroke edits, protects selected regions, and verifies the exported layers. |
| [Paint11](../../src/LineJudge/Paint11/) and [Paint12](../../src/LineJudge/Paint12/) | Explore color and lighting edits with the ink layer fixed, first by region and then by entire object. |
| [Paint13](../../src/LineJudge/Paint13/) | Stitches full-color redraws and corrects selected areas while retaining the lighting and brushwork of the chosen drafts. |
| [Paint14](../../src/LineJudge/Paint14/) | [Review lighting across tiles](paint14.md), select surfaces and export a color correction with unchanged ink. |

## Review a new image

The [general entry point](../../src/LineJudge/Paint13/general.py) reads the window layout and seeds from each job. After [GPU setup](setup.md), run these commands from the project root.

```powershell
$work = '.\runs\example-p13'
.\Run.ps1 -Action PreparePaint13 -InputImage 'D:\Art\example.jpg' -OutputDirectory $work
```

This creates a sibling directory ending in `-sources`. To reuse a complete local Restore job, replace the input argument with `-CandidateJob <job-directory>`. Check that the source hash matches your original. Open `review-input.json` for the job location, available seeds and boxes. Compare the original, base, each sheet under `evidence/` and aligned candidates. Codex or a human reviewer fills in `review.json`.

- Keep `binding`. Write an observation in `note` for every window. Each main tile needs a `pick` of either an integer seed or `"base"`. The `left` and `top` seam preferences range from 0 to 1 across the overlap. Leave them at 0.5 to start. Detail windows only require notes.
- Start with empty `edits` and `protect` if needed. Inspect the stitched trial before adding corrections. Coordinates are global pixels on the 4× canvas. A 1024-square donor at `[x,y,n]` maps a local point `(u,v)` to `(round(x+u*n/1024), round(y+v*n/1024))`.
- Each item in `edits` needs a unique `id`, a `note`, a `from` value of `base`, `source` or `window/seed`, a polygon `path` like `"18,244 130,220 123,322 15,318"` and a `feather` of 0.25 to 80 pixels. Keep the feather inside the donor. The `protect` object maps names to rectangles `[left,top,right,bottom]` with exclusive right and bottom edges. These lock the stitched pixels against later edits.

```powershell
.\Run.ps1 -Action TrialPaint13 -OutputDirectory $work
```

Inspect `trial/result.png`, `stitched.png` and `changes.png`. Revise the decisions and rerun the trial as needed. Set `$seenHash` to the printed hash of the trial you inspected and `$note` to your review observations.

```powershell
.\Run.ps1 -Action PublishPaint13 -OutputDirectory $work -TrialHash $seenHash -ReviewNote $note
.\Run.ps1 -Action CheckPaint13 -OutputDirectory $work
```

Open `final/index.html` and keep the related directories for comparison and verification. Publication writes local files only. The scripts check hashes and pixels. Visual review stays with Codex or the reviewer.

## How Paint13 works

```mermaid
flowchart TD
  A[Original and base image] --> R[Review each window and select a draft]
  H[Aligned H3 redraws] --> R
  R --> S[Find seams in the overlaps]
  S --> P[Stitched color image]
  A --> C[Record local corrections]
  H --> C
  P --> C
  C --> M[Apply edits within approved regions]
  M --> D[Separate trial ink and color layers]
  D --> V[Codex or reviewer checks expression, gaps, lighting and seams]
  V -->|Revise| C
  V -->|Approve| E[Replay the approved trial and export]
  E --> T[Verify the composite and all seven layer channels]
  T --> Q{Unwanted color band?}
  Q -->|No| Z[Keep Paint13]
  Q -->|Yes| A14[Paint14 corrects surface color with ink locked]
  A14 --> B14[Visual review and replay]
```

The [two-window study](../../src/LineJudge/Paint13/restore.py) keeps one primary redraw and uses a second to cover the remaining edge. The [multi-window study](../../src/LineJudge/Paint13/daniya.py) builds a portrait from five rows of two tiles, then draws corrections from detail windows or the base image.

### Choosing what to keep

A sharper crop can change the expression by thickening eyelashes or darkening a pupil. Compare each draft with the whole illustration before selecting it. Check whether gaps in a ribbon pattern or highlights in a chain are intentional.

### Joining tiles

The program measures color differences and edge strength in overlapping regions. `find_cut` uses dynamic programming to trace a connected seam through similar pixels. `stitch` blends a narrow band along that path. The 4× render reuses the seam coordinates and resamples each source directly.

### Correcting and exporting

The reviewer records a source, path, feather width, and reason for each correction. The [compositor](../../src/LineJudge/Paint13/composition.py) checks that pixels outside the approved areas and inside protected rectangles match the stitched image. It verifies that recombining the two layers reproduces the approved pixels exactly.

This check measures export fidelity. A detail inferred from a blur, such as the shape of a key tooth, can still differ from the artist's original drawing.

Both studies use image-specific coordinates, source fingerprints, and cached candidates. To test the reusable seam and layer code without those archives, run the [smoke tests](../../tests/smoke.py) described in the [installation checks](../../README.en.md#check-the-installation).

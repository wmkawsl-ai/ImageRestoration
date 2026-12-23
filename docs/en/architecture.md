# LineJudge and the Paint13 experiments

[简体中文](../LineJudge/README.md) · **English** · [Project home](../../README.en.md)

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
  M --> V[Inspect expression, gaps, lighting, and seams]
  V -->|Revise| C
  V -->|Approve| E[Separate ink and color]
  E --> T[Verify the composite and all seven layer channels]
```

The [two-window study](../../src/LineJudge/Paint13/restore.py) keeps one primary redraw and uses a second to cover the remaining edge. The [multi-window study](../../src/LineJudge/Paint13/daniya.py) builds a portrait from five rows of two tiles, then draws corrections from detail windows or the base image.

### Choosing what to keep

A sharper crop can change the expression by thickening eyelashes or darkening a pupil. Compare each draft with the whole illustration before selecting it. Check whether gaps in a ribbon pattern or highlights in a chain are intentional.

### Joining tiles

The program measures color differences and edge strength in overlapping regions. `find_cut` uses dynamic programming to trace a connected seam through similar pixels. `stitch` blends a narrow band along that path. The 4× render reuses the seam coordinates and resamples each source directly.

### Correcting and exporting

The reviewer records a source, path, feather width, and reason for each correction. `apply` checks that pixels outside the approved areas and inside protected rectangles stay unchanged. After review, the program separates the final color image into two layers and verifies that recombining them reproduces the approved pixels exactly.

This check measures export fidelity. A detail inferred from a blur, such as the shape of a key tooth, can still differ from the artist's original drawing.

Both studies use image-specific coordinates, source fingerprints, and cached candidates. To test the reusable seam and layer code without those archives, run the [smoke tests](../../tests/smoke.py) described in the [installation checks](../../README.en.md#check-the-installation).

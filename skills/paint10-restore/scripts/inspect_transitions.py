"""Report locations for visual inspection. No image or review files are changed."""
import argparse
import hashlib
import json
from pathlib import Path

import cv2 as cv
import numpy as np


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def checked(path, expected, size):
    with path.open("rb") as stream:
        sha = hashlib.sha256()
        for block in iter(lambda: stream.read(1 << 20), b""):
            sha.update(block)
    if sha.hexdigest() != expected:
        raise ValueError(f"Input changed: {path}")
    image = cv.imread(str(path), cv.IMREAD_COLOR)
    if image is None or list(image.shape[1::-1]) != size:
        raise ValueError(f"Check image size: {path}")
    return cv.resize(image, (size[0] // 4, size[1] // 4), interpolation=cv.INTER_AREA)


def scan(base, render, count, box=None):
    """Rank excess color jumps on smooth base pixels at the input resolution."""
    residual = cv.GaussianBlur(render.astype("f") - base, (0, 0), 1.25)
    spread = cv.morphologyEx(base, cv.MORPH_GRADIENT, np.ones((7, 7), np.uint8)).max(2)
    smooth = (spread < 15).astype("f")
    scores = []
    for axis in (0, 1):
        mask = smooth * np.roll(smooth, 5, axis) * np.roll(smooth, -5, axis)
        gap = np.roll(residual, 5, axis) - np.roll(residual, -5, axis)
        peak = np.abs(gap).max(2) * mask
        kernel = (9, 3) if axis == 0 else (3, 9)
        score = cv.blur(peak, kernel) * mask
        score[:8] = score[-8:] = 0
        score[:, :8] = score[:, -8:] = 0
        scores.append(score)
    both = np.maximum(*scores)
    if box is not None:
        x1, y1, x2, y2 = box
        if not (0 <= x1 < x2 <= both.shape[1] and 0 <= y1 < y2 <= both.shape[0]):
            raise ValueError("Use a box inside the source image")
        both[:y1] = both[y2:] = 0
        both[:, :x1] = both[:, x2:] = 0
    for _ in range(count):
        _, peak, _, (x, y) = cv.minMaxLoc(both)
        if peak < 2:
            return
        direction = "up/down" if scores[0][y, x] >= scores[1][y, x] else "left/right"
        yield dict(x=x, y=y, axis=direction, score=round(peak, 2))
        both[max(0, y-30):y+31, max(0, x-30):x+31] = 0


def inspect(work, count, box):
    meta = read(work/"review-input.json")
    inputs = meta["inputs"]
    trial = work/"trial"
    report = read(trial/"trial.json")
    if report["binding"] != meta["binding"] or report["version"] != "Paint13":
        raise ValueError("Expected the Paint13 trial belonging to this review")
    if report["reviewSHA256"] != hashlib.sha256((work/"review.json").read_bytes()).hexdigest():
        raise ValueError("Review changed. Run TrialPaint13 before checking.")
    size = inputs["size"]
    base_path = "base/merged.png"
    base = checked(work/meta["job"]/base_path, inputs["files"][base_path], size)
    print("Inspect in source pixels (multiply x and y by 4 on the output).")
    print("Results are relative to the base. Real details can also rank highly.")
    for name in ("stitched", "result"):
        image = checked(trial/f"{name}.png", report["trialFiles"][name], size)
        print(name, json.dumps(list(scan(base, image, count, box))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review", type=Path)
    parser.add_argument("--count", type=int, default=12)
    parser.add_argument("--box", type=int, nargs=4, metavar=("L", "T", "R", "B"),
                        help="Restrict the search to one area in source pixels")
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be positive")
    inspect(args.review, args.count, args.box)

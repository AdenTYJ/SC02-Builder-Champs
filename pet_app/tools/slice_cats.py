"""Cut each 'how are you today?' sheet in Cat_pics into 8 transparent sprites.

Only needed when you add a new cat sheet. Run from the project folder:
    uv run --with pillow --with scipy python pet_app/tools/slice_cats.py

Sheets must use the same 4 x 2 layout: angry, happy, sad, stern on top,
stressed, reassuring, scared, fearful underneath, on a plain background.
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "Cat_pics"
OUTPUT = ROOT / "pet_app" / "sprites"
EMOTIONS = ["angry", "happy", "sad", "stern", "stressed", "reassuring", "scared", "fearful"]
SPRITE_HEIGHT = 160
SMALL_HEIGHT = 110


def slice_sheet(path, out_dir):
    image = Image.open(path).convert("RGB")
    rgb = np.asarray(image).astype(float)
    h, w, _ = rgb.shape
    corners = np.concatenate([rgb[:8, :8].reshape(-1, 3), rgb[:8, -8:].reshape(-1, 3),
                              rgb[-8:, :8].reshape(-1, 3), rgb[-8:, -8:].reshape(-1, 3)])
    background = np.median(corners, axis=0)
    distance = np.sqrt(((rgb - background) ** 2).sum(axis=2))
    ink = distance > 38
    # Drop the dark purple label text so long tails touching a word don't merge with it.
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    text = (r < 130) & (g < 90) & (b < 150) & (b - g > 25) & (r > g + 10)
    ink &= ~ndimage.binary_dilation(text, iterations=3)

    # Merge each cat with its nearby sweat drops and motion lines, keep text separate.
    grown = ndimage.binary_dilation(ink, iterations=max(4, w // 160))
    labels, count = ndimage.label(grown)
    blobs = []
    for index, box in enumerate(ndimage.find_objects(labels), start=1):
        bh, bw = box[0].stop - box[0].start, box[1].stop - box[1].start
        if bh > h * 0.15 and bw > w * 0.08 and bh < h * 0.6:
            blobs.append((index, box))
    if len(blobs) != 8:
        raise RuntimeError(f"{path.name}: found {len(blobs)} cats, expected 8")

    # Order top row left to right, then bottom row.
    blobs.sort(key=lambda b: b[1][0].start)
    rows = [sorted(blobs[:4], key=lambda b: b[1][1].start), sorted(blobs[4:], key=lambda b: b[1][1].start)]
    out_dir.mkdir(parents=True, exist_ok=True)
    for emotion, (index, box) in zip(EMOTIONS, rows[0] + rows[1]):
        region = labels[box] == index
        solid = ndimage.binary_fill_holes(ink[box] & region)
        # Fill the body, but reopen large gaps that are clearly background.
        gaps = solid & ~ink[box]
        gap_labels, _ = ndimage.label(gaps)
        sizes = ndimage.sum(gaps, gap_labels, range(gap_labels.max() + 1))
        open_gap = (sizes[gap_labels] > 60) & (distance[box] < 14)
        alpha = solid & ~open_gap
        alpha = ndimage.binary_erosion(alpha, iterations=1) | (ink[box] & (distance[box] > 90))

        crop = np.dstack([rgb[box].astype(np.uint8), (alpha * 255).astype(np.uint8)])
        sprite = Image.fromarray(crop, "RGBA")
        sprite = sprite.crop(sprite.getbbox())
        scale = SPRITE_HEIGHT / sprite.height
        sprite = sprite.resize((round(sprite.width * scale), SPRITE_HEIGHT), Image.LANCZOS)
        # Hard edges so the desktop window's transparency key never shows a halo.
        r, g, b, a = sprite.split()
        a = a.point(lambda v: 255 if v > 140 else 0)
        sprite = Image.merge("RGBA", (r, g, b, a))
        sprite.save(out_dir / f"{emotion}.png")
        # Smaller copies (and mirrored ones for walking left) for the desktop window.
        small_dir = out_dir / "small"
        small_dir.mkdir(exist_ok=True)
        small = sprite.resize((round(sprite.width * SMALL_HEIGHT / SPRITE_HEIGHT), SMALL_HEIGHT), Image.LANCZOS)
        r, g, b, a = small.split()
        small = Image.merge("RGBA", (r, g, b, a.point(lambda v: 255 if v > 140 else 0)))
        small.save(small_dir / f"{emotion}.png")
        small.transpose(Image.FLIP_LEFT_RIGHT).save(small_dir / f"{emotion}_left.png")


def main():
    sheets = sorted(SOURCE.glob("*.jpg")) + sorted(SOURCE.glob("*.png"))
    if not sheets:
        sys.exit(f"No sheets found in {SOURCE}")
    for sheet in sheets:
        name = sheet.stem.removesuffix("_cat")
        slice_sheet(sheet, OUTPUT / name)
        print(f"{sheet.name} -> pet_app/sprites/{name}/")


if __name__ == "__main__":
    main()

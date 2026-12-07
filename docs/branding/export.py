"""Regenerate the Store and picker images from the full-resolution artwork."""

from pathlib import Path

from PIL import Image

MASTERS = Path(__file__).resolve().parent
STORE = MASTERS.parents[1] / "store"


def export(source, target, size):
    with Image.open(MASTERS / source) as master:
        image = master.convert("RGB").resize(size, Image.Resampling.LANCZOS)
        image.save(STORE / target, compress_level=9)


if __name__ == "__main__":
    export("header.png", "thumbnail.png", (1000, 360))
    export("avatar.png", "avatar.png", (96, 96))

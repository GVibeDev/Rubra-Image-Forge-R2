from __future__ import annotations

import hashlib
from pathlib import Path

from PIL import Image, UnidentifiedImageError


class ImageReadError(RuntimeError):
    """Raised when a candidate image cannot be decoded safely."""


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_image(path: Path) -> tuple[int, int, str, bool]:
    try:
        with Image.open(path) as image:
            image.load()
            width, height = image.size
            mode = image.mode
            has_transparency = _has_actual_transparency(image)
            return width, height, mode, has_transparency
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ImageReadError(str(exc)) from exc


def _has_actual_transparency(image: Image.Image) -> bool:
    if "A" in image.getbands():
        alpha = image.getchannel("A")
        minimum, _maximum = alpha.getextrema()
        return minimum < 255

    if image.mode == "P" and "transparency" in image.info:
        rgba = image.convert("RGBA")
        minimum, _maximum = rgba.getchannel("A").getextrema()
        return minimum < 255

    return False

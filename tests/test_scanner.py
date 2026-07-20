from pathlib import Path
from shutil import copyfile

import pytest
from PIL import Image

from rubra_image_forge.models import ScanConfig
from rubra_image_forge.scanner import ScanConfigurationError, scan_images


def test_scan_detects_alpha_duplicates_and_corruption(tmp_path: Path) -> None:
    root = tmp_path / "assets"
    sub = root / "nested"
    sub.mkdir(parents=True)
    out = root / "generated-webp"

    opaque = root / "opaque.PNG"
    alpha = sub / "token.png"
    duplicate = sub / "token-copy.png"
    corrupted = root / "broken.jpg"

    Image.new("RGB", (16, 12), (10, 20, 30)).save(opaque)
    image = Image.new("RGBA", (8, 8), (255, 0, 0, 0))
    image.save(alpha)
    copyfile(alpha, duplicate)
    corrupted.write_bytes(b"not-an-image")
    out.mkdir()
    Image.new("RGB", (2, 2), (0, 0, 0)).save(out / "ignored.png")

    cfg = ScanConfig(
        source_roots=(root,),
        output_root=out,
        extensions=frozenset({"png", "jpg"}),
        recursive=True,
        preserve_structure=True,
    )
    report = scan_images(cfg)

    assert report.compatible_count == 4
    assert report.error_count == 1
    assert report.transparent_count == 2
    assert len(report.duplicate_groups) == 1
    assert set(report.duplicate_groups[0].files) == {alpha, duplicate}
    assert report.blocked is True
    assert all(out not in r.source_path.parents for r in report.records)


def test_overlapping_roots_are_rejected(tmp_path: Path) -> None:
    root = tmp_path / "assets"
    child = root / "child"
    child.mkdir(parents=True)
    cfg = ScanConfig(
        source_roots=(root, child),
        output_root=tmp_path / "out",
        extensions=frozenset({"png"}),
    )
    with pytest.raises(ScanConfigurationError):
        scan_images(cfg)

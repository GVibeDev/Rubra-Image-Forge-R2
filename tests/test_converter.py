from __future__ import annotations

import shutil
import threading
from pathlib import Path

import pytest
from PIL import Image

from rubra_image_forge import converter
from rubra_image_forge.converter import ConversionConfigurationError, convert_images, validate_conversion
from rubra_image_forge.models import ConversionConfig, ScanConfig
from rubra_image_forge.scanner import scan_images


def make_scan(root: Path, output: Path, extensions: set[str] | None = None):
    return scan_images(
        ScanConfig(
            source_roots=(root,),
            output_root=output,
            extensions=frozenset(extensions or {"png"}),
            preserve_structure=False,
            collision_policy="version",
        )
    )


def test_pillow_conversion_preserves_dimensions_and_alpha(tmp_path: Path) -> None:
    root = tmp_path / "assets"
    output = tmp_path / "out"
    root.mkdir()
    Image.new("RGB", (32, 20), (10, 20, 30)).save(root / "opaque.png")
    Image.new("RGBA", (18, 22), (255, 0, 0, 0)).save(root / "alpha.png")

    scan = make_scan(root, output)
    report = convert_images(
        scan,
        ConversionConfig(backend="pillow", quality=80, keep_larger=True, workers=2),
    )

    assert report.converted_count == 2
    assert report.failed_count == 0
    assert report.cancelled is False
    for result in report.results:
        assert result.status == "converted"
        assert result.output_path is not None and result.output_path.exists()
        with Image.open(result.output_path) as image:
            assert image.format == "WEBP"
    with Image.open(output / "alpha.webp") as image:
        assert image.size == (18, 22)
        assert "A" in image.getbands()
        assert image.getchannel("A").getextrema()[0] < 255


def test_duplicate_policy_first_converts_only_first_copy(tmp_path: Path) -> None:
    root = tmp_path / "assets"
    output = tmp_path / "out"
    root.mkdir()
    first = root / "a.png"
    second = root / "b.png"
    Image.new("RGBA", (12, 12), (1, 2, 3, 128)).save(first)
    shutil.copyfile(first, second)

    scan = make_scan(root, output)
    report = convert_images(
        scan,
        ConversionConfig(duplicate_policy="first", keep_larger=True, workers=2),
    )

    assert report.converted_count == 1
    assert sum(result.status == "skipped_duplicate" for result in report.results) == 1
    assert sum(path.exists() for path in (output / "a.webp", output / "b.webp")) == 1


def test_changed_source_is_rejected_after_preflight(tmp_path: Path) -> None:
    root = tmp_path / "assets"
    output = tmp_path / "out"
    root.mkdir()
    source = root / "token.png"
    Image.new("RGB", (10, 10), (10, 20, 30)).save(source)
    scan = make_scan(root, output)

    # Same dimensions and usually same file size, but a different content hash.
    Image.new("RGB", (10, 10), (30, 20, 10)).save(source)
    report = convert_images(scan, ConversionConfig(verify_source_hash=True))

    assert report.failed_count == 1
    assert "preflight" in report.results[0].error.lower()
    assert not (output / "token.webp").exists()


def test_destination_appearing_after_preflight_is_not_overwritten(tmp_path: Path) -> None:
    root = tmp_path / "assets"
    output = tmp_path / "out"
    root.mkdir()
    source = root / "token.png"
    Image.new("RGB", (10, 10), (10, 20, 30)).save(source)
    scan = make_scan(root, output)

    output.mkdir()
    destination = output / "token.webp"
    destination.write_bytes(b"do-not-overwrite")
    report = convert_images(scan, ConversionConfig())

    assert report.failed_count == 1
    assert destination.read_bytes() == b"do-not-overwrite"
    assert "destinazione" in report.results[0].error.lower()


def test_keep_larger_false_discards_generated_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "assets"
    output = tmp_path / "out"
    root.mkdir()
    source = root / "tiny.png"
    Image.new("RGB", (1, 1), (1, 2, 3)).save(source)
    scan = make_scan(root, output)

    def fake_encode(_source, destination, _config, _cancel_event):
        Image.new("RGB", (1, 1), (1, 2, 3)).save(destination, format="WEBP", quality=80)
        with destination.open("ab") as handle:
            handle.write(b"x" * 2048)
        return "fake"

    monkeypatch.setattr(converter, "_encode_with_selected_backend", fake_encode)
    report = convert_images(scan, ConversionConfig(keep_larger=False))

    assert report.results[0].status == "not_smaller"
    assert not (output / "tiny.webp").exists()


def test_pre_cancelled_conversion_marks_jobs_cancelled(tmp_path: Path) -> None:
    root = tmp_path / "assets"
    output = tmp_path / "out"
    root.mkdir()
    Image.new("RGB", (10, 10), (1, 2, 3)).save(root / "one.png")
    Image.new("RGB", (10, 10), (4, 5, 6)).save(root / "two.png")
    scan = make_scan(root, output)
    event = threading.Event()
    event.set()

    report = convert_images(scan, ConversionConfig(), cancel_event=event)

    assert report.cancelled is True
    assert report.cancelled_count == 2
    assert not output.exists()


def test_explicit_missing_cwebp_is_rejected(tmp_path: Path) -> None:
    root = tmp_path / "assets"
    root.mkdir()
    Image.new("RGB", (2, 2)).save(root / "a.png")
    scan = make_scan(root, tmp_path / "out")

    with pytest.raises(ConversionConfigurationError):
        validate_conversion(
            scan,
            ConversionConfig(backend="cwebp", cwebp_path=tmp_path / "missing-cwebp"),
        )


def test_same_source_and_destination_is_never_overwritten(tmp_path: Path) -> None:
    root = tmp_path / "assets"
    root.mkdir()
    source = root / "already.webp"
    Image.new("RGB", (8, 8), (7, 8, 9)).save(source, format="WEBP")
    original = source.read_bytes()
    scan = scan_images(
        ScanConfig(
            source_roots=(root,),
            output_root=root,
            extensions=frozenset({"webp"}),
            preserve_structure=False,
            collision_policy="overwrite",
        )
    )

    report = convert_images(scan, ConversionConfig())

    assert report.failed_count == 1
    assert source.read_bytes() == original
    assert "originali" in report.results[0].error.lower()

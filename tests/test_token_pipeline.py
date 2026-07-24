from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from rubra_image_forge.converter import convert_images
from rubra_image_forge.models import ConversionConfig, ScanConfig, TokenConfig
from rubra_image_forge.scanner import scan_images
from rubra_image_forge.token_pipeline import assess_token_candidate, process_token_image


def _checker_source(path: Path, size: int = 192) -> None:
    image = Image.new("RGB", (size, size), (252, 252, 252))
    draw = ImageDraw.Draw(image)
    tile = 16
    for y in range(0, size, tile):
        for x in range(0, size, tile):
            if ((x // tile) + (y // tile)) % 2:
                draw.rectangle((x, y, x + tile - 1, y + tile - 1), fill=(246, 246, 246))
    draw.ellipse((48, 24, 146, 176), fill=(52, 108, 64), outline=(25, 45, 28), width=4)
    # White detail enclosed by the subject must not be removed by a global white-key.
    draw.rectangle((82, 74, 112, 116), fill=(250, 250, 246), outline=(45, 72, 48), width=3)
    image.save(path)


def test_checkerboard_background_becomes_real_alpha_and_keeps_white_detail(tmp_path: Path, fake_gegl: Path) -> None:
    source = tmp_path / "token.png"
    _checker_source(source)

    result = process_token_image(source, TokenConfig(gegl_path=fake_gegl))

    assert result.output_dimensions == (256, 256)
    assert result.image.getpixel((0, 0))[3] == 0
    assert result.transparent_pixel_count > 0
    assert result.transparent_percent > 30
    # Center of the enclosed white detail remains part of the subject.
    assert result.image.getpixel((129, 127))[3] > 220


def test_bright_checkerboard_is_recognised_in_preflight(tmp_path: Path) -> None:
    source = tmp_path / "token.png"
    _checker_source(source)

    assessment = assess_token_candidate(source, TokenConfig())

    assert assessment.status == "bright_neutral"
    assert assessment.confidence >= 0.8
    assert assessment.background_rgb is not None


def test_uniform_coloured_border_can_be_removed_without_ai(tmp_path: Path, fake_gegl: Path) -> None:
    source = tmp_path / "blue.png"
    image = Image.new("RGB", (160, 120), (40, 90, 170))
    ImageDraw.Draw(image).rectangle((45, 18, 115, 110), fill=(190, 65, 45))
    image.save(source)

    result = process_token_image(
        source,
        TokenConfig(background_mode="auto_border", background_distance=24, gegl_path=fake_gegl),
    )

    assert result.image.size == (256, 256)
    assert result.image.getpixel((0, 0))[3] == 0
    assert result.transparent_percent > 40


def test_existing_alpha_is_preserved(tmp_path: Path, fake_gegl: Path) -> None:
    source = tmp_path / "alpha.png"
    image = Image.new("RGBA", (80, 100), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((10, 10, 70, 90), fill=(200, 80, 40, 255))
    image.save(source)

    result = process_token_image(source, TokenConfig(preserve_existing_alpha=True, gegl_path=fake_gegl))

    assert result.background_mode_used == "preserve_existing_alpha"
    assert result.image.size == (256, 256)
    assert result.image.getchannel("A").getextrema() == (0, 255)


def test_token_conversion_writes_verified_256_webp_and_metrics(tmp_path: Path, fake_gegl: Path) -> None:
    source = tmp_path / "single.png"
    output = tmp_path / "out"
    _checker_source(source)
    scan = scan_images(
        ScanConfig(
            source_roots=(source,),
            output_root=output,
            extensions=frozenset({"png"}),
            preserve_structure=False,
            pipeline_mode="token",
            token_config=TokenConfig(gegl_path=fake_gegl),
        )
    )

    assert scan.compatible_count == 1
    assert scan.token_ready_count == 1
    report = convert_images(
        scan,
        ConversionConfig(
            pipeline_mode="token",
            token_config=TokenConfig(gegl_path=fake_gegl),
            quality=88,
            method=6,
            keep_larger=True,
        ),
    )

    assert report.converted_count == 1
    result = report.results[0]
    assert result.output_dimensions == "256×256"
    assert result.token_preset == "BassAura"
    assert result.backend_used == "gegl-lohalo + pillow-webp"
    assert result.token_resize_engine == "GEGL LoHalo"
    assert result.token_resize_engine_version == "0.4.60"
    assert result.transparent_percent is not None and result.transparent_percent > 30
    assert result.output_path is not None and result.output_path.exists()
    with Image.open(result.output_path) as output_image:
        assert output_image.format == "WEBP"
        assert output_image.size == (256, 256)
        assert output_image.convert("RGBA").getchannel("A").getextrema()[0] == 0


def test_file_and_folder_sources_cannot_overlap(tmp_path: Path) -> None:
    root = tmp_path / "assets"
    root.mkdir()
    source = root / "one.png"
    _checker_source(source, size=64)

    from rubra_image_forge.scanner import ScanConfigurationError
    import pytest

    with pytest.raises(ScanConfigurationError, match="sovrappongono"):
        scan_images(
            ScanConfig(
                source_roots=(root, source),
                output_root=tmp_path / "out",
                extensions=frozenset({"png"}),
            )
        )

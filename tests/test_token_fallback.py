from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from rubra_image_forge.converter import convert_images
from rubra_image_forge.gegl_backend import GeglBackendError, find_gegl
from rubra_image_forge.models import ConversionConfig, ScanConfig, TokenConfig
from rubra_image_forge.scanner import scan_images
from rubra_image_forge.token_pipeline import TokenPipelineError, process_token_image


def _source(path: Path) -> None:
    image = Image.new("RGB", (180, 140), (250, 250, 250))
    draw = ImageDraw.Draw(image)
    draw.ellipse((42, 15, 145, 132), fill=(42, 92, 58), outline=(20, 35, 24), width=4)
    image.save(path)


def test_manual_lanczos_fallback_produces_256_alpha_webp(tmp_path: Path) -> None:
    source = tmp_path / "token.png"
    _source(source)

    result = process_token_image(
        source,
        TokenConfig(resize_backend="lanczos"),
    )

    assert result.output_dimensions == (256, 256)
    assert result.resize_engine == "Pillow Lanczos"
    assert result.resize_engine_path == ""
    assert result.preset == "Lanczos fallback"
    assert result.transparent_pixel_count > 0
    assert "selezionato manualmente" in result.warning


def test_auto_falls_back_when_gegl_is_unavailable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "token.png"
    _source(source)

    def fail(*args, **kwargs):
        raise GeglBackendError("runtime assente nel test")

    monkeypatch.setattr("rubra_image_forge.token_pipeline.bassaura_resize", fail)
    result = process_token_image(source, TokenConfig(resize_backend="auto"))

    assert result.resize_engine == "Pillow Lanczos"
    assert "runtime assente nel test" in result.warning
    assert result.image.size == (256, 256)


def test_strict_gegl_does_not_hide_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "token.png"
    _source(source)

    def fail(*args, **kwargs):
        raise GeglBackendError("GEGL strict non disponibile")

    monkeypatch.setattr("rubra_image_forge.token_pipeline.bassaura_resize", fail)
    with pytest.raises(TokenPipelineError, match="strict non disponibile"):
        process_token_image(source, TokenConfig(resize_backend="gegl"))


def test_scan_and_conversion_work_without_gegl_in_lanczos_mode(tmp_path: Path) -> None:
    source = tmp_path / "token.png"
    output = tmp_path / "out"
    _source(source)

    token_cfg = TokenConfig(resize_backend="lanczos")
    scan = scan_images(
        ScanConfig(
            source_roots=(source,),
            output_root=output,
            extensions=frozenset({"png"}),
            preserve_structure=False,
            pipeline_mode="token",
            token_config=token_cfg,
        )
    )

    assert scan.planned_count == 1
    assert any("Pillow Lanczos" in warning for warning in scan.warnings)

    report = convert_images(
        scan,
        ConversionConfig(
            pipeline_mode="token",
            token_config=token_cfg,
            quality=88,
            method=6,
        ),
    )
    assert report.converted_count == 1
    result = report.results[0]
    assert result.backend_used == "pillow-lanczos + pillow-webp"
    assert result.token_resize_engine == "Pillow Lanczos"
    assert result.output_path is not None
    with Image.open(result.output_path) as rendered:
        assert rendered.size == (256, 256)
        assert rendered.convert("RGBA").getchannel("A").getextrema()[0] == 0


def test_find_gegl_accepts_a_runtime_directory(tmp_path: Path) -> None:
    runtime = tmp_path / "runtime" / "gegl"
    bin_dir = runtime / "bin"
    bin_dir.mkdir(parents=True)
    executable = bin_dir / "gegl"
    executable.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    executable.chmod(0o755)

    assert find_gegl(runtime) == executable.resolve()

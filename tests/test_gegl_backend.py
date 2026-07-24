from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from rubra_image_forge.gegl_backend import GeglBackendError, bassaura_resize, probe_gegl


def test_probe_executes_real_lohalo_chain(fake_gegl: Path) -> None:
    probe = probe_gegl(fake_gegl, use_cache=False)

    assert probe.supports_lohalo is True
    assert probe.version == "0.4.60"
    assert probe.executable == fake_gegl.resolve()


def test_bassaura_resize_preserves_aspect_and_centers_without_second_resampling(
    tmp_path: Path,
    fake_gegl: Path,
) -> None:
    source = tmp_path / "wide.png"
    Image.new("RGBA", (200, 100), (120, 40, 20, 255)).save(source)

    output, probe = bassaura_resize(
        source,
        source_size=(200, 100),
        output_size=256,
        configured_path=fake_gegl,
    )

    assert output.size == (256, 256)
    assert probe.version == "0.4.60"
    alpha = output.getchannel("A")
    assert alpha.getbbox() == (0, 64, 256, 192)


def test_probe_rejects_executable_without_lohalo_support(tmp_path: Path) -> None:
    executable = tmp_path / "gegl"
    executable.write_text(
        "#!/bin/sh\n"
        "if [ \"$1\" = \"--version\" ]; then echo 'GEGL 0.4.60'; exit 0; fi\n"
        "echo 'sampler lohalo unsupported'\n"
        "exit 3\n",
        encoding="utf-8",
    )
    executable.chmod(0o755)

    with pytest.raises(GeglBackendError, match="test BassAura/LoHalo"):
        probe_gegl(executable, use_cache=False)

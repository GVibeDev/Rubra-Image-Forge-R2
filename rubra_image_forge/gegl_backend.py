from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, UnidentifiedImageError


class GeglBackendError(RuntimeError):
    """Raised when the external GEGL BassAura/LoHalo engine is unavailable or fails."""


@dataclass(frozen=True, slots=True)
class GeglProbe:
    executable: Path
    version: str
    supports_lohalo: bool
    diagnostic: str = ""

    @property
    def label(self) -> str:
        version = f" {self.version}" if self.version else ""
        return f"GEGL{version} · sampler LoHalo"


_EXECUTABLE_NAMES = (
    "gegl",
    "gegl.exe",
    "gegl-0.4",
    "gegl-0.4.exe",
)


def _unique_existing(paths: list[Path]) -> list[Path]:
    result: list[Path] = []
    seen: set[str] = set()
    for path in paths:
        try:
            resolved = path.expanduser().resolve()
        except OSError:
            continue
        key = os.path.normcase(str(resolved))
        if key in seen or not resolved.is_file():
            continue
        seen.add(key)
        result.append(resolved)
    return result


def _windows_candidates() -> list[Path]:
    candidates: list[Path] = []
    roots = [
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
        os.environ.get("LOCALAPPDATA"),
    ]
    relative_dirs = (
        Path("GIMP 3") / "bin",
        Path("GIMP 3.0") / "bin",
        Path("GIMP 3.2") / "bin",
        Path("GIMP 2") / "bin",
        Path("GIMP 2.10") / "bin",
    )
    for root_value in roots:
        if not root_value:
            continue
        root = Path(root_value)
        for relative in relative_dirs:
            directory = root / relative
            for name in _EXECUTABLE_NAMES:
                candidates.append(directory / name)
        # Covers minor-versioned GIMP folders without recursively scanning Program Files.
        for gimp_dir in root.glob("GIMP*"):
            if not gimp_dir.is_dir():
                continue
            for name in _EXECUTABLE_NAMES:
                candidates.append(gimp_dir / "bin" / name)
    return candidates


def find_gegl(configured_path: Path | None = None) -> Path | None:
    """Find the GEGL command line program distributed with GEGL/GIMP."""
    candidates: list[Path] = []
    if configured_path is not None and str(configured_path).strip():
        candidates.append(Path(configured_path))

    env_path = os.environ.get("RUBRA_GEGL_PATH")
    if env_path:
        candidates.append(Path(env_path))

    for name in _EXECUTABLE_NAMES:
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))

    if os.name == "nt":
        candidates.extend(_windows_candidates())

    existing = _unique_existing(candidates)
    return existing[0] if existing else None


def _subprocess_environment(executable: Path) -> dict[str, str]:
    env = dict(os.environ)
    binary_dir = str(executable.parent)
    env["PATH"] = binary_dir + os.pathsep + env.get("PATH", "")
    # Reference-quality, deterministic CPU processing. GEGL's LoHalo sampler is
    # the actual interpolation used by GIMP; Pillow is not used for token resizing.
    env["GEGL_QUALITY"] = "best"
    env["GEGL_THREADS"] = "1"
    env["GEGL_USE_OPENCL"] = "no"
    env["LC_ALL"] = "C"
    return env


def _run(
    command: list[str],
    *,
    executable: Path,
    timeout_seconds: int,
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command,
            cwd=executable.parent,
            env=_subprocess_environment(executable),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
            creationflags=(subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise GeglBackendError(
            f"GEGL non ha completato l'operazione entro {timeout_seconds} secondi."
        ) from exc
    except OSError as exc:
        raise GeglBackendError(f"Impossibile avviare GEGL: {exc}") from exc


def _parse_version(output: str) -> str:
    match = re.search(r"(?:GEGL|gegl)[^0-9]*([0-9]+(?:\.[0-9]+){1,3})", output)
    return match.group(1) if match else ""


_probe_lock = threading.Lock()
_probe_cache: dict[tuple[str, int, int], GeglProbe] = {}


def probe_gegl(
    configured_path: Path | None = None,
    *,
    timeout_seconds: int = 30,
    use_cache: bool = True,
) -> GeglProbe:
    """Run an actual LoHalo resize probe, not merely a path existence check."""
    executable = find_gegl(configured_path)
    if executable is None:
        raise GeglBackendError(
            "Motore BassAura non trovato. Installa GIMP/GEGL oppure seleziona "
            "gegl.exe (o gegl-0.4.exe) nella cartella bin di GIMP."
        )

    try:
        stat = executable.stat()
        cache_key = (os.path.normcase(str(executable)), stat.st_mtime_ns, stat.st_size)
    except OSError as exc:
        raise GeglBackendError(f"Impossibile leggere l'eseguibile GEGL: {exc}") from exc

    if use_cache:
        with _probe_lock:
            cached = _probe_cache.get(cache_key)
            if cached is not None:
                return cached

    version_result = _run(
        [str(executable), "--version"],
        executable=executable,
        timeout_seconds=timeout_seconds,
    )
    version = _parse_version(version_result.stdout or "")

    with tempfile.TemporaryDirectory(prefix="rubra-gegl-probe-") as temp_name:
        temp_dir = Path(temp_name)
        source = temp_dir / "probe.png"
        output = temp_dir / "probe-out.png"
        Image.new("RGBA", (8, 8), (40, 90, 160, 255)).save(source)
        command = [
            str(executable),
            str(source),
            "-o",
            str(output),
            "--",
            "scale-size",
            "x=4",
            "y=4",
            "sampler=lohalo",
        ]
        result = _run(command, executable=executable, timeout_seconds=timeout_seconds)
        diagnostic = (result.stdout or "").strip()
        if result.returncode != 0 or not output.exists():
            detail = diagnostic[-1200:] if diagnostic else f"codice uscita {result.returncode}"
            raise GeglBackendError(
                "L'eseguibile trovato non ha completato il test BassAura/LoHalo. "
                f"Dettagli: {detail}"
            )
        try:
            with Image.open(output) as rendered:
                rendered.load()
                if rendered.size != (4, 4):
                    raise GeglBackendError(
                        f"Test GEGL non valido: output {rendered.size[0]}×{rendered.size[1]}, atteso 4×4."
                    )
        except (OSError, UnidentifiedImageError) as exc:
            raise GeglBackendError(f"GEGL ha prodotto un PNG di test non leggibile: {exc}") from exc

    probe = GeglProbe(
        executable=executable,
        version=version,
        supports_lohalo=True,
        diagnostic=diagnostic,
    )
    if use_cache:
        with _probe_lock:
            _probe_cache.clear()
            _probe_cache[cache_key] = probe
    return probe


def bassaura_resize(
    source_path: Path,
    *,
    source_size: tuple[int, int],
    output_size: int,
    configured_path: Path | None,
    timeout_seconds: int = 120,
) -> tuple[Image.Image, GeglProbe]:
    """Resize through GEGL's exact LoHalo sampler, then center without resampling."""
    probe = probe_gegl(configured_path, timeout_seconds=min(timeout_seconds, 30))
    width, height = source_size
    if width <= 0 or height <= 0:
        raise GeglBackendError("Dimensioni sorgente non valide per il ridimensionamento BassAura.")

    scale = min(output_size / width, output_size / height)
    target_width = max(1, min(output_size, round(width * scale)))
    target_height = max(1, min(output_size, round(height * scale)))

    with tempfile.TemporaryDirectory(prefix="rubra-bassaura-") as temp_name:
        temp_dir = Path(temp_name)
        rendered_path = temp_dir / "resized-lohalo.png"
        command = [
            str(probe.executable),
            str(Path(source_path).resolve()),
            "-o",
            str(rendered_path),
            "--",
            "scale-size",
            f"x={target_width}",
            f"y={target_height}",
            "sampler=lohalo",
        ]
        result = _run(command, executable=probe.executable, timeout_seconds=timeout_seconds)
        if result.returncode != 0 or not rendered_path.exists():
            diagnostic = (result.stdout or "").strip()
            detail = diagnostic[-1600:] if diagnostic else f"codice uscita {result.returncode}"
            raise GeglBackendError(f"Ridimensionamento BassAura/LoHalo fallito: {detail}")
        try:
            with Image.open(rendered_path) as rendered:
                rendered.load()
                resized = rendered.convert("RGBA")
        except (OSError, UnidentifiedImageError) as exc:
            raise GeglBackendError(f"Output BassAura non leggibile: {exc}") from exc

    if resized.size != (target_width, target_height):
        raise GeglBackendError(
            "GEGL ha prodotto dimensioni inattese: "
            f"{resized.width}×{resized.height}, previste {target_width}×{target_height}."
        )

    canvas = Image.new("RGBA", (output_size, output_size), (0, 0, 0, 0))
    offset = ((output_size - target_width) // 2, (output_size - target_height) // 2)
    canvas.alpha_composite(resized, offset)
    return canvas, probe

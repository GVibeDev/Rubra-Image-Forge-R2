from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, UnidentifiedImageError


class GeglBackendError(RuntimeError):
    """Raised when the external GEGL LoHalo engine is unavailable or fails."""


@dataclass(frozen=True, slots=True)
class GeglProbe:
    executable: Path
    version: str
    supports_lohalo: bool
    diagnostic: str = ""
    runtime_root: Path | None = None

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


def _application_roots() -> list[Path]:
    roots: list[Path] = []

    # Source checkout / extracted ZIP.
    package_root = Path(__file__).resolve().parent.parent
    roots.append(package_root)

    # PyInstaller-compatible locations.
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass))

    executable = Path(sys.executable).resolve()
    roots.append(executable.parent)

    result: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        key = os.path.normcase(str(root))
        if key not in seen:
            seen.add(key)
            result.append(root)
    return result


def _expand_candidate(value: Path) -> list[Path]:
    candidate = Path(value).expanduser()
    if candidate.is_file():
        return [candidate]
    if not candidate.is_dir():
        return []

    paths: list[Path] = []
    for directory in (
        candidate,
        candidate / "bin",
        candidate / "runtime" / "gegl" / "bin",
        candidate / "vendor" / "gegl" / "bin",
    ):
        for name in _EXECUTABLE_NAMES:
            paths.append(directory / name)
    return paths


def _bundled_candidates() -> list[Path]:
    candidates: list[Path] = []
    relative_directories = (
        Path("runtime") / "gegl" / "bin",
        Path("vendor") / "gegl" / "bin",
        Path("tools") / "gegl" / "bin",
        Path("gegl") / "bin",
        Path("runtime") / "gegl",
        Path("vendor") / "gegl",
    )
    for root in _application_roots():
        for relative in relative_directories:
            directory = root / relative
            for name in _EXECUTABLE_NAMES:
                candidates.append(directory / name)
    return candidates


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
        for gimp_dir in root.glob("GIMP*"):
            if not gimp_dir.is_dir():
                continue
            for name in _EXECUTABLE_NAMES:
                candidates.append(gimp_dir / "bin" / name)
    return candidates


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


def find_gegl(configured_path: Path | None = None) -> Path | None:
    """Find configured, bundled, installed or PATH-based GEGL."""
    candidates: list[Path] = []

    if configured_path is not None and str(configured_path).strip():
        candidates.extend(_expand_candidate(Path(configured_path)))

    env_path = os.environ.get("RUBRA_GEGL_PATH")
    if env_path:
        candidates.extend(_expand_candidate(Path(env_path)))

    # Prefer a runtime distributed beside the application.
    candidates.extend(_bundled_candidates())

    for name in _EXECUTABLE_NAMES:
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))

    if os.name == "nt":
        candidates.extend(_windows_candidates())

    existing = _unique_existing(candidates)
    return existing[0] if existing else None


def _runtime_root(executable: Path) -> Path:
    # Typical portable layout: <root>/bin/gegl.exe
    if executable.parent.name.casefold() == "bin":
        return executable.parent.parent
    return executable.parent


def _operation_directories(root: Path) -> list[Path]:
    candidates = [
        root / "lib" / "gegl-0.4",
        root / "lib64" / "gegl-0.4",
        root / "lib" / "x86_64-w64-mingw32" / "gegl-0.4",
        root / "lib" / "aarch64-w64-mingw32" / "gegl-0.4",
        root / "gegl-0.4",
    ]
    return [path for path in candidates if path.is_dir()]


def _subprocess_environment(executable: Path) -> dict[str, str]:
    env = dict(os.environ)
    root = _runtime_root(executable)

    path_entries = [
        executable.parent,
        root / "bin",
        root / "lib",
        root / "lib64",
    ]
    existing_entries = [str(path) for path in path_entries if path.is_dir()]
    if existing_entries:
        env["PATH"] = os.pathsep.join(existing_entries + [env.get("PATH", "")])

    operation_dirs = _operation_directories(root)
    if operation_dirs:
        env["GEGL_PATH"] = os.pathsep.join(str(path) for path in operation_dirs)

    typelib_candidates = [
        root / "lib" / "girepository-1.0",
        root / "lib64" / "girepository-1.0",
    ]
    typelibs = [str(path) for path in typelib_candidates if path.is_dir()]
    if typelibs:
        env["GI_TYPELIB_PATH"] = os.pathsep.join(typelibs)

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
        raise GeglBackendError(
            "Impossibile avviare GEGL. Un runtime portatile deve includere anche DLL, "
            f"babl e moduli operations, non soltanto gegl.exe. Dettagli: {exc}"
        ) from exc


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
    """Run a real LoHalo resize probe, not only a path check."""
    executable = find_gegl(configured_path)
    if executable is None:
        raise GeglBackendError(
            "GEGL eseguibile non trovato. Il file .tar.xz ufficiale contiene il codice sorgente, "
            "non un runtime Windows avviabile. Usa un runtime GEGL/GIMP compilato oppure il fallback Lanczos."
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
            detail = diagnostic[-1600:] if diagnostic else f"codice uscita {result.returncode}"
            raise GeglBackendError(
                "L'eseguibile trovato non ha completato il test BassAura/LoHalo. "
                "Controlla che il runtime includa DLL e moduli GEGL. "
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
        runtime_root=_runtime_root(executable),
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
    """Resize through GEGL LoHalo, then center without a second resampling."""
    probe = probe_gegl(configured_path, timeout_seconds=min(timeout_seconds, 30))
    width, height = source_size
    if width <= 0 or height <= 0:
        raise GeglBackendError("Dimensioni sorgente non valide per il ridimensionamento LoHalo.")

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
            raise GeglBackendError(f"Ridimensionamento GEGL LoHalo fallito: {detail}")
        try:
            with Image.open(rendered_path) as rendered:
                rendered.load()
                resized = rendered.convert("RGBA")
        except (OSError, UnidentifiedImageError) as exc:
            raise GeglBackendError(f"Output GEGL LoHalo non leggibile: {exc}") from exc

    if resized.size != (target_width, target_height):
        raise GeglBackendError(
            "GEGL ha prodotto dimensioni inattese: "
            f"{resized.width}×{resized.height}, previste {target_width}×{target_height}."
        )

    canvas = Image.new("RGBA", (output_size, output_size), (0, 0, 0, 0))
    offset = ((output_size - target_width) // 2, (output_size - target_height) // 2)
    canvas.alpha_composite(resized, offset)
    return canvas, probe

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable

from PIL import Image, UnidentifiedImageError

from .gegl_backend import GeglBackendError, probe_gegl
from .image_info import inspect_image, sha256_file
from .models import (
    ConversionConfig,
    ConversionReport,
    ConversionResult,
    FileRecord,
    ScanReport,
)
from .token_pipeline import (
    TokenPipelineError,
    process_token_image,
    save_token_webp,
    validate_token_config,
)

ConversionProgressCallback = Callable[[int, int, str], None]


class ConversionConfigurationError(ValueError):
    """Raised when a conversion cannot start safely."""


class BackendExecutionError(RuntimeError):
    """Raised when an encoder backend fails for one file."""


class ConversionCancelled(RuntimeError):
    """Internal signal used to stop a running backend."""


VALID_BACKENDS = {"pillow", "cwebp", "auto"}
VALID_METADATA_POLICIES = {"strip", "preserve"}
VALID_DUPLICATE_POLICIES = {"all", "first"}
_CWEBP_NATIVE_INPUTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"}


def find_cwebp(configured_path: Path | None = None) -> Path | None:
    """Return a usable cwebp executable, if available."""
    if configured_path is not None:
        candidate = Path(configured_path).expanduser()
        if candidate.exists() and candidate.is_file():
            return candidate.resolve()
        return None
    found = shutil.which("cwebp")
    return Path(found).resolve() if found else None


def validate_conversion(scan_report: ScanReport, config: ConversionConfig) -> ConversionConfig:
    cfg = config.normalized()
    if scan_report.blocked:
        raise ConversionConfigurationError(
            "Il preflight contiene file illeggibili. Correggi gli errori e ripeti l'analisi prima di convertire."
        )
    if not scan_report.records:
        raise ConversionConfigurationError("Il preflight non contiene file compatibili.")
    if scan_report.planned_count == 0:
        raise ConversionConfigurationError("Nessun file ha una destinazione pianificata.")
    if cfg.pipeline_mode not in {"standard", "token"}:
        raise ConversionConfigurationError(f"Modalità pipeline sconosciuta: {cfg.pipeline_mode}")
    if cfg.backend not in VALID_BACKENDS:
        raise ConversionConfigurationError(f"Backend sconosciuto: {cfg.backend}")
    if cfg.pipeline_mode == "token":
        try:
            token_cfg = validate_token_config(cfg.token_config)
            if token_cfg.resize_backend == "gegl":
                probe_gegl(
                    token_cfg.gegl_path,
                    timeout_seconds=min(token_cfg.gegl_timeout_seconds, 30),
                )
        except (TokenPipelineError, GeglBackendError) as exc:
            raise ConversionConfigurationError(str(exc)) from exc
    if not 1 <= cfg.quality <= 100:
        raise ConversionConfigurationError("La qualità deve essere compresa tra 1 e 100.")
    if not 0 <= cfg.alpha_quality <= 100:
        raise ConversionConfigurationError("La qualità alpha deve essere compresa tra 0 e 100.")
    if not 0 <= cfg.method <= 6:
        raise ConversionConfigurationError("Il metodo di compressione deve essere compreso tra 0 e 6.")
    if cfg.metadata_policy not in VALID_METADATA_POLICIES:
        raise ConversionConfigurationError("Politica metadati non valida.")
    if cfg.duplicate_policy not in VALID_DUPLICATE_POLICIES:
        raise ConversionConfigurationError("Politica duplicati non valida.")
    if not 1 <= cfg.workers <= 16:
        raise ConversionConfigurationError("Il numero di processi paralleli deve essere compreso tra 1 e 16.")
    if cfg.backend == "cwebp" and find_cwebp(cfg.cwebp_path) is None:
        location = f" nel percorso '{cfg.cwebp_path}'" if cfg.cwebp_path else " nel PATH di sistema"
        raise ConversionConfigurationError(f"Eseguibile cwebp non trovato{location}.")
    return cfg


def convert_images(
    scan_report: ScanReport,
    config: ConversionConfig,
    progress: ConversionProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> ConversionReport:
    """Convert every eligible preflight record, preserving the preflight order."""
    cfg = validate_conversion(scan_report, config)
    cancellation = cancel_event or threading.Event()
    report = ConversionReport(scan_report=scan_report, config=cfg)
    total = len(scan_report.records)
    completed = 0
    indexed_results: dict[Path, ConversionResult] = {}
    jobs: list[FileRecord] = []
    duplicate_first: dict[str, Path] = {}

    for record in scan_report.records:
        if record.duplicate_group and record.duplicate_group not in duplicate_first:
            duplicate_first[record.duplicate_group] = record.source_path

        pre_result = _preclassified_result(record, cfg, duplicate_first)
        if pre_result is None:
            jobs.append(record)
            continue
        indexed_results[record.source_path] = pre_result
        completed += 1
        if progress:
            progress(completed, total, f"{pre_result.status}: {record.source_path}")

    if cancellation.is_set():
        for record in jobs:
            indexed_results[record.source_path] = _cancelled_result(record)
            completed += 1
            if progress:
                progress(completed, total, f"Annullato: {record.source_path}")
    else:
        max_workers = min(cfg.workers, max(1, len(jobs)))
        futures: dict[Future[ConversionResult], FileRecord] = {}
        with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="rubra-webp") as executor:
            for record in jobs:
                futures[executor.submit(_convert_record, record, cfg, cancellation)] = record

            for future in as_completed(futures):
                record = futures[future]
                try:
                    result = future.result()
                except Exception as exc:  # Last-resort worker boundary.
                    result = ConversionResult(
                        source_path=record.source_path,
                        output_path=record.planned_output,
                        status="failed",
                        source_size_bytes=record.size_bytes,
                        error=f"Errore inatteso del worker: {exc}",
                    )
                indexed_results[record.source_path] = result
                completed += 1
                if progress:
                    progress(completed, total, f"{result.status}: {record.source_path}")

    report.results = [indexed_results[record.source_path] for record in scan_report.records]
    was_cancelled = cancellation.is_set() or any(r.status == "cancelled" for r in report.results)
    report.finish(cancelled=was_cancelled)

    if report.failed_count:
        report.warnings.append(
            f"{report.failed_count} conversioni non sono riuscite; gli originali non sono stati modificati."
        )
    not_smaller_count = sum(1 for result in report.results if result.status == "not_smaller")
    if not_smaller_count:
        report.warnings.append(
            f"{not_smaller_count} file non sono stati salvati perché il WebP risultava più grande dell'originale."
        )
    if was_cancelled:
        report.warnings.append("Conversione annullata dall'utente; i file già completati restano validi.")
    return report


def _preclassified_result(
    record: FileRecord,
    config: ConversionConfig,
    duplicate_first: dict[str, Path],
) -> ConversionResult | None:
    if record.planned_output is None or record.destination_status == "skip":
        return ConversionResult(
            source_path=record.source_path,
            output_path=None,
            status="skipped_preflight",
            source_size_bytes=record.size_bytes,
            source_sha256=record.sha256,
        )
    if (
        config.duplicate_policy == "first"
        and record.duplicate_group
        and duplicate_first.get(record.duplicate_group) != record.source_path
    ):
        return ConversionResult(
            source_path=record.source_path,
            output_path=record.planned_output,
            status="skipped_duplicate",
            source_size_bytes=record.size_bytes,
            source_sha256=record.sha256,
        )
    return None


def _cancelled_result(record: FileRecord) -> ConversionResult:
    return ConversionResult(
        source_path=record.source_path,
        output_path=record.planned_output,
        status="cancelled",
        source_size_bytes=record.size_bytes,
        source_sha256=record.sha256,
    )


def _convert_record(
    record: FileRecord,
    config: ConversionConfig,
    cancel_event: threading.Event,
) -> ConversionResult:
    started = time.perf_counter()
    destination = record.planned_output
    if destination is None:
        return ConversionResult(
            source_path=record.source_path,
            output_path=None,
            status="skipped_preflight",
            source_size_bytes=record.size_bytes,
            source_sha256=record.sha256,
        )
    if cancel_event.is_set():
        return _cancelled_result(record)

    temp_output: Path | None = None
    current_hash: str | None = None
    backend_used = ""
    try:
        source_stat = record.source_path.stat()
        if destination.resolve() == record.source_path.resolve() or (
            destination.exists() and os.path.samefile(record.source_path, destination)
        ):
            raise BackendExecutionError(
                "La destinazione coincide con il sorgente. Rubra Image Forge non modifica mai gli originali."
            )
        if source_stat.st_size != record.size_bytes:
            raise BackendExecutionError(
                "Il file sorgente è cambiato dopo il preflight (dimensione differente). Ripetere l'analisi."
            )
        if config.verify_source_hash:
            current_hash = sha256_file(record.source_path)
            if record.sha256 and current_hash != record.sha256:
                raise BackendExecutionError(
                    "Il file sorgente è cambiato dopo il preflight (SHA-256 differente). Ripetere l'analisi."
                )
        else:
            current_hash = record.sha256

        if record.destination_status in {"new", "versioned"} and destination.exists():
            raise BackendExecutionError(
                "La destinazione è comparsa dopo il preflight. Ripetere l'analisi per evitare una sovrascrittura inattesa."
            )

        destination.parent.mkdir(parents=True, exist_ok=True)
        temp_output = _unique_temp_path(destination)
        token_result = None
        if config.pipeline_mode == "token":
            if cancel_event.is_set():
                raise ConversionCancelled("Conversione annullata.")
            token_result = process_token_image(record.source_path, config.token_config)
            save_token_webp(
                token_result,
                temp_output,
                quality=config.quality,
                lossless=config.lossless,
                method=config.method,
                metadata_policy=config.metadata_policy,
            )
            backend_used = (
                "gegl-lohalo + pillow-webp"
                if token_result.resize_engine == "GEGL LoHalo"
                else "pillow-lanczos + pillow-webp"
            )
        else:
            backend_used = _encode_with_selected_backend(
                record.source_path,
                temp_output,
                config,
                cancel_event,
            )
        if cancel_event.is_set():
            raise ConversionCancelled("Conversione annullata.")

        output_size = temp_output.stat().st_size
        if output_size <= 0:
            raise BackendExecutionError("Il backend ha prodotto un file vuoto.")
        if config.verify_output:
            _verify_webp(temp_output, record, config)

        if not config.keep_larger and output_size > record.size_bytes:
            temp_output.unlink(missing_ok=True)
            return ConversionResult(
                source_path=record.source_path,
                output_path=destination,
                status="not_smaller",
                source_size_bytes=record.size_bytes,
                output_size_bytes=output_size,
                backend_used=backend_used,
                duration_ms=_elapsed_ms(started),
                source_sha256=current_hash,
                input_dimensions=(
                    f"{token_result.input_dimensions[0]}×{token_result.input_dimensions[1]}"
                    if token_result else record.dimensions
                ),
                output_dimensions=(
                    f"{token_result.output_dimensions[0]}×{token_result.output_dimensions[1]}"
                    if token_result else record.dimensions
                ),
                token_preset=token_result.preset if token_result else "",
                background_mode_used=token_result.background_mode_used if token_result else "",
                transparent_pixel_count=token_result.transparent_pixel_count if token_result else None,
                transparent_percent=token_result.transparent_percent if token_result else None,
                semi_transparent_pixel_count=token_result.semi_transparent_pixel_count if token_result else None,
                token_warning=token_result.warning if token_result else "",
                token_resize_engine=token_result.resize_engine if token_result else "",
                token_resize_engine_path=token_result.resize_engine_path if token_result else "",
                token_resize_engine_version=token_result.resize_engine_version if token_result else "",
            )

        # os.replace is atomic when source and destination are on the same filesystem.
        os.replace(temp_output, destination)
        temp_output = None
        if config.preserve_timestamps:
            os.utime(destination, ns=(source_stat.st_atime_ns, source_stat.st_mtime_ns))
        output_hash = sha256_file(destination)
        return ConversionResult(
            source_path=record.source_path,
            output_path=destination,
            status="converted",
            source_size_bytes=record.size_bytes,
            output_size_bytes=destination.stat().st_size,
            backend_used=backend_used,
            duration_ms=_elapsed_ms(started),
            source_sha256=current_hash,
            output_sha256=output_hash,
            input_dimensions=(
                f"{token_result.input_dimensions[0]}×{token_result.input_dimensions[1]}"
                if token_result else record.dimensions
            ),
            output_dimensions=(
                f"{token_result.output_dimensions[0]}×{token_result.output_dimensions[1]}"
                if token_result else record.dimensions
            ),
            token_preset=token_result.preset if token_result else "",
            background_mode_used=token_result.background_mode_used if token_result else "",
            transparent_pixel_count=token_result.transparent_pixel_count if token_result else None,
            transparent_percent=token_result.transparent_percent if token_result else None,
            semi_transparent_pixel_count=token_result.semi_transparent_pixel_count if token_result else None,
            token_warning=token_result.warning if token_result else "",
            token_resize_engine=token_result.resize_engine if token_result else "",
            token_resize_engine_path=token_result.resize_engine_path if token_result else "",
            token_resize_engine_version=token_result.resize_engine_version if token_result else "",
        )
    except ConversionCancelled as exc:
        return ConversionResult(
            source_path=record.source_path,
            output_path=destination,
            status="cancelled",
            source_size_bytes=record.size_bytes,
            backend_used=backend_used,
            duration_ms=_elapsed_ms(started),
            error=str(exc),
            source_sha256=current_hash or record.sha256,
        )
    except (OSError, ValueError, UnidentifiedImageError, BackendExecutionError, TokenPipelineError) as exc:
        return ConversionResult(
            source_path=record.source_path,
            output_path=destination,
            status="failed",
            source_size_bytes=record.size_bytes,
            backend_used=backend_used,
            duration_ms=_elapsed_ms(started),
            error=str(exc),
            source_sha256=current_hash or record.sha256,
        )
    finally:
        if temp_output is not None:
            temp_output.unlink(missing_ok=True)


def _unique_temp_path(destination: Path) -> Path:
    descriptor, name = tempfile.mkstemp(
        prefix=f".{destination.stem}.rif-",
        suffix=".webp.tmp",
        dir=destination.parent,
    )
    os.close(descriptor)
    path = Path(name)
    path.unlink(missing_ok=True)
    return path


def _encode_with_selected_backend(
    source: Path,
    destination: Path,
    config: ConversionConfig,
    cancel_event: threading.Event,
) -> str:
    if config.backend == "pillow":
        _encode_pillow(source, destination, config, cancel_event)
        return "pillow"

    cwebp = find_cwebp(config.cwebp_path)
    if config.backend == "cwebp":
        if cwebp is None:
            raise BackendExecutionError("cwebp non è disponibile.")
        _encode_cwebp(source, destination, config, cwebp, cancel_event)
        return "cwebp"

    # Auto prefers cwebp when present, but falls back to Pillow per-file.
    if cwebp is not None:
        try:
            _encode_cwebp(source, destination, config, cwebp, cancel_event)
            return "cwebp"
        except ConversionCancelled:
            raise
        except BackendExecutionError:
            destination.unlink(missing_ok=True)
    _encode_pillow(source, destination, config, cancel_event)
    return "pillow"


def _encode_pillow(
    source: Path,
    destination: Path,
    config: ConversionConfig,
    cancel_event: threading.Event,
) -> None:
    if cancel_event.is_set():
        raise ConversionCancelled("Conversione annullata.")
    try:
        with Image.open(source) as original:
            original.load()
            converted = _webp_compatible_image(original)
            save_options: dict[str, object] = {
                "format": "WEBP",
                "lossless": config.lossless,
                "quality": config.quality,
                "alpha_quality": config.alpha_quality,
                "method": config.method,
                "exact": True,
            }
            if config.metadata_policy == "preserve":
                _copy_supported_metadata(original, save_options)
            try:
                converted.save(destination, **save_options)
            finally:
                if converted is not original:
                    converted.close()
    except (OSError, ValueError, UnidentifiedImageError) as exc:
        raise BackendExecutionError(f"Pillow: {exc}") from exc


def _webp_compatible_image(image: Image.Image) -> Image.Image:
    bands = image.getbands()
    if "A" in bands or (image.mode == "P" and "transparency" in image.info):
        return image.convert("RGBA")
    if image.mode == "RGB":
        return image
    return image.convert("RGB")


def _copy_supported_metadata(image: Image.Image, options: dict[str, object]) -> None:
    icc_profile = image.info.get("icc_profile")
    exif = image.info.get("exif")
    xmp = image.info.get("xmp") or image.info.get("XML:com.adobe.xmp")
    if icc_profile:
        options["icc_profile"] = icc_profile
    if exif:
        options["exif"] = exif
    if xmp:
        options["xmp"] = xmp


def _encode_cwebp(
    source: Path,
    destination: Path,
    config: ConversionConfig,
    executable: Path,
    cancel_event: threading.Event,
) -> None:
    prepared_input: Path | None = None
    command_input = source
    try:
        if source.suffix.lower() not in _CWEBP_NATIVE_INPUTS:
            prepared_input = destination.with_name(f"{destination.name}.input.png")
            _prepare_png_input(source, prepared_input)
            command_input = prepared_input

        command = [str(executable), "-quiet"]
        if config.lossless:
            command.append("-lossless")
        command.extend(
            [
                "-q",
                str(config.quality),
                "-alpha_q",
                str(config.alpha_quality),
                "-m",
                str(config.method),
                "-exact",
                "-metadata",
                "all" if config.metadata_policy == "preserve" else "none",
                str(command_input),
                "-o",
                str(destination),
            ]
        )
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        except OSError as exc:
            raise BackendExecutionError(f"Impossibile avviare cwebp: {exc}") from exc

        while process.poll() is None:
            if cancel_event.is_set():
                process.terminate()
                try:
                    process.wait(timeout=1.5)
                except subprocess.TimeoutExpired:
                    process.kill()
                raise ConversionCancelled("Conversione annullata durante cwebp.")
            time.sleep(0.05)
        stdout, stderr = process.communicate()
        if process.returncode != 0:
            detail = (stderr or stdout or "errore non specificato").strip()
            raise BackendExecutionError(f"cwebp ({process.returncode}): {detail}")
    finally:
        if prepared_input is not None:
            prepared_input.unlink(missing_ok=True)


def _prepare_png_input(source: Path, destination: Path) -> None:
    try:
        with Image.open(source) as image:
            image.load()
            converted = _webp_compatible_image(image)
            try:
                converted.save(destination, format="PNG")
            finally:
                if converted is not image:
                    converted.close()
    except (OSError, ValueError, UnidentifiedImageError) as exc:
        raise BackendExecutionError(f"Preparazione input per cwebp: {exc}") from exc


def _verify_webp(path: Path, record: FileRecord, config: ConversionConfig) -> None:
    try:
        width, height, _mode, has_transparency = inspect_image(path)
        with Image.open(path) as image:
            if image.format != "WEBP":
                raise BackendExecutionError("Il file prodotto non è riconosciuto come WebP.")
        if config.pipeline_mode == "token":
            expected = config.token_config.output_size
            if (width, height) != (expected, expected):
                raise BackendExecutionError(
                    f"Dimensioni token inattese: {width}×{height}, previste {expected}×{expected}."
                )
            if config.token_config.require_transparency and has_transparency is not True:
                raise BackendExecutionError("La modalità Token non ha prodotto alpha reale.")
        else:
            if record.width is not None and record.height is not None:
                if (width, height) != (record.width, record.height):
                    raise BackendExecutionError(
                        f"Dimensioni output inattese: {width}×{height}, "
                        f"previste {record.width}×{record.height}."
                    )
            if record.has_transparency is True and has_transparency is not True:
                raise BackendExecutionError("Il canale alpha è stato perso durante la conversione.")
    except (OSError, ValueError, UnidentifiedImageError) as exc:
        if isinstance(exc, BackendExecutionError):
            raise
        raise BackendExecutionError(f"Verifica WebP fallita: {exc}") from exc


def _elapsed_ms(started: float) -> int:
    return max(0, round((time.perf_counter() - started) * 1000))

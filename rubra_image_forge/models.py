from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True, slots=True)
class TokenConfig:
    """Deterministic settings shared by token preflight, preview and conversion."""

    preset: str = "bassaura"
    resize_backend: str = "auto"
    output_size: int = 256
    background_mode: str = "auto_border"
    white_threshold: int = 240
    neutral_tolerance: int = 14
    background_distance: int = 28
    feather_radius: float = 0.65
    defringe_strength: int = 80
    preserve_existing_alpha: bool = True
    require_transparency: bool = True
    gegl_path: Path | None = None
    gegl_timeout_seconds: int = 120

    def normalized(self) -> "TokenConfig":
        return TokenConfig(
            preset=self.preset.strip().lower(),
            resize_backend=self.resize_backend.strip().lower(),
            output_size=int(self.output_size),
            background_mode=self.background_mode.strip().lower(),
            white_threshold=int(self.white_threshold),
            neutral_tolerance=int(self.neutral_tolerance),
            background_distance=int(self.background_distance),
            feather_radius=float(self.feather_radius),
            defringe_strength=int(self.defringe_strength),
            preserve_existing_alpha=bool(self.preserve_existing_alpha),
            require_transparency=bool(self.require_transparency),
            gegl_path=(
                Path(self.gegl_path).expanduser().resolve()
                if self.gegl_path is not None and str(self.gegl_path).strip()
                else None
            ),
            gegl_timeout_seconds=int(self.gegl_timeout_seconds),
        )

    def as_serializable_dict(self) -> dict[str, object]:
        cfg = self.normalized()
        return {
            "preset": cfg.preset,
            "resize_backend_requested": cfg.resize_backend,
            "output_size": cfg.output_size,
            "background_mode": cfg.background_mode,
            "white_threshold": cfg.white_threshold,
            "neutral_tolerance": cfg.neutral_tolerance,
            "background_distance": cfg.background_distance,
            "feather_radius": cfg.feather_radius,
            "defringe_strength": cfg.defringe_strength,
            "preserve_existing_alpha": cfg.preserve_existing_alpha,
            "require_transparency": cfg.require_transparency,
            "resize_engine_policy": {
                "auto": "GEGL LoHalo se disponibile, altrimenti Pillow Lanczos",
                "gegl": "Solo GEGL LoHalo",
                "lanczos": "Solo Pillow Lanczos",
            }.get(cfg.resize_backend, cfg.resize_backend),
            "gegl_path": str(cfg.gegl_path) if cfg.gegl_path else None,
            "gegl_timeout_seconds": cfg.gegl_timeout_seconds,
        }


@dataclass(frozen=True, slots=True)
class ScanConfig:
    source_roots: tuple[Path, ...]
    output_root: Path
    extensions: frozenset[str]
    recursive: bool = True
    preserve_structure: bool = True
    include_root_name: bool = True
    include_substrings: tuple[str, ...] = ()
    exclude_substrings: tuple[str, ...] = ()
    include_globs: tuple[str, ...] = ()
    exclude_globs: tuple[str, ...] = ()
    regex_pattern: str = ""
    collision_policy: str = "version"
    pipeline_mode: str = "standard"
    token_config: TokenConfig = field(default_factory=TokenConfig)

    def normalized(self) -> "ScanConfig":
        roots = tuple(Path(p).expanduser().resolve() for p in self.source_roots)
        extensions = frozenset(
            (ext if ext.startswith(".") else f".{ext}").lower().strip()
            for ext in self.extensions
            if ext.strip()
        )
        return ScanConfig(
            source_roots=roots,
            output_root=Path(self.output_root).expanduser().resolve(),
            extensions=extensions,
            recursive=self.recursive,
            preserve_structure=self.preserve_structure,
            include_root_name=self.include_root_name,
            include_substrings=tuple(v.strip().lower() for v in self.include_substrings if v.strip()),
            exclude_substrings=tuple(v.strip().lower() for v in self.exclude_substrings if v.strip()),
            include_globs=tuple(v.strip().lower() for v in self.include_globs if v.strip()),
            exclude_globs=tuple(v.strip().lower() for v in self.exclude_globs if v.strip()),
            regex_pattern=self.regex_pattern.strip(),
            collision_policy=self.collision_policy.strip().lower(),
            pipeline_mode=self.pipeline_mode.strip().lower(),
            token_config=self.token_config.normalized(),
        )


@dataclass(frozen=True, slots=True)
class ConversionConfig:
    backend: str = "pillow"
    quality: int = 82
    lossless: bool = False
    alpha_quality: int = 100
    method: int = 4
    metadata_policy: str = "strip"
    keep_larger: bool = True
    duplicate_policy: str = "all"
    preserve_timestamps: bool = True
    verify_source_hash: bool = True
    verify_output: bool = True
    workers: int = 4
    cwebp_path: Path | None = None
    pipeline_mode: str = "standard"
    token_config: TokenConfig = field(default_factory=TokenConfig)

    def normalized(self) -> "ConversionConfig":
        path = None
        if self.cwebp_path is not None and str(self.cwebp_path).strip():
            path = Path(self.cwebp_path).expanduser().resolve()
        return ConversionConfig(
            backend=self.backend.strip().lower(),
            quality=int(self.quality),
            lossless=bool(self.lossless),
            alpha_quality=int(self.alpha_quality),
            method=int(self.method),
            metadata_policy=self.metadata_policy.strip().lower(),
            keep_larger=bool(self.keep_larger),
            duplicate_policy=self.duplicate_policy.strip().lower(),
            preserve_timestamps=bool(self.preserve_timestamps),
            verify_source_hash=bool(self.verify_source_hash),
            verify_output=bool(self.verify_output),
            workers=int(self.workers),
            cwebp_path=path,
            pipeline_mode=self.pipeline_mode.strip().lower(),
            token_config=self.token_config.normalized(),
        )

    def as_serializable_dict(self) -> dict[str, object]:
        cfg = self.normalized()
        return {
            "backend": cfg.backend,
            "quality": cfg.quality,
            "lossless": cfg.lossless,
            "alpha_quality": cfg.alpha_quality,
            "method": cfg.method,
            "metadata_policy": cfg.metadata_policy,
            "keep_larger": cfg.keep_larger,
            "duplicate_policy": cfg.duplicate_policy,
            "preserve_timestamps": cfg.preserve_timestamps,
            "verify_source_hash": cfg.verify_source_hash,
            "verify_output": cfg.verify_output,
            "workers": cfg.workers,
            "cwebp_path": str(cfg.cwebp_path) if cfg.cwebp_path else None,
            "pipeline_mode": cfg.pipeline_mode,
            "token_config": cfg.token_config.as_serializable_dict(),
        }


@dataclass(slots=True)
class FileRecord:
    source_root: Path
    source_path: Path
    relative_path: Path
    extension: str
    size_bytes: int
    width: int | None = None
    height: int | None = None
    mode: str | None = None
    has_transparency: bool | None = None
    sha256: str | None = None
    readable: bool = True
    error: str = ""
    planned_output: Path | None = None
    destination_status: str = "new"
    duplicate_group: str = ""
    collision_group: str = ""
    token_assessment: str = ""
    token_confidence: float | None = None
    token_background_rgb: str = ""
    token_warning: str = ""

    @property
    def dimensions(self) -> str:
        if self.width is None or self.height is None:
            return "—"
        return f"{self.width}×{self.height}"

    @property
    def short_hash(self) -> str:
        return (self.sha256 or "")[:12]

    def as_serializable_dict(self) -> dict[str, object]:
        result = asdict(self)
        for key in ("source_root", "source_path", "relative_path", "planned_output"):
            value = result[key]
            result[key] = str(value) if value is not None else None
        result["dimensions"] = self.dimensions
        return result


@dataclass(slots=True)
class DuplicateGroup:
    group_id: str
    sha256: str
    files: list[Path]
    total_bytes: int
    reclaimable_bytes: int

    def as_serializable_dict(self) -> dict[str, object]:
        return {
            "group_id": self.group_id,
            "sha256": self.sha256,
            "files": [str(p) for p in self.files],
            "total_bytes": self.total_bytes,
            "reclaimable_bytes": self.reclaimable_bytes,
        }


@dataclass(slots=True)
class CollisionGroup:
    group_id: str
    requested_output: Path
    files: list[Path]
    reason: str

    def as_serializable_dict(self) -> dict[str, object]:
        return {
            "group_id": self.group_id,
            "requested_output": str(self.requested_output),
            "files": [str(p) for p in self.files],
            "reason": self.reason,
        }


@dataclass(slots=True)
class ScanReport:
    config: ScanConfig
    records: list[FileRecord] = field(default_factory=list)
    duplicate_groups: list[DuplicateGroup] = field(default_factory=list)
    collision_groups: list[CollisionGroup] = field(default_factory=list)
    excluded_count: int = 0
    scanned_directory_count: int = 0
    warnings: list[str] = field(default_factory=list)

    @property
    def compatible_count(self) -> int:
        return len(self.records)

    @property
    def readable_count(self) -> int:
        return sum(1 for r in self.records if r.readable)

    @property
    def error_count(self) -> int:
        return sum(1 for r in self.records if not r.readable)

    @property
    def planned_count(self) -> int:
        return sum(1 for r in self.records if r.readable and r.planned_output is not None)

    @property
    def preflight_skip_count(self) -> int:
        return sum(1 for r in self.records if r.destination_status == "skip")

    @property
    def total_bytes(self) -> int:
        return sum(r.size_bytes for r in self.records)

    @property
    def planned_bytes(self) -> int:
        return sum(r.size_bytes for r in self.records if r.readable and r.planned_output is not None)

    @property
    def transparent_count(self) -> int:
        return sum(1 for r in self.records if r.has_transparency is True)

    @property
    def token_ready_count(self) -> int:
        return sum(
            1
            for r in self.records
            if r.token_assessment in {"already_transparent", "bright_neutral", "uniform_border"}
        )

    @property
    def token_ambiguous_count(self) -> int:
        return sum(1 for r in self.records if r.token_assessment == "ambiguous")

    @property
    def blocked(self) -> bool:
        return self.error_count > 0

    def as_serializable_dict(self) -> dict[str, object]:
        cfg = self.config.normalized()
        return {
            "schema_version": 4,
            "summary": {
                "compatible_count": self.compatible_count,
                "readable_count": self.readable_count,
                "error_count": self.error_count,
                "planned_count": self.planned_count,
                "preflight_skip_count": self.preflight_skip_count,
                "excluded_count": self.excluded_count,
                "scanned_directory_count": self.scanned_directory_count,
                "total_bytes": self.total_bytes,
                "planned_bytes": self.planned_bytes,
                "transparent_count": self.transparent_count,
                "duplicate_group_count": len(self.duplicate_groups),
                "collision_group_count": len(self.collision_groups),
                "token_ready_count": self.token_ready_count,
                "token_ambiguous_count": self.token_ambiguous_count,
                "blocked": self.blocked,
            },
            "config": {
                "source_roots": [str(p) for p in cfg.source_roots],
                "output_root": str(cfg.output_root),
                "extensions": sorted(cfg.extensions),
                "recursive": cfg.recursive,
                "preserve_structure": cfg.preserve_structure,
                "include_root_name": cfg.include_root_name,
                "include_substrings": list(cfg.include_substrings),
                "exclude_substrings": list(cfg.exclude_substrings),
                "include_globs": list(cfg.include_globs),
                "exclude_globs": list(cfg.exclude_globs),
                "regex_pattern": cfg.regex_pattern,
                "collision_policy": cfg.collision_policy,
                "pipeline_mode": cfg.pipeline_mode,
                "token_config": cfg.token_config.as_serializable_dict(),
            },
            "warnings": list(self.warnings),
            "duplicates": [g.as_serializable_dict() for g in self.duplicate_groups],
            "collisions": [g.as_serializable_dict() for g in self.collision_groups],
            "files": [r.as_serializable_dict() for r in self.records],
        }


@dataclass(slots=True)
class ConversionResult:
    source_path: Path
    output_path: Path | None
    status: str
    source_size_bytes: int
    output_size_bytes: int | None = None
    backend_used: str = ""
    duration_ms: int = 0
    error: str = ""
    source_sha256: str | None = None
    output_sha256: str | None = None
    input_dimensions: str = ""
    output_dimensions: str = ""
    token_preset: str = ""
    background_mode_used: str = ""
    transparent_pixel_count: int | None = None
    transparent_percent: float | None = None
    semi_transparent_pixel_count: int | None = None
    token_warning: str = ""
    token_resize_engine: str = ""
    token_resize_engine_path: str = ""
    token_resize_engine_version: str = ""

    @property
    def saved_bytes(self) -> int | None:
        if self.output_size_bytes is None:
            return None
        return self.source_size_bytes - self.output_size_bytes

    @property
    def compression_percent(self) -> float | None:
        if self.output_size_bytes is None or self.source_size_bytes <= 0:
            return None
        return (1.0 - (self.output_size_bytes / self.source_size_bytes)) * 100.0

    def as_serializable_dict(self) -> dict[str, object]:
        return {
            "source_path": str(self.source_path),
            "output_path": str(self.output_path) if self.output_path else None,
            "status": self.status,
            "source_size_bytes": self.source_size_bytes,
            "output_size_bytes": self.output_size_bytes,
            "saved_bytes": self.saved_bytes,
            "compression_percent": self.compression_percent,
            "backend_used": self.backend_used,
            "duration_ms": self.duration_ms,
            "error": self.error,
            "source_sha256": self.source_sha256,
            "output_sha256": self.output_sha256,
            "input_dimensions": self.input_dimensions,
            "output_dimensions": self.output_dimensions,
            "token_preset": self.token_preset,
            "background_mode_used": self.background_mode_used,
            "transparent_pixel_count": self.transparent_pixel_count,
            "transparent_percent": self.transparent_percent,
            "semi_transparent_pixel_count": self.semi_transparent_pixel_count,
            "token_warning": self.token_warning,
            "token_resize_engine": self.token_resize_engine,
            "token_resize_engine_path": self.token_resize_engine_path,
            "token_resize_engine_version": self.token_resize_engine_version,
        }


@dataclass(slots=True)
class ConversionReport:
    scan_report: ScanReport
    config: ConversionConfig
    results: list[ConversionResult] = field(default_factory=list)
    started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    finished_at: str = ""
    cancelled: bool = False
    warnings: list[str] = field(default_factory=list)

    @property
    def converted_count(self) -> int:
        return sum(1 for r in self.results if r.status == "converted")

    @property
    def skipped_count(self) -> int:
        return sum(1 for r in self.results if r.status.startswith("skipped") or r.status == "not_smaller")

    @property
    def failed_count(self) -> int:
        return sum(1 for r in self.results if r.status == "failed")

    @property
    def cancelled_count(self) -> int:
        return sum(1 for r in self.results if r.status == "cancelled")

    @property
    def source_bytes_converted(self) -> int:
        return sum(r.source_size_bytes for r in self.results if r.status == "converted")

    @property
    def output_bytes(self) -> int:
        return sum(r.output_size_bytes or 0 for r in self.results if r.status == "converted")

    @property
    def saved_bytes(self) -> int:
        return self.source_bytes_converted - self.output_bytes

    @property
    def compression_percent(self) -> float | None:
        if self.source_bytes_converted <= 0:
            return None
        return (1.0 - (self.output_bytes / self.source_bytes_converted)) * 100.0

    def finish(self, cancelled: bool = False) -> None:
        self.cancelled = cancelled
        self.finished_at = datetime.now(timezone.utc).isoformat()

    def as_serializable_dict(self) -> dict[str, object]:
        return {
            "schema_version": 3,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "cancelled": self.cancelled,
            "summary": {
                "total_results": len(self.results),
                "converted_count": self.converted_count,
                "skipped_count": self.skipped_count,
                "failed_count": self.failed_count,
                "cancelled_count": self.cancelled_count,
                "source_bytes_converted": self.source_bytes_converted,
                "output_bytes": self.output_bytes,
                "saved_bytes": self.saved_bytes,
                "compression_percent": self.compression_percent,
            },
            "conversion_config": self.config.as_serializable_dict(),
            "scan_summary": self.scan_report.as_serializable_dict()["summary"],
            "warnings": list(self.warnings),
            "results": [result.as_serializable_dict() for result in self.results],
        }


def paths_to_tuple(values: Iterable[str | Path]) -> tuple[Path, ...]:
    return tuple(Path(v) for v in values)

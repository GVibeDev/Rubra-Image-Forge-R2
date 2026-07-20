from __future__ import annotations

import os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable

from .filters import FileFilter
from .image_info import ImageReadError, inspect_image, sha256_file
from .models import DuplicateGroup, FileRecord, ScanConfig, ScanReport
from .planner import assign_planned_outputs

ProgressCallback = Callable[[int, int, str], None]


class ScanConfigurationError(ValueError):
    """Raised when the scan cannot start because its inputs are inconsistent."""


def scan_images(config: ScanConfig, progress: ProgressCallback | None = None) -> ScanReport:
    cfg = config.normalized()
    _validate_config(cfg)
    file_filter = FileFilter(cfg)

    report = ScanReport(config=cfg)
    candidates: list[tuple[Path, Path, Path]] = []

    for root in cfg.source_roots:
        iterator = _iter_files(root, cfg.recursive, cfg.output_root)
        for path in iterator:
            relative = path.relative_to(root)
            if file_filter.accepts(path, relative):
                candidates.append((root, path, relative))
            else:
                report.excluded_count += 1
        report.scanned_directory_count += _count_directories(root, cfg.recursive, cfg.output_root)

    total = len(candidates)
    if progress:
        progress(0, total, "Preflight avviato")

    records: list[FileRecord] = []
    max_workers = min(8, max(2, (os.cpu_count() or 2)))
    with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="rubra-scan") as executor:
        futures = {
            executor.submit(_inspect_candidate, root, path, relative): path
            for root, path, relative in candidates
        }
        done = 0
        for future in as_completed(futures):
            records.append(future.result())
            done += 1
            if progress:
                progress(done, total, str(futures[future]))

    records.sort(key=lambda r: (str(r.source_root).lower(), r.relative_path.as_posix().lower()))
    report.records = records
    report.duplicate_groups = _assign_duplicate_groups(records)
    report.collision_groups = assign_planned_outputs(records, cfg)

    if report.error_count:
        report.warnings.append(
            f"Conversione bloccata: {report.error_count} file non sono leggibili come immagini valide."
        )
    if report.collision_groups:
        report.warnings.append(
            f"Rilevate {len(report.collision_groups)} collisioni di destinazione; il piano applica la politica '{cfg.collision_policy}'."
        )
    if report.duplicate_groups:
        report.warnings.append(
            f"Rilevati {len(report.duplicate_groups)} gruppi di duplicati identici tramite SHA-256."
        )

    return report


def _validate_config(config: ScanConfig) -> None:
    if not config.source_roots:
        raise ScanConfigurationError("Seleziona almeno una cartella sorgente.")
    if not config.extensions:
        raise ScanConfigurationError("Seleziona almeno un'estensione sorgente.")
    if config.collision_policy not in {"version", "skip", "overwrite"}:
        raise ScanConfigurationError("Politica collisioni non valida.")

    seen: set[Path] = set()
    for root in config.source_roots:
        if root in seen:
            raise ScanConfigurationError(f"Cartella sorgente duplicata: {root}")
        seen.add(root)
        if not root.exists():
            raise ScanConfigurationError(f"Cartella sorgente inesistente: {root}")
        if not root.is_dir():
            raise ScanConfigurationError(f"La sorgente non è una cartella: {root}")

    for left in config.source_roots:
        for right in config.source_roots:
            if left == right:
                continue
            try:
                right.relative_to(left)
            except ValueError:
                continue
            raise ScanConfigurationError(
                f"Le cartelle sorgente si sovrappongono: '{left}' contiene '{right}'. Selezionane una sola."
            )


def _iter_files(root: Path, recursive: bool, output_root: Path):
    if not recursive:
        for path in root.iterdir():
            if path.is_file():
                yield path
        return

    output_inside_root = _is_relative_to(output_root, root)
    for current, dirs, files in os.walk(root):
        current_path = Path(current)
        if output_inside_root:
            dirs[:] = [d for d in dirs if not _is_relative_to((current_path / d).resolve(), output_root)]
        for name in files:
            yield current_path / name


def _count_directories(root: Path, recursive: bool, output_root: Path) -> int:
    if not recursive:
        return 1
    count = 0
    output_inside_root = _is_relative_to(output_root, root)
    for current, dirs, _files in os.walk(root):
        count += 1
        current_path = Path(current)
        if output_inside_root:
            dirs[:] = [d for d in dirs if not _is_relative_to((current_path / d).resolve(), output_root)]
    return count


def _inspect_candidate(root: Path, path: Path, relative: Path) -> FileRecord:
    try:
        stat = path.stat()
        width, height, mode, has_transparency = inspect_image(path)
        digest = sha256_file(path)
        return FileRecord(
            source_root=root,
            source_path=path,
            relative_path=relative,
            extension=path.suffix.lower(),
            size_bytes=stat.st_size,
            width=width,
            height=height,
            mode=mode,
            has_transparency=has_transparency,
            sha256=digest,
        )
    except (OSError, ImageReadError) as exc:
        size = 0
        try:
            size = path.stat().st_size
        except OSError:
            pass
        return FileRecord(
            source_root=root,
            source_path=path,
            relative_path=relative,
            extension=path.suffix.lower(),
            size_bytes=size,
            readable=False,
            error=str(exc),
        )


def _assign_duplicate_groups(records: list[FileRecord]) -> list[DuplicateGroup]:
    grouped: dict[str, list[FileRecord]] = defaultdict(list)
    for record in records:
        if record.readable and record.sha256:
            grouped[record.sha256].append(record)

    duplicate_groups: list[DuplicateGroup] = []
    for digest, members in sorted(grouped.items()):
        if len(members) < 2:
            continue
        members = sorted(members, key=lambda item: str(item.source_path).lower())
        group_id = f"DUP-{len(duplicate_groups) + 1:03d}"
        for member in members:
            member.duplicate_group = group_id
        sizes = [m.size_bytes for m in members]
        duplicate_groups.append(
            DuplicateGroup(
                group_id=group_id,
                sha256=digest,
                files=[m.source_path for m in members],
                total_bytes=sum(sizes),
                reclaimable_bytes=sum(sizes) - max(sizes),
            )
        )
    return duplicate_groups


def _is_relative_to(path: Path, other: Path) -> bool:
    try:
        path.relative_to(other)
        return True
    except ValueError:
        return False

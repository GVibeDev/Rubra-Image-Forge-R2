from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from .models import CollisionGroup, FileRecord, ScanConfig


VALID_COLLISION_POLICIES = {"version", "skip", "overwrite"}


def assign_planned_outputs(records: list[FileRecord], config: ScanConfig) -> list[CollisionGroup]:
    if config.collision_policy not in VALID_COLLISION_POLICIES:
        raise ValueError(f"Politica collisioni sconosciuta: {config.collision_policy}")

    output_root = config.output_root
    root_labels = _unique_root_labels(config.source_roots)

    requested: dict[Path, list[FileRecord]] = defaultdict(list)
    for record in records:
        destination = _requested_destination(record, config, output_root, root_labels)
        requested[destination].append(record)

    collision_groups: list[CollisionGroup] = []
    reserved: set[Path] = set()

    for index, destination in enumerate(sorted(requested, key=lambda p: str(p).lower()), start=1):
        group_records = requested[destination]
        has_batch_collision = len(group_records) > 1
        has_existing_collision = destination.exists()

        if has_batch_collision or has_existing_collision:
            group_id = f"COL-{len(collision_groups) + 1:03d}"
            reason_parts = []
            if has_batch_collision:
                reason_parts.append("più sorgenti richiedono lo stesso percorso")
            if has_existing_collision:
                reason_parts.append("la destinazione esiste già")
            collision_groups.append(
                CollisionGroup(
                    group_id=group_id,
                    requested_output=destination,
                    files=[r.source_path for r in group_records],
                    reason="; ".join(reason_parts),
                )
            )
            for r in group_records:
                r.collision_group = group_id

        for position, record in enumerate(sorted(group_records, key=lambda r: str(r.source_path).lower())):
            planned, status = _resolve_destination(
                destination=destination,
                reserved=reserved,
                policy=config.collision_policy,
                force_version=position > 0,
            )
            record.planned_output = planned
            record.destination_status = status
            if planned is not None:
                reserved.add(planned)

    return collision_groups


def _requested_destination(
    record: FileRecord,
    config: ScanConfig,
    output_root: Path,
    root_labels: dict[Path, str],
) -> Path:
    webp_name = f"{record.source_path.stem}.webp"

    if config.preserve_structure:
        relative_parent = record.relative_path.parent
        parts: list[str | Path] = []
        if config.include_root_name and record.source_root.is_dir():
            parts.append(root_labels[record.source_root])
        if str(relative_parent) not in ("", "."):
            parts.append(relative_parent)
        return output_root.joinpath(*parts, webp_name)

    return output_root / webp_name


def _resolve_destination(
    destination: Path,
    reserved: set[Path],
    policy: str,
    force_version: bool,
) -> tuple[Path | None, str]:
    # A batch collision must never send two different sources to the same file,
    # even when the user allows overwriting an already existing destination.
    if force_version:
        candidate = _next_version(destination, reserved)
        return candidate, "versioned"

    collision = destination.exists() or destination in reserved
    if not collision:
        return destination, "new"

    if policy == "skip":
        return None, "skip"
    if policy == "overwrite":
        return destination, "overwrite"

    candidate = _next_version(destination, reserved)
    return candidate, "versioned"


def _next_version(destination: Path, reserved: set[Path]) -> Path:
    version = 2
    while True:
        candidate = destination.with_name(f"{destination.stem}__v{version}{destination.suffix}")
        if not candidate.exists() and candidate not in reserved:
            return candidate
        version += 1


def _unique_root_labels(roots: tuple[Path, ...]) -> dict[Path, str]:
    labels: dict[Path, str] = {}
    counts: dict[str, int] = defaultdict(int)
    for root in roots:
        base = root.name or "root"
        counts[base.lower()] += 1
        occurrence = counts[base.lower()]
        labels[root] = base if occurrence == 1 else f"{base}__{occurrence}"
    return labels

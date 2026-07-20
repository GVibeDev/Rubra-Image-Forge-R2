from __future__ import annotations

import csv
import json
from pathlib import Path

from .models import ConversionReport, ScanReport


def export_scan_json(report: ScanReport, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8") as handle:
        json.dump(report.as_serializable_dict(), handle, ensure_ascii=False, indent=2)


def export_scan_csv(report: ScanReport, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "source_root",
        "source_path",
        "relative_path",
        "extension",
        "size_bytes",
        "width",
        "height",
        "mode",
        "has_transparency",
        "sha256",
        "readable",
        "error",
        "planned_output",
        "destination_status",
        "duplicate_group",
        "collision_group",
    ]
    with destination.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for record in report.records:
            writer.writerow(record.as_serializable_dict())


def export_conversion_json(report: ConversionReport, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8") as handle:
        json.dump(report.as_serializable_dict(), handle, ensure_ascii=False, indent=2)


def export_conversion_csv(report: ConversionReport, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "source_path",
        "output_path",
        "status",
        "source_size_bytes",
        "output_size_bytes",
        "saved_bytes",
        "compression_percent",
        "backend_used",
        "duration_ms",
        "error",
        "source_sha256",
        "output_sha256",
    ]
    with destination.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for result in report.results:
            writer.writerow(result.as_serializable_dict())


# Backwards-compatible R1 names.
export_json = export_scan_json
export_csv = export_scan_csv

from pathlib import Path

from rubra_image_forge.models import FileRecord, ScanConfig
from rubra_image_forge.planner import assign_planned_outputs


def record(root: Path, name: str) -> FileRecord:
    return FileRecord(
        source_root=root,
        source_path=root / name,
        relative_path=Path(name),
        extension=Path(name).suffix.lower(),
        size_bytes=10,
    )


def test_flattened_collisions_are_versioned(tmp_path: Path) -> None:
    root_a = tmp_path / "a"
    root_b = tmp_path / "b"
    root_a.mkdir()
    root_b.mkdir()
    out = tmp_path / "out"
    out.mkdir()
    (out / "token.webp").write_bytes(b"existing")

    records = [record(root_a, "token.png"), record(root_b, "token.jpg")]
    cfg = ScanConfig(
        source_roots=(root_a, root_b),
        output_root=out,
        extensions=frozenset({"png", "jpg"}),
        preserve_structure=False,
        collision_policy="version",
    ).normalized()

    groups = assign_planned_outputs(records, cfg)
    outputs = {r.planned_output.name for r in records if r.planned_output}
    assert outputs == {"token__v2.webp", "token__v3.webp"}
    assert len(groups) == 1
    assert all(r.collision_group == "COL-001" for r in records)


def test_preserved_structure_avoids_cross_root_collision(tmp_path: Path) -> None:
    root_a = tmp_path / "nexus"
    root_b = tmp_path / "liberti"
    root_a.mkdir()
    root_b.mkdir()
    records = [record(root_a, "token.png"), record(root_b, "token.png")]
    cfg = ScanConfig(
        source_roots=(root_a, root_b),
        output_root=tmp_path / "out",
        extensions=frozenset({"png"}),
        preserve_structure=True,
        include_root_name=True,
    ).normalized()

    groups = assign_planned_outputs(records, cfg)
    assert not groups
    assert records[0].planned_output != records[1].planned_output


def test_overwrite_policy_never_maps_two_batch_sources_to_same_output(tmp_path: Path) -> None:
    root_a = tmp_path / "a"
    root_b = tmp_path / "b"
    root_a.mkdir()
    root_b.mkdir()
    out = tmp_path / "out"
    out.mkdir()
    (out / "token.webp").write_bytes(b"existing")

    records = [record(root_a, "token.png"), record(root_b, "token.jpg")]
    cfg = ScanConfig(
        source_roots=(root_a, root_b),
        output_root=out,
        extensions=frozenset({"png", "jpg"}),
        preserve_structure=False,
        collision_policy="overwrite",
    ).normalized()

    groups = assign_planned_outputs(records, cfg)
    assert len(groups) == 1
    assert records[0].planned_output != records[1].planned_output
    statuses = {record.destination_status for record in records}
    assert statuses == {"overwrite", "versioned"}

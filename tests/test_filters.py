from pathlib import Path

import pytest

from rubra_image_forge.filters import FileFilter, FilterConfigurationError
from rubra_image_forge.models import ScanConfig


def base_config(tmp_path: Path, **changes) -> ScanConfig:
    values = dict(
        source_roots=(tmp_path,),
        output_root=tmp_path / "out",
        extensions=frozenset({"png", "JPG"}),
    )
    values.update(changes)
    return ScanConfig(**values).normalized()


def test_extensions_are_case_insensitive(tmp_path: Path) -> None:
    file_filter = FileFilter(base_config(tmp_path))
    assert file_filter.accepts(tmp_path / "TOKEN.PNG", Path("TOKEN.PNG"))
    assert file_filter.accepts(tmp_path / "card.jpg", Path("card.jpg"))
    assert not file_filter.accepts(tmp_path / "notes.txt", Path("notes.txt"))


def test_include_exclude_and_glob_filters(tmp_path: Path) -> None:
    cfg = base_config(
        tmp_path,
        include_substrings=("nexus",),
        exclude_substrings=("draft",),
        include_globs=("*token*",),
        exclude_globs=("*_old.*",),
    )
    file_filter = FileFilter(cfg)
    assert file_filter.accepts(tmp_path / "nexus-token.png", Path("nexus-token.png"))
    assert not file_filter.accepts(tmp_path / "nexus-token-draft.png", Path("nexus-token-draft.png"))
    assert not file_filter.accepts(tmp_path / "nexus-token_old.png", Path("nexus-token_old.png"))
    assert not file_filter.accepts(tmp_path / "liberti-token.png", Path("liberti-token.png"))


def test_invalid_regex_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(FilterConfigurationError):
        FileFilter(base_config(tmp_path, regex_pattern="["))

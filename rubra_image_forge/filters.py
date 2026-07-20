from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path

from .models import ScanConfig


class FilterConfigurationError(ValueError):
    """Raised when a user-provided filter cannot be compiled."""


@dataclass(slots=True)
class FileFilter:
    config: ScanConfig
    _regex: re.Pattern[str] | None = None

    def __post_init__(self) -> None:
        if self.config.regex_pattern:
            try:
                self._regex = re.compile(self.config.regex_pattern, re.IGNORECASE)
            except re.error as exc:
                raise FilterConfigurationError(f"Espressione regolare non valida: {exc}") from exc

    def accepts(self, path: Path, relative_path: Path) -> bool:
        if path.suffix.lower() not in self.config.extensions:
            return False

        rel = relative_path.as_posix().lower()
        name = path.name.lower()

        if self.config.include_substrings and not any(
            token in name or token in rel for token in self.config.include_substrings
        ):
            return False

        if any(token in name or token in rel for token in self.config.exclude_substrings):
            return False

        if self.config.include_globs and not any(
            fnmatch.fnmatch(name, pattern) or fnmatch.fnmatch(rel, pattern)
            for pattern in self.config.include_globs
        ):
            return False

        if any(
            fnmatch.fnmatch(name, pattern) or fnmatch.fnmatch(rel, pattern)
            for pattern in self.config.exclude_globs
        ):
            return False

        if self._regex is not None and self._regex.search(relative_path.as_posix()) is None:
            return False

        return True

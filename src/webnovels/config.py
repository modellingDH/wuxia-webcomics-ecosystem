"""Configuration and path helpers for the webnovels research warehouse."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class ProjectPaths:
    root: Path = field(default_factory=lambda: Path(os.environ.get("WEBNOVELS_ROOT", Path.cwd())))

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "warehouse.duckdb"

    @property
    def chapters_dir(self) -> Path:
        return self.data_dir / "chapters"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def semantic_batches_dir(self) -> Path:
        return self.data_dir / "semantic_batches"

    @property
    def trope_wiki_dir(self) -> Path:
        return self.data_dir / "trope_wiki"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    def ensure_dirs(self) -> None:
        for d in (
            self.data_dir,
            self.chapters_dir,
            self.cache_dir,
            self.semantic_batches_dir,
            self.trope_wiki_dir,
            self.raw_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)

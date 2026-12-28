"""Data acquisition and normalization modules."""

from webnovels.ingest.fulltext import ingest_fulltext_directory, ingest_fulltext_jsonl
from webnovels.ingest.public_datasets import ingest_comments_file, ingest_novels_file
from webnovels.ingest.sourcing import (
    source_wuxiaworld_comments,
    source_wuxiaworld_free_chapters,
    source_wuxiaworld_top_catalog,
)
from webnovels.ingest.tvtropes import TVTropesIngestor
from webnovels.ingest.wuxiaworld import WuxiaworldHarvester

__all__ = [
    "ingest_novels_file",
    "ingest_comments_file",
    "ingest_fulltext_directory",
    "ingest_fulltext_jsonl",
    "source_wuxiaworld_top_catalog",
    "source_wuxiaworld_free_chapters",
    "source_wuxiaworld_comments",
    "WuxiaworldHarvester",
    "TVTropesIngestor",
]

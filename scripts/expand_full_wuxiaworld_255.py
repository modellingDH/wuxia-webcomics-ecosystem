"""Expand the Wuxiaworld ecosystem harvest to ALL 255 works + AniList + MangaUpdates + rebuild viewer.

Resumes cleanly from all existing caches (0 redundant downloads for the first 136 works).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from rapidfuzz import fuzz

from webnovels.config import ProjectPaths
from webnovels.db.schema import Warehouse
from webnovels.ingest.crossmedia import (
    fetch_anilist_crossmedia,
    fetch_mangaupdates_metadata,
    ingest_anilist_reviews_to_warehouse,
)
from webnovels.ingest.sourcing import source_wuxiaworld_free_chapters, source_wuxiaworld_top_catalog


def _norm(s: str) -> str:
    return (s or "").replace("’", "'").replace("‘", "'").replace("(Novel)", "").strip().lower()


def _extract_year(val: object) -> int | None:
    if val is None:
        return None
    m = re.search(r"(19\d{2}|20\d{2})", str(val))
    return int(m.group(1)) if m else None


def main() -> None:
    paths = ProjectPaths()
    paths.ensure_dirs()
    db_path = paths.data_dir / "wuxiaworld_top100.duckdb"

    with Warehouse(db_path, paths.chapters_dir) as wh:
        print("1/4 Sourcing ALL 255 Wuxiaworld works...")
        entries = source_wuxiaworld_top_catalog(wh, paths.raw_dir, top_n=260, delay_seconds=0.18)
        print(f"    Catalog size now: {len(wh.list_novels())} works")

        print("2/4 Fetching free opening chapters (resuming cleanly for newly added works)...")
        ch_stats = source_wuxiaworld_free_chapters(wh, entries, max_chapters_per_novel=5, delay_seconds=0.45)
        print(f"    Chapter harvest delta: {ch_stats}")

        novels = wh.list_novels()
        targets = [(n["novel_id"], n["canonical_title"]) for n in novels]

        print(f"3/4 Enriching all {len(targets)} works via MangaUpdates REST API...")
        mu_recs = fetch_mangaupdates_metadata(targets, paths.raw_dir / "mangaupdates_wuxiaworld.jsonl", delay_seconds=0.35)
        good_mu = [
            r for r in mu_recs
            if fuzz.token_set_ratio(_norm(r.get("query_title", "")), _norm(r.get("matched_title", ""))) >= 80
        ]
        dates_added = 0
        for r in good_mu:
            nid = r["novel_id"]
            if (r.get("type") or "").lower() == "novel":
                yr = _extract_year(r.get("year"))
                if yr and 2000 <= yr <= 2026:
                    wh.conn.execute(
                        "UPDATE novels SET original_publication_date = COALESCE(original_publication_date, ?) WHERE novel_id = ?",
                        [f"{yr}-01-01", nid],
                    )
                    dates_added += 1
            voted = [c["category"] for c in (r.get("categories") or []) if c.get("votes", 0) >= 1]
            if voted:
                wh.conn.execute(
                    "UPDATE novels SET tags = list_distinct(list_concat(COALESCE(tags, []), ?)) WHERE novel_id = ?",
                    [voted, nid],
                )
        print(f"    MangaUpdates high-confidence: {len(good_mu)} / {len(novels)} | Dates synced: {dates_added}")

        print(f"4/4 Expanding AniList cross-media across top 136 works...")
        al_recs = fetch_anilist_crossmedia(targets[:136], paths.raw_dir / "anilist_crossmedia.jsonl", delay_seconds=0.6)
        n_rev = ingest_anilist_reviews_to_warehouse(wh, al_recs)
        print(f"    AniList adaptations matched: {len(al_recs)} | Anonymized reviews in DB: {n_rev}")


if __name__ == "__main__":
    main()

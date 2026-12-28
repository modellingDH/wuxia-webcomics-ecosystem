"""Ingest public webnovel metadata and review/comment datasets (CSV, JSONL, Parquet).

Supports common column conventions from NovelUpdates, Webnovel, and Royal Road dumps,
explicitly preserving `original_publication_date` separately from `translation_date`
and generating acronym/short-title aliases for high-recall comment linking.
"""

from __future__ import annotations

import ast
import csv
import json
import re
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from webnovels.db.schema import Warehouse, slugify_id


_STOPWORDS = {"the", "of", "a", "an", "in", "to", "and", "for", "on", "at", "by", "from"}


def generate_title_aliases(title: str, raw_aliases: list[str] | None = None) -> list[str]:
    """Generate normalized aliases + common fandom acronyms (e.g. 'Lord of the Mysteries' -> 'LOTM')."""
    aliases = {a.strip() for a in (raw_aliases or []) if a and a.strip()}
    clean = re.sub(r"\([^)]*\)", "", title).strip()
    if clean and clean != title:
        aliases.add(clean)
    words = [w for w in re.findall(r"[A-Za-z0-9]+", clean) if w]
    if len(words) >= 3:
        acronym_all = "".join(w[0].upper() for w in words)
        if 3 <= len(acronym_all) <= 7:
            aliases.add(acronym_all)
        sig_words = [w for w in words if w.lower() not in _STOPWORDS]
        if len(sig_words) >= 2:
            acronym_sig = "".join(w[0].upper() for w in sig_words)
            if 2 <= len(acronym_sig) <= 7:
                aliases.add(acronym_sig)
    return sorted(aliases)


def _parse_list(val: Any) -> list[str]:
    if val is None or val == "":
        return []
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    s = str(val).strip()
    if s.startswith("[") and s.endswith("]"):
        try:
            parsed = ast.literal_eval(s)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except (ValueError, SyntaxError):
            pass
    return [part.strip() for part in re.split(r"[;,|]", s) if part.strip()]


def _pick(row: dict[str, Any], *keys: str) -> Any:
    for k in keys:
        if k in row and row[k] not in (None, ""):
            return row[k]
    return None


def _iter_records(path: Path) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix == ".jsonl":
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else data.get("items", data.get("novels", []))
    if suffix == ".csv":
        with path.open("r", encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    if suffix == ".parquet":
        return pq.read_table(path).to_pylist()
    raise ValueError(f"Unsupported dataset format: {path.suffix}")


def ingest_novels_file(warehouse: Warehouse, path: Path, source: str = "public_dataset") -> int:
    """Ingest a public metadata dump (NovelUpdates / Webnovel / etc.) into DuckDB."""
    records = _iter_records(Path(path))
    count = 0
    for row in records:
        title = _pick(row, "canonical_title", "title", "name", "novel_name")
        if not title:
            continue
        raw_aliases = _parse_list(_pick(row, "aliases", "associated_names", "alt_titles", "alternative_titles"))
        aliases = generate_title_aliases(str(title), raw_aliases)
        novel_id = str(_pick(row, "novel_id", "id") or slugify_id(str(title)))
        warehouse.upsert_novel(
            {
                "novel_id": novel_id,
                "canonical_title": str(title).strip(),
                "aliases": aliases,
                "author": _pick(row, "author", "authors"),
                "source": str(_pick(row, "source") or source),
                "original_language": _pick(row, "original_language", "language", "orig_lang"),
                "original_publication_date": _pick(
                    row,
                    "original_publication_date",
                    "original_year",
                    "year",
                    "start_year",
                    "publication_date",
                ),
                "translation_date": _pick(row, "translation_date", "english_release_date"),
                "status": _pick(row, "status"),
                "popularity_rank": _to_int(_pick(row, "popularity_rank", "rank")),
                "rating": _to_float(_pick(row, "rating", "score", "avg_rating")),
                "reader_count": _to_int(_pick(row, "reader_count", "readers", "followers", "bookmarks")),
                "chapter_count": _to_int(_pick(row, "chapter_count", "chapters")),
                "word_count": _to_int(_pick(row, "word_count", "words")),
                "synopsis": _pick(row, "synopsis", "description", "summary"),
                "tags": _parse_list(_pick(row, "tags", "genres", "genre")),
                "url": _pick(row, "url", "link"),
            }
        )
        count += 1
    return count


def ingest_comments_file(warehouse: Warehouse, path: Path, source: str = "public_dataset") -> int:
    """Ingest a public comments/reviews file with AoIR 3.0 handle hashing."""
    records = _iter_records(Path(path))
    normalized = []
    for row in records:
        body = _pick(row, "body", "text", "review", "comment", "content")
        novel_ref = _pick(row, "novel_id", "novel_title", "title")
        if not body or not novel_ref:
            continue
        normalized.append(
            {
                "comment_id": _pick(row, "comment_id", "id"),
                "novel_id": slugify_id(str(novel_ref)) if " " in str(novel_ref) else str(novel_ref),
                "source": str(_pick(row, "source") or source),
                "chapter_number": _to_int(_pick(row, "chapter_number", "chapter")),
                "author_handle": _pick(row, "author_handle", "user", "username", "reviewer"),
                "created_at": _pick(row, "created_at", "date", "timestamp"),
                "upvotes": _to_int(_pick(row, "upvotes", "likes", "votes")) or 0,
                "body": str(body),
            }
        )
    return warehouse.insert_comments(normalized)


def _to_int(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        return int(float(str(val).replace(",", "").strip()))
    except ValueError:
        return None


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(str(val).replace(",", "").strip())
    except ValueError:
        return None

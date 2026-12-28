"""Full-text chapter corpus loaders (local TXT directories, JSONL dumps, split-chapter TXT).

Streams chapters into partitioned Parquet files in the DuckDB warehouse so multi-million-word
unofficial translations and open webnovel corpora remain fast and low-memory.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from webnovels.db.schema import Warehouse, slugify_id


_CHAPTER_HEADER_RE = re.compile(
    r"^(?:chapter|ch\.?)\s*(\d+)\s*[:\-–—]?\s*(.*)$",
    re.IGNORECASE | re.MULTILINE,
)


def ingest_fulltext_jsonl(warehouse: Warehouse, path: Path) -> dict[str, int]:
    """Ingest chapters from a JSONL file where each line has novel_id, chapter_number, title, text."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        nid = str(rec.get("novel_id") or slugify_id(str(rec.get("novel_title", "unknown"))))
        grouped.setdefault(nid, []).append(
            {
                "chapter_number": int(rec.get("chapter_number") or (len(grouped.get(nid, [])) + 1)),
                "title": rec.get("title") or f"Chapter {rec.get('chapter_number', len(grouped.get(nid, [])) + 1)}",
                "text": str(rec.get("text") or ""),
            }
        )
    totals = {}
    for nid, chapters in grouped.items():
        chapters.sort(key=lambda c: c["chapter_number"])
        totals[nid] = warehouse.write_chapters(nid, chapters)
    return totals


def ingest_fulltext_directory(warehouse: Warehouse, novel_id: str, directory: Path) -> int:
    """Ingest a folder of per-chapter .txt files (e.g. ch_0001.txt, 0002.txt) for one novel."""
    files = sorted(Path(directory).glob("*.txt"), key=_extract_sort_key)
    chapters: list[dict[str, Any]] = []
    for idx, fpath in enumerate(files, start=1):
        text = fpath.read_text(encoding="utf-8", errors="replace").strip()
        if not text:
            continue
        first_line = text.splitlines()[0].strip() if text.splitlines() else f"Chapter {idx}"
        num_match = re.search(r"(\d+)", fpath.stem)
        ch_num = int(num_match.group(1)) if num_match else idx
        chapters.append(
            {
                "chapter_number": ch_num,
                "title": first_line[:120],
                "text": text,
            }
        )
    chapters.sort(key=lambda c: c["chapter_number"])
    return warehouse.write_chapters(novel_id, chapters)


def split_single_text_into_chapters(raw_text: str) -> list[dict[str, Any]]:
    """Split a single concatenated webnovel .txt file into chapter dicts."""
    matches = list(_CHAPTER_HEADER_RE.finditer(raw_text))
    if not matches:
        return [{"chapter_number": 1, "title": "Full Text", "text": raw_text.strip()}]
    chapters: list[dict[str, Any]] = []
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(raw_text)
        body = raw_text[start:end].strip()
        if body:
            chapters.append(
                {
                    "chapter_number": int(m.group(1)),
                    "title": m.group(2).strip() or f"Chapter {m.group(1)}",
                    "text": body,
                }
            )
    return chapters


def _extract_sort_key(path: Path) -> tuple[int, str]:
    m = re.search(r"(\d+)", path.stem)
    return (int(m.group(1)) if m else 10**9, path.name)

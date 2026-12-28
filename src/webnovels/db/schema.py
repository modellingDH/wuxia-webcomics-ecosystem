"""DuckDB relational schema and partitioned Parquet chapter storage.

Implements AoIR 3.0 privacy-by-construction:
- Commenter handles are NEVER persisted; only an irreversible salted SHA-256
  hash is stored for optional per-novel deduplication.
- Original-language publication dates are tracked separately from English
  translation dates so temporal lineage ordering reflects true causal order.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq


_DEFAULT_SALT = os.environ.get("WEBNOVELS_PRIVACY_SALT", "webnovels-aoir-3.0-local-salt")

CHAPTER_ARROW_SCHEMA = pa.schema(
    [
        ("novel_id", pa.string()),
        ("chapter_number", pa.int32()),
        ("title", pa.string()),
        ("word_count", pa.int32()),
        ("text", pa.string()),
    ]
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS novels (
    novel_id VARCHAR PRIMARY KEY,
    canonical_title VARCHAR NOT NULL,
    aliases VARCHAR[],
    author VARCHAR,
    source VARCHAR NOT NULL,
    original_language VARCHAR,
    original_publication_date DATE,
    translation_date DATE,
    status VARCHAR,
    popularity_rank INTEGER,
    rating DOUBLE,
    reader_count INTEGER,
    chapter_count INTEGER,
    word_count BIGINT,
    synopsis VARCHAR,
    tags VARCHAR[],
    url VARCHAR
);

CREATE TABLE IF NOT EXISTS comments (
    comment_id VARCHAR PRIMARY KEY,
    novel_id VARCHAR NOT NULL,
    source VARCHAR NOT NULL,
    chapter_number INTEGER,
    commenter_hash VARCHAR,
    created_at TIMESTAMP,
    upvotes INTEGER DEFAULT 0,
    body VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS lineage_edges (
    edge_id VARCHAR PRIMARY KEY,
    source_novel_id VARCHAR NOT NULL,
    target_novel_id VARCHAR NOT NULL,
    evidence_type VARCHAR NOT NULL,
    relation_type VARCHAR NOT NULL,
    confidence DOUBLE NOT NULL,
    evidence_comment_id VARCHAR,
    evidence_summary VARCHAR,
    shared_element VARCHAR
);

CREATE TABLE IF NOT EXISTS clusters (
    cluster_id VARCHAR PRIMARY KEY,
    label VARCHAR NOT NULL,
    seed_novel_ids VARCHAR[],
    member_novel_ids VARCHAR[],
    earliest_date DATE,
    latest_date DATE,
    metadata_json VARCHAR
);

CREATE TABLE IF NOT EXISTS tropes (
    trope_id VARCHAR PRIMARY KEY,
    canonical_name VARCHAR NOT NULL,
    source VARCHAR NOT NULL,
    laconic VARCHAR NOT NULL,
    definition VARCHAR NOT NULL,
    mechanical_rules_json VARCHAR,
    parent_tropes VARCHAR[],
    diagnostic_cues VARCHAR[],
    examples_json VARCHAR
);

CREATE TABLE IF NOT EXISTS novel_tropes (
    novel_id VARCHAR NOT NULL,
    trope_id VARCHAR NOT NULL,
    first_chapter INTEGER,
    first_word_offset BIGINT,
    exposition_word_count INTEGER,
    gloss_density DOUBLE,
    confidence DOUBLE DEFAULT 1.0,
    PRIMARY KEY (novel_id, trope_id)
);
"""


def hash_commenter(handle: str | None, salt: str = _DEFAULT_SALT) -> str | None:
    """One-way salted hash of a commenter handle (AoIR 3.0 privacy-by-construction)."""
    if not handle or not handle.strip():
        return None
    digest = hashlib.sha256(f"{salt}::{handle.strip().lower()}".encode("utf-8")).hexdigest()
    return digest[:16]


def slugify_id(text: str) -> str:
    """Create a deterministic, filesystem-safe identifier."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]


class Warehouse:
    """DuckDB warehouse paired with partitioned Parquet storage for full-text chapters."""

    def __init__(self, db_path: Path, chapters_dir: Path) -> None:
        self.db_path = Path(db_path)
        self.chapters_dir = Path(chapters_dir)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.chapters_dir.mkdir(parents=True, exist_ok=True)
        self.conn = duckdb.connect(str(self.db_path))
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.execute(SCHEMA_SQL)

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> Warehouse:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Novels
    # ------------------------------------------------------------------
    def upsert_novel(self, record: dict[str, Any]) -> str:
        novel_id = record.get("novel_id") or slugify_id(record["canonical_title"])
        aliases = sorted({a.strip() for a in (record.get("aliases") or []) if a and a.strip()})
        tags = sorted({t.strip() for t in (record.get("tags") or []) if t and t.strip()})
        self.conn.execute(
            """
            INSERT INTO novels (
                novel_id, canonical_title, aliases, author, source,
                original_language, original_publication_date, translation_date,
                status, popularity_rank, rating, reader_count,
                chapter_count, word_count, synopsis, tags, url
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (novel_id) DO UPDATE SET
                canonical_title = COALESCE(EXCLUDED.canonical_title, novels.canonical_title),
                aliases = list_distinct(list_concat(COALESCE(novels.aliases, []), COALESCE(EXCLUDED.aliases, []))),
                author = COALESCE(EXCLUDED.author, novels.author),
                original_language = COALESCE(EXCLUDED.original_language, novels.original_language),
                original_publication_date = COALESCE(EXCLUDED.original_publication_date, novels.original_publication_date),
                translation_date = COALESCE(EXCLUDED.translation_date, novels.translation_date),
                status = COALESCE(EXCLUDED.status, novels.status),
                popularity_rank = COALESCE(EXCLUDED.popularity_rank, novels.popularity_rank),
                rating = COALESCE(EXCLUDED.rating, novels.rating),
                reader_count = COALESCE(EXCLUDED.reader_count, novels.reader_count),
                chapter_count = COALESCE(EXCLUDED.chapter_count, novels.chapter_count),
                word_count = COALESCE(EXCLUDED.word_count, novels.word_count),
                synopsis = COALESCE(EXCLUDED.synopsis, novels.synopsis),
                tags = list_distinct(list_concat(COALESCE(novels.tags, []), COALESCE(EXCLUDED.tags, []))),
                url = COALESCE(EXCLUDED.url, novels.url)
            """,
            [
                novel_id,
                record["canonical_title"],
                aliases,
                record.get("author"),
                record.get("source", "unknown"),
                record.get("original_language"),
                _coerce_date(record.get("original_publication_date")),
                _coerce_date(record.get("translation_date")),
                record.get("status"),
                record.get("popularity_rank"),
                record.get("rating"),
                record.get("reader_count"),
                record.get("chapter_count"),
                record.get("word_count"),
                record.get("synopsis"),
                tags,
                record.get("url"),
            ],
        )
        return novel_id

    def list_novels(self) -> list[dict[str, Any]]:
        rel = self.conn.execute("SELECT * FROM novels ORDER BY original_publication_date NULLS LAST, canonical_title")
        cols = [d[0] for d in rel.description]
        return [dict(zip(cols, row)) for row in rel.fetchall()]

    # ------------------------------------------------------------------
    # Comments (privacy-by-construction)
    # ------------------------------------------------------------------
    def insert_comments(self, comments: Iterable[dict[str, Any]]) -> int:
        rows = []
        for c in comments:
            body = (c.get("body") or "").strip()
            if not body:
                continue
            commenter_hash = c.get("commenter_hash") or hash_commenter(c.get("author_handle"))
            cid = c.get("comment_id") or hashlib.sha1(
                f"{c['novel_id']}::{c.get('chapter_number')}::{body[:120]}".encode("utf-8")
            ).hexdigest()[:16]
            rows.append(
                (
                    cid,
                    c["novel_id"],
                    c.get("source", "unknown"),
                    c.get("chapter_number"),
                    commenter_hash,
                    _coerce_timestamp(c.get("created_at")),
                    int(c.get("upvotes") or 0),
                    body,
                )
            )
        if not rows:
            return 0
        self.conn.executemany(
            """
            INSERT INTO comments (
                comment_id, novel_id, source, chapter_number,
                commenter_hash, created_at, upvotes, body
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (comment_id) DO NOTHING
            """,
            rows,
        )
        return len(rows)

    def list_comments(self, novel_id: str | None = None) -> list[dict[str, Any]]:
        if novel_id:
            rel = self.conn.execute("SELECT * FROM comments WHERE novel_id = ?", [novel_id])
        else:
            rel = self.conn.execute("SELECT * FROM comments")
        cols = [d[0] for d in rel.description]
        return [dict(zip(cols, row)) for row in rel.fetchall()]

    # ------------------------------------------------------------------
    # Chapters (Partitioned Parquet)
    # ------------------------------------------------------------------
    def write_chapters(self, novel_id: str, chapters: list[dict[str, Any]]) -> int:
        """Write full-text chapters for a novel into partitioned Parquet and update stats."""
        if not chapters:
            return 0
        safe_id = slugify_id(novel_id)
        part_dir = self.chapters_dir / f"novel_id={safe_id}"
        part_dir.mkdir(parents=True, exist_ok=True)
        out_file = part_dir / "chapters.parquet"

        records = {
            "novel_id": [],
            "chapter_number": [],
            "title": [],
            "word_count": [],
            "text": [],
        }
        total_words = 0
        for idx, ch in enumerate(chapters, start=1):
            text = ch.get("text") or ""
            wc = int(ch.get("word_count") or len(text.split()))
            total_words += wc
            records["novel_id"].append(novel_id)
            records["chapter_number"].append(int(ch.get("chapter_number") or idx))
            records["title"].append(str(ch.get("title") or f"Chapter {idx}"))
            records["word_count"].append(wc)
            records["text"].append(text)

        table = pa.Table.from_pydict(records, schema=CHAPTER_ARROW_SCHEMA)
        pq.write_table(table, out_file, compression="zstd")

        # Update novel aggregate counts if novel exists
        self.conn.execute(
            """
            UPDATE novels
            SET chapter_count = ?, word_count = ?
            WHERE novel_id = ?
            """,
            [len(chapters), total_words, novel_id],
        )
        return len(chapters)

    def iter_chapters(self, novel_id: str) -> list[dict[str, Any]]:
        safe_id = slugify_id(novel_id)
        part_file = self.chapters_dir / f"novel_id={safe_id}" / "chapters.parquet"
        if not part_file.exists():
            return []
        rel = self.conn.execute(
            "SELECT novel_id, chapter_number, title, word_count, text FROM read_parquet(?) ORDER BY chapter_number",
            [str(part_file)],
        )
        cols = [d[0] for d in rel.description]
        return [dict(zip(cols, row)) for row in rel.fetchall()]

    # ------------------------------------------------------------------
    # Lineage Edges, Clusters, Tropes
    # ------------------------------------------------------------------
    def upsert_lineage_edges(self, edges: Iterable[dict[str, Any]]) -> int:
        rows = []
        for e in edges:
            eid = e.get("edge_id") or hashlib.sha1(
                f"{e['source_novel_id']}->{e['target_novel_id']}::{e['evidence_type']}::{e.get('evidence_comment_id')}".encode(
                    "utf-8"
                )
            ).hexdigest()[:16]
            rows.append(
                (
                    eid,
                    e["source_novel_id"],
                    e["target_novel_id"],
                    e["evidence_type"],
                    e["relation_type"],
                    float(e.get("confidence", 0.5)),
                    e.get("evidence_comment_id"),
                    e.get("evidence_summary"),
                    e.get("shared_element"),
                )
            )
        if not rows:
            return 0
        self.conn.executemany(
            """
            INSERT INTO lineage_edges (
                edge_id, source_novel_id, target_novel_id, evidence_type,
                relation_type, confidence, evidence_comment_id,
                evidence_summary, shared_element
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (edge_id) DO UPDATE SET
                confidence = EXCLUDED.confidence,
                relation_type = EXCLUDED.relation_type,
                evidence_summary = EXCLUDED.evidence_summary,
                shared_element = EXCLUDED.shared_element
            """,
            rows,
        )
        return len(rows)

    def list_lineage_edges(self) -> list[dict[str, Any]]:
        rel = self.conn.execute("SELECT * FROM lineage_edges")
        cols = [d[0] for d in rel.description]
        return [dict(zip(cols, row)) for row in rel.fetchall()]

    def upsert_cluster(self, cluster: dict[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO clusters (
                cluster_id, label, seed_novel_ids, member_novel_ids,
                earliest_date, latest_date, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (cluster_id) DO UPDATE SET
                label = EXCLUDED.label,
                seed_novel_ids = EXCLUDED.seed_novel_ids,
                member_novel_ids = EXCLUDED.member_novel_ids,
                earliest_date = EXCLUDED.earliest_date,
                latest_date = EXCLUDED.latest_date,
                metadata_json = EXCLUDED.metadata_json
            """,
            [
                cluster["cluster_id"],
                cluster["label"],
                cluster.get("seed_novel_ids", []),
                cluster.get("member_novel_ids", []),
                _coerce_date(cluster.get("earliest_date")),
                _coerce_date(cluster.get("latest_date")),
                json.dumps(cluster.get("metadata", {})),
            ],
        )

    def list_clusters(self) -> list[dict[str, Any]]:
        rel = self.conn.execute("SELECT * FROM clusters ORDER BY cluster_id")
        cols = [d[0] for d in rel.description]
        out = []
        for row in rel.fetchall():
            d = dict(zip(cols, row))
            d["metadata"] = json.loads(d.pop("metadata_json") or "{}")
            out.append(d)
        return out

    def upsert_trope(self, trope: dict[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO tropes (
                trope_id, canonical_name, source, laconic, definition,
                mechanical_rules_json, parent_tropes, diagnostic_cues, examples_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (trope_id) DO UPDATE SET
                canonical_name = EXCLUDED.canonical_name,
                source = EXCLUDED.source,
                laconic = EXCLUDED.laconic,
                definition = EXCLUDED.definition,
                mechanical_rules_json = EXCLUDED.mechanical_rules_json,
                parent_tropes = EXCLUDED.parent_tropes,
                diagnostic_cues = EXCLUDED.diagnostic_cues,
                examples_json = EXCLUDED.examples_json
            """,
            [
                trope["trope_id"],
                trope["canonical_name"],
                trope.get("source", "emergent"),
                trope["laconic"],
                trope["definition"],
                json.dumps(trope.get("mechanical_rules", [])),
                trope.get("parent_tropes", []),
                trope.get("diagnostic_cues", []),
                json.dumps(trope.get("examples", [])),
            ],
        )

    def list_tropes(self) -> list[dict[str, Any]]:
        rel = self.conn.execute("SELECT * FROM tropes ORDER BY source, canonical_name")
        cols = [d[0] for d in rel.description]
        out = []
        for row in rel.fetchall():
            d = dict(zip(cols, row))
            d["mechanical_rules"] = json.loads(d.pop("mechanical_rules_json") or "[]")
            d["examples"] = json.loads(d.pop("examples_json") or "[]")
            out.append(d)
        return out

    def upsert_novel_trope(self, rec: dict[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO novel_tropes (
                novel_id, trope_id, first_chapter, first_word_offset,
                exposition_word_count, gloss_density, confidence
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (novel_id, trope_id) DO UPDATE SET
                first_chapter = EXCLUDED.first_chapter,
                first_word_offset = EXCLUDED.first_word_offset,
                exposition_word_count = EXCLUDED.exposition_word_count,
                gloss_density = EXCLUDED.gloss_density,
                confidence = EXCLUDED.confidence
            """,
            [
                rec["novel_id"],
                rec["trope_id"],
                rec.get("first_chapter"),
                rec.get("first_word_offset"),
                rec.get("exposition_word_count"),
                rec.get("gloss_density"),
                float(rec.get("confidence", 1.0)),
            ],
        )


def _coerce_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    s = str(value).strip()
    if re.fullmatch(r"\d{4}", s):
        return date(int(s), 1, 1)
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def _coerce_timestamp(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None

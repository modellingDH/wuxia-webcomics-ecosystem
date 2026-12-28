"""Polite, rate-limited, cached harvester for Wuxiaworld catalog metadata & comments.

Strictly respects HTTP status codes and anti-bot boundaries (never bypasses paywalls
or Cloudflare challenges). Designed to enrich canonical novels with Wuxiaworld
popularity metrics, synopses, tags, and accessible public comments.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any

import httpx
from bs4 import BeautifulSoup

from webnovels.db.schema import Warehouse, slugify_id
from webnovels.ingest.public_datasets import generate_title_aliases


DEFAULT_USER_AGENT = "WebnovelsDigitalHumanitiesResearch/0.1 (academic non-commercial research)"


class WuxiaworldHarvester:
    """Cached, rate-limited Wuxiaworld metadata and comment harvester."""

    BASE_URL = "https://www.wuxiaworld.com"

    def __init__(
        self,
        cache_dir: Path,
        delay_seconds: float = 2.0,
        timeout_seconds: float = 20.0,
    ) -> None:
        self.cache_dir = Path(cache_dir) / "wuxiaworld"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.delay_seconds = delay_seconds
        self.timeout_seconds = timeout_seconds
        self._last_request_ts = 0.0

    def _cache_path(self, url: str) -> Path:
        key = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
        return self.cache_dir / f"{key}.cache"

    def fetch_url(self, url: str, force: bool = False) -> str | None:
        """Fetch a public page with polite rate limiting and disk caching.

        Returns None cleanly if blocked (403/429/503) or unreachable rather than
        attempting any anti-bot bypass.
        """
        cpath = self._cache_path(url)
        if cpath.exists() and not force:
            return cpath.read_text(encoding="utf-8")

        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)

        headers = {"User-Agent": DEFAULT_USER_AGENT, "Accept": "text/html,application/json"}
        try:
            with httpx.Client(timeout=self.timeout_seconds, follow_redirects=True, headers=headers) as client:
                resp = client.get(url)
            self._last_request_ts = time.monotonic()
            if resp.status_code in (403, 429, 503):
                return None
            resp.raise_for_status()
            cpath.write_text(resp.text, encoding="utf-8")
            return resp.text
        except httpx.HTTPError:
            return None

    @staticmethod
    def parse_novel_page_html(html: str, url: str) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        """Extract novel metadata + accessible public comments from a Wuxiaworld novel HTML page."""
        soup = BeautifulSoup(html, "lxml")

        # Try embedded Next.js __NEXT_DATA__ first (cleanest structured metadata)
        next_script = soup.find("script", id="__NEXT_DATA__")
        if next_script and next_script.string:
            try:
                payload = json.loads(next_script.string)
                novel_data = _extract_next_data_novel(payload, url)
                if novel_data:
                    return novel_data
            except json.JSONDecodeError:
                pass

        # Fallback to semantic HTML parsing
        title_el = soup.find("h1")
        if not title_el:
            return None, []
        title = title_el.get_text(" ", strip=True)
        novel_id = slugify_id(title)

        synopsis = ""
        meta_desc = soup.find("meta", attrs={"name": "description"})
        if meta_desc and meta_desc.get("content"):
            synopsis = str(meta_desc["content"]).strip()

        tags = [
            a.get_text(" ", strip=True)
            for a in soup.select("a[href*='/novels?genre='], a[href*='/tag/'], .novel-tag")
            if a.get_text(strip=True)
        ]

        novel_record = {
            "novel_id": novel_id,
            "canonical_title": title,
            "aliases": generate_title_aliases(title),
            "source": "wuxiaworld",
            "synopsis": synopsis or None,
            "tags": tags,
            "url": url,
        }

        comments: list[dict[str, Any]] = []
        for idx, el in enumerate(soup.select(".comment-body, [data-testid='comment-body'], .review-content")):
            text = el.get_text(" ", strip=True)
            if len(text) >= 15:
                comments.append(
                    {
                        "novel_id": novel_id,
                        "source": "wuxiaworld",
                        "chapter_number": None,
                        "author_handle": f"ww_anon_{idx}",
                        "body": text,
                    }
                )
        return novel_record, comments

    def ingest_novel_urls(self, warehouse: Warehouse, urls: list[str]) -> dict[str, int]:
        """Fetch and ingest a list of Wuxiaworld novel URLs into the warehouse."""
        ingested_novels = 0
        ingested_comments = 0
        blocked_urls = 0
        for url in urls:
            html = self.fetch_url(url)
            if html is None:
                blocked_urls += 1
                continue
            novel, comments = self.parse_novel_page_html(html, url)
            if novel:
                warehouse.upsert_novel(novel)
                ingested_novels += 1
                if comments:
                    ingested_comments += warehouse.insert_comments(comments)
        return {
            "novels": ingested_novels,
            "comments": ingested_comments,
            "blocked_or_unavailable": blocked_urls,
        }


def _extract_next_data_novel(payload: dict[str, Any], url: str) -> tuple[dict[str, Any], list[dict[str, Any]]] | None:
    """Attempt to locate a novel object inside Next.js pageProps."""
    page_props = payload.get("props", {}).get("pageProps", {})
    novel = page_props.get("novel") or page_props.get("series")
    if not isinstance(novel, dict):
        return None
    title = novel.get("name") or novel.get("title")
    if not title:
        return None
    novel_id = slugify_id(str(title))
    raw_synopsis = novel.get("synopsis") or novel.get("description") or ""
    clean_synopsis = re.sub(r"<[^>]+>", " ", str(raw_synopsis)).strip()
    tags = [str(t.get("name") if isinstance(t, dict) else t) for t in (novel.get("genres") or novel.get("tags") or [])]

    rec = {
        "novel_id": novel_id,
        "canonical_title": str(title).strip(),
        "aliases": generate_title_aliases(str(title), [novel.get("abbreviation") or ""]),
        "author": novel.get("authorName") or novel.get("author"),
        "source": "wuxiaworld",
        "original_language": novel.get("language"),
        "status": str(novel.get("status") or ""),
        "popularity_rank": novel.get("rank"),
        "rating": novel.get("rating"),
        "reader_count": novel.get("bookmarks") or novel.get("followers") or novel.get("views"),
        "chapter_count": novel.get("chapterCount"),
        "synopsis": clean_synopsis or None,
        "tags": [t for t in tags if t],
        "url": url,
    }
    comments: list[dict[str, Any]] = []
    for r in page_props.get("reviews") or page_props.get("comments") or []:
        if not isinstance(r, dict):
            continue
        body = r.get("content") or r.get("body") or r.get("text")
        if body:
            comments.append(
                {
                    "novel_id": novel_id,
                    "source": "wuxiaworld",
                    "chapter_number": r.get("chapterNumber"),
                    "author_handle": r.get("username") or r.get("author"),
                    "created_at": r.get("createdAt"),
                    "upvotes": r.get("upvotes") or r.get("likes") or 0,
                    "body": str(body),
                }
            )
    return rec, comments

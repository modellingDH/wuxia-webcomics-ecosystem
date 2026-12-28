"""Automated Wuxiaworld-ecosystem sourcing for Top-N popular works, free raw chapters, and comments.

100% focused on the Wuxiaworld translated Chinese/Korean webnovel ecosystem:
1. Catalog & popularity: `https://www.wuxiaworld.com/api/novels` + `/api/novels/details/{slug}`
   (ranked by `reviewCount` & `reviewScore`, capturing official abbreviations like ISSTH, CD, ATG).
2. Raw opening chapters: Politely fetches public free chapters (Chapter 1..N) from
   `https://www.wuxiaworld.com/novel/{slug}/...`, stopping immediately at any locked/paywalled
   chapter (never circumvents paywalls or anti-bot protections).
3. Reader comments (unvolunteered crowdsourced close-reading proxy):
   Queries `api.pullpush.io` across `r/noveltranslations` and `r/MartialMemes` (the primary
   Wuxiaworld/CN-KR translated webnovel reader communities), enforcing AoIR 3.0
   privacy-by-construction (handles irreversibly hashed on ingest, never stored).
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

import httpx
from bs4 import BeautifulSoup

from webnovels.db.schema import Warehouse, slugify_id
from webnovels.ingest.public_datasets import generate_title_aliases


WW_BASE = "https://www.wuxiaworld.com"
WW_CATALOG_API = f"{WW_BASE}/api/novels"
WW_DETAILS_API = f"{WW_BASE}/api/novels/details"
PULLPUSH_COMMENT_API = "https://api.pullpush.io/reddit/search/comment/"
WW_SUBREDDITS = ["noveltranslations"]
HEADERS = {"User-Agent": "WebnovelsDigitalHumanitiesResearch/0.1 (academic non-commercial)"}


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    return BeautifulSoup(raw, "lxml").get_text(" ", strip=True)


def source_wuxiaworld_top_catalog(
    warehouse: Warehouse,
    raw_dir: Path,
    top_n: int = 100,
    delay_seconds: float = 0.25,
) -> list[dict[str, Any]]:
    """Fetch Top-N most popular Wuxiaworld novels (ranked by reviewCount & reviewScore)."""
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    cache_file = raw_dir / f"wuxiaworld_top_{top_n}_catalog.json"

    if cache_file.exists():
        enriched = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        with httpx.Client(timeout=20.0, follow_redirects=True, headers=HEADERS) as client:
            all_items: list[dict[str, Any]] = []
            seen_slugs: set[str] = set()
            page = 1
            while True:
                resp = client.get(f"{WW_CATALOG_API}?page={page}")
                resp.raise_for_status()
                payload = resp.json()
                batch_items = payload.get("items", [])
                if not batch_items:
                    break
                new_count = 0
                for it in batch_items:
                    sl = it.get("slug")
                    if sl and sl not in seen_slugs:
                        seen_slugs.add(sl)
                        all_items.append(it)
                        new_count += 1
                total_expected = int(payload.get("total") or 0)
                if new_count == 0 or (total_expected and len(all_items) >= total_expected):
                    break
                page += 1
                time.sleep(0.2)

            # Rank by reviewCount desc, then reviewScore desc
            visible = [it for it in all_items if it.get("visible", True) and it.get("slug")]
            visible.sort(
                key=lambda x: (int(x.get("reviewCount") or 0), float(x.get("reviewScore") or 0.0)),
                reverse=True,
            )
            top_items = visible[:top_n]

            enriched = []
            for item in top_items:
                slug = item["slug"]
                try:
                    dresp = client.get(f"{WW_DETAILS_API}/{slug}")
                    if dresp.status_code == 200:
                        detail = dresp.json().get("item") or item
                    else:
                        detail = item
                except httpx.HTTPError:
                    detail = item
                enriched.append(detail)
                if delay_seconds > 0:
                    time.sleep(delay_seconds)

        cache_file.write_text(json.dumps(enriched, indent=2, ensure_ascii=False), encoding="utf-8")

    entries: list[dict[str, Any]] = []
    for rank, item in enumerate(enriched, start=1):
        slug = str(item["slug"])
        title = str(item["name"]).strip()
        novel_id = f"ww-{slug}"
        abbr = (item.get("abbreviation") or "").strip()
        raw_aliases = [abbr] if abbr else []

        genres = [g["name"] for g in (item.get("genres") or []) if isinstance(g, dict) and g.get("name")]
        tags = [t["name"] for t in (item.get("tags") or []) if isinstance(t, dict) and t.get("name")]
        all_tags = sorted(set(genres + tags))

        lang_raw = (item.get("language") or "").lower()
        lang_code = "zh" if "chin" in lang_raw else ("ko" if "kor" in lang_raw else lang_raw[:2] or None)

        rec = {
            "novel_id": novel_id,
            "canonical_title": title,
            "aliases": generate_title_aliases(title, raw_aliases),
            "author": item.get("authorName"),
            "source": "wuxiaworld",
            "original_language": lang_code,
            "status": "active" if item.get("active") else "completed_or_inactive",
            "popularity_rank": rank,
            "rating": float(item["reviewScore"]) if item.get("reviewScore") is not None else None,
            "reader_count": int(item.get("reviewCount") or 0),
            "synopsis": _strip_html(item.get("synopsis") or item.get("description")),
            "tags": all_tags,
            "url": f"{WW_BASE}/novel/{slug}",
        }
        warehouse.upsert_novel(rec)
        entries.append(
            {
                "novel_id": novel_id,
                "slug": slug,
                "title": title,
                "abbreviation": abbr,
                "review_count": rec["reader_count"],
                "language": lang_code,
            }
        )
    return entries


def _extract_wuxiaworld_chapter_text(html: str) -> tuple[str, str, str | None]:
    """Extract (chapter_title, body_text, next_chapter_href) from a free Wuxiaworld chapter page."""
    soup = BeautifulSoup(html, "lxml")

    title_el = soup.find("h4") or soup.find("h1")
    ch_title = title_el.get_text(" ", strip=True) if title_el else "Chapter"

    # Wuxiaworld chapter content lives inside `.chapter-content` or `<div id="chapter-outer">`
    container = (
        soup.select_one(".chapter-content")
        or soup.select_one("[class*='chapter-content']")
        or soup.select_one("article")
    )
    paragraphs: list[str] = []
    if container:
        for p in container.find_all("p"):
            txt = p.get_text(" ", strip=True)
            if len(txt) >= 15 and "chapter is locked" not in txt.lower():
                paragraphs.append(txt)

    # Fallback: scan main text paragraphs if class names shifted
    if len(paragraphs) < 3:
        paragraphs = []
        for p in soup.find_all("p"):
            txt = p.get_text(" ", strip=True)
            if len(txt) >= 40 and not any(
                skip in txt.lower()
                for skip in ("cookie", "privacy policy", "all rights reserved", "unlock with karma", "vip")
            ):
                paragraphs.append(txt)

    # Find next chapter link on the same novel
    next_href: str | None = None
    for a in soup.find_all("a", href=True):
        label = a.get_text(" ", strip=True).lower()
        if "next chapter" in label or label == "next":
            href = str(a["href"])
            if href.startswith("/novel/"):
                next_href = href
                break

    return ch_title, "\n\n".join(paragraphs), next_href


def source_wuxiaworld_free_chapters(
    warehouse: Warehouse,
    entries: list[dict[str, Any]],
    max_chapters_per_novel: int = 5,
    delay_seconds: float = 0.6,
) -> dict[str, int]:
    """Politely fetch free opening chapters (Chapter 1..N) from public Wuxiaworld pages.

    Stops immediately whenever a chapter is locked/paywalled or returns non-200.
    """
    novels_fetched = 0
    chapters_written = 0
    skipped_or_locked = 0

    with httpx.Client(timeout=20.0, follow_redirects=True, headers=HEADERS) as client:
        for entry in entries:
            nid = entry["novel_id"]
            slug = entry["slug"]

            # Skip if already fetched
            if len(warehouse.iter_chapters(nid)) >= max_chapters_per_novel:
                continue

            try:
                novel_resp = client.get(f"{WW_BASE}/novel/{slug}")
                if novel_resp.status_code != 200:
                    skipped_or_locked += 1
                    continue
            except httpx.HTTPError:
                skipped_or_locked += 1
                continue

            # Find first chapter URL on the novel landing page
            pattern = re.compile(rf"/novel/{re.escape(slug)}/([a-z0-9\-]+)")
            matches = pattern.findall(novel_resp.text)
            if not matches:
                skipped_or_locked += 1
                continue

            next_path: str | None = f"/novel/{slug}/{matches[0]}"
            visited: set[str] = set()
            collected: list[dict[str, Any]] = []

            while next_path and len(collected) < max_chapters_per_novel and next_path not in visited:
                visited.add(next_path)
                time.sleep(delay_seconds)
                try:
                    ch_resp = client.get(f"{WW_BASE}{next_path}")
                    if ch_resp.status_code != 200:
                        break
                except httpx.HTTPError:
                    break

                ch_title, text, next_href = _extract_wuxiaworld_chapter_text(ch_resp.text)
                if len(text.split()) < 80:
                    # Likely paywalled/teaser chapter -> stop politely
                    break

                collected.append(
                    {
                        "chapter_number": len(collected) + 1,
                        "title": ch_title[:140],
                        "text": text,
                    }
                )
                next_path = next_href if (next_href and f"/novel/{slug}/" in next_href) else None

            if collected:
                chapters_written += warehouse.write_chapters(nid, collected)
                novels_fetched += 1
            else:
                skipped_or_locked += 1

    return {
        "novels_fetched": novels_fetched,
        "chapters_written": chapters_written,
        "skipped_or_locked": skipped_or_locked,
    }


def source_wuxiaworld_comments(
    warehouse: Warehouse,
    raw_dir: Path,
    entries: list[dict[str, Any]],
    subreddits: list[str] | None = None,
    comments_per_novel: int = 25,
    delay_seconds: float = 0.5,
) -> dict[str, int]:
    """Fetch public reader comments on Wuxiaworld works from r/noveltranslations & r/MartialMemes.

    Enforces AoIR 3.0 privacy-by-construction: commenter handles are hashed immediately
    inside `warehouse.insert_comments()` and never written to the raw JSONL cache.
    """
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    cache_path = raw_dir / "wuxiaworld_comments_cache.jsonl"
    target_subs = subreddits or WW_SUBREDDITS

    existing_nids: set[str] = set()
    if cache_path.exists():
        for line in cache_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    existing_nids.add(json.loads(line)["novel_id"])
                except (KeyError, json.JSONDecodeError):
                    pass

    total_inserted = 0
    novels_queried = 0
    http_errors = 0
    rate_limited = False

    with httpx.Client(timeout=20.0, follow_redirects=True, headers=HEADERS) as client, cache_path.open(
        "a", encoding="utf-8"
    ) as cf:
        for entry in entries:
            if rate_limited:
                break
            nid = entry["novel_id"]
            title = entry["title"]
            if nid in existing_nids or len(title) < 4:
                continue

            novels_queried += 1
            per_sub = max(5, comments_per_novel // len(target_subs))
            batch = []
            seen_ids: set[str] = set()

            for sub in target_subs:
                params = {"subreddit": sub, "q": f'"{title}"', "size": min(100, per_sub)}
                try:
                    resp = client.get(PULLPUSH_COMMENT_API, params=params)
                    if resp.status_code == 429:
                        http_errors += 1
                        rate_limited = True
                        break
                    if resp.status_code != 200:
                        http_errors += 1
                        time.sleep(delay_seconds)
                        continue
                    items = resp.json().get("data", [])
                except (httpx.HTTPError, ValueError):
                    http_errors += 1
                    time.sleep(delay_seconds)
                    continue

                for item in items:
                    cid = f"pp-{item.get('id')}"
                    if cid in seen_ids:
                        continue
                    body = (item.get("body") or "").strip()
                    if len(body) < 25 or body in ("[deleted]", "[removed]"):
                        continue
                    seen_ids.add(cid)
                    rec = {
                        "comment_id": cid,
                        "novel_id": nid,
                        "source": f"reddit:{sub}",
                        "chapter_number": None,
                        "author_handle": item.get("author"),  # hashed on ingest, never cached
                        "upvotes": int(item.get("score") or 0),
                        "body": body,
                    }
                    batch.append(rec)
                    safe_cache = {k: v for k, v in rec.items() if k != "author_handle"}
                    cf.write(json.dumps(safe_cache, ensure_ascii=False) + "\n")
                cf.flush()

                time.sleep(delay_seconds)

            if batch:
                total_inserted += warehouse.insert_comments(batch)

    # Always ensure all cached comments (including prior runs) are loaded into DuckDB
    if cache_path.exists():
        cached = [json.loads(l) for l in cache_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        warehouse.insert_comments(cached)
        total_inserted = len(warehouse.list_comments())

    return {
        "novels_queried": novels_queried,
        "comments_inserted": total_inserted,
        "http_errors": http_errors,
    }

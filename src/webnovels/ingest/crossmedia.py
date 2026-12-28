"""Cross-media adaptation harvester (AniList GraphQL API — official, public, zero API keys).

Enriches Wuxiaworld novels via their webcomic (manhwa/manhua) & light-novel entries on AniList:
1. Completion status (`FINISHED`, `RELEASING`, `HIATUS`, `CANCELLED`), start/end dates, popularity.
2. Structured community recommendations (`recommendations.nodes`) with upvote ratings —
   a direct quantitative proxy for audience migration / cannibalization when a work stalls.
3. Public user reviews (anonymized on ingest per AoIR 3.0 — no usernames stored).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import httpx

from webnovels.db.schema import Warehouse, slugify_id


ANILIST_URL = "https://graphql.anilist.co"
MANGAUPDATES_SEARCH_URL = "https://api.mangaupdates.com/v1/series/search"
MANGAUPDATES_DETAIL_URL = "https://api.mangaupdates.com/v1/series"

ANILIST_QUERY = """
query ($search: String) {
  Media(search: $search, type: MANGA) {
    id
    siteUrl
    format
    status
    popularity
    favourites
    averageScore
    startDate { year month day }
    endDate { year month day }
    title { romaji english native }
    recommendations(perPage: 8, sort: RATING_DESC) {
      nodes {
        rating
        mediaRecommendation {
          id
          status
          popularity
          startDate { year }
          title { romaji english }
          siteUrl
        }
      }
    }
    reviews(perPage: 5, sort: RATING_DESC) {
      nodes {
        id
        rating
        summary
        body
      }
    }
  }
}
"""


def fetch_anilist_crossmedia(
    titles: list[tuple[str, str]],
    cache_path: Path,
    delay_seconds: float = 0.75,
) -> list[dict[str, Any]]:
    """Query AniList GraphQL politely for a list of (novel_id, search_title) pairs."""
    cache_path = Path(cache_path)
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    cached_by_nid: dict[str, dict[str, Any]] = {}
    if cache_path.exists():
        for line in cache_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                cached_by_nid[rec["novel_id"]] = rec

    results: list[dict[str, Any]] = []
    with httpx.Client(timeout=20.0) as client, cache_path.open("a", encoding="utf-8") as cf:
        for nid, title in titles:
            if nid in cached_by_nid:
                results.append(cached_by_nid[nid])
                continue
            try:
                resp = client.post(ANILIST_URL, json={"query": ANILIST_QUERY, "variables": {"search": title}})
                if resp.status_code == 429:
                    break
                if resp.status_code != 200:
                    time.sleep(delay_seconds)
                    continue
                media = (resp.json().get("data") or {}).get("Media")
                if not media:
                    time.sleep(delay_seconds)
                    continue
                rec = {
                    "novel_id": nid,
                    "query_title": title,
                    "anilist_id": media["id"],
                    "matched_title": media["title"].get("english") or media["title"].get("romaji"),
                    "format": media.get("format"),
                    "status": media.get("status"),
                    "popularity": media.get("popularity") or 0,
                    "favourites": media.get("favourites") or 0,
                    "average_score": media.get("averageScore"),
                    "start_year": (media.get("startDate") or {}).get("year"),
                    "end_year": (media.get("endDate") or {}).get("year"),
                    "site_url": media.get("siteUrl"),
                    "recommendations": [
                        {
                            "rating": n.get("rating") or 0,
                            "title": n["mediaRecommendation"]["title"].get("english")
                            or n["mediaRecommendation"]["title"].get("romaji"),
                            "status": n["mediaRecommendation"].get("status"),
                            "popularity": n["mediaRecommendation"].get("popularity") or 0,
                            "start_year": (n["mediaRecommendation"].get("startDate") or {}).get("year"),
                            "site_url": n["mediaRecommendation"].get("siteUrl"),
                        }
                        for n in (media.get("recommendations") or {}).get("nodes", [])
                        if n.get("mediaRecommendation") and (n.get("rating") or 0) > 0
                    ],
                    "reviews": [
                        {
                            "review_id": f"al-rev-{r['id']}",
                            "rating": r.get("rating") or 0,
                            "summary": r.get("summary") or "",
                            "body": (r.get("body") or "")[:2000],
                        }
                        for r in (media.get("reviews") or {}).get("nodes", [])
                        if r.get("body")
                    ],
                }
                cf.write(json.dumps(rec, ensure_ascii=False) + "\n")
                cf.flush()
                results.append(rec)
            except (httpx.HTTPError, ValueError):
                pass
            time.sleep(delay_seconds)

    return results


def detect_cannibalization_candidates(anilist_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Identify unfinished/stalled/hiatus/cancelled works and rank successors that captured their audience.

    A cannibalization candidate occurs when:
    - Origin work A is NOT finished (`HIATUS`, `CANCELLED`, or long-running `RELEASING` stalled work), AND
    - Recommended successor B debuted at or after A's start year (or holds higher/comparable popularity)
      with positive community recommendation upvotes migrating readers from A -> B.
    """
    candidates: list[dict[str, Any]] = []
    for rec in anilist_records:
        status = (rec.get("status") or "").upper()
        is_unfinished = status in ("HIATUS", "CANCELLED", "RELEASING")
        if not is_unfinished:
            continue
        origin_pop = max(1, int(rec.get("popularity") or 1))
        origin_yr = rec.get("start_year") or 0

        successors = []
        for target in rec.get("recommendations") or []:
            t_yr = target.get("start_year") or 0
            t_pop = int(target.get("popularity") or 0)
            rec_votes = int(target.get("rating") or 0)
            if rec_votes <= 0:
                continue
            # Flag as successor / cannibalizer if debuted after/near origin OR captured large audience
            if (origin_yr and t_yr and t_yr >= origin_yr) or t_pop >= origin_pop * 0.5:
                capture_ratio = round(t_pop / origin_pop, 2)
                successors.append(
                    {
                        "successor_title": target["title"],
                        "successor_status": target.get("status"),
                        "successor_start_year": t_yr or None,
                        "recommendation_votes": rec_votes,
                        "successor_popularity": t_pop,
                        "audience_capture_ratio": capture_ratio,
                        "site_url": target.get("site_url"),
                    }
                )
        if successors:
            successors.sort(key=lambda x: (-x["recommendation_votes"], -x["audience_capture_ratio"]))
            candidates.append(
                {
                    "novel_id": rec["novel_id"],
                    "origin_title": rec["matched_title"] or rec["query_title"],
                    "origin_status": status,
                    "origin_start_year": origin_yr or None,
                    "origin_popularity": origin_pop,
                    "origin_url": rec.get("site_url"),
                    "top_cannibalizers": successors[:5],
                }
            )
    candidates.sort(key=lambda x: (0 if x["origin_status"] in ("HIATUS", "CANCELLED") else 1, -x["origin_popularity"]))
    return candidates


def ingest_anilist_reviews_to_warehouse(warehouse: Warehouse, anilist_records: list[dict[str, Any]]) -> int:
    """Ingest anonymized AniList cross-media reviews into DuckDB comments table and update status."""
    comments = []
    for rec in anilist_records:
        nid = rec["novel_id"]
        if rec.get("status"):
            warehouse.conn.execute("UPDATE novels SET status = ? WHERE novel_id = ?", [rec["status"], nid])
        for rev in rec.get("reviews") or []:
            comments.append(
                {
                    "comment_id": rev["review_id"],
                    "novel_id": nid,
                    "source": "anilist_webcomic_review",
                    "chapter_number": None,
                    "author_handle": None,  # AoIR 3.0: never fetched or stored
                    "upvotes": int(rev.get("rating") or 0),
                    "body": f"{rev.get('summary', '')}\n{rev.get('body', '')}".strip(),
                }
            )
    return warehouse.insert_comments(comments)


def fetch_mangaupdates_metadata(
    titles: list[tuple[str, str]],
    cache_path: Path,
    delay_seconds: float = 0.6,
) -> list[dict[str, Any]]:
    """Query the official public MangaUpdates REST API v1 for verified years, completion status,
    community-voted trope categories, and weighted recommendations (zero API keys).
    """
    cache_path = Path(cache_path)
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    cached_by_nid: dict[str, dict[str, Any]] = {}
    if cache_path.exists():
        for line in cache_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                cached_by_nid[rec["novel_id"]] = rec

    results: list[dict[str, Any]] = []
    headers = {"User-Agent": "WebnovelsDigitalHumanitiesResearch/0.1 (academic non-commercial)"}

    with httpx.Client(timeout=20.0, headers=headers) as client, cache_path.open("a", encoding="utf-8") as cf:
        for nid, title in titles:
            if nid in cached_by_nid:
                results.append(cached_by_nid[nid])
                continue
            try:
                sresp = client.post(MANGAUPDATES_SEARCH_URL, json={"search": title, "perpage": 3})
                if sresp.status_code == 429:
                    break
                if sresp.status_code != 200:
                    time.sleep(delay_seconds)
                    continue
                hits = sresp.json().get("results") or []
                if not hits:
                    time.sleep(delay_seconds)
                    continue
                # Prefer Novel or Manhwa/Manhua entry with highest relevance
                best = hits[0]["record"]
                for h in hits:
                    if (h.get("record", {}).get("type") or "").lower() == "novel":
                        best = h["record"]
                        break
                sid = best["series_id"]
                dresp = client.get(f"{MANGAUPDATES_DETAIL_URL}/{sid}")
                if dresp.status_code != 200:
                    time.sleep(delay_seconds)
                    continue
                d = dresp.json()
                rec = {
                    "novel_id": nid,
                    "query_title": title,
                    "series_id": sid,
                    "matched_title": d.get("title"),
                    "type": d.get("type"),
                    "year": d.get("year"),
                    "completed": d.get("completed"),
                    "status": d.get("status"),
                    "url": d.get("url"),
                    "genres": [g.get("genre") for g in (d.get("genres") or []) if g.get("genre")],
                    "categories": [
                        {"category": c.get("category"), "votes": int(c.get("votes") or 0)}
                        for c in (d.get("categories") or [])
                        if c.get("category")
                    ],
                    "recommendations": [
                        {"title": r.get("series_name"), "weight": int(r.get("weight") or 0)}
                        for r in (d.get("recommendations") or [])
                        if r.get("series_name")
                    ],
                }
                cf.write(json.dumps(rec, ensure_ascii=False) + "\n")
                cf.flush()
                results.append(rec)
            except (httpx.HTTPError, ValueError):
                pass
            time.sleep(delay_seconds)

    return results

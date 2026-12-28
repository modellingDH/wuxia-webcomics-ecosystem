"""TV Tropes structural blueprint ingestor.

Parses TV Tropes wiki pages (or offline HTML snapshots) to capture canonical trope
definitions and use their level of detail (laconic, definition, mechanics, sub-tropes,
examples) as the blueprint for inductively codifying new webnovel tropes.
"""

from __future__ import annotations

import hashlib
import re
import time
from pathlib import Path
from typing import Any

import httpx
from bs4 import BeautifulSoup

from webnovels.db.schema import Warehouse, slugify_id


DEFAULT_SEED_SLUGS = [
    "Cultivation",
    "Wuxia",
    "Xianxia",
    "LitRPG",
    "PeggySue",
    "TrappedInAnotherWorld",
    "GameSystem",
    "MysteriousPast",
    "TrainingFromHell",
    "PowerLevels",
]


class TVTropesIngestor:
    """Polite, cached TV Tropes page parser & warehouse importer."""

    BASE_URL = "https://tvtropes.org/pmwiki/pmwiki.php/Main"

    def __init__(self, cache_dir: Path, delay_seconds: float = 2.0) -> None:
        self.cache_dir = Path(cache_dir) / "tvtropes"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.delay_seconds = delay_seconds
        self._last_ts = 0.0

    def fetch_page(self, slug: str, force: bool = False) -> str | None:
        url = f"{self.BASE_URL}/{slug}"
        cpath = self.cache_dir / f"{slugify_id(slug)}.html"
        if cpath.exists() and not force:
            return cpath.read_text(encoding="utf-8")

        elapsed = time.monotonic() - self._last_ts
        if elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)

        headers = {"User-Agent": "WebnovelsDigitalHumanitiesResearch/0.1 (academic non-commercial)"}
        try:
            with httpx.Client(timeout=20.0, follow_redirects=True, headers=headers) as client:
                resp = client.get(url)
            self._last_ts = time.monotonic()
            if resp.status_code in (403, 404, 429, 503):
                return None
            resp.raise_for_status()
            cpath.write_text(resp.text, encoding="utf-8")
            return resp.text
        except httpx.HTTPError:
            return None

    @staticmethod
    def parse_trope_html(html: str, slug: str) -> dict[str, Any]:
        """Extract a structured TV Tropes blueprint record from a TV Tropes Main/ HTML page."""
        soup = BeautifulSoup(html, "lxml")
        h1 = soup.find("h1")
        canonical_name = h1.get_text(" ", strip=True) if h1 else re.sub(r"(?<!^)(?=[A-Z])", " ", slug)
        canonical_name = re.sub(r"^Main\s*/\s*", "", canonical_name).strip()

        article = soup.find("div", id="main-article") or soup.find("article") or soup.body
        paragraphs = []
        related_tropes: list[str] = []
        examples: list[dict[str, str]] = []

        if article:
            for p in article.find_all("p", recursive=False)[:6]:
                txt = p.get_text(" ", strip=True)
                if len(txt) >= 25:
                    paragraphs.append(txt)
            if not paragraphs:
                for p in article.find_all("p")[:5]:
                    txt = p.get_text(" ", strip=True)
                    if len(txt) >= 25:
                        paragraphs.append(txt)

            for a in article.select("a[href*='/pmwiki/pmwiki.php/Main/']"):
                name = a.get_text(" ", strip=True)
                if name and name != canonical_name and len(name) <= 60:
                    related_tropes.append(name)

            for li in article.select("ul li")[:10]:
                txt = li.get_text(" ", strip=True)
                if ":" in txt and len(txt) >= 30:
                    work, desc = txt.split(":", 1)
                    examples.append({"work": work.strip()[:80], "how_used": desc.strip()[:280]})

        definition = "\n\n".join(paragraphs) if paragraphs else f"TV Tropes blueprint entry for {canonical_name}."
        laconic = paragraphs[0].split(".")[0].strip() + "." if paragraphs else canonical_name

        return {
            "trope_id": f"tvt-{slugify_id(slug)}",
            "canonical_name": canonical_name,
            "source": "tvtropes",
            "laconic": laconic,
            "definition": definition,
            "mechanical_rules": [],
            "parent_tropes": sorted(set(related_tropes))[:10],
            "diagnostic_cues": [canonical_name.lower()],
            "examples": examples,
        }

    def ingest_slugs(self, warehouse: Warehouse, slugs: list[str] | None = None) -> dict[str, int]:
        targets = slugs or DEFAULT_SEED_SLUGS
        ok = 0
        unavailable = 0
        for slug in targets:
            html = self.fetch_page(slug)
            if not html:
                unavailable += 1
                continue
            trope = self.parse_trope_html(html, slug)
            warehouse.upsert_trope(trope)
            ok += 1
        return {"ingested": ok, "unavailable": unavailable}

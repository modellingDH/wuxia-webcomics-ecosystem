"""Operationalizing Size, World-Ontology Depth, and Narrative Traversal Diversity.

Treats an agonistic collective-work cluster as multiple competing narrative traversals
through a shared, tacitly evolving world-state:
- Aggregate Scale: total words, chapters, distinct authors, active timespan.
- World-Ontology Depth: union size of mechanics/tropes, shared substrate ratio
  (mechanics present in >= 2 works / total cluster mechanics).
- Narrative Traversal Divergence: pairwise cosine distance between novels' normalized
  chapter-trajectory embeddings across narrative time t in [0, 1].
"""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_distances

from webnovels.db.schema import Warehouse


def analyze_cluster_traversals(
    warehouse: Warehouse,
    cluster_novel_ids: list[str],
    mechanic_lexicon: dict[str, list[str]] | None = None,
    n_time_bins: int = 5,
) -> dict[str, Any]:
    """Compute aggregate scale, shared world-ontology depth, and narrative traversal divergence."""
    novel_map = {n["novel_id"]: n for n in warehouse.list_novels()}
    members = [novel_map[nid] for nid in cluster_novel_ids if nid in novel_map]

    total_words = 0
    total_chapters = 0
    authors: set[str] = set()
    years: list[int] = []
    novel_fulltexts: dict[str, str] = {}
    novel_bin_texts: dict[str, list[str]] = {}

    for m in members:
        nid = m["novel_id"]
        if m.get("author"):
            authors.add(str(m["author"]).strip())
        if m.get("original_publication_date"):
            years.append(m["original_publication_date"].year)

        chapters = warehouse.iter_chapters(nid)
        if chapters:
            ch_words = sum(int(c.get("word_count") or len(c["text"].split())) for c in chapters)
            total_words += ch_words
            total_chapters += len(chapters)
            novel_fulltexts[nid] = "\n\n".join(c["text"] for c in chapters)
            novel_bin_texts[nid] = _bin_chapters(chapters, n_time_bins)
        else:
            total_words += int(m.get("word_count") or 0)
            total_chapters += int(m.get("chapter_count") or 0)

    # Ontology depth: how many mechanics are shared substrate vs. novel-specific
    mechanic_presence: dict[str, set[str]] = {}
    if mechanic_lexicon and novel_fulltexts:
        for mech, variants in mechanic_lexicon.items():
            mech_set: set[str] = set()
            lower_vars = [v.lower() for v in variants if v.strip()]
            for nid, txt in novel_fulltexts.items():
                tl = txt.lower()
                if any(v in tl for v in lower_vars):
                    mech_set.add(nid)
            if mech_set:
                mechanic_presence[mech] = mech_set

    total_active_mechanics = len(mechanic_presence)
    shared_substrate_mechanics = sum(1 for s in mechanic_presence.values() if len(s) >= 2)
    substrate_ratio = (
        round(shared_substrate_mechanics / total_active_mechanics, 3) if total_active_mechanics > 0 else 0.0
    )

    # Narrative traversal divergence across normalized narrative time bins
    traversal_divergence = _compute_traversal_divergence(novel_bin_texts, n_time_bins)

    return {
        "novel_count": len(members),
        "distinct_authors": len(authors),
        "timespan_years": (max(years) - min(years)) if len(years) >= 2 else 0,
        "earliest_original_year": min(years) if years else None,
        "latest_original_year": max(years) if years else None,
        "total_chapters": total_chapters,
        "total_words": total_words,
        "active_mechanics_union": total_active_mechanics,
        "shared_substrate_mechanics": shared_substrate_mechanics,
        "shared_substrate_ratio": substrate_ratio,
        "mean_traversal_divergence": traversal_divergence,
    }


def _bin_chapters(chapters: list[dict[str, Any]], n_bins: int) -> list[str]:
    """Partition a novel's chapters into n_bins normalized narrative-time segments."""
    if not chapters:
        return [""] * n_bins
    bins: list[list[str]] = [[] for _ in range(n_bins)]
    total = len(chapters)
    for idx, ch in enumerate(chapters):
        b = min(n_bins - 1, int(idx * n_bins / total))
        bins[b].append(ch.get("text") or "")
    return ["\n".join(part) for part in bins]


def _compute_traversal_divergence(novel_bin_texts: dict[str, list[str]], n_bins: int) -> float | None:
    """Measure average pairwise narrative-trajectory cosine distance across novels in a cluster."""
    nids = list(novel_bin_texts.keys())
    if len(nids) < 2:
        return None
    flat_docs = [doc for nid in nids for doc in novel_bin_texts[nid]]
    if not any(d.strip() for d in flat_docs):
        return None
    vec = TfidfVectorizer(stop_words="english", max_features=3000)
    try:
        mat = vec.fit_transform(flat_docs)
    except ValueError:
        return None

    # Reshape into (n_novels, n_bins, n_features) by computing per-bin pairwise cosine distances
    bin_divergences = []
    for b in range(n_bins):
        rows = [i * n_bins + b for i in range(len(nids))]
        sub = mat[rows]
        if sub.nnz == 0:
            continue
        dists = cosine_distances(sub)
        tri = dists[np.triu_indices(len(nids), k=1)]
        if len(tri) > 0:
            bin_divergences.append(float(tri.mean()))
    return round(float(np.mean(bin_divergences)), 4) if bin_divergences else None

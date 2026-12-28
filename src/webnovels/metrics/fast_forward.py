"""Operationalizing 'Worldbuilding Fast-Forwarding' (Exposition Compression).

Tests the core hypothesis: as an agonistic collective work matures over original-language
publication time, later novels introduce shared world mechanics earlier and with
significantly less definitional/expository prose because readers are already literate
in the shared substrate.

Includes a same-era non-cluster control baseline to separate cluster-specific reader
literacy from platform-wide pacing shifts.
"""

from __future__ import annotations

import re
import zlib
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

import numpy as np
from scipy import stats
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_distances

from webnovels.db.schema import Warehouse


# Linguistic markers of explicit worldbuilding exposition / glossing
_DEFINITIONAL_PATTERNS = [
    re.compile(r"\b(?:is|are|was|were)\s+(?:a|an|the)\s+(?:type|kind|form|stage|realm|tier|system|energy|organ|place|artifact|rank|ability|technique)\b", re.IGNORECASE),
    re.compile(r"\b(?:known\s+as|referred\s+to\s+as|called|termed|defined\s+as|means\s+that|consists?\s+of|divided\s+into|classified\s+into|comprises?)\b", re.IGNORECASE),
    re.compile(r"\b(?:in\s+this\s+world|according\s+to|the\s+rules?\s+of|simply\s+put|in\s+other\s+words|that\s+is\s+to\s+say|for\s+example)\b", re.IGNORECASE),
    re.compile(r"\([^)]{12,120}\)"),  # parenthetical glosses
]


# Boyd, Blackburn & Pennebaker (2020, Science Advances) Staging vs. Plot Progression lexicons
_STAGING_WORDS = frozenset(
    {
        "a", "an", "the",
        "in", "on", "at", "by", "for", "with", "about", "against", "between",
        "into", "through", "during", "before", "after", "above", "below",
        "to", "from", "up", "down", "of", "over", "under", "within", "across",
        "around", "behind", "beside", "beneath", "beyond", "near", "toward",
    }
)
_PLOT_PROGRESSION_WORDS = frozenset(
    {
        "i", "me", "my", "you", "your", "he", "him", "his", "she", "her", "we", "us", "they", "them", "their",
        "was", "were", "had", "did", "would", "could", "should", "will", "can", "must",
        "then", "now", "suddenly", "immediately", "quickly", "again", "still", "already", "just",
    }
)


def compute_narrative_density(chapters: list[dict[str, Any]], mattr_window: int = 200) -> dict[str, float]:
    """Scale-invariant narrative & idea density metrics (guards against serialized word-count padding).

    - `mattr`: Moving-Average Type-Token Ratio (length-invariant lexical richness).
    - `info_density`: zlib compressed_bytes / raw_bytes (higher = less repetitive/padded prose).
    - `chapter_progression`: mean TF-IDF cosine distance between consecutive chapters (state-change rate).
    """
    texts = [(c.get("text") or "").strip() for c in chapters if (c.get("text") or "").strip()]
    if not texts:
        return {"mattr": 0.0, "info_density": 0.0, "chapter_progression": 0.0}

    joined = "\n\n".join(texts)
    tokens = re.findall(r"[a-z]+", joined.lower())
    if len(tokens) <= mattr_window:
        mattr = (len(set(tokens)) / len(tokens)) if tokens else 0.0
    else:
        # Sample sliding windows evenly for speed on long chapters
        step = max(1, (len(tokens) - mattr_window) // 60)
        ratios = [
            len(set(tokens[i : i + mattr_window])) / mattr_window
            for i in range(0, len(tokens) - mattr_window + 1, step)
        ]
        mattr = float(np.mean(ratios))

    raw_bytes = joined.encode("utf-8")
    comp_bytes = zlib.compress(raw_bytes, level=6)
    info_density = len(comp_bytes) / len(raw_bytes) if raw_bytes else 0.0

    progression = 0.0
    if len(texts) >= 2:
        try:
            mat = TfidfVectorizer(stop_words="english", max_features=2000).fit_transform(texts)
            dists = [float(cosine_distances(mat[i], mat[i + 1])[0, 0]) for i in range(len(texts) - 1)]
            progression = float(np.mean(dists))
        except ValueError:
            progression = 0.0

    return {
        "mattr": round(mattr, 4),
        "info_density": round(info_density, 4),
        "chapter_progression": round(progression, 4),
    }


def compute_staging_score(chapters: list[dict[str, Any]], max_chapters: int = 5) -> dict[str, float]:
    """Compute Boyd et al. (2020) Staging vs. Plot Progression metrics on opening chapters.

    Higher `staging_ratio` indicates traditional world-setting / scene-staging exposition
    (articles + prepositions); lower `staging_ratio` indicates compressed staging and
    immediate plot progression (pronouns, auxiliaries, temporal adverbs).
    """
    text = " ".join((c.get("text") or "") for c in chapters[:max_chapters])
    tokens = re.findall(r"[a-z]+", text.lower())
    if not tokens:
        return {"staging_rate": 0.0, "plot_progression_rate": 0.0, "staging_ratio": 0.0}
    n = len(tokens)
    staging = sum(1 for t in tokens if t in _STAGING_WORDS)
    progression = sum(1 for t in tokens if t in _PLOT_PROGRESSION_WORDS)
    denom = staging + progression
    return {
        "staging_rate": round(staging / n, 4),
        "plot_progression_rate": round(progression / n, 4),
        "staging_ratio": round(staging / denom, 4) if denom > 0 else 0.0,
    }


@dataclass(slots=True)
class MechanicExpositionObservation:
    novel_id: str
    canonical_title: str
    original_year: int | None
    mechanic_name: str
    first_chapter: int
    first_word_offset: int
    exposition_word_count: int
    gloss_density: float
    total_mentions: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def measure_novel_mechanic_exposition(
    novel_id: str,
    canonical_title: str,
    original_pub_date: date | None,
    chapters: list[dict[str, Any]],
    mechanic_name: str,
    surface_variants: list[str],
    window_words: int = 120,
    first_k_mentions: int = 3,
) -> MechanicExpositionObservation | None:
    """Measure first-mention latency and gloss/exposition density for a mechanic (with TL variants)."""
    if not chapters or not surface_variants:
        return None

    pattern = re.compile(
        r"\b(?:" + "|".join(re.escape(v) for v in surface_variants if v.strip()) + r")\b",
        re.IGNORECASE,
    )

    first_chapter: int | None = None
    first_word_offset: int | None = None
    running_words = 0
    total_mentions = 0
    exposition_windows: list[str] = []

    for ch in chapters:
        text = ch.get("text") or ""
        words = text.split()
        ch_num = int(ch.get("chapter_number") or 1)

        for m in pattern.finditer(text):
            total_mentions += 1
            char_idx = m.start()
            words_before = len(text[:char_idx].split())
            if first_chapter is None:
                first_chapter = ch_num
                first_word_offset = running_words + words_before

            if len(exposition_windows) < first_k_mentions:
                lo = max(0, words_before - window_words // 3)
                hi = min(len(words), words_before + window_words)
                exposition_windows.append(" ".join(words[lo:hi]))

        running_words += len(words)

    if first_chapter is None or first_word_offset is None:
        return None

    # Score gloss/exposition density across the first-k occurrence windows
    gloss_hits = 0
    exposition_sentences = 0
    total_sentences = 0
    exposition_words = 0

    for win in exposition_windows:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", win) if s.strip()]
        total_sentences += len(sentences)
        for sent in sentences:
            is_dialogue = sent.startswith('"') or sent.startswith("“")
            hits = sum(len(p.findall(sent)) for p in _DEFINITIONAL_PATTERNS)
            if hits > 0 and not is_dialogue:
                gloss_hits += hits
                exposition_sentences += 1
                exposition_words += len(sent.split())

    gloss_density = (exposition_sentences / total_sentences) if total_sentences > 0 else 0.0
    # Boost subtly when dense multi-cue definitions appear in a single sentence
    if total_sentences > 0:
        gloss_density = min(1.0, round(0.7 * gloss_density + 0.3 * min(1.0, gloss_hits / (2.0 * total_sentences)), 4))

    return MechanicExpositionObservation(
        novel_id=novel_id,
        canonical_title=canonical_title,
        original_year=original_pub_date.year if original_pub_date else None,
        mechanic_name=mechanic_name,
        first_chapter=first_chapter,
        first_word_offset=first_word_offset,
        exposition_word_count=exposition_words,
        gloss_density=gloss_density,
        total_mentions=total_mentions,
    )


def analyze_cluster_fast_forwarding(
    warehouse: Warehouse,
    cluster_novel_ids: list[str],
    mechanic_lexicon: dict[str, list[str]],
    control_novel_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Compute fast-forwarding slopes across a cluster and compare against a same-era control baseline."""
    novel_map = {n["novel_id"]: n for n in warehouse.list_novels()}

    def _collect(nids: list[str]) -> list[MechanicExpositionObservation]:
        obs: list[MechanicExpositionObservation] = []
        for nid in nids:
            novel = novel_map.get(nid)
            if not novel:
                continue
            chapters = warehouse.iter_chapters(nid)
            if not chapters:
                continue
            for mech_name, variants in mechanic_lexicon.items():
                res = measure_novel_mechanic_exposition(
                    novel_id=nid,
                    canonical_title=novel["canonical_title"],
                    original_pub_date=novel.get("original_publication_date"),
                    chapters=chapters,
                    mechanic_name=mech_name,
                    surface_variants=variants,
                )
                if res is not None:
                    obs.append(res)
        return obs

    cluster_obs = _collect(cluster_novel_ids)
    control_obs = _collect(control_novel_ids or [])

    return {
        "cluster_observations": [o.to_dict() for o in cluster_obs],
        "control_observations": [o.to_dict() for o in control_obs],
        "cluster_trend": _compute_temporal_trend(cluster_obs),
        "control_trend": _compute_temporal_trend(control_obs),
    }


def _compute_temporal_trend(obs: list[MechanicExpositionObservation]) -> dict[str, Any]:
    dated = [o for o in obs if o.original_year is not None]
    if len(dated) < 2:
        return {
            "n_observations": len(dated),
            "gloss_density_slope_per_year": None,
            "first_offset_slope_per_year": None,
            "spearman_r_gloss": None,
            "spearman_p_gloss": None,
        }
    years = np.array([o.original_year for o in dated], dtype=float)
    gloss = np.array([o.gloss_density for o in dated], dtype=float)
    offsets = np.array([o.first_word_offset for o in dated], dtype=float)

    if np.ptp(years) == 0:
        return {
            "n_observations": len(dated),
            "gloss_density_slope_per_year": 0.0,
            "first_offset_slope_per_year": 0.0,
            "spearman_r_gloss": None,
            "spearman_p_gloss": None,
        }

    gloss_slope = float(stats.linregress(years, gloss).slope)
    offset_slope = float(stats.linregress(years, offsets).slope)
    rho, pval = stats.spearmanr(years, gloss)
    return {
        "n_observations": len(dated),
        "gloss_density_slope_per_year": round(gloss_slope, 5),
        "first_offset_slope_per_year": round(offset_slope, 2),
        "spearman_r_gloss": round(float(rho), 4) if not np.isnan(rho) else None,
        "spearman_p_gloss": round(float(pval), 4) if not np.isnan(pval) else None,
    }

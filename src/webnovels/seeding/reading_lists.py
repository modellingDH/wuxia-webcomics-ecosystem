"""Co-readership & reading-list mining for fuzzy cluster candidate support.

Extracts multi-novel co-occurrences from reader comments, tier lists, and recommendation
lists (AoIR 3.0 compliant: outputs only aggregate work-pair statistics, zero user PII).

Computes:
- `co_mentions`: number of distinct lists/comments mentioning both work A and work B.
- `jaccard`: |lists(A) & lists(B)| / |lists(A) | lists(B)|.
- `pmi`: Pointwise Mutual Information log2( P(A,B) / (P(A) * P(B)) ), which down-weights
  globally popular bestsellers and surfaces *specific* shared-literacy niches.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import asdict, dataclass
from itertools import combinations
from typing import Any

from webnovels.db.schema import Warehouse


@dataclass(slots=True)
class CoReadershipPair:
    novel_a: str
    title_a: str
    novel_b: str
    title_b: str
    co_mentions: int
    mentions_a: int
    mentions_b: int
    jaccard: float
    pmi: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def mine_reading_list_cooccurrences(
    warehouse: Warehouse,
    min_co_mentions: int = 2,
    min_title_len: int = 6,
) -> list[CoReadershipPair]:
    """Scan comments/reading lists for multi-work co-occurrences and compute Jaccard + PMI."""
    novels = warehouse.list_novels()
    title_map = {n["novel_id"]: n["canonical_title"] for n in novels}

    # Build strict full-title regexes (skip short ambiguous acronyms like 'OP'/'SSS')
    patterns: list[tuple[str, re.Pattern[str]]] = []
    for n in novels:
        t = n["canonical_title"].strip()
        if len(t) >= min_title_len:
            patterns.append((n["novel_id"], re.compile(rf"\b{re.escape(t)}\b", re.IGNORECASE)))

    comments = warehouse.list_comments()
    doc_mentions: Counter[str] = Counter()
    pair_mentions: Counter[tuple[str, str]] = Counter()
    n_lists = 0

    for c in comments:
        body = c.get("body") or ""
        if len(body) < 30:
            continue
        found = sorted({nid for nid, pat in patterns if pat.search(body)})
        if len(found) < 2:
            continue
        n_lists += 1
        for nid in found:
            doc_mentions[nid] += 1
        for a, b in combinations(found, 2):
            pair_mentions[(a, b)] += 1

    if n_lists == 0:
        return []

    results: list[CoReadershipPair] = []
    for (a, b), co in pair_mentions.items():
        if co < min_co_mentions:
            continue
        ma, mb = doc_mentions[a], doc_mentions[b]
        union = ma + mb - co
        jaccard = co / union if union > 0 else 0.0
        p_ab = co / n_lists
        p_a = ma / n_lists
        p_b = mb / n_lists
        pmi = math.log2(p_ab / (p_a * p_b)) if (p_a > 0 and p_b > 0 and p_ab > 0) else 0.0
        results.append(
            CoReadershipPair(
                novel_a=a,
                title_a=title_map.get(a, a),
                novel_b=b,
                title_b=title_map.get(b, b),
                co_mentions=co,
                mentions_a=ma,
                mentions_b=mb,
                jaccard=round(jaccard, 4),
                pmi=round(pmi, 4),
            )
        )

    results.sort(key=lambda x: (-x.co_mentions, -x.pmi, -x.jaccard))
    return results

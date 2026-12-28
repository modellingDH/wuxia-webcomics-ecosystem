"""Comment-first agonistic lineage seeder.

Treats reader comments as an unvolunteered crowdsourced close-reading proxy:
1. Detects comparative / borrowing linguistic cues.
2. Links candidate mentions to other novels in the catalog via exact + fuzzy title/alias matching.
3. Exports privacy-preserving candidate batches (no commenter handles) for semantic verification.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from rapidfuzz import fuzz

from webnovels.db.schema import Warehouse


AGONISTIC_CUES: list[tuple[str, str]] = [
    (r"\b(?:clone|rip[\s-]?off|copy|copied|copycat|plagiar\w*|stole|stolen|bootleg|discount|knock[\s-]?off)\b", "borrowing"),
    (r"\b(?:same\s+(?:system|setting|world|cultivation|power\s+system|premise|mechanics|realms?))\b", "system_clone"),
    (r"\b(?:just\s+like|reminds?\s+me\s+of|similar\s+to|vibes?\s+of|inspired\s+by|borrows?\s+from|takes?\s+from)\b", "setting_reuse"),
    (r"\b(?:another|yet\s+another)\s+[A-Z][A-Za-z0-9\s]{2,35}", "shared_subgenre"),
]

_COMPILED_CUES = [(re.compile(pat, re.IGNORECASE), rel) for pat, rel in AGONISTIC_CUES]


@dataclass(slots=True)
class CommentCandidate:
    comment_id: str
    commenting_novel_id: str
    commenting_novel_title: str
    matched_novel_id: str
    matched_novel_title: str
    matched_surface: str
    match_score: float
    cue_relation: str
    cue_matched: str
    body_for_internal_coding: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _build_alias_index(novels: list[dict[str, Any]]) -> list[tuple[str, str, str, bool]]:
    """Return list of (surface_form, novel_id, canonical_title, is_short_acronym)."""
    entries: list[tuple[str, str, str, bool]] = []
    for n in novels:
        nid = n["novel_id"]
        title = n["canonical_title"]
        entries.append((title, nid, title, False))
        for alias in n.get("aliases") or []:
            a = alias.strip()
            if len(a) >= 2:
                is_acronym = a.isupper() and len(a) <= 6
                entries.append((a, nid, title, is_acronym))
    # Longer surfaces first to prefer full titles over short acronyms
    entries.sort(key=lambda x: len(x[0]), reverse=True)
    return entries


def mine_comment_candidates(
    warehouse: Warehouse,
    fuzzy_threshold: float = 88.0,
) -> list[CommentCandidate]:
    """Scan all comments in the warehouse for agonistic cross-novel references."""
    novels = warehouse.list_novels()
    novel_map = {n["novel_id"]: n for n in novels}
    alias_index = _build_alias_index(novels)
    comments = warehouse.list_comments()

    candidates: list[CommentCandidate] = []
    seen_pairs: set[tuple[str, str]] = set()

    for c in comments:
        body = c["body"]
        src_nid = c["novel_id"]
        src_title = novel_map.get(src_nid, {}).get("canonical_title", src_nid)

        # Step 1: check for agonistic/comparative cues
        matched_cue = None
        cue_relation = "setting_reuse"
        for pattern, rel in _COMPILED_CUES:
            m = pattern.search(body)
            if m:
                matched_cue = m.group(0)
                cue_relation = rel
                break
        if not matched_cue:
            continue

        # Step 2: link to other novels in catalog (exact word-boundary first, then fuzzy)
        body_lower = body.lower()
        for surface, target_nid, target_title, is_acronym in alias_index:
            if target_nid == src_nid:
                continue
            if (c["comment_id"], target_nid) in seen_pairs:
                continue

            score = 0.0
            if is_acronym:
                if re.search(rf"\b{re.escape(surface)}\b", body):
                    score = 95.0
            else:
                if re.search(rf"\b{re.escape(surface.lower())}\b", body_lower):
                    score = 100.0
                elif len(surface) >= 8:
                    partial = fuzz.partial_ratio(surface.lower(), body_lower)
                    if partial >= fuzzy_threshold:
                        score = float(partial)

            if score >= fuzzy_threshold:
                seen_pairs.add((c["comment_id"], target_nid))
                candidates.append(
                    CommentCandidate(
                        comment_id=c["comment_id"],
                        commenting_novel_id=src_nid,
                        commenting_novel_title=src_title,
                        matched_novel_id=target_nid,
                        matched_novel_title=target_title,
                        matched_surface=surface,
                        match_score=score,
                        cue_relation=cue_relation,
                        cue_matched=matched_cue,
                        body_for_internal_coding=body,
                    )
                )

    return candidates

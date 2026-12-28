"""Empirical serialization-health metrics (pauses, hiatuses, cadence decay, dormancy).

Replaces unreliable platform status flags (`HIATUS` / `DROPPED`) with behavioral metrics
derived directly from chapter release timestamps and post-chapter author/translator notes:
- Baseline cadence (median inter-chapter interval in days)
- Empirical Hiatuses (inter-chapter gaps >= 30 days, or >= max(14d, 7 * median_cadence))
- Cadence Decay Ratio (late-run median interval / early-run median interval -> "slugging down")
- Authorial Dormancy / Long Pause (time since last chapter >= 180 days without formal ending)
- Post-chapter note reason extraction (health/burnout vs. schedule pause vs. translation/portal drop)
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

import numpy as np


_NOTE_HEADER_RE = re.compile(
    r"(?:author'?s?\s*note|a/n|tl\s*note|translator'?s?\s*note|editor'?s?\s*note|p\.?s\.?)\s*[:\-–—]",
    re.IGNORECASE,
)

_REASON_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "health_burnout",
        re.compile(r"\b(?:hospital|sick|illness|wrist|surgery|fever|burnout|exhausted|doctor|recover(?:ing|y)?|health)\b", re.I),
    ),
    (
        "schedule_hiatus",
        re.compile(r"\b(?:hiatus|on\s+break|taking\s+a\s+break|pause|slow(?:ing)?\s+down|no\s+update|irregular\s+update|delayed)\b", re.I),
    ),
    (
        "translation_portal_issue",
        re.compile(r"\b(?:translator|tl\s+note|dropped\s+by|licensed|new\s+translator|site\s+migration|unedited)\b", re.I),
    ),
]


@dataclass(slots=True)
class SerializationHealthMetrics:
    novel_id: str
    n_dated_chapters: int
    baseline_cadence_days: float | None
    cadence_decay_ratio: float | None
    micro_pause_count: int
    major_hiatus_count: int
    max_gap_days: float | None
    days_since_last_chapter: float | None
    empirical_state: str  # active | slowing_down | major_hiatus_history | dormant_long_pause | completed | insufficient_timestamps

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compute_serialization_health(
    novel_id: str,
    chapter_timestamps: list[datetime],
    is_formally_completed: bool = False,
    reference_now: datetime | None = None,
) -> SerializationHealthMetrics:
    """Compute empirical hiatus, slowdown, and dormancy metrics from chapter release timestamps."""
    now = reference_now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    ts = sorted(t if t.tzinfo else t.replace(tzinfo=timezone.utc) for t in chapter_timestamps)
    if len(ts) < 2:
        return SerializationHealthMetrics(
            novel_id=novel_id,
            n_dated_chapters=len(ts),
            baseline_cadence_days=None,
            cadence_decay_ratio=None,
            micro_pause_count=0,
            major_hiatus_count=0,
            max_gap_days=None,
            days_since_last_chapter=round((now - ts[-1]).total_seconds() / 86400.0, 1) if ts else None,
            empirical_state="completed" if is_formally_completed else "insufficient_timestamps",
        )

    gaps_days = np.array([(ts[i + 1] - ts[i]).total_seconds() / 86400.0 for i in range(len(ts) - 1)], dtype=float)
    baseline = float(np.median(gaps_days))
    micro_thresh = max(14.0, 7.0 * max(0.5, baseline))
    micro_pauses = int(np.sum((gaps_days >= micro_thresh) & (gaps_days < 30.0)))
    major_hiatuses = int(np.sum(gaps_days >= 30.0))
    max_gap = float(np.max(gaps_days))
    days_since_last = (now - ts[-1]).total_seconds() / 86400.0

    # Cadence decay: late quartile median gap / early quartile median gap
    decay: float | None = None
    if len(gaps_days) >= 8:
        q = max(2, len(gaps_days) // 4)
        early_med = max(0.1, float(np.median(gaps_days[:q])))
        late_med = float(np.median(gaps_days[-q:]))
        decay = round(late_med / early_med, 2)

    if is_formally_completed:
        state = "completed"
    elif days_since_last >= 180.0:
        state = "dormant_long_pause"
    elif decay is not None and decay >= 3.0:
        state = "slowing_down"
    elif major_hiatuses > 0:
        state = "active_with_hiatus_history"
    else:
        state = "active"

    return SerializationHealthMetrics(
        novel_id=novel_id,
        n_dated_chapters=len(ts),
        baseline_cadence_days=round(baseline, 2),
        cadence_decay_ratio=decay,
        micro_pause_count=micro_pauses,
        major_hiatus_count=major_hiatuses,
        max_gap_days=round(max_gap, 1),
        days_since_last_chapter=round(days_since_last, 1),
        empirical_state=state,
    )


def extract_post_chapter_pause_notes(chapters: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Scan chapter tails (last 20% of text) for author/translator notes mentioning pauses or issues."""
    findings: list[dict[str, Any]] = []
    for ch in chapters:
        text = (ch.get("text") or "").strip()
        if not text:
            continue
        tail = text[int(len(text) * 0.78) :]
        has_note_header = bool(_NOTE_HEADER_RE.search(tail))
        matched_reasons = [name for name, pat in _REASON_PATTERNS if pat.search(tail)]
        if has_note_header or (len(matched_reasons) >= 1 and ("schedule_hiatus" in matched_reasons or "translation_portal_issue" in matched_reasons)):
            findings.append(
                {
                    "chapter_number": ch.get("chapter_number"),
                    "has_explicit_note_header": has_note_header,
                    "reasons": matched_reasons or ["general_author_or_tl_note"],
                }
            )
    return findings

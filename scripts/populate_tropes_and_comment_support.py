"""Populate DuckDB `tropes` and `novel_tropes` tables across all 255 Wuxiaworld works
with 3-channel triangulation: Opening Full Text + Synopsis/MU Tags + Reader Comment Support.

Also surfaces emergent reader-coined trope candidates from AoIR-anonymized comments
(zero commenter handles, zero verbatim user quotes).
"""

from __future__ import annotations

import json
import re
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from webnovels.config import ProjectPaths
from webnovels.db.schema import Warehouse
from webnovels.tropes.extractor import CANONICAL_4TIER_TROPES, mine_comment_trope_candidates

_GLOSS_RE = re.compile(
    r"\b(is a|means|refers to|known as|called|consists of|divided into|represents|essentially|basically|in other words)\b",
    re.IGNORECASE,
)


def _find_first_mention(chapters: list[dict[str, Any]], cues: list[str]) -> dict[str, Any] | None:
    """Locate first chapter, word offset, and local gloss density for any cue in opening chapters."""
    cum_words = 0
    low_cues = [c.lower() for c in cues]
    for ch in chapters:
        text = ch.get("text") or ""
        low = text.lower()
        earliest_pos = None
        for cue in low_cues:
            pos = low.find(cue)
            if pos != -1 and (earliest_pos is None or pos < earliest_pos):
                earliest_pos = pos
        if earliest_pos is not None:
            prefix_words = len(low[:earliest_pos].split())
            window = text[max(0, earliest_pos - 200) : min(len(text), earliest_pos + 600)]
            win_words = max(len(window.split()), 1)
            gloss_hits = len(_GLOSS_RE.findall(window))
            return {
                "first_chapter": int(ch.get("chapter_number") or 1),
                "first_word_offset": int(cum_words + prefix_words),
                "exposition_word_count": int(win_words),
                "gloss_density": round(gloss_hits / win_words, 5),
            }
        cum_words += int(ch.get("word_count") or len(text.split()))
    return None


def main() -> None:
    paths = ProjectPaths()
    db_path = paths.data_dir / "wuxiaworld_top100.duckdb"
    out_path = paths.data_dir / "wuxiaworld_full_analysis" / "trope_comment_support.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with Warehouse(db_path, paths.chapters_dir) as wh:
        print(f"1/3 Persisting {len(CANONICAL_4TIER_TROPES)} 4-tier tropes into DuckDB `tropes` table...")
        wh.conn.execute("DELETE FROM tropes")
        wh.conn.execute("DELETE FROM novel_tropes")

        for t in CANONICAL_4TIER_TROPES:
            meta_rules = {
                "trope_tier": t["trope_tier"],
                "analytical_role": t["analytical_role"],
                "rules": t["mechanical_rules"],
                "mu_categories": t.get("mu_categories", []),
            }
            wh.conn.execute(
                """
                INSERT INTO tropes (
                    trope_id, canonical_name, source, laconic, definition,
                    mechanical_rules_json, parent_tropes, diagnostic_cues, examples_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    t["trope_id"],
                    t["canonical_name"],
                    t["source"],
                    t["laconic"],
                    t["definition"],
                    json.dumps(meta_rules, ensure_ascii=False),
                    t.get("parent_tropes", []),
                    t.get("diagnostic_cues", []),
                    json.dumps([], ensure_ascii=False),
                ],
            )

        print("2/3 Mining AoIR-anonymized reader comments for trope corroboration & emergent candidates...")
        comment_audit = mine_comment_trope_candidates(wh, CANONICAL_4TIER_TROPES)
        comment_hits_map: dict[str, int] = comment_audit["novel_trope_comment_hits"]

        print("3/3 Populating `novel_tropes` across all 255 Wuxiaworld works (3-channel triangulation)...")
        novels = wh.list_novels()
        trope_stats: dict[str, dict[str, Any]] = {
            t["trope_id"]: {
                "trope_id": t["trope_id"],
                "canonical_name": t["canonical_name"],
                "trope_tier": t["trope_tier"],
                "analytical_role": t["analytical_role"],
                "works_total": 0,
                "works_text": 0,
                "works_tags_synopsis": 0,
                "works_comment_corroborated": 0,
                "works_multi_channel": 0,
                "comment_mentions": 0,
                "first_offsets": [],
                "sample_works": [],
            }
            for t in CANONICAL_4TIER_TROPES
        }
        # Merge corpus-wide comment mention counts
        for ct in comment_audit["corroborated_tropes"]:
            trope_stats[ct["trope_id"]]["comment_mentions"] = ct["comment_mentions"]

        total_links = 0
        channel_counts: Counter[str] = Counter()

        for n in novels:
            nid = n["novel_id"]
            title = n["canonical_title"]
            synopsis_low = (n.get("synopsis") or "").lower()
            tags_low = {str(tg).lower() for tg in (n.get("tags") or [])}
            chapters = list(wh.iter_chapters(nid))

            for t in CANONICAL_4TIER_TROPES:
                tid = t["trope_id"]
                cues = t["diagnostic_cues"]
                mu_cats = {c.lower() for c in t.get("mu_categories", [])}

                text_hit = _find_first_mention(chapters, cues) if chapters else None
                tag_hit = bool(tags_low & mu_cats) or any(c.lower() in synopsis_low for c in cues)
                comm_cnt = comment_hits_map.get(f"{nid}::{tid}", 0)
                comm_hit = comm_cnt > 0

                if not (text_hit or tag_hit or comm_hit):
                    continue

                conf = 0.0
                channels: list[str] = []
                if text_hit:
                    conf += 0.45
                    channels.append("text")
                if tag_hit:
                    conf += 0.35
                    channels.append("tags")
                if comm_hit:
                    conf += min(0.30, 0.20 + 0.05 * comm_cnt)
                    channels.append("comments")
                conf = round(min(1.0, conf), 3)
                ch_label = "+".join(channels)
                channel_counts[ch_label] += 1

                wh.conn.execute(
                    """
                    INSERT INTO novel_tropes (
                        novel_id, trope_id, first_chapter, first_word_offset,
                        exposition_word_count, gloss_density, confidence
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        nid,
                        tid,
                        text_hit["first_chapter"] if text_hit else None,
                        text_hit["first_word_offset"] if text_hit else None,
                        text_hit["exposition_word_count"] if text_hit else None,
                        text_hit["gloss_density"] if text_hit else None,
                        conf,
                    ],
                )
                total_links += 1

                st = trope_stats[tid]
                st["works_total"] += 1
                if text_hit:
                    st["works_text"] += 1
                    st["first_offsets"].append(text_hit["first_word_offset"])
                if tag_hit:
                    st["works_tags_synopsis"] += 1
                if comm_hit:
                    st["works_comment_corroborated"] += 1
                if len(channels) >= 2:
                    st["works_multi_channel"] += 1
                if len(st["sample_works"]) < 6:
                    st["sample_works"].append(title)

        summary_tropes = []
        for tid, st in trope_stats.items():
            offs = st.pop("first_offsets")
            st["median_first_word_offset"] = int(statistics.median(offs)) if offs else None
            summary_tropes.append(st)
        summary_tropes.sort(key=lambda x: (x["trope_tier"], -x["works_total"]))

        report = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "novels_scanned": len(novels),
            "tropes_populated": len(CANONICAL_4TIER_TROPES),
            "novel_trope_links": total_links,
            "comments_scanned": comment_audit["total_comments_scanned"],
            "channel_breakdown": dict(channel_counts),
            "tropes": summary_tropes,
            "emergent_comment_candidates": comment_audit["emergent_comment_candidates"],
        }
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

        print(f"DONE! DuckDB `tropes`={len(CANONICAL_4TIER_TROPES)}, `novel_tropes`={total_links}")
        print(f"Channel triangulation: {dict(channel_counts)}")
        print("Top emergent comment-supported trope candidates:")
        for ec in comment_audit["emergent_comment_candidates"][:8]:
            print(f"  - {ec['candidate_id']:24s}: {ec['comment_mentions']} mentions across {ec['novel_spread']} works")


if __name__ == "__main__":
    main()

"""Build a self-contained, white-based interactive Worlds & Timelines viewer (1/3 left sidebar, 2/3 right canvas).

Reads:
- `data/wuxiaworld_top100.duckdb` (255 works, 243 with real opening chapters, Staging ratios, Murim sects)
- `data/wuxiaworld_argumentation/argumentation_xaif.json` (Dung AF, justifications, quotes, attacks, Stable Extensions)
- `data/warehouse.duckdb` (4-tier TV Tropes blueprint & emergent trope definitions)
- `webnovels.metrics.classic_benchmark` (Classic Fantasy narratology comparison)

Outputs:
- `data/wuxiaworld_presentation/index.html`
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from webnovels.db.schema import Warehouse
from webnovels.ingest.crossmedia import detect_cannibalization_candidates
from webnovels.metrics.classic_benchmark import CLASSIC_FANTASY_BENCHMARKS
from webnovels.metrics.fast_forward import (
    analyze_cluster_fast_forwarding,
    compute_narrative_density,
    compute_staging_score,
)
from webnovels.metrics.health import extract_post_chapter_pause_notes
from webnovels.seeding.reading_lists import mine_reading_list_cooccurrences


SECTS_PATTERNS = {
    "Wudang": re.compile(r"\bwudang\b", re.I),
    "Shaolin": re.compile(r"\bshaolin\b", re.I),
    "Mount Hua / Huashan": re.compile(r"\b(?:mount\s+hua|huashan)\b", re.I),
    "Tang Clan": re.compile(r"\btang\s+(?:clan|family|sect)\b", re.I),
    "Demon Cult / Heavenly Demon": re.compile(r"\b(?:demon(?:ic)?\s+cult|heavenly\s+demon)\b", re.I),
    "Beggars' Sect": re.compile(r"\bbeggars?\s+(?:sect|gang|clan)\b", re.I),
    "Murim / Jianghu": re.compile(r"\b(?:murim|jianghu|martial\s+world)\b", re.I),
}


def _first_quote(chapters: list[dict[str, Any]], keywords: list[str], max_chars: int = 230) -> str:
    if not chapters:
        return "(No local opening chapter cached.)"
    kw = re.compile(r"\b(?:" + "|".join(re.escape(k) for k in keywords) + r")\b", re.I)
    for ch in chapters[:3]:
        for para in (ch.get("text") or "").split("\n\n"):
            p = " ".join(para.split())
            if len(p) >= 55 and kw.search(p):
                return f'[Ch.{ch["chapter_number"]}] "{p[:max_chars].rstrip()}..."'
    for ch in chapters[:1]:
        for para in (ch.get("text") or "").split("\n\n"):
            p = " ".join(para.split())
            if len(p) >= 60:
                return f'[Ch.{ch["chapter_number"]}] "{p[:max_chars].rstrip()}..."'
    return "(No quote extracted.)"


def collect_presentation_data() -> dict[str, Any]:
    xaif = json.loads(Path("data/wuxiaworld_argumentation/argumentation_xaif.json").read_text(encoding="utf-8"))

    rmji_lineage_ids = [
        "ww-rmji",
        "ww-desolate-era",
        "ww-unsheathed",
        "ww-star-gate",
        "ww-alchemists-path-to-eternity",
        "ww-the-overlord-of-puluo",
    ]
    murim_works = []
    story_details: dict[str, dict[str, Any]] = {}

    with Warehouse(Path("data/wuxiaworld_top100.duckdb"), Path("data/chapters")) as wh:
        novels = wh.list_novels()
        total_comments = len(wh.list_comments())
        works_with_chapters = 0
        total_chapters = 0
        total_words = 0

        for n in novels:
            nid = n["novel_id"]
            chs = wh.iter_chapters(nid)
            if chs:
                works_with_chapters += 1
                total_chapters += len(chs)
                total_words += sum(c["word_count"] for c in chs)

            st = compute_staging_score(chs) if chs else {"staging_ratio": None}
            dens = compute_narrative_density(chs) if chs else {"mattr": None, "info_density": None, "chapter_progression": None}
            blob = (n.get("synopsis") or "") + "\n" + "\n".join(c["text"] for c in chs)
            found_sects = [k for k, p in SECTS_PATTERNS.items() if p.search(blob)]
            if found_sects:
                murim_works.append(
                    {
                        "novel_id": nid,
                        "title": n["canonical_title"],
                        "url": n.get("url") or f"https://www.wuxiaworld.com/novel/{nid.removeprefix('ww-')}",
                        "language": n.get("original_language") or "?",
                        "sects": found_sects,
                    }
                )

            story_details[nid] = {
                "novel_id": nid,
                "title": n["canonical_title"],
                "url": n.get("url") or f"https://www.wuxiaworld.com/novel/{nid.removeprefix('ww-')}",
                "status": n.get("status") or "unknown",
                "author": n.get("author") or "Unknown",
                "language": n.get("original_language") or "zh",
                "year": n["original_publication_date"].year if n.get("original_publication_date") else None,
                "tags": n.get("tags") or [],
                "rating": n.get("rating"),
                "chapters": len(chs),
                "staging_ratio": st["staging_ratio"],
                "mattr": dens["mattr"],
                "info_density": dens["info_density"],
                "chapter_progression": dens["chapter_progression"],
                "synopsis": (n.get("synopsis") or "")[:340],
                "sects": found_sects,
                "quote": _first_quote(chs, ["sect", "qi", "game", "god", "world", "cultivat", "mount hua", "satisfy", "immortal"]),
            }

        murim_works.sort(key=lambda x: (-len(x["sects"]), x["title"]))
        lexicon = {
            "Qi / Spiritual Energy": ["qi", "spiritual energy", "spirit energy", "vital energy"],
            "Cultivation / Realm": ["cultivation", "cultivator", "immortal", "realm", "foundation establishment", "qi condensation", "qi refining"],
            "Sect / Clan": ["sect", "outer disciple", "inner disciple", "elder"],
            "Dantian / Meridians": ["dantian", "meridians", "spirit root", "spiritual root"],
        }
        ff = analyze_cluster_fast_forwarding(wh, rmji_lineage_ids, lexicon)
        coread_pairs = [p.to_dict() for p in mine_reading_list_cooccurrences(wh, min_co_mentions=2)[:25]]
        note_reason_counts: dict[str, int] = {}
        works_with_notes = 0
        total_notes = 0
        for n in novels:
            notes = extract_post_chapter_pause_notes(wh.iter_chapters(n["novel_id"]))
            if notes:
                works_with_notes += 1
                total_notes += len(notes)
                for item in notes:
                    for r in item["reasons"]:
                        note_reason_counts[r] = note_reason_counts.get(r, 0) + 1

    # 4-Tier Tropes
    tropes = []
    pilot_db = Path("data/warehouse.duckdb")
    if pilot_db.exists():
        with Warehouse(pilot_db, Path("data/chapters")) as pwh:
            tropes = pwh.list_tropes()

    tropes.extend(
        [
            {
                "trope_id": "em-inherited-murim-institutions",
                "canonical_name": "Inherited Murim Institutional Substrate",
                "source": "emergent",
                "trope_tier": 1,
                "analytical_role": "substrate_convention",
                "what_it_informs": "Necessary fast-forwarding substrate — Wudang, Shaolin, Mount Hua, Tang Clan, Heavenly Demon Cult shared literacy.",
                "laconic": "Authors deploy historic martial sects and families with zero onboarding because readers share a canonical mental map.",
                "definition": "Nine Great Sects, Five Great Families, and the Heavenly Demon Cult act as a pre-loaded institutional ontology across Chinese wuxia and Korean Murim.",
                "diagnostic_cues": ["Wudang", "Shaolin", "Mount Hua", "Tang Clan", "Heavenly Demon Cult", "Murim"],
            },
            {
                "trope_id": "em-escaping-fate-overlord",
                "canonical_name": "Escaping a Fate-Controlling Cosmic Overlord",
                "source": "emergent",
                "trope_tier": 3,
                "analytical_role": "diagnostic_plot_arc",
                "what_it_informs": "Candidate sufficient condition — binds works where regression/loops are merely the vehicle to outmaneuver an omniscient fate-controller.",
                "laconic": "Protagonists loop or ascend specifically to break free from a supreme entity manipulating destiny across cycles.",
                "definition": "Root cosmological conflict shared by works like A Regressor's Tale of Cultivation (Seat of Light), Tales of Demons and Gods (Sage Emperor), and Infinite Flow fate-escape narratives.",
                "diagnostic_cues": ["Seat of Light", "Sage Emperor", "Main God", "programmed fate"],
            },
        ]
    )
    tier_defaults = {
        "tvt-cultivation": (0, "macro_domain", "Coarse separation only — separates eastern progression fantasy from western fantasy; zero lineage evidence."),
        "em-fast-forwarded-cultivation": (2, "unique_mechanic", "Fuzzy family-resemblance signal — compresses Qi Refining / Dantian onboarding via cheats or Ch.1 action."),
        "em-regression-gate-speedrun": (3, "diagnostic_plot_arc", "Candidate sufficient signal — combines regression with looming apocalypse/overlord fate-escape."),
    }
    for t in tropes:
        if "trope_tier" not in t:
            tier, role, informs = tier_defaults.get(t["trope_id"], (2, "unique_mechanic", "Distinguishes specific world mechanics."))
            t["trope_tier"] = tier
            t["analytical_role"] = role
            t["what_it_informs"] = informs
    tropes.sort(key=lambda x: (x["trope_tier"], x["canonical_name"]))

    # Possible Worlds Graph (Economy of Plurality) + Direct World-to-World Conflicts
    worlds = [
        {
            "id": "world-vrmmo",
            "parent": "root-cosmos",
            "name": "Commercial VRMMO Earth",
            "short": "VRMMO Earth",
            "color": "#2563eb",
            "x": 380,
            "y": 78,
            "ontology": "vrmmo_near_future_earth",
            "root_cause": "Near-future Earth commercial full-dive VR capsules (Conviction / Satisfy) where in-game wealth converts to real-world status.",
            "parsimony_note": "Parsimonious extension of Baseline Earth: players log in and out of commercial hardware without altering physical reality.",
            "works": [
                {"id": "ww-rebirth-of-the-thief-who-roamed-the-world", "title": "Rebirth of the Thief Who Roamed the World", "start": 2010, "end": 2012, "diegetic_years": 4, "diegetic_label": "~4 yrs (post-10yr regression)", "closeness": 0.84, "dung_in": True, "arg_id": "arg-thief-overgeared"},
                {"id": "ww-overgeared", "title": "Overgeared", "start": 2014, "end": 2024, "diegetic_years": 18, "diegetic_label": "~18 in-game/real yrs", "closeness": 0.84, "dung_in": True, "arg_id": "arg-thief-overgeared"},
            ],
            "timeline_links": [
                {"from": "ww-rebirth-of-the-thief-who-roamed-the-world", "to": "ww-overgeared", "arg_id": "arg-thief-overgeared", "status": "IN", "label": "Compossible commercial VRMMO economy"},
            ],
        },
        {
            "id": "world-xianxia",
            "parent": "root-cosmos",
            "name": "Daoist Cultivation Cosmos",
            "short": "Cultivation Cosmos",
            "color": "#059669",
            "x": 380,
            "y": 195,
            "ontology": "xianxia_daoist_cultivation",
            "root_cause": "Daoist spiritual-energy scarcity economy governing mortal-to-immortal ascension across connected realms/planets.",
            "parsimony_note": "Parsimoniously connected to Baseline Earth via ascension, reincarnation, or star-gates (economy of plurality).",
            "works": [
                {"id": "ww-rmji", "title": "A Record of a Mortal's Journey (RMJI)", "start": 2008, "end": 2013, "diegetic_years": 2500, "diegetic_label": "~2,500 yrs (Mortal -> Ascension)", "closeness": 0.95, "dung_in": True, "arg_id": "arg-rmji-apte"},
                {"id": "ww-renegade-immortal", "title": "Renegade Immortal", "start": 2009, "end": 2012, "diegetic_years": 3200, "diegetic_label": "~3,200 yrs (Mortal -> Step 4)", "closeness": 0.88, "dung_in": False, "arg_id": "arg-ri-issth"},
                {"id": "ww-desolate-era", "title": "Desolate Era", "start": 2012, "end": 2015, "diegetic_years": 10000000000, "diegetic_label": "~10¹⁰ yrs (Chaos Cycles)", "closeness": 0.56, "dung_in": False, "arg_id": "arg-rmji-desolate"},
                {"id": "ww-i-shall-seal-the-heavens", "title": "I Shall Seal the Heavens", "start": 2014, "end": 2016, "diegetic_years": 10000, "diegetic_label": "~10,000 yrs (Mountain & Sea)", "closeness": 0.88, "dung_in": False, "arg_id": "arg-ri-issth"},
                {"id": "ww-unsheathed", "title": "Unsheathed", "start": 2017, "end": 2024, "diegetic_years": 45, "diegetic_label": "~45 yrs (Jianghu -> Dao)", "closeness": 0.78, "dung_in": True, "arg_id": "arg-rmji-stargate"},
                {"id": "ww-star-gate", "title": "Star Gate", "start": 2021, "end": 2023, "diegetic_years": 8, "diegetic_label": "~8 yrs (Silver City -> Star Gate)", "closeness": 0.78, "dung_in": True, "arg_id": "arg-rmji-stargate"},
                {"id": "ww-alchemists-path-to-eternity", "title": "An Alchemist's Path to Eternity", "start": 2023, "end": 2025, "diegetic_years": 1200, "diegetic_label": "~1,200 yrs (Longevity Alchemy)", "closeness": 0.92, "dung_in": True, "arg_id": "arg-rmji-apte"},
                {"id": "ww-the-overlord-of-puluo", "title": "The Overlord of Puluo", "start": 2023, "end": 2025, "diegetic_years": 15, "diegetic_label": "~15 yrs (Regional Rise)", "closeness": 0.76, "dung_in": True, "arg_id": "arg-rmji-stargate"},
            ],
            "timeline_links": [
                {"from": "ww-rmji", "to": "ww-alchemists-path-to-eternity", "arg_id": "arg-rmji-apte", "status": "IN", "label": "Agonistic lineage + fast-forwarded Ch.1"},
                {"from": "ww-rmji", "to": "ww-star-gate", "arg_id": "arg-rmji-stargate", "status": "IN", "label": "Rational high-realm cultivator ecology"},
                {"from": "ww-rmji", "to": "ww-desolate-era", "arg_id": "arg-rmji-desolate", "status": "OUT", "label": "Undercut: surface cheat only, distinct cosmology"},
                {"from": "ww-renegade-immortal", "to": "ww-i-shall-seal-the-heavens", "arg_id": "arg-ri-issth", "status": "OUT", "label": "Undercut: single-author Er Gen franchise"},
            ],
        },
        {
            "id": "world-murim",
            "parent": "world-xianxia",
            "name": "Murim / Historic Sects Plane",
            "short": "Murim / Jianghu",
            "color": "#7c3aed",
            "x": 680,
            "y": 195,
            "ontology": "murim_historic_sects",
            "root_cause": "Inherited Nine Great Sects, Five Families, and Heavenly Demon Cult institutional ontology (Wudang, Mount Hua, Shaolin, Tang Clan).",
            "parsimony_note": "Nested as a lower martial plane under the Cultivation Cosmos; opens the Coexistent History vs. Parallel Rewriting fork.",
            "works": [
                {"id": "ww-daddy-is-too-strong", "title": "Daddy is too Strong", "start": 2019, "end": 2023, "diegetic_years": 100, "diegetic_label": "~100 yrs Murim + modern Earth", "closeness": 0.48, "dung_in": False, "arg_id": None},
                {"id": "ww-tome-of-troubled-times", "title": "Tome of Troubled Times", "start": 2021, "end": 2024, "diegetic_years": 12, "diegetic_label": "~12 yrs (Jianghu War)", "closeness": 0.64, "dung_in": True, "arg_id": None},
                {"id": "ww-the-regressor-of-mount-hua", "title": "The Regressor of Mount Hua", "start": 2022, "end": 2025, "diegetic_years": 120, "diegetic_label": "~120 yrs (across 100yr regression)", "closeness": 0.85, "dung_in": True, "arg_id": None},
                {"id": "ww-not-a-regressor", "title": "Not a Regressor", "start": 2022, "end": 2024, "diegetic_years": 25, "diegetic_label": "~25 yrs (Murim Era)", "closeness": 0.62, "dung_in": True, "arg_id": None},
            ],
            "timeline_links": [
                {"from": "ww-tome-of-troubled-times", "to": "ww-the-regressor-of-mount-hua", "arg_id": None, "status": "IN", "label": "Shared Demon Cult & Jianghu institutional substrate"},
            ],
        },
        {
            "id": "world-infinite",
            "parent": "root-cosmos",
            "name": "Main-God / Simulated Fate Cage",
            "short": "Infinite Flow Cage",
            "color": "#d97706",
            "x": 380,
            "y": 312,
            "ontology": "infinite_flow_abduction",
            "root_cause": "Transcendent Main-God / System abducting humans or awakening NPCs inside lethal game-instances to escape programmed fate.",
            "parsimony_note": "Requires a parallel universe split: humanity's baseline reality is an ontological cage, contradicting ordinary commercial Earth.",
            "works": [
                {"id": "ww-terror-infinity", "title": "Terror Infinity", "start": 2007, "end": 2009, "diegetic_years": 3, "diegetic_label": "~3 subjective yrs (across instances)", "closeness": 0.91, "dung_in": True, "arg_id": "arg-terror-gate"},
                {"id": "ww-gate-of-revelation", "title": "Gate of Revelation", "start": 2015, "end": 2017, "diegetic_years": 6, "diegetic_label": "~6 yrs (NPC Awakening)", "closeness": 0.91, "dung_in": True, "arg_id": "arg-terror-gate"},
                {"id": "ww-sss-class-revival-hunter", "title": "SSS-Class Revival Hunter", "start": 2018, "end": 2020, "diegetic_years": 15, "diegetic_label": "~15 yrs + 4,090-day regression loop", "closeness": 0.72, "dung_in": True, "arg_id": None},
            ],
            "timeline_links": [
                {"from": "ww-terror-infinity", "to": "ww-gate-of-revelation", "arg_id": "arg-terror-gate", "status": "IN", "label": "Infinite Flow instance-world fate-escape lineage"},
            ],
        },
        {
            "id": "world-dark-fantasy",
            "parent": "root-cosmos",
            "name": "Dark Fantasy / Magus / Other Worlds",
            "short": "Dark Fantasy & Other",
            "color": "#e11d48",
            "x": 680,
            "y": 312,
            "ontology": "dark_fantasy_and_other",
            "root_cause": "Western-inspired magus hierarchies, bloodline empires, sci-fi/urban fantasy, and unclustered Wuxiaworld works.",
            "parsimony_note": "Holds non-Xianxia/non-VRMMO works from the 136-work Wuxiaworld harvest until comment-seeded lineages split out new sub-worlds.",
            "works": [],
            "timeline_links": [],
        },
    ]

    # Populate ALL remaining works from the 136-work Wuxiaworld DuckDB harvest automatically
    # so zero harvested works are hidden!
    already_placed = {wk["id"] for w in worlds for wk in w["works"]}
    for w in worlds:
        for wk in w["works"]:
            wk["evidence"] = "comment_seeded"

    w_by_id = {w["id"]: w for w in worlds}
    for nid, det in story_details.items():
        if nid in already_placed:
            continue
        blob = f"{det['title']} {' '.join(det.get('tags') or [])} {det.get('synopsis') or ''}".lower()
        sects = det.get("sects") or []
        yr = det.get("year")  # NEVER fabricate a default year!

        if sects and any(s in sects for s in ("Wudang", "Shaolin", "Mount Hua / Huashan", "Demon Cult / Heavenly Demon", "Murim / Jianghu")):
            target_w = "world-murim"
            closeness = min(0.74, 0.42 + 0.08 * len(sects))
        elif any(k in blob for k in ("vrmmo", "virtual reality", "full-dive", "capsule", "mmorpg")):
            target_w = "world-vrmmo"
            closeness = 0.58
        elif any(k in blob for k in ("dungeon", "hunter", "tower", "gate", "apocalypse", "system", "regressor", "infinite")):
            target_w = "world-infinite"
            closeness = 0.52
        elif any(k in blob for k in ("xianxia", "xuanhuan", "cultivat", "immortal", "dao", "qi ", "sect", "martial", "alchemy", "pill")):
            target_w = "world-xianxia"
            closeness = 0.55 if "xianxia" in blob else 0.44
        else:
            target_w = "world-dark-fantasy"
            closeness = 0.40

        w_by_id[target_w]["works"].append(
            {
                "id": nid,
                "title": det["title"],
                "start": yr,
                "end": None,
                "diegetic_years": None,
                "diegetic_label": None,
                "closeness": round(closeness, 2),
                "dung_in": False,
                "arg_id": None,
                "evidence": "auto_text_classified",
            }
        )

    # Direct conflicts drawn BETWEEN incompatible universes (NOT on branching edges)
    universe_conflicts = [
        {
            "id": "conf-vrmmo-infinite",
            "world_a": "world-vrmmo",
            "world_b": "world-infinite",
            "title": "Compossibility Conflict: Commercial VRMMO Earth vs. Simulated Fate Cage",
            "summary": (
                "Cannot coexist in one unified Earth: Overgeared / Rebirth of the Thief rely on players logging "
                "freely in and out of commercial VR headsets in normal society, which contradicts Gate of Revelation / "
                "Terror Infinity where baseline reality is an ontological abduction/NPC cage."
            ),
            "attacks": ["ca-001", "ca-002", "ca-005"],
        },
        {
            "id": "conf-vrmmo-murim",
            "world_a": "world-vrmmo",
            "world_b": "world-murim",
            "title": "Compossibility Conflict: Commercial VRMMO Earth vs. Classical Murim History",
            "summary": (
                "Classical Murim stories (Mount Hua, Wudang, Demon Cult) operate as physical martial-historical "
                "societies rather than commercial VR software—except when explicitly bridged by a syncretic "
                "transmigration portal (e.g., Daddy is too Strong)."
            ),
            "attacks": [],
        },
    ]

    classic_benchmarks = [
        {
            "work": ref.work,
            "author_model": ref.author_model,
            "status": ref.status,
            "approx_words": ref.approx_words,
            "volumes": ref.approx_works_or_volumes,
            "author_words_per_year": ref.author_words_per_year,
            "approx_audience_millions": ref.approx_audience_millions,
            "exposition": ref.exposition_strategy,
            "traversals": ref.narrative_traversal_profile,
        }
        for ref in CLASSIC_FANTASY_BENCHMARKS
    ]

    anilist_cache = Path("data/raw/anilist_crossmedia.jsonl")
    anilist_records = (
        [json.loads(l) for l in anilist_cache.read_text(encoding="utf-8").splitlines() if l.strip()]
        if anilist_cache.exists()
        else []
    )
    cannibalization = detect_cannibalization_candidates(anilist_records)

    health_path = Path("data/wuxiaworld_full_analysis/ecosystem_health_metrics.json")
    health_metrics = json.loads(health_path.read_text(encoding="utf-8")) if health_path.exists() else {}
    health_metrics["post_chapter_notes"] = {
        "works_with_notes": works_with_notes,
        "total_notes": total_notes,
        "reason_counts": note_reason_counts,
    }

    # Empirical CN vs KR debut-year shift from DuckDB (for View 6: Platforms, IP & Acquisitions)
    with Warehouse(Path("data/wuxiaworld_top100.duckdb"), Path("data/chapters")) as wh:
        lang_yr_rows = wh.conn.execute(
            """
            SELECT YEAR(original_publication_date) AS yr,
                   SUM(CASE WHEN original_language = 'zh' THEN 1 ELSE 0 END) AS zh,
                   SUM(CASE WHEN original_language = 'ko' THEN 1 ELSE 0 END) AS ko
            FROM novels
            WHERE original_publication_date IS NOT NULL
            GROUP BY yr
            ORDER BY yr ASC
            """
        ).fetchall()
    platform_shift_by_year = [{"year": int(r[0]), "zh": int(r[1]), "ko": int(r[2])} for r in lang_yr_rows]

    prov_path = Path("data/provenance/harvest_provenance.json")
    provenance = json.loads(prov_path.read_text(encoding="utf-8")) if prov_path.exists() else {}

    track_b_path = Path("data/track_b_informal/track_b_results.json")
    track_b = json.loads(track_b_path.read_text(encoding="utf-8")) if track_b_path.exists() else {}

    rq2_path = Path("data/rq2_piracy_outreach/rq2_results.json")
    rq2 = json.loads(rq2_path.read_text(encoding="utf-8")) if rq2_path.exists() else {}

    trope_audit_path = Path("data/wuxiaworld_full_analysis/trope_comment_support.json")
    trope_audit = json.loads(trope_audit_path.read_text(encoding="utf-8")) if trope_audit_path.exists() else {}

    platform_milestones = [
        {
            "year": "2001–2013",
            "title": "SPCNet & Grassroots Wuxia Fan-TL Era",
            "actors": "SPCNet Forums · WordPress Blogs · RWX",
            "tag": "Pre-Wuxiaworld",
            "summary": "Western readers collaboratively translated Jin Yong classics and early Chinese webnovels as unpaid hobbies on SPCNet (Soju & Peanut's Chinese Entertainment Net), establishing the glossary (Qi, Dantian, Jianghu) later fast-forwarded by commercial portals.",
        },
        {
            "year": "2002 → 2004",
            "title": "Qidian Founded & Shanda Acquisition",
            "actors": "Qidian (起点) → Shanda Interactive",
            "tag": "Monetization Birth",
            "summary": "Qidian invented the VIP pay-per-1,000-words serialization model in 2002–2003, turning Chinese webnovels into a commercial daily-quota industry and triggering mass agonistic trope borrowing.",
        },
        {
            "year": "Dec 2014",
            "title": "Wuxiaworld Founded by RWX",
            "actors": "Lai Jingping (RWX) · Coiling Dragon",
            "tag": "Portal Launch",
            "summary": "Former U.S. diplomat and SPCNet veteran RWX launched Wuxiaworld around Coiling Dragon (2008), professionalizing English xianxia/wuxia translations alongside peer hub Gravity Tales.",
        },
        {
            "year": "2015 → 2017",
            "title": "China Literature (Yuewen) Merger & Webnovel Split",
            "actors": "Tencent + Shanda → Yuewen · Webnovel.com (2017)",
            "tag": "IP Clawback",
            "summary": "Tencent merged Shanda Literature into China Literature (2015, HKEX IPO 2017) and launched Qidian International / Webnovel (2017), sparking a major licensing dispute with Wuxiaworld. Flagships like Stellar Transformations & Tales of Demons and Gods left Wuxiaworld, forcing WW to pivot sharply toward Korean publishers (61.5% KR in 2017–2020 debuts!).",
        },
        {
            "year": "2021",
            "title": "Korean Platform Consolidation: Kakao & Naver",
            "actors": "Kakao Ent. → Wuxiaworld ($37.5M), Tapas, Radish · Naver → Munpia, Wattpad",
            "tag": "Global M&A",
            "summary": "In Dec 2021 Kakao Entertainment acquired 100% of Wuxiaworld for ~$37.5M USD via Radish to anchor its male-skewed North American IP triangle, while rival Naver acquired Munpia and Wattpad to lock down global webtoon/drama IP funnels.",
        },
        {
            "year": "2020–2025",
            "title": "Free Ad-Supported Boom (Tomato / Fanqie)",
            "actors": "ByteDance (Fanqie Novel) vs. Yuewen Paid Wall",
            "tag": "Ecosystem Shift",
            "summary": "ByteDance's free ad-supported Tomato Novel overtook paid walls in domestic Chinese DAU, accelerating ultra-fast Ch. 1–10 algorithmic retention and even denser trope compression—largely absent from Wuxiaworld's licensed export catalog.",
        },
    ]

    early_traces = [
        {"year": 1932, "title": "Legend of the Swordsmen of the Mountains of Shu (Shushan Jianxia Zhuan)", "lang": "ZH", "origin": "Print Serial (Huanzhulouzhu)", "ww_status": "Pre-Webnovel Ur-Text", "role": "Codified flying swords, Daoist immortal sects, spirit beasts & tribulations—the foundational DNA of modern Xianxia."},
        {"year": 1957, "title": "Legend of the Condor Heroes / Heaven Sword & Dragon Saber (1961)", "lang": "ZH", "origin": "HK Newspaper Serial (Jin Yong)", "ww_status": "Pre-Wuxiaworld (SPCNet Fan-TL)", "role": "Standardized Shaolin, Wudang, Beggar's Sect, Mount Hua, Ming/Demon Cult & Neigong internal energy across CN & KR Murim."},
        {"year": 1994, "title": "A Step into the Past (Xun Qin Ji)", "lang": "ZH", "origin": "HK Print (Huang Yi)", "ww_status": "Pre-Webnovel Bridge", "role": "Pioneered modern time-travel/transmigration fused with Wuxia martial arts."},
        {"year": 1997, "title": "Dragon Raja", "lang": "KO", "origin": "Hitel BBS (Lee Yeongdo)", "ww_status": "Pre-Wuxiaworld BBS Pioneer", "role": "Landmark Korean internet-serialized epic fantasy that proved mass-market BBS/web serialization in Korea."},
        {"year": 2003, "title": "Piao Miao Zhi Lü (The Ethereal Journey)", "lang": "ZH", "origin": "Early CN Web (Xiao Qian)", "ww_status": "Pre-Wuxiaworld Ur-Webnovel", "role": "Invented the standardized Xianxia cultivation realm ladder (Foundation Establishment → Golden Core → Nascent Soul) used by hundreds of Wuxiaworld works."},
        {"year": 2003, "title": "Zhu Xian (Jade Dynasty)", "lang": "ZH", "origin": "Huanjian Shumeng (Xiao Ding)", "ww_status": "Pre-Wuxiaworld Ur-Webnovel", "role": "Defined modern orthodox-vs-demonic sect tragedy and web-era Xianxia emotional arcs."},
        {"year": 2004, "title": "Child of Light", "lang": "ZH", "origin": "Qidian (Tang Jia San Shao)", "ww_status": "Retained in WW Catalog", "role": "Earliest dated work still present in our 255-work Wuxiaworld warehouse (2004 debut)."},
        {"year": 2007, "title": "The Legendary Moonlight Sculptor", "lang": "KO", "origin": "KR Print/Web (Nam Heesung)", "ww_status": "Outside WW (Fan-TL / Royal Road)", "role": "Ur-text of Korean VRMMO crafting-class LitRPG—direct unattributed precursor to Overgeared (2014)."},
        {"year": 2007, "title": "Stellar Transformations", "lang": "ZH", "origin": "Qidian (I Eat Tomatoes)", "ww_status": "Removed from WW (Qidian Split)", "role": "Early 2015–2016 Wuxiaworld flagship translation; absent from current post-acquisition 255-work catalog."},
        {"year": 2008, "title": "Coiling Dragon & RMJI", "lang": "ZH", "origin": "Qidian (IET / Wang Yu)", "ww_status": "Retained in WW Catalog", "role": "Foundational 2014–2015 Wuxiaworld launch pillars (Coiling Dragon launched WW; RMJI anchored the Mortal Cultivation lineage)."},
        {"year": 2015, "title": "Tales of Demons and Gods", "lang": "ZH", "origin": "Qidian (Mad Snail)", "ww_status": "Removed from WW (Qidian Split)", "role": "Former top-traffic Wuxiaworld regression Xianxia; absent from current catalog; slow cadence fed Martial Peak (111 AniList votes)."},
        {"year": 2015, "title": "True Martial World", "lang": "ZH", "origin": "Qidian (Cocooned Cow)", "ww_status": "Removed from WW (Gravity/Qidian)", "role": "Originally hosted on peer hub Gravity Tales during the 2015–2017 boom; absent from current WW catalog."},
    ]

    copyright_matrix = [
        {"platform": "Wuxiaworld (Kakao Ent.)", "owner": "Kakao Entertainment (via Radish, 2021)", "ip_model": "Licensed English translations + paid VIP/Karma paywall", "tdm_posture": "Public API metadata + free opening chapters only; paywalls strictly respected; local non-consumptive TDM only (no redistribution).", "robots": "Archived (robots + PNG ToS)"},
        {"platform": "Qidian / Webnovel", "owner": "China Literature / Yuewen (Tencent)", "ip_model": "Exclusive author IP contracts + global multi-media licensing", "tdm_posture": "Not scraped directly; referenced via public metadata/bibliographic records and cross-media APIs.", "robots": "Not harvested directly"},
        {"platform": "Munpia / Naver Series", "owner": "Naver Webtoon (2021 acquisition)", "ip_model": "Korean paid serialization + Naver Webtoon IP funnel", "tdm_posture": "Not scraped directly; Korean works studied via Wuxiaworld licensed catalog & public MangaUpdates/AniList indices.", "robots": "Not harvested directly"},
        {"platform": "JJWXC (Track B-1 CN)", "owner": "Jinjiang Literature City", "ip_model": "Self-published Chinese webnovels (metadata-only Track B)", "tdm_posture": "robots.txt Allow: /; uncurated chronological metadata only (zero text scraped).", "robots": "Archived (robots + PNG)"},
        {"platform": "MangaUpdates REST API v1", "owner": "Baka-Updates Community", "ip_model": "Community-curated bibliographic index & trope taxonomy", "tdm_posture": "Official public REST API v1; used for verified debut years, completion status & aggregate trope votes.", "robots": "Archived (robots + PNG ToS)"},
        {"platform": "AniList GraphQL API", "owner": "AniList", "ip_model": "Public anime/manga/LN metadata & aggregate user stats", "tdm_posture": "Official public GraphQL API; strictly aggregate counts & AoIR 3.0 salted-SHA256 anonymized reviews.", "robots": "Archived (robots + PNG ToS)"},
        {"platform": "TV Tropes", "owner": "TV Tropes (CC BY-NC-SA 3.0)", "ip_model": "Creative Commons community trope encyclopedia", "tdm_posture": "Used as blueprint & ontology reference for our 4-Tier Trope Hierarchy (CC BY-NC-SA attribution).", "robots": "Archived (robots + PNG ToS)"},
    ]

    return {
        "stats": {
            "total_works": len(novels),
            "works_with_chapters": works_with_chapters,
            "total_chapters": total_chapters,
            "total_words": total_words,
            "total_comments": total_comments,
            "first_offset_slope": ff["cluster_trend"]["first_offset_slope_per_year"],
        },
        "health_metrics": health_metrics,
        "platform_shift_by_year": platform_shift_by_year,
        "provenance": provenance,
        "track_b": track_b,
        "rq2_piracy": rq2,
        "trope_audit": trope_audit,
        "platform_milestones": platform_milestones,
        "early_traces": early_traces,
        "copyright_matrix": copyright_matrix,
        "cannibalization": cannibalization,
        "coreadership_pairs": coread_pairs,
        "classic_benchmarks": classic_benchmarks,
        "root": {
            "id": "root-cosmos",
            "name": "Baseline Earth + Connected Cosmos",
            "x": 115,
            "y": 195,
            "desc": (
                "Economy of Plurality (Parsimony): Assume one unified starting cosmos where Baseline Earth "
                "connects to Cultivation planets and lower Murim planes. Only draw a conflict when two worlds "
                "are ontologically incompatible and cannot coexist."
            ),
        },
        "worlds": worlds,
        "universe_conflicts": universe_conflicts,
        "story_details": story_details,
        "xaif": xaif,
        "tropes": tropes,
        "murim_works": murim_works,
    }


HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Webnovels Worlds, Cluster Builder &amp; Comparative Explorer</title>
<script src="https://cdn.jsdelivr.net/npm/cytoscape@3.30.2/dist/cytoscape.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js"></script>
<style>
  :root {
    --bg: #ffffff;
    --sidebar-bg: #f8fafc;
    --surface: #ffffff;
    --surface-muted: #f1f5f9;
    --border: #e2e8f0;
    --border-strong: #cbd5e1;
    --ink: #0f172a;
    --muted: #475569;
    --accent: #2563eb;
    --in: #059669;
    --out: #dc2626;
    --warn: #d97706;
    --violet: #7c3aed;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
    background: var(--bg);
    color: var(--ink);
    line-height: 1.5;
  }
  header {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: .75rem 1.5rem;
    padding: .85rem 1.5rem;
    background: var(--bg);
    border-block-end: 1px solid var(--border);
  }
  header h1 { margin: 0; font-size: 1.12rem; font-weight: 700; }
  header .sub { margin: .1rem 0 0; font-size: .8rem; color: var(--muted); }
  .header-stats { display: flex; flex-wrap: wrap; gap: .45rem; }
  .stat-chip {
    background: var(--surface-muted);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: .22rem .65rem;
    font-size: .76rem;
    color: var(--muted);
  }
  .stat-chip strong { color: var(--ink); }

  /* 1/3 Left Sidebar + 2/3 Right Main Canvas */
  .app-shell {
    display: grid;
    grid-template-columns: minmax(300px, 1fr) minmax(0, 2fr);
    min-height: calc(100vh - 64px);
  }
  @media (max-width: 960px) { .app-shell { grid-template-columns: 1fr; } }

  aside.sidebar {
    background: var(--sidebar-bg);
    border-inline-end: 1px solid var(--border);
    padding: 1.15rem 1.25rem;
    overflow-y: auto;
    max-height: calc(100vh - 64px);
    position: sticky;
    top: 0;
  }
  @media (max-width: 960px) {
    aside.sidebar { position: static; max-height: none; border-inline-end: 0; border-block-end: 1px solid var(--border); }
  }
  main.workspace { background: var(--bg); padding: 1rem 1.5rem 2.5rem; overflow-y: auto; }

  .view-bar {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: .75rem;
    margin-block-end: 1rem;
    padding-block-end: .65rem;
    border-block-end: 1px solid var(--border);
  }
  [role="tablist"] { display: flex; flex-wrap: wrap; gap: .25rem; }
  [role="tab"] {
    position: relative;
    background: transparent;
    border: 0;
    padding: .45rem .8rem;
    font: inherit;
    font-size: .85rem;
    font-weight: 500;
    color: var(--muted);
    cursor: pointer;
    border-radius: 6px;
  }
  [role="tab"]:hover { background: var(--surface-muted); color: var(--ink); }
  [role="tab"][aria-selected="true"] { color: var(--accent); font-weight: 600; }
  [role="tab"][aria-selected="true"]::after {
    content: "";
    position: absolute;
    inset: auto .5rem 0;
    border-block-end: 2.5px solid var(--accent);
  }

  .section-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 1rem 1.15rem;
    margin-block-end: 1rem;
  }
  .section-card h2 { margin: 0 0 .25rem; font-size: .98rem; font-weight: 700; }
  .section-card .hint { margin: 0 0 .7rem; font-size: .81rem; color: var(--muted); }

  .viz-box {
    width: 100%;
    background: #fcfdff;
    border: 1px solid var(--border);
    border-radius: 10px;
    overflow: hidden;
  }
  #worlds-cy { height: 390px; }
  #dung-cy { height: 330px; }
  #compare-chart { height: 300px; }

  .parallel-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 1rem;
  }
  @media (max-width: 1200px) { .parallel-grid { grid-template-columns: 1fr; } }

  .breadcrumb-bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: .5rem;
    margin-block-end: .85rem;
    padding: .55rem .85rem;
    background: var(--surface-muted);
    border: 1px solid var(--border);
    border-radius: 10px;
  }
  .btn {
    background: var(--surface);
    border: 1px solid var(--border-strong);
    border-radius: 8px;
    padding: .35rem .75rem;
    font: inherit;
    font-size: .82rem;
    font-weight: 600;
    color: var(--ink);
    cursor: pointer;
  }
  .btn:hover { border-color: var(--accent); color: var(--accent); }
  .btn.primary { background: var(--accent); color: #fff; border-color: var(--accent); }
  .btn.active { background: var(--ink); color: #fff; border-color: var(--ink); }

  .controls-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
    gap: .55rem;
    margin-block-end: .85rem;
  }
  .ctrl-card {
    display: flex;
    align-items: flex-start;
    gap: .5rem;
    background: var(--sidebar-bg);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: .55rem .7rem;
    font-size: .81rem;
    cursor: pointer;
  }
  .ctrl-card input { margin-top: .18rem; accent-color: var(--accent); }
  .ctrl-card strong { display: block; color: var(--ink); }
  .ctrl-card span { color: var(--muted); font-size: .76rem; }

  .cluster-cards {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: .65rem;
    margin-block-start: .75rem;
  }
  .cluster-card {
    background: var(--sidebar-bg);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: .75rem .9rem;
    text-align: left;
    cursor: pointer;
    font: inherit;
  }
  .cluster-card:hover { border-color: var(--accent); }

  /* Sidebar typography */
  .sidebar-kicker { font-size: .7rem; font-weight: 700; text-transform: uppercase; letter-spacing: .06em; color: var(--muted); margin: 0 0 .3rem; }
  .sidebar h2 { margin: 0 0 .45rem; font-size: 1.12rem; line-height: 1.3; }
  .sidebar h3 { margin: .9rem 0 .35rem; font-size: .82rem; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); }
  .sidebar p { margin: .35rem 0; font-size: .86rem; }
  .meta-grid { display: grid; grid-template-columns: 1fr 1fr; gap: .45rem; margin: .65rem 0; }
  .meta-box { background: var(--bg); border: 1px solid var(--border); border-radius: 8px; padding: .42rem .6rem; }
  .meta-box .k { font-size: .68rem; color: var(--muted); text-transform: uppercase; }
  .meta-box .v { font-size: .84rem; font-weight: 600; color: var(--ink); }
  blockquote {
    margin: .45rem 0;
    padding: .55rem .75rem;
    background: var(--bg);
    border: 1px solid var(--border);
    border-inline-start: 3px solid var(--accent);
    border-radius: 0 8px 8px 0;
    font-size: .82rem;
    color: #1e293b;
  }
  .pill {
    display: inline-block;
    padding: .1rem .48rem;
    border-radius: 999px;
    font-size: .71rem;
    font-weight: 600;
    border: 1px solid transparent;
    margin: 0 .22rem .22rem 0;
  }
  .pill.IN { background: #ecfdf5; color: var(--in); border-color: #a7f3d0; }
  .pill.OUT { background: #fef2f2; color: var(--out); border-color: #fecaca; }
  .pill.UNDEC { background: #fffbeb; color: var(--warn); border-color: #fde68a; }
  .pill.blue { background: #eff6ff; color: var(--accent); border-color: #bfdbfe; }
  .pill.violet { background: #f5f3ff; color: var(--violet); border-color: #ddd6fe; }

  .list-item {
    width: 100%;
    text-align: left;
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: .5rem .7rem;
    margin-block-end: .4rem;
    cursor: pointer;
    font: inherit;
    font-size: .82rem;
  }
  .list-item:hover { border-color: var(--accent); }

  .table-wrapper { overflow: auto; container-type: inline-size; border: 1px solid var(--border); border-radius: 10px; }
  table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: .84rem; }
  thead { position: sticky; inset-block-start: 0; background: var(--surface-muted); z-index: 1; }
  th, td { padding: .55rem .75rem; text-align: left; border-block-end: 1px solid var(--border); vertical-align: top; }
  th { font-weight: 600; color: var(--ink); }
  tbody tr:hover { background: #f8fafc; }
  .panel-inner { padding-block-start: .15rem; }
  @media print {
    aside.sidebar, .view-bar, .no-print { display: none !important; }
    .app-shell { display: block !important; }
    main.workspace { padding: 0 !important; }
    .section-card { break-inside: avoid; border: 1px solid #cbd5e1; }
  }
</style>
</head>
<body>
<header>
  <div>
    <h1>Agonistic Collective Works — Worlds, Clusters &amp; Comparative Explorer</h1>
    <p class="sub">Wuxiaworld Ecosystem · Click into any World for parallel Publication + Narrative views, or build clusters live with Argumentation constraints</p>
  </div>
  <div style="display:flex;align-items:center;gap:.55rem;flex-wrap:wrap;">
    <div class="header-stats" id="header-stats"></div>
    <a href="./paper.html" class="btn primary" style="text-decoration:none;white-space:nowrap;">Read Short Paper →</a>
  </div>
</header>

<div class="app-shell">
  <!-- LEFT 1/3 DETAILS SIDEBAR -->
  <aside class="sidebar" aria-label="Inspector details">
    <div id="sidebar-content"></div>
  </aside>

  <!-- RIGHT 2/3 MAIN WORKSPACE -->
  <main class="workspace">
    <div class="view-bar">
      <div role="tablist" aria-label="Research workflow views">
        <button type="button" role="tab" id="t-worlds" aria-selected="true">1. Worlds &amp; Drill-Down</button>
        <button type="button" role="tab" id="t-builder" aria-selected="false">2. Cluster Builder (Argumentation)</button>
        <button type="button" role="tab" id="t-compare" aria-selected="false">3. Comparative Analysis</button>
        <button type="button" role="tab" id="t-tropes" aria-selected="false">4. Tropes &amp; Classification</button>
        <button type="button" role="tab" id="t-health" aria-selected="false">5. Health Report &amp; Figures</button>
        <button type="button" role="tab" id="t-platforms" aria-selected="false">6. Platforms, IP &amp; Early Traces</button>
      </div>
      <div id="live-cluster-badge" style="font-size:.8rem;color:var(--muted);"></div>
    </div>

    <!-- VIEW 1: WORLDS GRAPH -> CLICK IN TO OPEN PARALLEL PUBLICATION + NARRATIVE TIMELINES -->
    <div role="tabpanel" aria-labelledby="t-worlds" tabindex="0">
      <div class="panel-inner">
        <!-- Level A: All Worlds Overview -->
        <div id="worlds-overview-pane">
          <div class="section-card">
            <h2>Possible Worlds Map (Click a Universe to Drill In)</h2>
            <p class="hint">
              Parsimonious root branching into connected worlds. <strong style="color:#dc2626;">Dashed red lines between worlds</strong> show universes that cannot coexist (click a red line to inspect the contradiction). <strong>Click any World box</strong> to open its parallel Publication &amp; Narrative views.
            </p>
            <div id="worlds-cy" class="viz-box" role="img" aria-label="Possible Worlds Map"></div>
          </div>
        </div>

        <!-- Level B: Drilled-In World View (Parallel Publication + Narrative Timelines) -->
        <div id="world-drilldown-pane" hidden>
          <div class="breadcrumb-bar">
            <div style="display:flex;align-items:center;gap:.6rem;flex-wrap:wrap;">
              <button type="button" class="btn" onclick="closeWorldDrilldown()">← All Worlds</button>
              <strong id="drill-world-title" style="font-size:.98rem;"></strong>
            </div>
            <div id="drill-world-switcher" style="display:flex;gap:.35rem;flex-wrap:wrap;"></div>
          </div>

          <div style="display:flex;flex-wrap:wrap;gap:.85rem;align-items:center;font-size:.78rem;color:var(--muted);margin-block-end:.75rem;padding:.45rem .75rem;background:#f8fafc;border:1px solid var(--border);border-radius:8px;">
            <span><strong>Legend:</strong></span>
            <span><span style="display:inline-block;width:12px;height:12px;border-radius:3px;background:#059669;vertical-align:-2px;margin-right:4px;"></span><strong>Colored bar</strong> = Active in current cluster (passes Fuzzy + Dung rules)</span>
            <span><span style="display:inline-block;width:12px;height:12px;border-radius:3px;background:#cbd5e1;vertical-align:-2px;margin-right:4px;"></span><strong>Grey bar</strong> = Filtered out by Fuzzy threshold or defeated <code>OUT</code> in View 2</span>
          </div>

          <div class="parallel-grid">
            <div class="section-card" style="margin-block-end:0;">
              <h2>Publication Timeline (Verified Original Dates Only)</h2>
              <p class="hint">Extradiegetic serialization order. Works without verified original dates are listed below rather than fabricated.</p>
              <div id="pub-chart" class="viz-box" style="height:310px;"></div>
            </div>
            <div class="section-card" style="margin-block-end:0;">
              <h2 id="nar-chart-title">Narrative Timeline (Verified Diegetic Spans)</h2>
              <p class="hint" id="nar-chart-hint">In-story duration (auto log₁₀ scale when spanning orders of magnitude).</p>
              <div id="nar-chart" class="viz-box" style="height:310px;"></div>
            </div>
          </div>

          <div class="section-card" style="margin-block-start:1rem;">
            <h2>Lineage Connections Inside This Universe</h2>
            <div id="drill-links-bar" style="display:flex;flex-wrap:wrap;gap:.45rem;"></div>
          </div>

          <div class="section-card" id="undated-works-card">
            <h2 id="undated-works-heading">Undated Harvested Works in This Universe</h2>
            <p class="hint">Harvested from Wuxiaworld (with real opening chapters &amp; Staging ratios) but awaiting verified original-language publication dates—not plotted with fake dates.</p>
            <div id="undated-works-list" style="display:flex;flex-wrap:wrap;gap:.4rem;"></div>
          </div>
        </div>
      </div>
    </div>

    <!-- VIEW 2: GENERAL PARALLEL CLUSTERS TIMELINE + SPLIT / AGGREGATE WORKBENCH -->
    <div role="tabpanel" aria-labelledby="t-builder" hidden="until-found">
      <div class="panel-inner">
        <div class="section-card">
          <h2>Cluster Formation Workbench — General Split &amp; Aggregate Policies</h2>
          <p class="hint">Operate on general structural rules to <strong>split or aggregate parallel clusters</strong>. Every change live-updates the parallel cluster timeline, cluster metrics, and <strong>View 3: Comparative Analysis</strong>.</p>
          <div class="controls-grid">
            <label class="ctrl-card" style="flex-direction:column;gap:.25rem;">
              <strong>Fuzzy Closeness Threshold: <span id="b-cval" style="color:var(--accent);">0.50</span></strong>
              <input type="range" id="b-slider" min="0.20" max="0.95" step="0.05" value="0.50" style="width:100%;">
              <span>Controls Wittgensteinian family-resemblance membership across all 136 works.</span>
            </label>
            <label class="ctrl-card">
              <input type="checkbox" id="pol-aggregate-nested">
              <div>
                <strong>Aggregate Nested Sub-Planes (Parsimony)</strong>
                <span>Merges nested planes (e.g., Murim → Cultivation Cosmos) into one broader collective world.</span>
              </div>
            </label>
            <label class="ctrl-card">
              <input type="checkbox" id="rule-strict-dung" checked>
              <div>
                <strong>Strict Compossibility Split (Dung AF)</strong>
                <span>Splits ontologically incompatible worlds &amp; prunes defeated claims (<code>OUT</code>).</span>
              </div>
            </label>
            <label class="ctrl-card">
              <input type="checkbox" id="pol-exclude-single-author" checked>
              <div>
                <strong>Split Out Single-Author Franchises</strong>
                <span>Separates single-author multiverses from uncoordinated agonistic collective works.</span>
              </div>
            </label>
            <label class="ctrl-card">
              <input type="checkbox" id="pol-require-root-cause" checked>
              <div>
                <strong>Require Shared Root Cause (Tier 3)</strong>
                <span>Filters out edges sharing only atomic Tier-2 surface mechanics.</span>
              </div>
            </label>
          </div>
        </div>

        <div class="section-card">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.5rem;">
            <h2 style="margin:0;">Parallel Clusters Timeline &amp; Cross-Cluster Feeding Flows</h2>
            <button type="button" class="btn primary" onclick="selectTab(document.getElementById('t-compare'))">View Comparative Analysis →</button>
          </div>
          <p class="hint">Each bar spans a cluster's verified publication range (click any bar or cluster card below to inspect full metrics in the left sidebar).</p>
          <div id="parallel-clusters-chart" class="viz-box" style="height:260px;"></div>
          <div id="cluster-feeds-bar" style="display:flex;flex-wrap:wrap;gap:.45rem;margin-block-start:.7rem;padding-block-start:.65rem;border-block-start:1px solid var(--border);"></div>
        </div>

        <div class="section-card">
          <h2>Inspectable Cluster Metrics (Live Output)</h2>
          <p class="hint">Click any cluster card to open its full metrics, member works, and density breakdown in the left sidebar.</p>
          <div id="derived-clusters-grid" class="cluster-cards"></div>
        </div>

        <div class="section-card">
          <h2>Reading-List &amp; Comment Co-Readership Signals (Shared Reader Literacy · Top 25 by PMI)</h2>
          <p class="hint">Computed anonymously from multi-work reading lists &amp; comments (AoIR 3.0). Positive <strong>PMI</strong> surfaces specific niche readership overlap (supporting Layer-1 fuzzy clusters); Dung rules then separate same-author fandoms &amp; non-compossible tastes.</p>
          <div tabindex="0" role="region" aria-label="Co-readership PMI table" class="table-wrapper" style="max-block-size:280px;">
            <table>
              <thead><tr><th>Work A</th><th>Work B</th><th>Co-Lists</th><th>Jaccard</th><th>PMI (Lift)</th></tr></thead>
              <tbody id="coread-tbody"></tbody>
            </table>
          </div>
        </div>

        <div class="section-card">
          <h2>Underlying Dung Argumentation Graph &lt;A, R&gt;</h2>
          <div id="builder-semantics-banner" style="font-size:.82rem;padding:.5rem .75rem;background:var(--surface-muted);border-radius:8px;border:1px solid var(--border);margin-block-end:.65rem;"></div>
          <div id="dung-cy" class="viz-box" role="img" aria-label="Live Dung Argumentation Graph"></div>
        </div>
      </div>
    </div>

    <!-- VIEW 3: COMPARATIVE ANALYSIS (COMPACT, NO-SCROLL, CLICK BUBBLES -> LEFT SIDEBAR) -->
    <div role="tabpanel" aria-labelledby="t-compare" hidden="until-found">
      <div class="panel-inner">
        <div class="section-card" style="margin-block-end:.75rem;">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.5rem;">
            <h2 style="margin:0;">Scale-Invariant Quadrant: Author Productivity vs. Audience Reach</h2>
            <div style="display:flex;gap:.35rem;">
              <button type="button" class="btn active" id="cmp-sub-matrix" onclick="setCompareSub('matrix')">Narratology Matrix</button>
              <button type="button" class="btn" id="cmp-sub-cannibal" onclick="setCompareSub('cannibal')">Audience Cannibalization</button>
            </div>
          </div>
          <p class="hint" style="margin-block-end:.5rem;">Click any bubble to inspect full metrics &amp; narratology notes in the <strong>left sidebar</strong>. Updates live from View 2 clusters.</p>
          <div id="compare-chart" class="viz-box" style="height:310px;"></div>
        </div>
        <div class="section-card" id="cmp-matrix-card" style="margin-block-end:0;">
          <div tabindex="0" role="region" aria-label="Comparative analysis table" class="table-wrapper" style="max-block-size:250px;">
            <table>
              <thead><tr><th>Work / Cluster</th><th>Status</th><th>Productivity</th><th>Audience</th><th>Narrative Density</th></tr></thead>
              <tbody id="compare-tbody"></tbody>
            </table>
          </div>
        </div>
        <div class="section-card" id="cmp-cannibal-card" hidden style="margin-block-end:0;">
          <div tabindex="0" role="region" aria-label="Audience cannibalization table" class="table-wrapper" style="max-block-size:250px;">
            <table>
              <thead><tr><th>Origin Work</th><th>Status</th><th>Origin Pop.</th><th>Top Successors (Votes · Capture Ratio)</th></tr></thead>
              <tbody id="cannibal-tbody"></tbody>
            </table>
          </div>
        </div>
      </div>
    </div>

    <!-- VIEW 4: TROPES & CLASSIFICATION -->
    <div role="tabpanel" aria-labelledby="t-tropes" hidden="until-found">
      <div class="panel-inner">
        <div class="section-card">
          <h2>4-Tier Trope Hierarchy &amp; 3-Channel Comment Support (28 Tropes · 3,521 Links in DuckDB)</h2>
          <p class="hint">Every trope is triangulated across <strong>Opening Text</strong>, <strong>Synopsis/MU Tags</strong>, and <strong>AoIR-Anonymized Reader Comments</strong>. Filter by tier or show comment-corroborated tropes.</p>
          <div id="tier-filters" style="display:flex;flex-wrap:wrap;gap:.4rem;margin-block-end:.8rem;"></div>
          <div id="tropes-list" style="max-block-size:340px;overflow-y:auto;"></div>
        </div>
        <div class="section-card">
          <h2>Emergent Comment-Mined Trope Candidates (Reader-Coined Slang &amp; Pacing Cues)</h2>
          <p class="hint">Candidate tropes surfaced directly from 363 AoIR-anonymized reader comments (aggregate counts only; zero verbatim quotes)—capturing mid/late-story tropes missed in opening chapters.</p>
          <div id="emergent-candidates-grid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:.5rem;"></div>
        </div>
        <div class="section-card">
          <h2 id="murim-section-title">Historic Martial Sects &amp; Murim Classification</h2>
          <p class="hint">Works sharing named institutions (<em>Wudang, Shaolin, Mount Hua, Tang Clan, Heavenly Demon Cult</em>)—candidates for the Coexistent History vs. Parallel Rewriting test.</p>
          <div tabindex="0" role="region" aria-label="Murim classification table" class="table-wrapper" style="max-block-size:260px;">
            <table>
              <thead><tr><th>Work</th><th>Lang</th><th>Detected Historic Sects / Institutions</th></tr></thead>
              <tbody id="murim-tbody"></tbody>
            </table>
          </div>
        </div>
      </div>
    </div>

    <!-- VIEW 5: SHARABLE ECOSYSTEM HEALTH REPORT & FIGURES -->
    <div role="tabpanel" aria-labelledby="t-health" hidden="until-found">
      <div class="panel-inner">
        <div class="section-card">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.5rem;">
            <div>
              <h2 style="margin:0;">Ecosystem Health Analytics — Sharable Research Report</h2>
              <p class="hint" style="margin:.2rem 0 0;">Wuxiaworld Licensed Catalog (N = 255) · MangaUpdates (n = 238) · AniList (n = 38) · Zero Fabricated Dates</p>
            </div>
            <div class="no-print" style="display:flex;gap:.4rem;flex-wrap:wrap;">
              <button type="button" class="btn" onclick="inspectHealthEconomics()">Economics &amp; Manga</button>
              <button type="button" class="btn" onclick="inspectHealthMethodology()">Methodology &amp; Caveats</button>
              <button type="button" class="btn primary" onclick="window.print()">Print / Save PDF</button>
            </div>
          </div>
          <div id="health-kpi-grid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:.55rem;margin-block-start:.8rem;"></div>
        </div>

        <div class="parallel-grid">
          <div class="section-card" style="margin-block-end:0;">
            <h2>Fig. 1 — Significant Works Entering Canon by Year</h2>
            <p class="hint">Verified original debut years (n = 115 dated significant works; 2021–2023 right-censored).</p>
            <div id="health-cadence-chart" class="viz-box" style="height:260px;"></div>
          </div>
          <div class="section-card" style="margin-block-end:0;">
            <h2>Fig. 2 — Empirical Post-Chapter Note Cues</h2>
            <p class="hint">Real tail-text audit across 243 opening corpora (97 notes in 62 works; distinguishes portal drops from author pauses).</p>
            <div id="health-notes-chart" class="viz-box" style="height:260px;"></div>
          </div>
        </div>

        <div class="section-card" style="margin-block-start:1rem;">
          <h2>Fig. 3 — Top Community-Voted MangaUpdates Trope Categories (n = 238 Matched Works)</h2>
          <p class="hint">Aggregate community votes from the official public MangaUpdates REST API v1.</p>
          <div id="health-cats-chart" class="viz-box" style="height:250px;"></div>
        </div>
      </div>
    </div>

    <!-- VIEW 6: PLATFORMS, IP, ACQUISITIONS & EARLY PRE-WUXIAWORLD TRACES -->
    <div role="tabpanel" aria-labelledby="t-platforms" hidden="until-found">
      <div class="panel-inner">
        <div class="parallel-grid">
          <div class="section-card" style="margin-block-end:0;">
            <h2>Empirical Licensing Footprint: CN vs. KR Debuts (N = 255)</h2>
            <p class="hint">Real DuckDB debut cohorts (2004–2025). Notice the abrupt flip to <strong>61.5% Korean</strong> in 2017–2020 right after the Qidian/Webnovel split.</p>
            <div id="platform-shift-chart" class="viz-box" style="height:270px;"></div>
          </div>
          <div class="section-card" style="margin-block-end:0;">
            <h2>Platform Consolidation &amp; Acquisitions Timeline</h2>
            <p class="hint">Click any corporate or community milestone to inspect its structural impact in the left sidebar.</p>
            <div id="platform-milestones-list" style="display:flex;flex-direction:column;gap:.4rem;max-block-size:270px;overflow-y:auto;"></div>
          </div>
        </div>

        <div class="section-card" style="margin-block-start:1rem;">
          <h2>Early Pre-Webnovel &amp; Pre-Acquisition Traces (Beyond Wuxiaworld, 1932–2015)</h2>
          <p class="hint">Tracing the unattributed worldbuilding substrate back to pre-webnovel Wuxia/Xianxia Ur-texts, pre-Wuxiaworld BBS/SPCNet fan translations, and early Wuxiaworld flagships removed after the 2017 Qidian split. Click any row to inspect.</p>
          <div tabindex="0" role="region" aria-label="Early traces table" class="table-wrapper" style="max-block-size:275px;">
            <table>
              <thead><tr><th>Year</th><th>Work</th><th>Lang</th><th>Origin Platform</th><th>Wuxiaworld Status</th><th>Role in Collective Substrate</th></tr></thead>
              <tbody id="early-traces-tbody"></tbody>
            </table>
          </div>
        </div>

        <div class="section-card">
          <h2>Two-Track Split: Track A (Export Canon) vs. Track B (Self-Publishing / Informal / Minor)</h2>
          <p class="hint">CN/KR platforms supply <strong>metadata-only</strong> minor-tier churn (JJWXC n=293, MU minor n=180); <strong>English text analysis</strong> compares Wuxiaworld (n=243) vs. minor Royal Road indie works (&lt;200 followers, n=172) so non-speaker researchers can directly verify prose.</p>
          <div class="parallel-grid">
            <div>
              <div id="track-split-chart" class="viz-box" style="height:245px;"></div>
            </div>
            <div>
              <div style="display:flex;gap:.35rem;flex-wrap:wrap;margin-block-end:.5rem;">
                <button type="button" class="btn primary" id="tb-btn-en" onclick="renderTrackBSample('en')">EN Minor Text (n=172)</button>
                <button type="button" class="btn" id="tb-btn-cn" onclick="renderTrackBSample('cn')">CN JJWXC Minor Meta (n=293)</button>
                <button type="button" class="btn" id="tb-btn-mu" onclick="renderTrackBSample('mu')">KR/CN Minor MU Meta (n=180)</button>
              </div>
              <div tabindex="0" role="region" aria-label="Track B minor sample table" class="table-wrapper" style="max-block-size:210px;">
                <table>
                  <thead id="track-b-thead"></thead>
                  <tbody id="track-b-tbody"></tbody>
                </table>
              </div>
            </div>
          </div>
        </div>

        <div class="section-card">
          <h2>RQ5: Piracy, Informal Translation &amp; Transnational Outreach (Non-Source Languages)</h2>
          <p class="hint">Measured ethically without scraping pirate sites: <strong>CC0 Wikidata multilingual Wikipedia sitelinks</strong> (17 flagship CN/KR works, excluding ZH/KO/JA) paired with <strong>Kakao P.CoK (&gt;1B takedowns)</strong> &amp; Yuewen enforcement reports. Notice massive <strong>ES, FR, ID, IT, UK, VI, AR</strong> footprints despite minimal official prose localization.</p>
          <div class="parallel-grid">
            <div>
              <div id="rq2-langs-chart" class="viz-box" style="height:245px;"></div>
            </div>
            <div id="rq2-benchmarks-list" style="display:flex;flex-direction:column;gap:.45rem;max-block-size:245px;overflow-y:auto;"></div>
          </div>
        </div>

        <div class="section-card">
          <h2>Platform Copyright, IP Ownership &amp; Harvest-Time TDM Provenance</h2>
          <p class="hint" id="provenance-timestamp-hint">Timestamped robots.txt snapshots archived at harvest time.</p>
          <div tabindex="0" role="region" aria-label="Copyright and TDM provenance table" class="table-wrapper">
            <table>
              <thead><tr><th>Platform</th><th>Corporate Owner</th><th>IP &amp; Monetization Model</th><th>Research TDM Posture</th><th>Robots.txt Proof</th></tr></thead>
              <tbody id="copyright-tbody"></tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  </main>
</div>

<script>
const DATA = __DATA_JSON__;

// Header stats
document.getElementById("header-stats").innerHTML = [
  `<strong>${DATA.stats.total_works}</strong> Wuxiaworld works`,
  `<strong>${DATA.stats.total_chapters}</strong> opening chs (${(DATA.stats.total_words / 1e6).toFixed(2)}M words)`,
  `<strong>${DATA.stats.total_comments}</strong> comments`,
  `<strong>${DATA.stats.first_offset_slope} w/yr</strong> fast-forwarding`,
].map(s => `<span class="stat-chip">${s}</span>`).join("");

// Parse AIF nodes & attacks
const iNodes = DATA.xaif.AIF.nodes.filter(n => n.type === "I");
const iMap = Object.fromEntries(iNodes.map(n => [n.nodeID, n]));
const caNodes = DATA.xaif.AIF.nodes.filter(n => n.type === "CA");
const baseAttacks = caNodes.map(ca => {
  const inc = DATA.xaif.AIF.edges.find(e => e.toID === ca.nodeID);
  const out = DATA.xaif.AIF.edges.find(e => e.fromID === ca.nodeID);
  return { id: ca.nodeID, attacker: inc?.fromID, target: out?.toID, type: ca.attackType, rationale: ca.text };
}).filter(a => a.attacker && a.target);

// Global reactive clustering state
const state = {
  drilledWorldId: null,
  minCloseness: 0.50,
  aggregateNested: false,
  strictDung: true,
  excludeSingleAuthor: true,
  requireRootCause: true,
  activeTier: "all",
  dungResult: null,
  derivedClusters: [],
};

// Accessible Tabs
const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
const panels = Array.from(document.querySelectorAll('[role="tabpanel"]'));
function selectTab(tab) {
  tabs.forEach((t, i) => {
    const on = t === tab;
    t.setAttribute("aria-selected", String(on));
    if (on) { panels[i].removeAttribute("hidden"); panels[i].setAttribute("tabindex", "0"); }
    else { panels[i].setAttribute("hidden", "until-found"); panels[i].removeAttribute("tabindex"); }
  });
  setTimeout(() => {
    if (worldsCy && !state.drilledWorldId) { worldsCy.resize(); worldsCy.fit(undefined, 28); }
    if (dungCy) { dungCy.resize(); dungCy.fit(undefined, 24); }
    if (pubChart) pubChart.resize();
    if (narChart) narChart.resize();
    if (parallelClustersChart) parallelClustersChart.resize();
    if (compareChart) compareChart.resize();
    if (healthCadenceChart) healthCadenceChart.resize();
    if (healthNotesChart) healthNotesChart.resize();
    if (healthCatsChart) healthCatsChart.resize();
    if (platformShiftChart) platformShiftChart.resize();
    if (trackSplitChart) trackSplitChart.resize();
    if (rq2LangsChart) rq2LangsChart.resize();
    syncSidebarToTab(tab.id);
  }, 45);
}

function syncSidebarToTab(tabId) {
  if (tabId === "t-worlds") {
    if (state.drilledWorldId) {
      const w = DATA.worlds.find(x => x.id === state.drilledWorldId);
      if (w) renderDrilledSidebar(w);
    } else {
      inspectRoot();
    }
  } else if (tabId === "t-builder") {
    if (state.derivedClusters.length) inspectClusterMetrics(state.derivedClusters[0].worldId);
    else inspectRoot();
  } else if (tabId === "t-compare") {
    if (window._cmpRows && window._cmpRows.length) inspectComparativeItem(window._cmpRows[0]);
  } else if (tabId === "t-tropes") {
    inspectTropesGuide();
  } else if (tabId === "t-health") {
    inspectHealthEconomics();
  } else if (tabId === "t-platforms") {
    inspectPlatformOverview();
  }
}

function inspectTropesGuide() {
  setSidebar(`
    <p class="sidebar-kicker">4-Tier Trope Classification</p>
    <h2>What Each Trope Tier Actually Informs</h2>
    <p>Generic labels like <em>Cultivation</em> do not establish lineage—only lower, more specific tiers carry diagnostic power:</p>
    <div class="meta-grid">
      <div class="meta-box"><div class="k">Tier 0 · Domain</div><div class="v">Coarse separation only</div></div>
      <div class="meta-box"><div class="k">Tier 1 · Substrate</div><div class="v">Fast-forwarding literacy</div></div>
      <div class="meta-box"><div class="k">Tier 2 · Mechanic</div><div class="v">Fuzzy closeness</div></div>
      <div class="meta-box"><div class="k">Tier 3 · Plot-Arc</div><div class="v">Sufficient lineage cue</div></div>
    </div>
    <h3>Murim / Historic Sects Fork</h3>
    <p><strong>${DATA.murim_works.length} / ${DATA.stats.total_works}</strong> Wuxiaworld works share named historic martial institutions (<em>Wudang, Shaolin, Mount Hua, Tang Clan, Heavenly Demon Cult</em>), testing <strong>Coexistent Shared History</strong> vs. <strong>Parallel Counterfactual Rewriting</strong>.</p>
  `);
}
tabs.forEach((t, i) => {
  t.addEventListener("click", () => selectTab(t));
  t.addEventListener("keydown", e => {
    if (e.key === "ArrowRight") { const n = tabs[(i + 1) % tabs.length]; n.focus(); selectTab(n); }
    if (e.key === "ArrowLeft") { const p = tabs[(i - 1 + tabs.length) % tabs.length]; p.focus(); selectTab(p); }
  });
});
panels.forEach((p, i) => p.addEventListener("beforematch", () => selectTab(tabs[i])));

// Exact Dung Solver
function solveDung(ids, attacks) {
  const attOf = Object.fromEntries(ids.map(id => [id, new Set()]));
  const tgtOf = Object.fromEntries(ids.map(id => [id, new Set()]));
  attacks.forEach(a => { if (attOf[a.target] && tgtOf[a.attacker]) { attOf[a.target].add(a.attacker); tgtOf[a.attacker].add(a.target); } });
  const def = (id, S) => [...attOf[id]].every(att => [...attOf[att]].some(d => S.has(d)));
  let gr = new Set();
  while (true) {
    const nx = new Set(ids.filter(id => def(id, gr)));
    if (nx.size === gr.size && [...nx].every(x => gr.has(x))) break;
    gr = nx;
  }
  const lab = {};
  ids.forEach(id => { lab[id] = gr.has(id) ? "IN" : ([...attOf[id]].some(a => gr.has(a)) ? "OUT" : "UNDEC"); });
  const stables = [];
  (function bt(idx, cur) {
    if (idx === ids.length) {
      if (ids.every(id => cur.has(id) || [...attOf[id]].some(a => cur.has(a)))) stables.push([...cur].sort());
      return;
    }
    const c = ids[idx];
    if (!attOf[c].has(c) && ![...tgtOf[c]].some(x => cur.has(x)) && ![...attOf[c]].some(x => cur.has(x))) {
      cur.add(c); bt(idx + 1, cur); cur.delete(c);
    }
    bt(idx + 1, cur);
  })(0, new Set());
  return { lab, stables };
}

function generateDynamicClusterName(bucket, members) {
  const dated = members.filter(m => m.start != null).sort((a, b) => a.start - b.start);
  const anchor = (dated[0] || members[0])?.title?.split("(")[0]?.trim() || bucket.short;
  const shortAnchor = anchor.length > 22 ? anchor.slice(0, 21) + "…" : anchor;
  // Compute dominant tag across active members
  const tagCounts = {};
  members.forEach(m => {
    (DATA.story_details[m.id]?.tags || []).forEach(t => {
      if (!["Chinese", "Korean", "Completed", "Web Novel", "Action", "Adventure"].includes(t)) {
        tagCounts[t] = (tagCounts[t] || 0) + 1;
      }
    });
  });
  const topTag = Object.entries(tagCounts).sort((a, b) => b[1] - a[1])[0]?.[0] || bucket.short;
  const modePrefix = state.aggregateNested && bucket.sourceWorlds.length > 1
    ? "Unified"
    : (state.strictDung ? "Strict" : "Fuzzy");
  return `${modePrefix}: ${shortAnchor} · ${topTag}`;
}

// Recompute live clusters from general Split/Aggregate policies + Dung AF constraints
function recomputeLiveSystem() {
  // Map general structural policies to formal Dung objection types
  const enabledObjs = new Set();
  if (state.strictDung) enabledObjs.add("obj-thief-vrmmo-not-abduction");
  if (state.excludeSingleAuthor) enabledObjs.add("obj-same-author-ergen");
  if (state.requireRootCause) enabledObjs.add("obj-surface-mechanic-desolate");

  const active = iNodes.filter(n => n.argKind !== "undercutting_objection" || enabledObjs.has(n.nodeID));
  const ids = active.map(n => n.nodeID);
  const idSet = new Set(ids);
  const atts = baseAttacks.filter(a => idSet.has(a.attacker) && idSet.has(a.target));
  const res = solveDung(ids, atts);
  state.dungResult = { active, atts, ...res };

  // Build world buckets (optionally aggregating nested sub-planes like Murim -> Cultivation Cosmos)
  const buckets = [];
  const bucketMap = {};
  DATA.worlds.forEach(w => {
    const mergeIntoParent = state.aggregateNested && w.parent !== DATA.root.id && bucketMap[w.parent];
    if (mergeIntoParent) {
      bucketMap[w.parent].sourceWorlds.push(w);
      bucketMap[w.parent].works.push(...w.works);
      bucketMap[w.parent].timeline_links = [...(bucketMap[w.parent].timeline_links || []), ...(w.timeline_links || [])];
      bucketMap[w.parent].short = `${bucketMap[w.parent].short} + ${w.short}`;
    } else {
      const b = { ...w, sourceWorlds: [w], works: [...w.works], timeline_links: [...(w.timeline_links || [])] };
      buckets.push(b);
      bucketMap[w.id] = b;
    }
  });

  const derived = [];
  buckets.forEach(w => {
    const members = w.works.filter(wk => {
      if (wk.closeness < state.minCloseness) return false;
      if (!state.strictDung) return true;
      if (wk.arg_id && res.lab[wk.arg_id]) return res.lab[wk.arg_id] !== "OUT";
      return wk.dung_in;
    });
    if (members.length > 0) {
      const dets = members.map(m => DATA.story_details[m.id]).filter(Boolean);
      const authors = new Set(dets.map(d => d.author).filter(a => a && a !== "Unknown"));
      const harvestedWords = dets.reduce((s, d) => s + (d.chapters || 0) * 2000, 0);
      const avgMetric = key => {
        const vals = dets.map(d => d[key]).filter(v => v != null && v > 0);
        return vals.length ? (vals.reduce((a, b) => a + b, 0) / vals.length) : null;
      };
      const dated = members.filter(m => m.start != null);
      const minYr = dated.length ? Math.min(...dated.map(m => m.start)) : null;
      const maxYr = dated.length ? Math.max(...dated.map(m => m.end || m.start)) : null;
      const dynName = generateDynamicClusterName(w, members);
      derived.push({
        worldId: w.id,
        parent: w.parent,
        sourceWorldIds: w.sourceWorlds.map(sw => sw.id),
        name: dynName,
        short: dynName,
        baseName: w.name,
        color: w.color,
        ontology: w.ontology,
        root_cause: w.root_cause,
        parsimony_note: w.parsimony_note,
        timeline_links: w.timeline_links,
        allWorks: w.works,
        members,
        datedCount: dated.length,
        distinctAuthors: authors.size,
        harvestedWords,
        estWords: members.length * 1600000,
        minYr,
        maxYr,
        span: minYr ? `${minYr}–${maxYr}` : "undated",
        avgStaging: avgMetric("staging_ratio"),
        avgMattr: avgMetric("mattr"),
        avgInfo: avgMetric("info_density"),
        avgProg: avgMetric("chapter_progression"),
      });
    }
  });
  state.derivedClusters = derived;

  const totalDerivedWorks = derived.reduce((s, c) => s + c.members.length, 0);
  document.getElementById("live-cluster-badge").innerHTML =
    `<span class="pill blue">${derived.length} parallel clusters</span><span class="pill IN">${totalDerivedWorks} works</span><span class="pill violet">${res.stables.length} Stable Config${res.stables.length === 1 ? "" : "s"}</span>`;

  renderWorldsGraph();
  if (state.drilledWorldId) renderDrilledWorld(state.drilledWorldId);
  renderBuilderView();
  renderComparativeView();
}

function inspectClusterMetrics(worldId) {
  const c = state.derivedClusters.find(x => x.worldId === worldId);
  if (!c) return;
  setSidebar(`
    <p class="sidebar-kicker">Inspectable Cluster Metrics</p>
    <h2 style="color:${c.color};">${c.name}</h2>
    <div class="meta-grid">
      <div class="meta-box"><div class="k">Active Works</div><div class="v">${c.members.length} (${c.datedCount} dated)</div></div>
      <div class="meta-box"><div class="k">Distinct Authors</div><div class="v">${c.distinctAuthors}</div></div>
      <div class="meta-box"><div class="k">Verified Span</div><div class="v">${c.span}</div></div>
      <div class="meta-box"><div class="k">Est. Full Scale</div><div class="v">~${(c.estWords / 1e6).toFixed(1)}M words</div></div>
      <div class="meta-box"><div class="k">Avg. Boyd Staging</div><div class="v">${c.avgStaging != null ? c.avgStaging.toFixed(4) : "n/a"}</div></div>
      <div class="meta-box"><div class="k">Avg. MATTR Density</div><div class="v">${c.avgMattr != null ? c.avgMattr.toFixed(4) : "n/a"}</div></div>
      <div class="meta-box"><div class="k">Avg. Info Density</div><div class="v">${c.avgInfo != null ? c.avgInfo.toFixed(4) : "n/a"}</div></div>
      <div class="meta-box"><div class="k">Avg. Ch. Progression</div><div class="v">${c.avgProg != null ? c.avgProg.toFixed(4) : "n/a"}</div></div>
    </div>
    <h3>Shared Root Cause</h3>
    <p>${c.root_cause}</p>
    <button type="button" class="btn primary" style="width:100%;margin-block:.5rem;" onclick="drillIntoWorld('${c.worldId}')">Open Parallel Timelines for This Cluster →</button>
    <h3>Active Member Works (${c.members.length})</h3>
    ${c.members.slice(0, 15).map(m => `
      <button type="button" class="list-item" onclick="inspectStory('${c.worldId}','${m.id}')">
        <strong>${m.title}</strong>
        <div style="font-size:.75rem;color:var(--muted);">${m.start ? `${m.start}${m.end ? '–'+m.end : ''}` : 'undated'} · closeness c=${m.closeness.toFixed(2)}</div>
      </button>
    `).join("")}
  `);
}

// Left 1/3 Sidebar Inspector
function setSidebar(html) { document.getElementById("sidebar-content").innerHTML = html; }

function inspectRoot() {
  setSidebar(`
    <p class="sidebar-kicker">Parsimonious Root</p>
    <h2>${DATA.root.name}</h2>
    <p>${DATA.root.desc}</p>
    <h3>Click a Universe to Drill In</h3>
    ${DATA.worlds.map(w => `
      <button type="button" class="list-item" onclick="drillIntoWorld('${w.id}')">
        <strong style="color:${w.color};">●</strong> <strong>${w.name}</strong>
        <div style="font-size:.76rem;color:var(--muted);">${w.works.length} works · open parallel timelines →</div>
      </button>
    `).join("")}
  `);
}

function inspectConflict(conflictId) {
  const c = DATA.universe_conflicts.find(x => x.id === conflictId);
  if (!c) return;
  const wa = DATA.worlds.find(w => w.id === c.world_a);
  const wb = DATA.worlds.find(w => w.id === c.world_b);
  setSidebar(`
    <p class="sidebar-kicker">Inter-Universe Conflict</p>
    <span class="pill OUT">CANNOT COEXIST</span>
    <h2>${c.title}</h2>
    <div class="meta-grid">
      <div class="meta-box"><div class="k">Universe A</div><div class="v" style="color:${wa.color};">${wa.short}</div></div>
      <div class="meta-box"><div class="k">Universe B</div><div class="v" style="color:${wb.color};">${wb.short}</div></div>
    </div>
    <h3>Ontological Contradiction</h3>
    <p>${c.summary}</p>
    <button type="button" class="list-item" onclick="drillIntoWorld('${wa.id}')">Drill into ${wa.short} →</button>
    <button type="button" class="list-item" onclick="drillIntoWorld('${wb.id}')">Drill into ${wb.short} →</button>
  `);
}

function inspectStory(worldId, storyId) {
  const w = DATA.worlds.find(x => x.id === worldId);
  const wk = w?.works.find(x => x.id === storyId);
  const det = DATA.story_details[storyId] || {};
  const arg = wk?.arg_id ? iMap[wk.arg_id] : null;
  const liveLab = (wk?.arg_id && state.dungResult?.lab[wk.arg_id]) || (wk?.dung_in ? "IN" : "UNDEC");
  setSidebar(`
    <p class="sidebar-kicker">${w ? w.name : "Work"}</p>
    <h2>${det.title || wk?.title || storyId}</h2>
    <div style="margin-block-end:.5rem;">
      <a href="${det.url || '#'}" target="_blank" rel="noopener noreferrer" class="btn primary" style="display:inline-block;text-decoration:none;font-size:.78rem;padding:.28rem .65rem;">Open on Wuxiaworld ↗</a>
    </div>
    <div>
      <span class="pill ${liveLab}">${liveLab}</span>
      <span class="pill blue">Closeness c=${wk ? wk.closeness.toFixed(2) : "n/a"}</span>
      <span class="pill violet">${(det.language || "zh").toUpperCase()}</span>
      <span class="pill ${wk?.evidence === 'comment_seeded' ? 'IN' : 'UNDEC'}">${wk?.evidence === 'comment_seeded' ? 'Comment-Seeded' : 'Text-Classified'}</span>
      <span class="pill ${det.status === 'CANCELLED' ? 'OUT' : (det.status === 'FINISHED' ? 'IN' : 'UNDEC')}">${(det.status || 'unknown').toUpperCase()}</span>
    </div>
    <div class="meta-grid">
      <div class="meta-box"><div class="k">Publication Span</div><div class="v">${wk ? `${wk.start}–${wk.end}` : "?"}</div></div>
      <div class="meta-box"><div class="k">Narrative Span</div><div class="v">${wk?.diegetic_label || "?"}</div></div>
      <div class="meta-box"><div class="k">Boyd Staging Ratio</div><div class="v">${det.staging_ratio != null ? det.staging_ratio.toFixed(4) : "n/a"}</div></div>
      <div class="meta-box"><div class="k">Author</div><div class="v">${det.author || "Unknown"}</div></div>
    </div>
    ${det.sects && det.sects.length ? `<h3>Detected Historic Sects</h3><div>${det.sects.map(s => `<span class="pill violet">${s}</span>`).join("")}</div>` : ""}
    <h3>Opening-Chapter Quote</h3>
    <blockquote>${det.quote || "(No quote available)"}</blockquote>
    ${arg ? `<h3>Linked Argument (<code>${arg.nodeID}</code>)</h3><p>${arg.justificationSummary}</p>` : ""}
    ${w ? `<button type="button" class="list-item" onclick="drillIntoWorld('${w.id}')">← Back to ${w.short} Overview</button>` : ""}
  `);
}

function inspectArgument(argId) {
  const n = iMap[argId];
  if (!n) return;
  const liveLab = state.dungResult?.lab[argId] || n.groundedLabel;
  const inc = baseAttacks.filter(a => a.target === argId);
  const out = baseAttacks.filter(a => a.attacker === argId);
  setSidebar(`
    <p class="sidebar-kicker">Formal Argument (${n.argKind})</p>
    <h2><code>${n.nodeID}</code> <span class="pill ${liveLab}">${liveLab}</span></h2>
    <p><strong>${n.text}</strong></p>
    ${n.sharedRootCause ? `<h3>Shared Root Cause</h3><p>${n.sharedRootCause}</p>` : ""}
    <h3>Justification</h3>
    <p>${n.justificationSummary}</p>
    ${(n.textualQuotes && n.textualQuotes.length) ? `<h3>Opening-Chapter Quotes</h3>` + n.textualQuotes.map(q => `<blockquote>${q}</blockquote>`).join("") : ""}
    ${inc.length ? `<h3>Attacked By</h3><ul>` + inc.map(a => `<li><code>${a.attacker}</code>: ${a.rationale}</li>`).join("") + `</ul>` : ""}
    ${out.length ? `<h3>Attacks</h3><ul>` + out.map(a => `<li><code>${a.target}</code>: ${a.rationale}</li>`).join("") + `</ul>` : ""}
  `);
}

// VIEW 1: Possible Worlds Graph + Click-In Drill-Down
let worldsCy = null;
let pubChart = null;
let narChart = null;

function renderWorldsGraph() {
  const r = DATA.root;
  const elements = [
    { data: { id: r.id, label: "PARSIMONIOUS ROOT\\nBaseline Earth +\\nConnected Cosmos", kind: "root", border: "#334155", bg: "#f8fafc", bw: 2 }, position: { x: 115, y: 185 } },
  ];
  const posMap = {
    "world-vrmmo": { x: 380, y: 65 },
    "world-xianxia": { x: 380, y: 180 },
    "world-murim": { x: 675, y: 180 },
    "world-infinite": { x: 380, y: 295 },
    "world-dark-fantasy": { x: 675, y: 295 },
  };
  // Render LIVE derived clusters from View 2 (dynamically named, merged, or pruned!)
  const activeClusterIds = new Set(state.derivedClusters.map(c => c.worldId));
  state.derivedClusters.forEach(c => {
    const parentId = activeClusterIds.has(c.parent) ? c.parent : r.id;
    elements.push({
      data: {
        id: c.worldId,
        label: `${c.name}\\n(${c.members.length} active · ${c.span})`,
        kind: "world",
        border: c.color,
        bg: "#ffffff",
        bw: 2.4,
      },
      position: posMap[c.worldId] || { x: 400, y: 180 },
    });
    elements.push({ data: { id: `br-${c.worldId}`, source: parentId, target: c.worldId, kind: "branch" } });
  });

  // Draw conflict lines between active incompatible clusters (respecting Strict Dung Split!)
  if (state.strictDung) {
    DATA.universe_conflicts.forEach(c => {
      const src = state.derivedClusters.find(dc => dc.sourceWorldIds.includes(c.world_a))?.worldId;
      const tgt = state.derivedClusters.find(dc => dc.sourceWorldIds.includes(c.world_b))?.worldId;
      if (src && tgt && src !== tgt) {
        elements.push({ data: { id: c.id, source: src, target: tgt, kind: "conflict", label: "⚔ Conflict" } });
      }
    });
  }

  if (worldsCy) worldsCy.destroy();
  worldsCy = cytoscape({
    container: document.getElementById("worlds-cy"),
    elements,
    layout: { name: "preset", fit: true, padding: 28 },
    userZoomingEnabled: false,
    style: [
      {
        selector: "node",
        style: {
          "shape": "round-rectangle", "width": 205, "height": 62, "label": "data(label)",
          "text-wrap": "wrap", "text-max-width": 190, "text-valign": "center", "text-halign": "center",
          "font-size": 11, "font-weight": 600, "color": "#0f172a", "background-color": "data(bg)",
          "border-color": "data(border)", "border-width": "data(bw)", "padding": "6px",
        },
      },
      { selector: 'node[kind="root"]', style: { "width": 175, "font-size": 10.5 } },
      {
        selector: 'edge[kind="branch"]',
        style: { "width": 2, "line-color": "#94a3b8", "curve-style": "taxi", "taxi-direction": "rightward", "target-arrow-shape": "triangle", "target-arrow-color": "#94a3b8", "arrow-scale": 0.9 },
      },
      {
        selector: 'edge[kind="conflict"]',
        style: {
          "width": 2.4, "line-color": "#dc2626", "line-style": "dashed",
          "curve-style": "unbundled-bezier", "control-point-distances": [115], "control-point-weights": [0.5],
          "label": "data(label)", "font-size": 10, "font-weight": 700, "color": "#dc2626",
          "text-background-color": "#fef2f2", "text-background-opacity": 1, "text-background-padding": "4px",
          "text-border-color": "#fecaca", "text-border-width": 1, "text-border-opacity": 1,
        },
      },
    ],
  });
  worldsCy.on("tap", "node", evt => {
    const id = evt.target.id();
    if (id === DATA.root.id) inspectRoot();
    else drillIntoWorld(id);
  });
  worldsCy.on("tap", 'edge[kind="conflict"]', evt => inspectConflict(evt.target.id()));
}

function renderDrilledSidebar(w) {
  const relConflicts = DATA.universe_conflicts.filter(c => c.world_a === w.id || c.world_b === w.id);
  setSidebar(`
    <p class="sidebar-kicker">Drilled-In Universe</p>
    <h2 style="color:${w.color};">${w.name}</h2>
    <p><strong>Root Cause:</strong> ${w.root_cause}</p>
    <p style="color:var(--muted);">${w.parsimony_note}</p>
    ${relConflicts.length ? `<h3>Cannot Coexist With</h3>` + relConflicts.map(c => `<button type="button" class="list-item" onclick="inspectConflict('${c.id}')"><span class="pill OUT">CONFLICT</span> ${c.title}</button>`).join("") : ""}
    <h3>Works in This Universe</h3>
    ${w.works.slice(0, 20).map(wk => {
      const liveLab = (wk.arg_id && state.dungResult?.lab[wk.arg_id]) || (wk.dung_in ? "IN" : "UNDEC");
      return `<button type="button" class="list-item" onclick="inspectStory('${w.id}','${wk.id}')"><span class="pill ${liveLab}">${liveLab}</span> <strong>${wk.title}</strong><div style="font-size:.76rem;color:var(--muted);">${wk.start ? `${wk.start}${wk.end ? '–'+wk.end : ''}` : 'undated'}${wk.diegetic_label ? ' · '+wk.diegetic_label : ''}</div></button>`;
    }).join("")}
  `);
}

function drillIntoWorld(worldId) {
  state.drilledWorldId = worldId;
  selectTab(document.getElementById("t-worlds"));
  document.getElementById("worlds-overview-pane").hidden = true;
  document.getElementById("world-drilldown-pane").hidden = false;
  renderDrilledWorld(worldId);

  const w = DATA.worlds.find(x => x.id === worldId);
  if (w) renderDrilledSidebar(w);
}

function closeWorldDrilldown() {
  state.drilledWorldId = null;
  document.getElementById("world-drilldown-pane").hidden = true;
  document.getElementById("worlds-overview-pane").hidden = false;
  setTimeout(() => { if (worldsCy) { worldsCy.resize(); worldsCy.fit(undefined, 28); } }, 30);
  inspectRoot();
}

function renderDrilledWorld(worldId) {
  const c = state.derivedClusters.find(x => x.worldId === worldId);
  const w = c ? { id: c.worldId, name: c.name, short: c.short, color: c.color, works: c.allWorks, timeline_links: c.timeline_links } : DATA.worlds.find(x => x.id === worldId);
  if (!w) return;
  document.getElementById("drill-world-title").innerHTML = `<span style="color:${w.color};">●</span> ${w.name}`;
  document.getElementById("drill-world-switcher").innerHTML = state.derivedClusters.map(x =>
    `<button type="button" class="btn ${x.worldId === worldId ? 'active' : ''}" onclick="drillIntoWorld('${x.worldId}')">${x.short.slice(0, 26)}</button>`
  ).join("");

  const ordered = [...w.works]
    .filter(wk => wk.start != null)
    .sort((a, b) => a.start - b.start);
  const undated = [...w.works].filter(wk => wk.start == null).sort((a, b) => b.closeness - a.closeness);

  document.getElementById("undated-works-card").hidden = undated.length === 0;
  document.getElementById("undated-works-heading").textContent = `Undated Harvested Works in ${w.short} (${undated.length} works awaiting verified original dates)`;
  document.getElementById("undated-works-list").innerHTML = undated.map(wk => {
    const det = DATA.story_details[wk.id] || {};
    const stg = det.staging_ratio != null ? ` · Stg ${det.staging_ratio.toFixed(2)}` : "";
    return `<button type="button" class="btn" style="font-weight:500;font-size:.78rem;" onclick="inspectStory('${w.id}','${wk.id}')">${wk.title}<span style="color:var(--muted);"> (c=${wk.closeness.toFixed(2)}${stg})</span></button>`;
  }).join("");

  const categories = ordered.map(wk => wk.title);
  const h = Math.max(220, ordered.length * 42 + 80) + "px";
  const pubEl = document.getElementById("pub-chart");
  const narEl = document.getElementById("nar-chart");
  pubEl.style.height = h;
  narEl.style.height = h;
  if (!pubChart) pubChart = echarts.init(pubEl); else pubChart.resize();
  if (!narChart) narChart = echarts.init(narEl); else narChart.resize();

  const filterReason = wk => {
    if (wk.closeness < state.minCloseness) return "Grey: below Fuzzy Closeness threshold";
    if (state.strictDung) {
      if (wk.arg_id && state.dungResult?.lab[wk.arg_id] === "OUT") return `Grey: defeated OUT by Dung objection (${wk.arg_id})`;
      if (!wk.arg_id && !wk.dung_in) return "Grey: excluded by Strict Dung Filter (unverified text-classified work)";
    }
    return "Active IN current cluster";
  };
  const isWorkActive = wk => filterReason(wk).startsWith("Active");

  // Left chart: Publication Timeline (Verified original years only)
  pubChart.setOption({
    animationDuration: 250,
    tooltip: {
      trigger: "item", appendToBody: true, confine: true,
      backgroundColor: "#fff", borderColor: "#cbd5e1", textStyle: { color: "#0f172a", fontSize: 12 },
      formatter: p => {
        const wk = ordered[p.dataIndex];
        const spanStr = wk.end ? `${wk.start}–${wk.end}` : `${wk.start} (debut verified, end unknown)`;
        return `<strong>${wk.title}</strong><br/>Original Published: ${spanStr}<br/>Closeness: c=${wk.closeness.toFixed(2)}<br/><em>${filterReason(wk)}</em>`;
      },
    },
    grid: { left: 175, right: 25, top: 24, bottom: 34 },
    xAxis: { type: "value", min: 2006, max: 2026, interval: 4, axisLabel: { color: "#475569", fontSize: 10.5 }, splitLine: { lineStyle: { color: "#e2e8f0" } } },
    yAxis: { type: "category", data: categories, inverse: true, axisLabel: { color: "#0f172a", fontWeight: 600, fontSize: 10.5, width: 160, overflow: "truncate" } },
    series: [{
      type: "custom",
      renderItem: (params, api) => {
        const idx = params.dataIndex, wk = ordered[idx];
        const s = api.coord([api.value(1), idx]);
        const hasEnd = wk.end != null;
        const e = hasEnd ? api.coord([api.value(2), idx]) : [s[0] + 10, s[1]];
        const active = isWorkActive(wk);
        if (!hasEnd) {
          // Point marker for debut-only verified date (no fabricated end date!)
          return {
            type: "circle",
            shape: { cx: s[0], cy: s[1], r: 7 },
            style: { fill: active ? w.color : "#cbd5e1", opacity: active ? 0.92 : 0.7 },
          };
        }
        return {
          type: "rect",
          shape: { x: s[0], y: s[1] - 10, width: Math.max(12, e[0] - s[0]), height: 20, r: 5 },
          style: { fill: active ? w.color : "#cbd5e1", opacity: active ? 0.88 : 0.7 },
        };
      },
      data: ordered.map((wk, idx) => [idx, wk.start, wk.end || wk.start]),
    }],
  }, true);
  pubChart.off("click");
  pubChart.on("click", p => inspectStory(w.id, ordered[p.dataIndex].id));

  // Right chart: Parallel Narrative Timeline (Verified diegetic spans only, Auto Log10)
  const validSpans = ordered.map(wk => wk.diegetic_years).filter(v => v != null && v > 0);
  const useLog = validSpans.length > 0 && (Math.max(...validSpans) / Math.min(...validSpans) > 50 || Math.max(...validSpans) >= 500);
  document.getElementById("nar-chart-title").innerHTML = `Narrative Timeline <span class="pill ${useLog ? 'violet' : 'blue'}">${useLog ? 'Log₁₀ Scale' : 'Linear Years'}</span>`;
  narChart.setOption({
    animationDuration: 250,
    tooltip: {
      trigger: "item", appendToBody: true, confine: true,
      backgroundColor: "#fff", borderColor: "#cbd5e1", textStyle: { color: "#0f172a", fontSize: 12 },
      formatter: p => {
        const wk = ordered[p.dataIndex];
        return `<strong>${wk.title}</strong><br/>Narrative Span: ${wk.diegetic_label || "Unverified"}<br/><em>${filterReason(wk)}</em>`;
      },
    },
    grid: { left: 16, right: 110, top: 24, bottom: 34 },
    xAxis: {
      type: useLog ? "log" : "value", logBase: 10, min: useLog ? 1 : 0,
      axisLabel: { color: "#475569", fontSize: 10.5, formatter: v => (v >= 1e9 ? (v/1e9)+"B" : v >= 1e6 ? (v/1e6)+"M" : v >= 1e3 ? (v/1e3)+"k" : v) + "y" },
      splitLine: { lineStyle: { color: "#e2e8f0" } },
    },
    yAxis: { type: "category", data: categories, inverse: true, axisLabel: { show: false }, axisLine: { lineStyle: { color: "#cbd5e1" } } },
    series: [{
      type: "bar", barWidth: 20,
      data: ordered.map(wk => {
        const active = isWorkActive(wk);
        return {
          value: wk.diegetic_years || null,
          itemStyle: { color: active ? "#7c3aed" : "#cbd5e1", opacity: active ? 0.85 : 0.7, borderRadius: [0, 5, 5, 0] },
          label: { show: wk.diegetic_years != null, position: "right", color: "#475569", fontSize: 10, formatter: wk.diegetic_label || "" },
        };
      }),
    }],
  }, true);
  narChart.off("click");
  narChart.on("click", p => inspectStory(w.id, ordered[p.dataIndex].id));

  // Lineage chips
  const wTitle = id => (w.works.find(x => x.id === id)?.title || id);
  document.getElementById("drill-links-bar").innerHTML = (w.timeline_links || []).map(lk => {
    const liveStatus = (lk.arg_id && state.dungResult?.lab[lk.arg_id]) || lk.status;
    return `<button type="button" class="btn" style="font-weight:500;" onclick="${lk.arg_id ? `inspectArgument('${lk.arg_id}')` : `inspectStory('${w.id}','${lk.to}')`}"><span class="pill ${liveStatus}" style="margin:0 .3rem 0 0;">${liveStatus}</span>${wTitle(lk.from)} → ${wTitle(lk.to)}</button>`;
  }).join("") || `<span style="font-size:.82rem;color:var(--muted);">No formal lineage edges coded in this universe yet.</span>`;
}

// VIEW 2: General Parallel Clusters Timeline + Split/Aggregate + Dung AF
let dungCy = null;
let parallelClustersChart = null;
function renderBuilderView() {
  const { active, atts, lab, stables } = state.dungResult;
  document.getElementById("builder-semantics-banner").innerHTML =
    `<strong>Dung Stable Configurations:</strong> <span class="pill blue">${stables.length}</span> &nbsp;` +
    stables.map((ext, i) => `<strong>Config ${i + 1}:</strong> <code>${ext.filter(id => iMap[id].argKind === "lineage_claim").join(", ")}</code>`).join(" &nbsp;|&nbsp; ");

  // 1. Parallel Clusters Timeline (ECharts Gantt across clusters)
  const datedClusters = state.derivedClusters.filter(c => c.minYr != null);
  const pcEl = document.getElementById("parallel-clusters-chart");
  pcEl.style.height = Math.max(210, datedClusters.length * 48 + 70) + "px";
  if (!parallelClustersChart) parallelClustersChart = echarts.init(pcEl); else parallelClustersChart.resize();

  parallelClustersChart.setOption({
    animationDuration: 250,
    tooltip: {
      trigger: "item", appendToBody: true, confine: true,
      backgroundColor: "#fff", borderColor: "#cbd5e1", textStyle: { color: "#0f172a", fontSize: 12 },
      formatter: p => {
        const c = datedClusters[p.dataIndex];
        return `<strong>${c.name}</strong><br/>Verified Span: ${c.span}<br/>Works: ${c.members.length} (${c.distinctAuthors} authors)<br/>Est. Scale: ~${(c.estWords / 1e6).toFixed(1)}M words` +
               (c.avgStaging != null ? `<br/>Avg. Staging: ${c.avgStaging.toFixed(3)} · MATTR: ${c.avgMattr?.toFixed(3) ?? 'n/a'}` : "");
      },
    },
    grid: { left: 195, right: 105, top: 24, bottom: 34 },
    xAxis: { type: "value", min: 2006, max: 2026, interval: 2, axisLabel: { color: "#475569", fontSize: 10.5 }, splitLine: { lineStyle: { color: "#e2e8f0" } } },
    yAxis: { type: "category", data: datedClusters.map(c => c.short), inverse: true, axisLabel: { color: "#0f172a", fontWeight: 700, fontSize: 11, width: 180, overflow: "truncate" } },
    series: [{
      type: "custom",
      renderItem: (params, api) => {
        const idx = params.dataIndex, c = datedClusters[idx];
        const s = api.coord([api.value(1), idx]), e = api.coord([api.value(2), idx]);
        const w = Math.max(24, e[0] - s[0]);
        return {
          type: "group",
          children: [
            { type: "rect", shape: { x: s[0], y: s[1] - 13, width: w, height: 26, r: 7 }, style: { fill: c.color, opacity: 0.85 } },
            { type: "text", style: { text: `${c.members.length} works · ~${(c.estWords / 1e6).toFixed(1)}M w`, x: s[0] + w + 8, y: s[1], textVerticalAlign: "middle", fill: "#334155", font: "600 10.5px system-ui, sans-serif" } },
          ],
        };
      },
      data: datedClusters.map((c, idx) => [idx, c.minYr, Math.max(c.minYr + 1, c.maxYr)]),
    }],
  }, true);
  parallelClustersChart.off("click");
  parallelClustersChart.on("click", p => inspectClusterMetrics(datedClusters[p.dataIndex].worldId));

  // Cross-cluster feeding flows
  const feeds = [
    { from: "Daoist Cultivation Cosmos (2008+)", to: "Murim / Historic Sects (2019+)", desc: "Feeds Qi-realm vocabulary & fast-forwarded sect hierarchies", kind: "IN" },
    { from: "Infinite Flow Cage (2007+)", to: "System / Hunter Regression (2018+)", desc: "Feeds survival-instance quests & System-UI constraints", kind: "IN" },
    { from: "Commercial VRMMO Earth (2010+)", to: "Infinite Flow Cage (2015+)", desc: "Incompatible ontology (commercial pod vs. literal abduction)", kind: "OUT" },
  ];
  document.getElementById("cluster-feeds-bar").innerHTML =
    `<span style="font-size:.78rem;font-weight:700;color:var(--muted);align-self:center;">Cross-Cluster Feeds:</span>` +
    feeds.map(f => `<span class="stat-chip"><span class="pill ${f.kind}" style="margin:0 .25rem 0 0;">${f.kind === 'IN' ? 'FEEDS' : 'CONFLICT'}</span><strong>${f.from}</strong> → <strong>${f.to}</strong> (${f.desc})</span>`).join("");

  // 2. Inspectable Cluster Metrics Cards
  document.getElementById("derived-clusters-grid").innerHTML = state.derivedClusters.map(c => `
    <button type="button" class="cluster-card" onclick="inspectClusterMetrics('${c.worldId}')">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <strong style="color:${c.color};">${c.short}</strong>
        <span class="pill IN">${c.members.length} works · ${c.distinctAuthors} authors</span>
      </div>
      <div style="font-size:.77rem;color:var(--muted);margin:.3rem 0;">
        Span: <strong>${c.span}</strong> · Est. Scale: <strong>~${(c.estWords / 1e6).toFixed(1)}M w</strong>
      </div>
      <div style="font-size:.75rem;color:var(--ink);">
        Staging: <code>${c.avgStaging != null ? c.avgStaging.toFixed(3) : 'n/a'}</code> ·
        MATTR: <code>${c.avgMattr != null ? c.avgMattr.toFixed(3) : 'n/a'}</code> ·
        Info: <code>${c.avgInfo != null ? c.avgInfo.toFixed(3) : 'n/a'}</code>
      </div>
    </button>
  `).join("") || `<p style="color:var(--muted);">No clusters pass the current threshold.</p>`;

  document.getElementById("coread-tbody").innerHTML = (DATA.coreadership_pairs || []).map(p => {
    const uA = DATA.story_details[p.novel_a]?.url || "#";
    const uB = DATA.story_details[p.novel_b]?.url || "#";
    const pmiCls = p.pmi >= 0.8 ? "IN" : (p.pmi >= 0.2 ? "blue" : "UNDEC");
    return `
      <tr>
        <td><a href="${uA}" target="_blank" rel="noopener noreferrer" style="color:var(--accent);font-weight:600;text-decoration:none;">${p.title_a} ↗</a></td>
        <td><a href="${uB}" target="_blank" rel="noopener noreferrer" style="color:var(--accent);font-weight:600;text-decoration:none;">${p.title_b} ↗</a></td>
        <td><strong>${p.co_mentions}×</strong></td>
        <td>${p.jaccard.toFixed(2)}</td>
        <td><span class="pill ${pmiCls}">${p.pmi >= 0 ? "+" : ""}${p.pmi.toFixed(2)}</span></td>
      </tr>
    `;
  }).join("");

  // 3. Dung Argumentation Graph
  const claims = active.filter(n => n.argKind === "lineage_claim");
  const objs = active.filter(n => n.argKind === "undercutting_objection");
  const cMap = { IN: "#059669", OUT: "#dc2626", UNDEC: "#d97706" };
  const elements = [];
  claims.forEach((n, i) => {
    const l = lab[n.nodeID];
    elements.push({ data: { id: n.nodeID, label: `${n.nodeID}\\n[${l}]`, border: cMap[l], bg: "#ffffff" }, position: { x: 115 + (i % 4) * 205, y: 65 + Math.floor(i / 4) * 110 } });
  });
  objs.forEach((n, i) => {
    const l = lab[n.nodeID];
    elements.push({ data: { id: n.nodeID, label: `${n.nodeID}\\n[${l}] Rule`, border: cMap[l], bg: "#f5f3ff" }, position: { x: 165 + i * 260, y: 275 } });
  });
  atts.forEach(a => elements.push({ data: { id: a.id, source: a.attacker, target: a.target, style: a.type === "compossibility_rebuttal" ? "dashed" : "solid" } }));

  if (dungCy) dungCy.destroy();
  dungCy = cytoscape({
    container: document.getElementById("dung-cy"),
    elements,
    layout: { name: "preset", fit: true, padding: 20 },
    userZoomingEnabled: false,
    style: [
      { selector: "node", style: { "shape": "round-rectangle", "width": 168, "height": 46, "label": "data(label)", "text-wrap": "wrap", "text-valign": "center", "text-halign": "center", "font-size": 10, "font-weight": 700, "color": "#0f172a", "background-color": "data(bg)", "border-color": "data(border)", "border-width": 2.2 } },
      { selector: "edge", style: { "width": 2, "line-color": "#dc2626", "line-style": "data(style)", "curve-style": "bezier", "target-arrow-shape": "triangle", "target-arrow-color": "#dc2626", "arrow-scale": 0.9 } },
    ],
  });
  dungCy.on("tap", "node", evt => inspectArgument(evt.target.id()));
}

function setCompareSub(which) {
  document.getElementById("cmp-sub-matrix").classList.toggle("active", which === "matrix");
  document.getElementById("cmp-sub-cannibal").classList.toggle("active", which === "cannibal");
  document.getElementById("cmp-matrix-card").hidden = which !== "matrix";
  document.getElementById("cmp-cannibal-card").hidden = which !== "cannibal";
}

function inspectComparativeItem(meta) {
  setSidebar(`
    <p class="sidebar-kicker">${meta.isCluster ? "Live Webnovel Cluster" : "Classic Fantasy Benchmark"}</p>
    <h2 style="color:${meta.isCluster ? meta.color : 'var(--ink)'};">${meta.name}</h2>
    <span class="pill ${meta.status.includes('UNFINISHED') ? 'OUT' : (meta.isCluster ? 'blue' : 'IN')}">${meta.status}</span>
    <div class="meta-grid">
      <div class="meta-box"><div class="k">Author Productivity</div><div class="v">${(meta.prod / 1e3).toLocaleString()}k w/yr</div></div>
      <div class="meta-box"><div class="k">Est. Audience</div><div class="v">~${meta.audience}M readers</div></div>
      <div class="meta-box"><div class="k">Est. Volume</div><div class="v">~${(meta.words / 1e6).toFixed(1)}M words</div></div>
      <div class="meta-box"><div class="k">Category</div><div class="v">${meta.isCluster ? "Agonistic Cluster" : "Classic Fantasy"}</div></div>
    </div>
    <h3>Narrative Density</h3>
    <p>${meta.densityStr}</p>
    <h3>Exposition &amp; Narrative Traversals</h3>
    <p>${meta.expoTrav}</p>
  `);
}

// VIEW 3: Scale-Invariant Comparative Analysis (Author Productivity vs. Audience Reach + Narrative Density)
let compareChart = null;
function renderComparativeView() {
  const classicRows = (DATA.classic_benchmarks || []).map(b => ({
    name: b.work,
    status: b.status,
    words: b.approx_words,
    prod: b.author_words_per_year,
    audience: b.approx_audience_millions,
    densityStr: "Literary print benchmark (high lexical/concept density)",
    expoTrav: `${b.exposition} · ${b.traversals}`,
    isCluster: false,
    color: "#64748b",
  }));

  const clusterRows = state.derivedClusters.map(c => {
    const dets = c.members.map(m => DATA.story_details[m.id]).filter(Boolean);
    const avg = key => {
      const vals = dets.map(d => d[key]).filter(v => v != null && v > 0);
      return vals.length ? (vals.reduce((a, b) => a + b, 0) / vals.length) : null;
    };
    const mMattr = avg("mattr"), mInfo = avg("info_density"), mProg = avg("chapter_progression");
    const densityStr = mMattr != null
      ? `MATTR ${mMattr.toFixed(3)} · Info ${mInfo.toFixed(3)} · Prog ${mProg.toFixed(3)}`
      : "Awaiting full chapters";
    // Audience estimate: ~1.8M–2.5M combined CN+EN+webcomic readers per major Wuxiaworld hit (sublinear deduplicated overlap)
    const estAudienceM = Number((Math.pow(c.members.length, 0.72) * 2.2).toFixed(1));
    return {
      name: `[Cluster] ${c.short} (${c.members.length} works)`,
      status: "AGONISTIC ECOSYSTEM",
      words: c.estWords,
      prod: 1500000, // Qidian/Munpia serialized average ~1.5M words/yr/author
      audience: estAudienceM,
      densityStr,
      expoTrav: `Fast-forwarded (${DATA.stats.first_offset_slope} w/yr) · Competing traversals (${c.ontology})`,
      isCluster: true,
      color: c.color,
    };
  });

  const allRows = [...clusterRows, ...classicRows];

  const el = document.getElementById("compare-chart");
  if (!compareChart) compareChart = echarts.init(el); else compareChart.resize();
  compareChart.setOption({
    animationDuration: 300,
    tooltip: {
      trigger: "item", appendToBody: true, confine: true,
      backgroundColor: "#fff", borderColor: "#cbd5e1", textStyle: { color: "#0f172a", fontSize: 12 },
      formatter: p => {
        const r = p.data.meta;
        return `<strong>${r.name}</strong><br/>Status: ${r.status}<br/>Avg. Author Productivity: ${(r.prod / 1e3).toLocaleString()}k w/yr<br/>Est. Audience: ~${r.audience}M readers<br/>Total Volume: ~${(r.words / 1e6).toFixed(1)}M words<br/>Density: ${r.densityStr}`;
      },
    },
    legend: { top: 6, right: 16, textStyle: { color: "#475569", fontSize: 11 } },
    grid: { left: 68, right: 32, top: 40, bottom: 52 },
    xAxis: {
      type: "log", logBase: 10, min: 20000, max: 4000000,
      name: "Avg. Author Productivity (words / year / author, log₁₀)", nameLocation: "middle", nameGap: 30,
      axisLabel: { color: "#475569", fontSize: 10.5, formatter: v => (v >= 1e6 ? (v / 1e6) + "M" : (v / 1e3) + "k") },
      splitLine: { lineStyle: { color: "#e2e8f0" } },
    },
    yAxis: {
      type: "log", logBase: 10, min: 1, max: 300,
      name: "Est. Audience (M readers, log₁₀)", nameLocation: "middle", nameGap: 46,
      axisLabel: { color: "#475569", fontSize: 10.5, formatter: v => v + "M" },
      splitLine: { lineStyle: { color: "#e2e8f0" } },
    },
    series: [
      {
        name: "Classic Fantasy (10 Benchmarks)",
        type: "scatter",
        symbolSize: (val, params) => Math.max(14, Math.min(34, Math.log10((params.data.meta.words || 1000000)) * 4.0)),
        itemStyle: { color: "#64748b", opacity: 0.82, borderColor: "#0f172a", borderWidth: 1 },
        label: { show: true, position: "top", fontSize: 9.5, color: "#334155", formatter: p => p.data.meta.name.split("(")[0].trim().slice(0, 18) },
        data: classicRows.map(r => ({ value: [r.prod, r.audience], meta: r })),
      },
      {
        name: "Live Wuxiaworld Clusters",
        type: "scatter",
        symbolSize: (val, params) => Math.max(18, Math.min(42, Math.log10((params.data.meta.words || 1000000)) * 4.6)),
        itemStyle: { opacity: 0.9, borderColor: "#0f172a", borderWidth: 1.5 },
        label: { show: true, position: "top", fontSize: 10, fontWeight: 700, color: "#0f172a", formatter: p => p.data.meta.name.replace("[Cluster] ", "") },
        data: clusterRows.map(r => ({ value: [r.prod, r.audience], itemStyle: { color: r.color }, meta: r })),
      },
    ],
  }, true);
  compareChart.off("click");
  compareChart.on("click", p => { if (p.data && p.data.meta) inspectComparativeItem(p.data.meta); });

  window._cmpRows = allRows;
  document.getElementById("compare-tbody").innerHTML = allRows.map((r, idx) => `
    <tr style="cursor:pointer;" onclick="inspectComparativeItem(window._cmpRows[${idx}])">
      <td><strong>${r.name}</strong></td>
      <td><span class="pill ${r.status.includes('UNFINISHED') ? 'OUT' : (r.isCluster ? 'blue' : 'IN')}">${r.status}</span></td>
      <td>${(r.prod / 1e3).toLocaleString()}k w/yr</td>
      <td>~${r.audience}M</td>
      <td style="font-size:.76rem;">${r.densityStr}</td>
    </tr>
  `).join("");

  document.getElementById("cannibal-tbody").innerHTML = (DATA.cannibalization || []).map(c => `
    <tr>
      <td><a href="${c.origin_url || '#'}" target="_blank" rel="noopener noreferrer" style="color:var(--accent);font-weight:600;text-decoration:none;">${c.origin_title} ↗</a></td>
      <td><span class="pill ${c.origin_status === 'CANCELLED' || c.origin_status === 'HIATUS' ? 'OUT' : 'UNDEC'}">${c.origin_status}</span></td>
      <td>${c.origin_popularity.toLocaleString()}</td>
      <td>${c.top_cannibalizers.slice(0, 3).map(s =>
        `<a href="${s.site_url || '#'}" target="_blank" rel="noopener noreferrer" class="pill blue" style="text-decoration:none;">${s.successor_title} (${s.recommendation_votes}v · ${s.audience_capture_ratio}×) ↗</a>`
      ).join("")}</td>
    </tr>
  `).join("");
}

// VIEW 4: 4-Tier Tropes & Classification
const tierMeta = {
  0: ["Tier 0 · Macro-Domain", "OUT"],
  1: ["Tier 1 · Fast-Forwarding Substrate", "UNDEC"],
  2: ["Tier 2 · Unique World Mechanic", "blue"],
  3: ["Tier 3 · Diagnostic Plot-Arc / Root Cause", "IN"],
};
function renderTropesView() {
  const btns = [
    ["all", "All Tiers (28)"],
    ["0", "Tier 0: Domain"],
    ["1", "Tier 1: Substrate"],
    ["2", "Tier 2: Mechanic"],
    ["3", "Tier 3: Plot-Arc"],
    ["comments", "Comment-Corroborated"],
  ];
  document.getElementById("tier-filters").innerHTML = btns.map(([k, lbl]) =>
    `<button type="button" class="btn ${state.activeTier === k ? 'active' : ''}" onclick="state.activeTier='${k}';renderTropesView();">${lbl}</button>`
  ).join("");
  const auditTropes = DATA.trope_audit?.tropes || [];
  const sourceList = auditTropes.length ? auditTropes : DATA.tropes;
  const shown = sourceList.filter(t => {
    if (state.activeTier === "all") return true;
    if (state.activeTier === "comments") return (t.works_comment_corroborated || 0) > 0 || (t.comment_mentions || 0) > 0;
    return String(t.trope_tier) === state.activeTier;
  });
  document.getElementById("tropes-list").innerHTML = shown.map(t => {
    const [tlbl, tcls] = tierMeta[t.trope_tier ?? 2];
    const commBadge = (t.comment_mentions || 0) > 0
      ? `<span class="pill green" style="margin:0;">💬 ${t.comment_mentions} comment mentions (${t.works_comment_corroborated || 0} works)</span>`
      : `<span class="pill amber" style="margin:0;">Text/Tags only</span>`;
    return `
      <div style="border:1px solid var(--border);border-radius:10px;padding:.7rem .95rem;margin-block-end:.55rem;background:#fcfdff;">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:.45rem;flex-wrap:wrap;">
          <strong>${t.canonical_name}</strong>
          <div style="display:flex;gap:.35rem;flex-wrap:wrap;align-items:center;">
            ${commBadge}
            <span class="pill ${tcls}" style="margin:0;">${tlbl}</span>
          </div>
        </div>
        <div style="display:flex;gap:.8rem;flex-wrap:wrap;margin:.3rem 0;font-size:.77rem;color:var(--muted);">
          <span><strong>${t.works_total ?? "—"}</strong> / 255 works</span>
          <span>Text: <strong>${t.works_text ?? 0}</strong></span>
          <span>Tags/Synopsis: <strong>${t.works_tags_synopsis ?? 0}</strong></span>
          <span>Multi-channel: <strong>${t.works_multi_channel ?? 0}</strong></span>
          ${t.median_first_word_offset != null ? `<span>Median 1st mention: <strong>${t.median_first_word_offset} w</strong></span>` : ""}
        </div>
        ${(t.sample_works || []).length ? `<div style="font-size:.75rem;color:var(--accent);">Examples: ${t.sample_works.slice(0, 5).join(" · ")}</div>` : ""}
      </div>
    `;
  }).join("");

  const ecGrid = document.getElementById("emergent-candidates-grid");
  if (ecGrid) {
    const ecs = DATA.trope_audit?.emergent_comment_candidates || [];
    ecGrid.innerHTML = ecs.map(ec => `
      <div class="meta-box" style="padding:.6rem .75rem;">
        <div class="k">${ec.candidate_id}</div>
        <div class="v" style="font-size:.86rem;color:var(--accent);">${ec.comment_mentions} mentions · ${ec.novel_spread} works</div>
        <div style="font-size:.71rem;color:var(--muted);margin-top:.2rem;">${(ec.cues || []).slice(0, 4).join(", ")}</div>
      </div>
    `).join("");
  }
  const mt = document.getElementById("murim-section-title");
  if (mt) mt.textContent = `Historic Martial Sects & Murim Classification (${DATA.murim_works.length} / ${DATA.stats.total_works} Wuxiaworld Works)`;
}
document.getElementById("murim-tbody").innerHTML = DATA.murim_works.map(m => `
  <tr><td><a href="${m.url}" target="_blank" rel="noopener noreferrer" style="color:var(--accent);font-weight:600;text-decoration:none;">${m.title} ↗</a></td><td>${m.language}</td><td>${m.sects.map(s => `<span class="pill violet">${s}</span>`).join("")}</td></tr>
`).join("");

// Wire general Split / Aggregate clustering policies
document.getElementById("b-slider").addEventListener("input", e => {
  state.minCloseness = parseFloat(e.target.value);
  document.getElementById("b-cval").textContent = state.minCloseness.toFixed(2);
  recomputeLiveSystem();
});
document.getElementById("pol-aggregate-nested").addEventListener("change", e => {
  state.aggregateNested = e.target.checked;
  recomputeLiveSystem();
});
document.getElementById("rule-strict-dung").addEventListener("change", e => {
  state.strictDung = e.target.checked;
  recomputeLiveSystem();
});
document.getElementById("pol-exclude-single-author").addEventListener("change", e => {
  state.excludeSingleAuthor = e.target.checked;
  recomputeLiveSystem();
});
document.getElementById("pol-require-root-cause").addEventListener("change", e => {
  state.requireRootCause = e.target.checked;
  recomputeLiveSystem();
});

window.addEventListener("resize", () => {
  if (worldsCy && !state.drilledWorldId) { worldsCy.resize(); worldsCy.fit(undefined, 28); }
  if (dungCy) { dungCy.resize(); dungCy.fit(undefined, 24); }
  if (pubChart) pubChart.resize();
  if (narChart) narChart.resize();
  if (parallelClustersChart) parallelClustersChart.resize();
  if (compareChart) compareChart.resize();
});

// VIEW 5: Sharable Ecosystem Health Report & Figures
let healthCadenceChart = null;
let healthNotesChart = null;
let healthCatsChart = null;

function inspectHealthEconomics() {
  setSidebar(`
    <p class="sidebar-kicker">Ecosystem Economics &amp; Manga Comparison</p>
    <h2>Why Revenue Drives Agonistic Fast-Forwarding</h2>
    <p>Webnovels sit <strong>between commercial manga and self-published doujinshi</strong>—combining zero-gatekeeping self-publishing volume with a winner-take-all IP adaptation funnel.</p>

    <h3>Public Revenue Cues (Webnovels)</h3>
    <div class="meta-grid">
      <div class="meta-box"><div class="k">China Lit. / Qidian</div><div class="v">$1.0B–$1.15B / yr</div></div>
      <div class="meta-box"><div class="k">Wuxiaworld (Kakao)</div><div class="v">$37.5M acq. (85% sub)</div></div>
      <div class="meta-box"><div class="k">Solo Leveling</div><div class="v">&gt;$30M (novel+webtoon)</div></div>
      <div class="meta-box"><div class="k">Overgeared (KR)</div><div class="v">~$7.5–8M (1.3B views)</div></div>
    </div>
    <p><strong>Top Platinum Authors:</strong> Peak earners like Tang Jia San Shao (<em>Soul Land</em>) reach ~$16M–$18M/yr via games, manhua &amp; donghua IP rights, while grassroots writers earn pennies per 1,000 words until passing Ch. 1–20 algorithmic retention gates.</p>

    <h3>Comparison with Hybrid Manga Ecosystem</h3>
    <p><strong>Commercial Manga (Shonen Jump / Apps):</strong> Strict editorial gatekeeping + ruthless weekly poll axes. Rookies earn <strong>¥8k–¥15k ($55–$100)/page</strong> (veterans ¥30k–¥65k+, paying 2–3 assistants) + <strong>8%–10% tankōbon royalties</strong>; IP is controlled by publishers &amp; production committees.</p>
    <p><strong>Self-Published Doujinshi (Comiket / DLsite / Pixiv):</strong> Zero upfront pay, <strong>50%–80%+ net margin</strong>, 100% creator IP ownership—crucially <em>explicitly attributed</em> fan derivative works.</p>

    <h3>Core Structural Takeaway</h3>
    <blockquote>Authors cannot license an explicitly attributed fanfic to Tencent or Kakao for a $10M game/webtoon deal—so they engage in <strong>unattributed agonistic world-sharing</strong>, borrowing proven substrates and fast-forwarding exposition to survive Ch. 1–20 retention gates.</blockquote>
    <button type="button" class="list-item" onclick="inspectHealthMethodology()">View Methodology &amp; Caveats →</button>
  `);
}

function inspectHealthMethodology() {
  const hm = DATA.health_metrics || {};
  setSidebar(`
    <p class="sidebar-kicker">Health Report Methodology</p>
    <h2>Empirical Serialization Health</h2>
    <p><strong>No Static Hiatus Flags:</strong> Platform checkboxes artificially report 0% hiatus. Real pauses are measured from inter-chapter timestamp gaps (&ge;30d major hiatus, &ge;180d authorial dormancy) and post-chapter author/TL notes.</p>
    <h3>Key Denominators</h3>
    <div class="meta-grid">
      <div class="meta-box"><div class="k">Reference Catalog</div><div class="v">N = ${hm.sample_size_N || 136}</div></div>
      <div class="meta-box"><div class="k">Significant Works</div><div class="v">${hm.significant_works_count || 85} (62.5%)</div></div>
      <div class="meta-box"><div class="k">Comic Adaptation</div><div class="v">${hm.comic_adaptation_rate_pct || 16.9}%</div></div>
      <div class="meta-box"><div class="k">Median Finish Time</div><div class="v">${hm.completion_duration_years?.median_years || 2.0} yrs</div></div>
    </div>
    <h3>Threats to Validity</h3>
    <p><strong>Survivorship Bias:</strong> Wuxiaworld reflects licensed hits, not the raw Qidian/Munpia slush pile.</p>
    <p><strong>Right-Censoring:</strong> 2021–2025 cohorts are still serializing.</p>
    <p><strong>Copyright &amp; Provenance:</strong> Timestamped <code>robots.txt</code> archived under <code>data/provenance/harvest_provenance.json</code>; AoIR 3.0 privacy-by-construction.</p>
  `);
}

function renderHealthReportView() {
  const hm = DATA.health_metrics || {};
  const notes = hm.post_chapter_notes || { works_with_notes: 0, total_notes: 0, reason_counts: {} };
  const kpis = [
    { k: "Significant Works", v: `${hm.significant_works_count || 0} / ${hm.sample_size_N || 136}` },
    { k: "Median Time to Finish", v: `${hm.completion_duration_years?.median_years ?? "2.0"} yrs` },
    { k: "Comic Adaptation Rate", v: `${hm.comic_adaptation_rate_pct ?? 16.9}% (${hm.comic_adaptation_count ?? 23})` },
    { k: "Median Adapt. Lag", v: `${hm.adaptation_lag_years?.median ?? "4.0"} yrs` },
    { k: "Opening Post-Ch Notes", v: `${notes.total_notes} (${notes.works_with_notes} works)` },
  ];
  document.getElementById("health-kpi-grid").innerHTML = kpis.map(x =>
    `<div class="meta-box"><div class="k">${x.k}</div><div class="v" style="font-size:1rem;color:var(--accent);">${x.v}</div></div>`
  ).join("");

  // Fig 1: Production Cadence by Original Year
  const byYr = Object.entries(hm.significant_works_by_year || {}).sort((a, b) => Number(a[0]) - Number(b[0]));
  const c1 = document.getElementById("health-cadence-chart");
  if (!healthCadenceChart) healthCadenceChart = echarts.init(c1);
  healthCadenceChart.setOption({
    animationDuration: 250,
    tooltip: { trigger: "axis", appendToBody: true, confine: true, backgroundColor: "#fff", borderColor: "#cbd5e1", textStyle: { color: "#0f172a", fontSize: 12 } },
    grid: { left: 42, right: 18, top: 20, bottom: 32 },
    xAxis: { type: "category", data: byYr.map(x => x[0]), axisLabel: { color: "#475569", fontSize: 10 } },
    yAxis: { type: "value", minInterval: 1, axisLabel: { color: "#475569", fontSize: 10 }, splitLine: { lineStyle: { color: "#e2e8f0" } } },
    series: [{
      name: "Significant Works",
      type: "bar",
      barWidth: "60%",
      data: byYr.map(([yr, cnt]) => ({
        value: cnt,
        itemStyle: { color: Number(yr) >= 2021 ? "#94a3b8" : "#2563eb", borderRadius: [4, 4, 0, 0] },
      })),
    }],
  }, true);

  // Fig 2: Empirical Post-Chapter Note Cues
  const rc = Object.entries(notes.reason_counts || {}).sort((a, b) => b[1] - a[1]);
  const niceLbl = {
    translation_portal_issue: "Translation / Portal Issue",
    general_author_or_tl_note: "General Author/TL Note",
    health_burnout: "Health / Burnout Cue",
    schedule_hiatus: "Schedule / Hiatus Cue",
  };
  const c2 = document.getElementById("health-notes-chart");
  if (!healthNotesChart) healthNotesChart = echarts.init(c2);
  healthNotesChart.setOption({
    animationDuration: 250,
    tooltip: { trigger: "item", appendToBody: true, confine: true, backgroundColor: "#fff", borderColor: "#cbd5e1", textStyle: { color: "#0f172a", fontSize: 12 } },
    grid: { left: 165, right: 32, top: 20, bottom: 28 },
    xAxis: { type: "value", minInterval: 5, axisLabel: { color: "#475569", fontSize: 10 }, splitLine: { lineStyle: { color: "#e2e8f0" } } },
    yAxis: { type: "category", data: rc.map(x => niceLbl[x[0]] || x[0]), inverse: true, axisLabel: { color: "#0f172a", fontWeight: 600, fontSize: 10.5 } },
    series: [{
      type: "bar", barWidth: 20,
      data: rc.map(([k, v]) => ({
        value: v,
        itemStyle: { color: k === "translation_portal_issue" ? "#d97706" : (k === "health_burnout" ? "#dc2626" : "#059669"), borderRadius: [0, 5, 5, 0] },
        label: { show: true, position: "right", color: "#334155", fontSize: 10.5, fontWeight: 700 },
      })),
    }],
  }, true);

  // Fig 3: Top Community-Voted MangaUpdates Trope Categories
  const cats = (hm.top_community_voted_categories || []).slice(0, 10);
  const c3 = document.getElementById("health-cats-chart");
  if (!healthCatsChart) healthCatsChart = echarts.init(c3);
  healthCatsChart.setOption({
    animationDuration: 250,
    tooltip: { trigger: "axis", appendToBody: true, confine: true, backgroundColor: "#fff", borderColor: "#cbd5e1", textStyle: { color: "#0f172a", fontSize: 12 } },
    grid: { left: 42, right: 20, top: 20, bottom: 60 },
    xAxis: { type: "category", data: cats.map(x => x[0]), axisLabel: { color: "#0f172a", fontSize: 10, rotate: 24, interval: 0 } },
    yAxis: { type: "value", axisLabel: { color: "#475569", fontSize: 10 }, splitLine: { lineStyle: { color: "#e2e8f0" } } },
    series: [{
      name: "Works with Category",
      type: "bar", barWidth: "55%",
      data: cats.map(x => ({ value: x[1], itemStyle: { color: "#7c3aed", borderRadius: [4, 4, 0, 0] } })),
    }],
  }, true);
}

// VIEW 6: Platforms, IP, Acquisitions & Early Pre-Wuxiaworld Traces
let platformShiftChart = null;
let trackSplitChart = null;
let rq2LangsChart = null;

function inspectRq2Benchmark(b) {
  setSidebar(`
    <p class="sidebar-kicker">RQ5 · Piracy &amp; Transnational Outreach</p>
    <h2>${b.entity}</h2>
    <p><strong>Observed Scale:</strong> ${b.scale}</p>
    <p><strong>Target Languages:</strong> ${(b.target_languages || []).map(l => `<span class="pill blue">${l}</span>`).join(" ")}</p>
    <h3>Structural Mechanism</h3>
    <p>${b.mechanism}</p>
    <blockquote><strong>The Piracy Paradox:</strong> Informal &amp; pirate translations cannibalize direct per-chapter paywall revenue in high-income markets while simultaneously subsidizing global fandom &amp; IP awareness (anime, manhwa, games) in underserved linguistic markets (Spanish, French, Indonesian, Russian, Arabic).</blockquote>
    <button type="button" class="list-item" onclick="inspectPlatformOverview()">← Back to Sampling Frame Overview</button>
  `);
}

function renderTrackBSample(mode) {
  ["en", "cn", "mu"].forEach(m => {
    const b = document.getElementById("tb-btn-" + m);
    if (b) b.className = m === mode ? "btn primary" : "btn";
  });
  const tb = DATA.track_b?.track_b_informal_minor || {};
  const th = document.getElementById("track-b-thead");
  const tbEl = document.getElementById("track-b-tbody");
  if (!th || !tbEl) return;
  if (mode === "en") {
    const rows = tb.en_royalroad_minor_text?.sample_works || [];
    th.innerHTML = "<tr><th>Title (Minor Indie, &lt;200 flw)</th><th>Flw</th><th>Prog/LitRPG</th><th>Staging</th><th>MATTR</th><th>zlib</th></tr>";
    tbEl.innerHTML = rows.map(r => `
      <tr>
        <td><strong>${r.title}</strong></td>
        <td>${r.followers}</td>
        <td><span class="pill ${r.is_progression_or_litrpg ? "blue" : "amber"}" style="margin:0;">${r.is_progression_or_litrpg ? "Yes" : "No"}</span></td>
        <td>${r.staging_ratio}</td>
        <td>${r.mattr}</td>
        <td>${r.info_density}</td>
      </tr>
    `).join("");
  } else if (mode === "cn") {
    const rows = tb.cn_jjwxc_meta?.sample_works || [];
    th.innerHTML = "<tr><th>Title (JJWXC Uncurated CN)</th><th>Status</th><th>Chars</th><th>Points</th><th>Genre</th></tr>";
    tbEl.innerHTML = rows.map(r => `
      <tr>
        <td><strong>${r.title}</strong></td>
        <td><span class="pill ${r.status === "completed" ? "green" : "amber"}" style="margin:0;">${r.status_raw}</span></td>
        <td>${(r.word_count_chars || 0).toLocaleString()}</td>
        <td>${(r.points || 0).toLocaleString()}</td>
        <td style="font-size:.72rem;color:var(--muted);">${r.genre_raw || ""}</td>
      </tr>
    `).join("");
  } else {
    const rows = tb.kr_cn_mu_minor_meta?.sample_works || [];
    th.innerHTML = "<tr><th>Title (Minor MU Novel)</th><th>Year</th><th>Votes</th><th>Genres</th></tr>";
    tbEl.innerHTML = rows.map(r => `
      <tr>
        <td><strong>${r.title}</strong></td>
        <td>${r.debut_year || "—"}</td>
        <td>${r.votes}</td>
        <td style="font-size:.72rem;color:var(--muted);">${(r.genres || []).slice(0, 3).join(", ")}</td>
      </tr>
    `).join("");
  }
}

function inspectPlatformOverview() {
  const ts = DATA.provenance?.harvest_timestamp_utc ? DATA.provenance.harvest_timestamp_utc.slice(0, 19).replace("T", " ") + " UTC" : "2026-12-28";
  setSidebar(`
    <p class="sidebar-kicker">Sampling Frame &amp; Platform History</p>
    <h2>Export Canon vs. Global Ecosystem</h2>
    <p>Our <strong>N = ${DATA.stats.total_works} Wuxiaworld corpus</strong> (161 CN, 94 KR) is a <strong>commercially filtered export canon</strong>—roughly the top 0.001%–0.1% of Qidian and Munpia—making our worldbuilding fast-forwarding test <em>conservative</em> while bounding cluster size to a lower limit.</p>
    <div class="meta-grid">
      <div class="meta-box"><div class="k">2004–2013 Era</div><div class="v">93.1% Chinese</div></div>
      <div class="meta-box"><div class="k">2017–2020 Pivot</div><div class="v">61.5% Korean</div></div>
      <div class="meta-box"><div class="k">Kakao Deal (2021)</div><div class="v">$37.5M USD</div></div>
      <div class="meta-box"><div class="k">Provenance Lock</div><div class="v">${ts.slice(0, 10)}</div></div>
    </div>
    <h3>Pre-Acquisition Traces</h3>
    <p>Before Kakao's Dec 2021 acquisition—and before Wuxiaworld launched in Dec 2014—Western fan-translation roots lived on <strong>SPCNet</strong> (Jin Yong classics) and <strong>Gravity Tales</strong>. Following the 2017 Qidian/Webnovel split, early Wuxiaworld flagships like <em>Stellar Transformations</em> (2007) and <em>Tales of Demons and Gods</em> (2015) disappeared from Wuxiaworld's catalog.</p>
    <h3>Key Blind Spots Outside Wuxiaworld</h3>
    <p>Female-oriented <em>Nüpin</em> / Korean <em>Rofan</em> (JJWXC, KakaoPage Romance), Japanese <em>Narou-kei</em> isekai, ByteDance's free ad-supported <em>Tomato/Fanqie Novel</em>, and English-native <em>Royal Road</em>.</p>
  `);
}

function inspectPlatformMilestone(m) {
  setSidebar(`
    <p class="sidebar-kicker">Platform Milestone · ${m.year}</p>
    <h2>${m.title}</h2>
    <p><span class="pill blue">${m.tag}</span></p>
    <p><strong>Key Actors:</strong> ${m.actors}</p>
    <h3>Impact on Agonistic World-Sharing</h3>
    <p>${m.summary}</p>
    <button type="button" class="list-item" onclick="inspectPlatformOverview()">← Back to Sampling Frame Overview</button>
  `);
}

function inspectEarlyTrace(item) {
  const pillCls = item.ww_status.includes("Removed") ? "red" : (item.ww_status.includes("Retained") ? "green" : "purple");
  setSidebar(`
    <p class="sidebar-kicker">Early Precursor · ${item.year} (${item.lang})</p>
    <h2>${item.title}</h2>
    <p><span class="pill ${pillCls}">${item.ww_status}</span></p>
    <div class="meta-grid">
      <div class="meta-box"><div class="k">Origin</div><div class="v">${item.origin}</div></div>
      <div class="meta-box"><div class="k">Debut Year</div><div class="v">${item.year}</div></div>
    </div>
    <h3>Role in Collective Worldbuilding</h3>
    <p>${item.role}</p>
    <button type="button" class="list-item" onclick="inspectPlatformOverview()">← Back to Sampling Frame Overview</button>
  `);
}

function renderPlatformsView() {
  // 1. Empirical CN vs KR stacked bar chart with acquisition markLines
  const shift = DATA.platform_shift_by_year || [];
  const el = document.getElementById("platform-shift-chart");
  if (!platformShiftChart) platformShiftChart = echarts.init(el);
  platformShiftChart.setOption({
    animationDuration: 250,
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, appendToBody: true, confine: true, backgroundColor: "#fff", borderColor: "#cbd5e1", textStyle: { color: "#0f172a", fontSize: 12 } },
    legend: { top: 2, right: 8, textStyle: { fontSize: 10.5, color: "#334155" } },
    grid: { left: 38, right: 16, top: 34, bottom: 28 },
    xAxis: { type: "category", data: shift.map(d => String(d.year)), axisLabel: { color: "#475569", fontSize: 10 } },
    yAxis: { type: "value", minInterval: 2, axisLabel: { color: "#475569", fontSize: 10 }, splitLine: { lineStyle: { color: "#e2e8f0" } } },
    series: [
      {
        name: "Chinese (zh)",
        type: "bar",
        stack: "lang",
        itemStyle: { color: "#2563eb" },
        data: shift.map(d => d.zh),
        markLine: {
          symbol: "none",
          label: { fontSize: 9.5, fontWeight: 700, color: "#dc2626", position: "insideEndTop" },
          lineStyle: { type: "dashed", color: "#dc2626", width: 1.4 },
          data: [
            { xAxis: "2014", name: "WW Launch" },
            { xAxis: "2017", name: "Qidian Split" },
            { xAxis: "2021", name: "Kakao $37.5M" },
          ],
        },
      },
      {
        name: "Korean (ko)",
        type: "bar",
        stack: "lang",
        itemStyle: { color: "#059669", borderRadius: [3, 3, 0, 0] },
        data: shift.map(d => d.ko),
      },
    ],
  }, true);

  // 2. Milestones list
  const mlBox = document.getElementById("platform-milestones-list");
  mlBox.innerHTML = (DATA.platform_milestones || []).map((m, idx) => `
    <button type="button" class="list-item" data-ms-idx="${idx}" style="margin:0;">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:.4rem;">
        <span class="t">${m.year} · ${m.title}</span>
        <span class="pill blue" style="margin:0;font-size:.66rem;">${m.tag}</span>
      </div>
      <div class="m">${m.actors}</div>
    </button>
  `).join("");
  mlBox.querySelectorAll("[data-ms-idx]").forEach(btn => {
    btn.addEventListener("click", () => inspectPlatformMilestone(DATA.platform_milestones[Number(btn.dataset.msIdx)]));
  });

  // 3. Early Pre-Webnovel & Pre-Acquisition Traces table
  const etBody = document.getElementById("early-traces-tbody");
  etBody.innerHTML = (DATA.early_traces || []).map((t, idx) => {
    const cls = t.ww_status.includes("Removed") ? "red" : (t.ww_status.includes("Retained") ? "green" : "purple");
    return `
      <tr data-et-idx="${idx}" style="cursor:pointer;">
        <td><strong>${t.year}</strong></td>
        <td><strong>${t.title}</strong></td>
        <td>${t.lang}</td>
        <td>${t.origin}</td>
        <td><span class="pill ${cls}" style="margin:0;">${t.ww_status}</span></td>
        <td style="font-size:.76rem;color:var(--muted);">${t.role}</td>
      </tr>
    `;
  }).join("");
  etBody.querySelectorAll("tr[data-et-idx]").forEach(tr => {
    tr.addEventListener("click", () => inspectEarlyTrace(DATA.early_traces[Number(tr.dataset.etIdx)]));
  });

  // 4. Two-Track Split Chart (Track A Export Canon vs Track B Informal/Minor)
  const ta = DATA.track_b?.track_a_export_canon || {};
  const tb = DATA.track_b?.track_b_informal_minor || {};
  const tbEn = tb.en_royalroad_minor_text || {};
  const tbCn = tb.cn_jjwxc_meta || {};
  const spEl = document.getElementById("track-split-chart");
  if (spEl) {
    if (!trackSplitChart) trackSplitChart = echarts.init(spEl);
    trackSplitChart.setOption({
      animationDuration: 250,
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, appendToBody: true, confine: true, backgroundColor: "#fff", borderColor: "#cbd5e1", textStyle: { color: "#0f172a", fontSize: 12 } },
      legend: { top: 2, right: 6, textStyle: { fontSize: 10, color: "#334155" } },
      grid: { left: 42, right: 12, top: 32, bottom: 32 },
      xAxis: { type: "category", data: ["Completion (%)", "Boyd Staging (×100)", "MATTR (×100)", "zlib Density (×100)"], axisLabel: { color: "#0f172a", fontSize: 9.8 } },
      yAxis: { type: "value", max: 100, axisLabel: { color: "#475569", fontSize: 10 }, splitLine: { lineStyle: { color: "#e2e8f0" } } },
      series: [
        {
          name: "Track A: Export Canon (WW)",
          type: "bar",
          itemStyle: { color: "#2563eb", borderRadius: [3, 3, 0, 0] },
          data: [
            ta.completion_rate_pct || 71.8,
            +((ta.mean_staging_ratio || 0.5822) * 100).toFixed(1),
            +((ta.mean_mattr || 0.626) * 100).toFixed(1),
            +((ta.mean_info_density || 0.3719) * 100).toFixed(1),
          ],
        },
        {
          name: "Track B: Self-Pub / Minor",
          type: "bar",
          itemStyle: { color: "#d97706", borderRadius: [3, 3, 0, 0] },
          data: [
            tbCn.completed_pct ?? 3.1,
            +((tbEn.mean_staging_ratio || 0.6206) * 100).toFixed(1),
            +((tbEn.mean_mattr || 0.6232) * 100).toFixed(1),
            +((tbEn.mean_info_density || 0.51) * 100).toFixed(1),
          ],
        },
      ],
    }, true);
  }
  renderTrackBSample("en");

  // 4b. RQ2 Piracy & Multilingual Outreach Chart + Benchmarks
  const rq2 = DATA.rq2_piracy || {};
  const langs = (rq2.top_non_source_languages || []).slice(0, 10);
  const rqEl = document.getElementById("rq2-langs-chart");
  if (rqEl && langs.length) {
    if (!rq2LangsChart) rq2LangsChart = echarts.init(rqEl);
    rq2LangsChart.setOption({
      animationDuration: 250,
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, appendToBody: true, confine: true, backgroundColor: "#fff", borderColor: "#cbd5e1", textStyle: { color: "#0f172a", fontSize: 12 } },
      grid: { left: 92, right: 28, top: 14, bottom: 26 },
      xAxis: { type: "value", minInterval: 2, axisLabel: { color: "#475569", fontSize: 10 }, splitLine: { lineStyle: { color: "#e2e8f0" } } },
      yAxis: { type: "category", data: langs.map(x => `${x.language} (${x.code})`), inverse: true, axisLabel: { color: "#0f172a", fontWeight: 600, fontSize: 10 } },
      series: [{
        name: "Flagships with Wikipedia Edition",
        type: "bar", barWidth: 14,
        data: langs.map(x => ({
          value: x.works_count,
          itemStyle: { color: x.code === "en" ? "#2563eb" : (["es", "fr", "id"].includes(x.code) ? "#7c3aed" : "#059669"), borderRadius: [0, 4, 4, 0] },
          label: { show: true, position: "right", color: "#334155", fontSize: 10, fontWeight: 700 },
        })),
      }],
    }, true);
  }
  const rqList = document.getElementById("rq2-benchmarks-list");
  if (rqList) {
    const bms = rq2.industry_enforcement_benchmarks || [];
    rqList.innerHTML = bms.map((b, idx) => `
      <button type="button" class="list-item" data-rq2-idx="${idx}" style="margin:0;">
        <div class="t">${b.entity}</div>
        <div class="m">${b.scale}</div>
      </button>
    `).join("");
    rqList.querySelectorAll("[data-rq2-idx]").forEach(btn => {
      btn.addEventListener("click", () => inspectRq2Benchmark(bms[Number(btn.dataset.rq2Idx)]));
    });
  }

  // 5. Copyright & TDM Provenance table
  const ts = DATA.provenance?.harvest_timestamp_utc || "2026-12-28T13:15:29Z";
  document.getElementById("provenance-timestamp-hint").textContent =
    `Harvest provenance manifest timestamp: ${ts} (archived in data/provenance/harvest_provenance.json).`;
  document.getElementById("copyright-tbody").innerHTML = (DATA.copyright_matrix || []).map(c => `
    <tr>
      <td><strong>${c.platform}</strong></td>
      <td>${c.owner}</td>
      <td style="font-size:.76rem;">${c.ip_model}</td>
      <td style="font-size:.76rem;color:var(--muted);">${c.tdm_posture}</td>
      <td><span class="pill ${c.robots.startsWith("Archived") ? "green" : "amber"}" style="margin:0;">${c.robots}</span></td>
    </tr>
  `).join("");
}

// Boot
renderTropesView();
renderHealthReportView();
renderPlatformsView();
recomputeLiveSystem();
inspectRoot();
</script>
</body>
</html>
"""


def main() -> None:
    data = collect_presentation_data()
    out_dir = Path("data/wuxiaworld_presentation")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "index.html"
    html = HTML_TEMPLATE.replace("__DATA_JSON__", json.dumps(data, ensure_ascii=False))
    out_path.write_text(html, encoding="utf-8")
    docs_path = Path("docs/index.html")
    docs_path.parent.mkdir(parents=True, exist_ok=True)
    docs_path.write_text(html, encoding="utf-8")
    print(f"White-based Worlds & Timelines viewer built: {out_path} & {docs_path} ({len(html):,} bytes)")


if __name__ == "__main__":
    main()

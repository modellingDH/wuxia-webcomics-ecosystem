"""Run a reproducible end-to-end Pilot Case Study on a curated sample corpus.

Demonstrates every stage of the pipeline:
1. Public catalog + Wuxiaworld-style metadata & anonymized reader comments
2. Full-text chapter streaming into partitioned Parquet
3. Comment-first lineage seeding & original-publication-date orientation
4. Leiden/Louvain clustering + TF-IDF similarity expansion
5. World-mechanic extraction & TV-Tropes-style emergent trope wiki generation
6. Worldbuilding fast-forwarding regression vs. same-era control baseline
7. Narrative traversal divergence & Classic Fantasy narratology comparison
8. Interactive Plotly HTML charts written to `data/pilot_outputs/`
"""

from __future__ import annotations

import json
from pathlib import Path

from webnovels.clustering.graph import build_and_expand_clusters
from webnovels.config import ProjectPaths
from webnovels.db.schema import Warehouse
from webnovels.export.dh_standards import export_all_dh_standards
from webnovels.metrics.classic_benchmark import build_comparison_table
from webnovels.metrics.fast_forward import analyze_cluster_fast_forwarding
from webnovels.metrics.traversals import analyze_cluster_traversals
from webnovels.seeding.comment_miner import mine_comment_candidates
from webnovels.semantic.batch_io import (
    export_comment_batch,
    import_comment_judgments,
    resolve_comment_candidates_locally,
)
from webnovels.tropes.extractor import extract_cluster_mechanics
from webnovels.tropes.schema import TropeEntry, TropeExample
from webnovels.tropes.wiki_export import export_trope_wiki
from webnovels.viz.charts import plot_fast_forwarding, plot_lineage_network


def build_pilot_dataset(wh: Warehouse) -> None:
    """Populate a realistic two-lineage + control pilot corpus to verify the full research stack."""
    novels = [
        # Lineage 1: Xianxia Cultivation (2008 -> 2022)
        {
            "novel_id": "mortal-dao-2008",
            "canonical_title": "Record of the Mortal Dao",
            "aliases": ["RMD", "Mortal Dao"],
            "author": "Wang Yu-Style",
            "source": "public_dataset",
            "original_language": "zh",
            "original_publication_date": "2008-02-20",
            "translation_date": "2017-01-10",
            "popularity_rank": 12,
            "rating": 4.7,
            "reader_count": 185000,
            "tags": ["Xianxia", "Cultivation", "Spirit Stones", "Cautious Protagonist"],
            "synopsis": "A mortal boy enters a minor sect and slowly climbs Qi Refining, Foundation Establishment, and Core Formation using spirit stones.",
        },
        {
            "novel_id": "seal-heavens-2014",
            "canonical_title": "Sealing the Nine Heavens",
            "aliases": ["SNH"],
            "author": "Er Gen-Style",
            "source": "wuxiaworld",
            "original_language": "zh",
            "original_publication_date": "2014-03-01",
            "translation_date": "2015-05-01",
            "popularity_rank": 4,
            "rating": 4.8,
            "reader_count": 320000,
            "tags": ["Xianxia", "Cultivation", "Spirit Stones", "Greedy Scholar"],
            "synopsis": "A penniless scholar forced into a mountain sect relies on a bronze mirror and spirit stones to push through Qi Condensation.",
        },
        {
            "novel_id": "sign-in-sect-2020",
            "canonical_title": "Signing In at the Sword Sect for Ten Thousand Years",
            "aliases": ["SISS"],
            "author": "Qidian Fast-Paced Author",
            "source": "public_dataset",
            "original_language": "zh",
            "original_publication_date": "2020-07-15",
            "translation_date": "2021-01-15",
            "popularity_rank": 28,
            "rating": 4.1,
            "reader_count": 94000,
            "tags": ["Xianxia", "Cultivation", "Sign-In System", "Spirit Stones"],
            "synopsis": "Reborn in the sweeping courtyard, he signs in daily to skip straight past Qi Refining and Foundation Establishment.",
        },
        {
            "novel_id": "unreferenced-jade-2022",
            "canonical_title": "Jade Pavilion Alchemist",
            "aliases": ["JPA"],
            "author": "New Wave Author",
            "source": "public_dataset",
            "original_language": "zh",
            "original_publication_date": "2022-04-01",
            "translation_date": "2022-09-01",
            "popularity_rank": 65,
            "rating": 4.0,
            "reader_count": 41000,
            "tags": ["Xianxia", "Cultivation", "Spirit Stones", "Alchemy"],
            "synopsis": "An outer-sect alchemist trades spirit stones and refines pills to blast from Qi Condensation to Core Formation.",
        },
        # Lineage 2: Korean Hunter / Regression System (2016 -> 2021)
        {
            "novel_id": "solo-gates-2016",
            "canonical_title": "Awakening of the Lone Hunter",
            "aliases": ["ALH"],
            "author": "Chugong-Style",
            "source": "public_dataset",
            "original_language": "ko",
            "original_publication_date": "2016-07-25",
            "translation_date": "2018-11-01",
            "popularity_rank": 1,
            "rating": 4.8,
            "reader_count": 490000,
            "tags": ["Hunter", "Dungeon Gates", "System", "LitRPG"],
            "synopsis": "After Dungeon Gates appear on Earth, the weakest E-Rank Hunter unlocks a mysterious Status Window.",
        },
        {
            "novel_id": "regressed-necromancer-2021",
            "canonical_title": "The Regressed S-Rank Necromancer",
            "aliases": ["RSN"],
            "author": "Munpia Rival",
            "source": "wuxiaworld",
            "original_language": "ko",
            "original_publication_date": "2021-02-10",
            "translation_date": "2021-08-01",
            "popularity_rank": 15,
            "rating": 4.3,
            "reader_count": 140000,
            "tags": ["Hunter", "Dungeon Gates", "Regression", "System"],
            "synopsis": "Sent back ten years before the first Dungeon Gate, he exploits his Status Window to claim hidden S-Rank relics.",
        },
        # Same-Era Control Novel (non-cluster original magic system)
        {
            "novel_id": "clockwork-sea-2021",
            "canonical_title": "Chronicles of the Clockwork Sea",
            "aliases": ["CCS"],
            "author": "Independent Author",
            "source": "public_dataset",
            "original_language": "en",
            "original_publication_date": "2021-05-01",
            "translation_date": "2021-05-01",
            "popularity_rank": 120,
            "rating": 4.5,
            "reader_count": 22000,
            "tags": ["Steampunk", "Nautical", "Original Magic"],
            "synopsis": "Navigators weave brass chronometers to sail across a frozen mercury ocean.",
        },
    ]
    for n in novels:
        wh.upsert_novel(n)

    # Anonymized paratextual reader comments (handles stripped & hashed on ingest)
    wh.insert_comments(
        [
            {
                "novel_id": "seal-heavens-2014",
                "author_handle": "reader_alpha",
                "body": "The early sect arcs and realms clearly take inspiration from Record of the Mortal Dao, same cultivation system.",
            },
            {
                "novel_id": "sign-in-sect-2020",
                "author_handle": "reader_beta",
                "body": "Total clone of Record of the Mortal Dao and Sealing the Nine Heavens, except the MC just speedruns Qi Refining.",
            },
            {
                "novel_id": "regressed-necromancer-2021",
                "author_handle": "reader_gamma",
                "body": "Another Awakening of the Lone Hunter rip-off with the exact same System and Dungeon Gate setup.",
            },
        ]
    )

    # Full-text opening chapters illustrating exposition compression over time
    chapters_by_novel = {
        "mortal-dao-2008": [
            {
                "chapter_number": 1,
                "title": "Entering the Path",
                "text": (
                    "In this world, immortality is a strict ladder divided into distinct tiers. "
                    "Qi Refining is a foundational stage known as the threshold of cultivation, which consists of "
                    "absorbing heaven-and-earth spiritual energy into the Dantian (a hidden energy reservoir located "
                    "three inches below the navel). According to ancient sect manuals, a mortal must fill thirteen "
                    "layers of Qi Refining before attempting Foundation Establishment, a realm defined as liquefying "
                    "gaseous qi into a true spiritual sea. Spirit Stones are a crystalline currency used by sects "
                    "both for trade and for replenishing depleted qi."
                ),
            },
            {
                "chapter_number": 2,
                "title": "The Minor Herb Garden",
                "text": (
                    "Han Li knelt beside the spirit-herb plots, counting two low-grade Spirit Stones. "
                    "Because his spiritual root was mediocre, every layer of Qi Refining required years of quiet "
                    "meditation and careful alchemy."
                ),
            },
        ],
        "seal-heavens-2014": [
            {
                "chapter_number": 1,
                "title": "Scholar on the Mountain",
                "text": (
                    "Qi Condensation is a necessary stage consisting of ten levels before Foundation Establishment. "
                    "Meng Hao stared at the elder's jade slip, realizing Spirit Stones were the true lifeblood of "
                    "the Reliance Sect. He clutched his empty purse and began drawing breath into his Dantian."
                ),
            },
            {
                "chapter_number": 2,
                "title": "A Mirror and a Debt",
                "text": (
                    "By dawn, the copper mirror duplicated a third Spirit Stone. Meng Hao grinned, already planning "
                    "how to trade pills with outer disciples."
                ),
            },
        ],
        "sign-in-sect-2020": [
            {
                "chapter_number": 1,
                "title": "[Ding! Sign-In Complete]",
                "text": (
                    "[Ding! Sword Pavilion Sign-In Successful!] [Reward: 100x Pure Spirit Stones, Instant Qi Refining Peak]. "
                    "Chu Feng didn't even blink. He swept the fallen peach blossoms, shoved the breakthrough wave down "
                    "into his Dantian, and ignored the arrogant inner-sect elders flying overhead. Foundation Establishment "
                    "could wait until after lunch."
                ),
            },
            {
                "chapter_number": 2,
                "title": "Quiet Sweep",
                "text": (
                    "[Status] Realm: Foundation Establishment Stage 3. He locked the courtyard gate and went back to sleep "
                    "while a demonic patriarch shattered the mountain barrier outside."
                ),
            },
        ],
        "unreferenced-jade-2022": [
            {
                "chapter_number": 1,
                "title": "Furnace Fire",
                "text": (
                    "Su Yan tossed three Spirit Stones into the bronze cauldron, flared his Qi Condensation flame, and "
                    "sealed the lid. His Dantian hummed. If this batch succeeded, Foundation Establishment was guaranteed "
                    "before the sect auction."
                ),
            },
            {
                "chapter_number": 2,
                "title": "Pill Auction",
                "text": (
                    "Bidders shouted over the jade pills while Su Yan slipped out the back alley with a spatial pouch "
                    "heavy with Spirit Stones."
                ),
            },
        ],
        "solo-gates-2016": [
            {
                "chapter_number": 1,
                "title": "The E-Rank Porter",
                "text": (
                    "Ten years ago, mysterious portals known as Dungeon Gates tore open across the globe. "
                    "A Dungeon Gate is a dimensional rift divided into ranks from E-Rank to S-Rank, and inside each "
                    "gate dwell mana beasts immune to conventional weapons. Hunters are awakened humans classified into "
                    "fixed ranks, whose abilities never grow—until Jin-Woo saw a translucent [Status] window appear."
                ),
            },
        ],
        "regressed-necromancer-2021": [
            {
                "chapter_number": 1,
                "title": "Ten Years Back",
                "text": (
                    "[Status] Level 1. Kang Min-ho checked the wall clock—twelve minutes before the Seoul S-Rank Dungeon Gate "
                    "opened. He grabbed a kitchen knife, sprinted for the subway station, and grinned. Last timeline he died "
                    "at the boss room; this time he knew every hidden quest."
                ),
            },
        ],
        "clockwork-sea-2021": [
            {
                "chapter_number": 1,
                "title": "Mercury Tides",
                "text": (
                    "In this world, Chrono-Weaving is a delicate craft defined as winding brass springs to bend local tides. "
                    "A Chrono-Weaving Loom consists of three counter-rotating escapements (known as the Mariner's Triad) "
                    "that keep a ship afloat on frozen mercury."
                ),
            },
        ],
    }
    for nid, chs in chapters_by_novel.items():
        wh.write_chapters(nid, chs)

    # Seed canonical TV Tropes anchor + newly codified emergent webnovel tropes
    tropes = [
        TropeEntry(
            trope_id="tvt-cultivation",
            canonical_name="Cultivation",
            source="tvtropes",
            laconic="A martial-mystical training progression where practitioners refine spiritual energy through discrete realms.",
            definition="Originating in Daoist internal alchemy and popularized in Chinese Xianxia webnovels, characters meditate and absorb spiritual energy to ascend mortal limits.",
            mechanical_rules=["Discrete realm hierarchy", "Resource bottlenecks (pills, spirit stones)"],
            parent_tropes=["Wuxia", "Xianxia", "PowerLevels"],
            diagnostic_cues=["cultivation", "qi refining", "qi condensation", "dantian"],
            examples=[TropeExample(work="Record of the Mortal Dao", how_used="Establishes canonical multi-layer Qi Refining onboarding.")],
        ),
        TropeEntry(
            trope_id="em-fast-forwarded-cultivation",
            canonical_name="Fast-Forwarded Cultivation Onboarding",
            source="emergent",
            laconic="Later cultivation webnovels skip explaining realms, Dantians, and Spirit Stones by relying on readers' prior genre literacy.",
            definition=(
                "In mature agonistic xianxia ecosystems, authors omit multi-paragraph definitions of Qi Refining, "
                "Foundation Establishment, and Dantian mechanics. Terms are deployed immediately in Chapter 1 action "
                "or compressed into gamified UI prompts, outsourcing worldbuilding onboarding to earlier canonical works."
            ),
            mechanical_rules=[
                "Assumes reader familiarity with the Qi Refining -> Foundation Establishment -> Core Formation ladder.",
                "Treats Spirit Stones and Dantian as self-evident nouns requiring zero gloss.",
            ],
            parent_tropes=["Cultivation", "Xianxia"],
            diagnostic_cues=["Qi Refining", "Qi Condensation", "Foundation Establishment", "Dantian", "Spirit Stones"],
            examples=[
                TropeExample(
                    work="Signing In at the Sword Sect for Ten Thousand Years",
                    how_used="Collapses the entire Qi Refining realm into a single Chapter 1 sign-in notification.",
                    subversion_or_variation="Combines cultivation substrate with a Sign-In System cheat.",
                ),
                TropeExample(
                    work="Jade Pavilion Alchemist",
                    how_used="Uses Spirit Stones and Qi Condensation flame in paragraph 1 without definition.",
                ),
            ],
        ),
        TropeEntry(
            trope_id="em-regression-gate-speedrun",
            canonical_name="Regression Gate Speedrun",
            source="emergent",
            laconic="A protagonist regresses minutes before the first Dungeon Gate opens and exploits reader-known System rules immediately.",
            definition=(
                "Built atop the Korean Hunter/Dungeon Gate substrate popularized in the mid-2010s, later works "
                "drop the protagonist directly into a pre-apocalypse countdown with a live [Status] UI, skipping "
                "all explanation of Dungeon Gates, Awakened ranks, and mana crystals."
            ),
            mechanical_rules=[
                "Global Dungeon Gate awakening ranked E through S.",
                "Translucent [Status] window visible only to the protagonist.",
                "Temporal regression provides metagame knowledge of hidden quests.",
            ],
            parent_tropes=["LitRPG", "PeggySue", "GameSystem"],
            diagnostic_cues=["Dungeon Gate", "Status", "S-Rank", "E-Rank", "Awakened"],
            examples=[
                TropeExample(
                    work="The Regressed S-Rank Necromancer",
                    how_used="Opens twelve minutes before the Seoul S-Rank Gate with zero rank/gate exposition.",
                )
            ],
        ),
    ]
    for t in tropes:
        wh.upsert_trope(t.to_warehouse_dict())


def main() -> None:
    paths = ProjectPaths()
    paths.ensure_dirs()
    out_dir = paths.data_dir / "pilot_outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    with Warehouse(paths.db_path, paths.chapters_dir) as wh:
        build_pilot_dataset(wh)

        # Stage 2: Comment-first seeding + local baseline resolution
        cands = mine_comment_candidates(wh)
        export_comment_batch(cands, paths.semantic_batches_dir / "pilot_comment_edges_in.jsonl")
        out_batch = paths.semantic_batches_dir / "pilot_comment_edges_out.jsonl"
        resolve_comment_candidates_locally(cands, out_batch)
        import_comment_judgments(wh, out_batch)

        clusters = build_and_expand_clusters(wh, min_seed_size=2, expansion_threshold=0.18)

        # Stage 3: Mechanic extraction, emergent trope wiki & DH standard exports
        export_trope_wiki(wh, paths.trope_wiki_dir)
        dh_outputs = export_all_dh_standards(wh, out_dir / "dh_standards")

        # Stage 4: Fast-forwarding & narrative traversal metrics on Cluster 1 (Xianxia Lineage)
        xianxia_cluster = next(c for c in clusters if "mortal-dao-2008" in c["member_novel_ids"])
        mechanics = extract_cluster_mechanics(
            wh,
            xianxia_cluster["member_novel_ids"],
            export_batch_path=out_dir / "xianxia_mechanics.json",
        )
        lexicon = {
            "Qi Refining / Condensation": ["Qi Refining", "Qi Condensation"],
            "Foundation Establishment": ["Foundation Establishment"],
            "Dantian": ["Dantian", "Spirit Sea"],
            "Spirit Stones": ["Spirit Stones", "Spirit Stone"],
        }
        ff = analyze_cluster_fast_forwarding(
            wh,
            xianxia_cluster["member_novel_ids"],
            lexicon,
            control_novel_ids=["clockwork-sea-2021"],
        )
        # Also include control novel's own mechanic to demonstrate control gloss density
        ff_control = analyze_cluster_fast_forwarding(
            wh,
            [],
            {"Chrono-Weaving": ["Chrono-Weaving"]},
            control_novel_ids=["clockwork-sea-2021"],
        )
        ff["control_observations"] = ff_control["control_observations"]

        trav = analyze_cluster_traversals(wh, xianxia_cluster["member_novel_ids"], lexicon)
        comp = build_comparison_table(xianxia_cluster["label"], trav, ff)

        # Stage 5: Interactive Plotly HTML exports + JSON summary
        fig_net = plot_lineage_network(wh.list_novels(), wh.list_lineage_edges())
        fig_net.write_html(out_dir / "lineage_network.html")

        fig_ff = plot_fast_forwarding(ff)
        fig_ff.write_html(out_dir / "fast_forwarding_curve.html")

        summary = {
            "clusters": clusters,
            "xianxia_mechanics": mechanics,
            "fast_forwarding": ff,
            "traversals": trav,
            "classic_fantasy_comparison": comp,
            "dh_standard_exports": dh_outputs,
        }
        (out_dir / "pilot_summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
        print("Pilot case study complete!")
        print(f"  Clusters discovered: {len(clusters)}")
        print(f"  Xianxia gloss density slope/year: {ff['cluster_trend']['gloss_density_slope_per_year']}")
        print(f"  Shared substrate mechanics: {trav['shared_substrate_mechanics']}/{trav['active_mechanics_union']}")
        print(f"  Mean traversal divergence: {trav['mean_traversal_divergence']}")
        print(f"  Outputs written to: {out_dir} and {paths.trope_wiki_dir}")


if __name__ == "__main__":
    main()

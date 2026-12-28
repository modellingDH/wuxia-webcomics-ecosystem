"""End-to-end unit & integration tests for the webnovels research pipeline."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from webnovels.argumentation.dung import (
    ArgumentationFramework,
    AttackRelation,
    EdgeArgument,
    build_compossibility_attacks,
)
from webnovels.clustering.graph import build_and_expand_clusters
from webnovels.db.schema import Warehouse, hash_commenter
from webnovels.export.dh_standards import export_all_dh_standards
from webnovels.ingest.fulltext import ingest_fulltext_jsonl, split_single_text_into_chapters
from webnovels.ingest.public_datasets import generate_title_aliases, ingest_comments_file, ingest_novels_file
from webnovels.ingest.tvtropes import TVTropesIngestor
from webnovels.ingest.wuxiaworld import WuxiaworldHarvester
from webnovels.metrics.classic_benchmark import build_comparison_table
from webnovels.metrics.fast_forward import (
    analyze_cluster_fast_forwarding,
    compute_staging_score,
    measure_novel_mechanic_exposition,
)
from webnovels.metrics.health import compute_serialization_health, extract_post_chapter_pause_notes
from webnovels.metrics.traversals import analyze_cluster_traversals
from webnovels.seeding.comment_miner import mine_comment_candidates
from webnovels.seeding.reading_lists import mine_reading_list_cooccurrences
from webnovels.semantic.batch_io import (
    export_comment_batch,
    import_comment_judgments,
    resolve_comment_candidates_locally,
)
from webnovels.tropes.extractor import extract_cluster_mechanics
from webnovels.tropes.schema import TropeEntry, TropeExample
from webnovels.tropes.wiki_export import export_trope_wiki


def test_privacy_by_construction_and_warehouse(tmp_path: Path) -> None:
    wh = Warehouse(tmp_path / "test.duckdb", tmp_path / "chapters")
    with wh:
        nid = wh.upsert_novel(
            {
                "canonical_title": "Reverend Insanity",
                "aliases": ["RI", "Gu Zhen Ren"],
                "original_publication_date": "2012-12-01",
                "translation_date": "2018-01-01",
                "source": "novelupdates",
                "tags": ["Xianxia", "Villainous Lead"],
            }
        )
        assert nid == "reverend-insanity"

        wh.insert_comments(
            [
                {
                    "novel_id": nid,
                    "author_handle": "real_user_123",
                    "body": "Great worldbuilding.",
                }
            ]
        )
        rows = wh.list_comments(nid)
        assert len(rows) == 1
        assert rows[0]["commenter_hash"] == hash_commenter("real_user_123")
        assert "real_user_123" not in str(rows[0])

        wh.write_chapters(
            nid,
            [
                {"chapter_number": 1, "title": "Ch 1", "text": "Gu worms are refined with primeval essence."},
                {"chapter_number": 2, "title": "Ch 2", "text": "The aperture awakens at age fifteen."},
            ],
        )
        chs = wh.iter_chapters(nid)
        assert len(chs) == 2
        assert chs[0]["chapter_number"] == 1


def test_alias_generation_and_parsers() -> None:
    aliases = generate_title_aliases("Lord of the Mysteries (Webnovel)")
    assert "LOTM" in aliases
    assert "Lord of the Mysteries" in aliases

    ww_html = """
    <html><body>
      <script id="__NEXT_DATA__" type="application/json">
        {"props":{"pageProps":{"novel":{"name":"Coiling Dragon","authorName":"I Eat Tomatoes","chapterCount":806,"rating":4.6,"genres":["Xianxia"]},"reviews":[{"content":"Classic cultivation novel!","username":"reader99"}]}}}
      </script>
    </body></html>
    """
    rec, comments = WuxiaworldHarvester.parse_novel_page_html(ww_html, "https://www.wuxiaworld.com/novel/coiling-dragon")
    assert rec is not None
    assert rec["canonical_title"] == "Coiling Dragon"
    assert len(comments) == 1

    tvt_html = """
    <html><body><h1>Main / Cultivation</h1><div id="main-article">
      <p>Cultivation is a martial-mystical training progression where practitioners refine spiritual energy through realms.</p>
      <a href="/pmwiki/pmwiki.php/Main/Wuxia">Wuxia</a>
      <ul><li>I Shall Seal the Heavens: Uses Qi Condensation and Foundation Establishment stages.</li></ul>
    </div></body></html>
    """
    trope = TVTropesIngestor.parse_trope_html(tvt_html, "Cultivation")
    assert trope["canonical_name"] == "Cultivation"
    assert "Wuxia" in trope["parent_tropes"]
    assert len(trope["examples"]) == 1

    split = split_single_text_into_chapters("Chapter 1: Dawn\nHello world.\nChapter 2: Dusk\nGoodbye world.")
    assert len(split) == 2
    assert split[1]["chapter_number"] == 2


def test_comment_seeding_temporal_orientation_and_clustering(tmp_path: Path) -> None:
    wh = Warehouse(tmp_path / "lineage.duckdb", tmp_path / "chapters")
    novels_jsonl = tmp_path / "novels.jsonl"
    novels_jsonl.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "novel_id": "origin-cultivation",
                        "canonical_title": "Origin Cultivation",
                        "original_publication_date": "2010-05-01",
                        "translation_date": "2019-01-01",  # Translated LATER than derivative!
                        "author": "Author A",
                        "tags": ["Xianxia", "Cultivation", "Spirit Stones"],
                        "synopsis": "A young disciple refines Qi Condensation and Foundation Establishment using spirit stones.",
                    }
                ),
                json.dumps(
                    {
                        "novel_id": "fast-cultivation",
                        "canonical_title": "Fast Cultivation",
                        "original_publication_date": "2018-03-01",
                        "translation_date": "2018-06-01",  # Translated EARLIER than origin!
                        "author": "Author B",
                        "tags": ["Xianxia", "Cultivation", "Spirit Stones"],
                        "synopsis": "Starting at Qi Condensation, he steals spirit stones to reach Foundation Establishment.",
                    }
                ),
                json.dumps(
                    {
                        "novel_id": "unreferenced-cultivation",
                        "canonical_title": "Unreferenced Cultivation",
                        "original_publication_date": "2021-01-01",
                        "author": "Author C",
                        "tags": ["Xianxia", "Cultivation", "Spirit Stones"],
                        "synopsis": "Another sect prodigy burns spirit stones to break through Qi Condensation and Foundation Establishment.",
                    }
                ),
            ]
        ),
        encoding="utf-8",
    )
    comments_jsonl = tmp_path / "comments.jsonl"
    comments_jsonl.write_text(
        json.dumps(
            {
                "novel_id": "fast-cultivation",
                "author_handle": "close_reader_1",
                "body": "Honestly this is a straight clone of Origin Cultivation with the exact same system.",
            }
        ),
        encoding="utf-8",
    )

    with wh:
        ingest_novels_file(wh, novels_jsonl)
        ingest_comments_file(wh, comments_jsonl)

        cands = mine_comment_candidates(wh)
        assert len(cands) == 1
        assert cands[0].matched_novel_id == "origin-cultivation"

        in_batch = export_comment_batch(cands, tmp_path / "in.jsonl")
        assert in_batch.exists()
        out_batch = tmp_path / "out.jsonl"
        resolve_comment_candidates_locally(cands, out_batch)
        n_edges = import_comment_judgments(wh, out_batch)
        assert n_edges == 1

        # Verify edge points from EARLIER original_publication_date (2010) -> LATER (2018),
        # ignoring the inverted translation_date!
        edges = wh.list_lineage_edges()
        assert edges[0]["source_novel_id"] == "origin-cultivation"
        assert edges[0]["target_novel_id"] == "fast-cultivation"

        clusters = build_and_expand_clusters(wh, min_seed_size=2, expansion_threshold=0.15)
        assert len(clusters) == 1
        assert "origin-cultivation" in clusters[0]["seed_novel_ids"]
        assert "fast-cultivation" in clusters[0]["seed_novel_ids"]
        assert "unreferenced-cultivation" in clusters[0]["member_novel_ids"]


def test_fast_forwarding_traversals_and_trope_wiki(tmp_path: Path) -> None:
    wh = Warehouse(tmp_path / "metrics.duckdb", tmp_path / "chapters")
    chapters_jsonl = tmp_path / "chapters.jsonl"
    chapters_jsonl.write_text(
        "\n".join(
            [
                # Origin novel (2010): heavy explicit exposition for Qi Condensation & Dantian
                json.dumps(
                    {
                        "novel_id": "origin-2010",
                        "chapter_number": 1,
                        "title": "Chapter 1",
                        "text": (
                            "In this world, cultivation is a strict hierarchy divided into nine realms. "
                            "Qi Condensation is a foundational stage known as the mortal threshold, which consists of "
                            "drawing ambient spiritual energy into the Dantian (the spiritual sea located below the navel). "
                            "According to the sect elders, the rules of Qi Condensation mean that a cultivator must "
                            "purify their meridians before attempting Foundation Establishment."
                        ),
                    }
                ),
                # Fast-forwarded novel (2021): drops Qi Condensation & Dantian immediately in action with zero gloss
                json.dumps(
                    {
                        "novel_id": "fast-2021",
                        "chapter_number": 1,
                        "title": "Chapter 1",
                        "text": (
                            "Lin Fan spat blood, cracked two Qi Condensation pills between his teeth, and slammed "
                            "the stray sword aura back into his Dantian. Three breaths later, the outer disciple "
                            "collapsed across the courtyard tiles while Lin Fan looted his storage ring and vaulted "
                            "the sect wall before the elders arrived."
                        ),
                    }
                ),
                # Control novel (2021): unrelated mechanic still explained explicitly
                json.dumps(
                    {
                        "novel_id": "control-2021",
                        "chapter_number": 1,
                        "title": "Chapter 1",
                        "text": (
                            "In this world, Aether Weaving is a rare craft defined as binding storm-glass filaments. "
                            "Aether Weaving consists of three harmonic knots (known as the Triad Loom) that stabilize "
                            "an airship's keel."
                        ),
                    }
                ),
            ]
        ),
        encoding="utf-8",
    )

    with wh:
        wh.upsert_novel({"novel_id": "origin-2010", "canonical_title": "Origin 2010", "author": "A", "original_publication_date": "2010-01-01", "source": "test"})
        wh.upsert_novel({"novel_id": "fast-2021", "canonical_title": "Fast 2021", "author": "B", "original_publication_date": "2021-01-01", "source": "test"})
        wh.upsert_novel({"novel_id": "control-2021", "canonical_title": "Control 2021", "author": "C", "original_publication_date": "2021-01-01", "source": "test"})
        ingest_fulltext_jsonl(wh, chapters_jsonl)

        obs_origin = measure_novel_mechanic_exposition(
            "origin-2010",
            "Origin 2010",
            date(2010, 1, 1),
            wh.iter_chapters("origin-2010"),
            "Qi Condensation",
            ["Qi Condensation", "Qi Refining"],
        )
        obs_fast = measure_novel_mechanic_exposition(
            "fast-2021",
            "Fast 2021",
            date(2021, 1, 1),
            wh.iter_chapters("fast-2021"),
            "Qi Condensation",
            ["Qi Condensation", "Qi Refining"],
        )
        assert obs_origin is not None and obs_fast is not None
        assert obs_origin.gloss_density > obs_fast.gloss_density

        # Boyd et al. (2020) Staging vs. Plot Progression check
        staging_origin = compute_staging_score(wh.iter_chapters("origin-2010"))
        staging_fast = compute_staging_score(wh.iter_chapters("fast-2021"))
        assert staging_origin["staging_ratio"] > staging_fast["staging_ratio"]

        ff = analyze_cluster_fast_forwarding(
            wh,
            ["origin-2010", "fast-2021"],
            {"Qi Condensation": ["Qi Condensation", "Qi Refining"], "Dantian": ["Dantian", "Spirit Sea"]},
            control_novel_ids=["control-2021"],
        )
        assert ff["cluster_trend"]["gloss_density_slope_per_year"] < 0

        trav = analyze_cluster_traversals(
            wh,
            ["origin-2010", "fast-2021"],
            {"Qi Condensation": ["Qi Condensation", "Qi Refining"], "Dantian": ["Dantian"]},
        )
        assert trav["shared_substrate_mechanics"] == 2
        assert trav["mean_traversal_divergence"] is not None

        mech = extract_cluster_mechanics(wh, ["origin-2010", "fast-2021"])
        assert mech["novels_with_fulltext"] == 2

        entry = TropeEntry(
            trope_id="em-fast-forwarded-cultivation",
            canonical_name="Fast-Forwarded Cultivation Onboarding",
            source="emergent",
            laconic="A cultivation novel skips explaining Qi realms and Dantians because readers already know them.",
            definition="Later xianxia webnovels treat Qi Condensation and Foundation Establishment as self-evident vocabulary.",
            mechanical_rules=["Assumes canonical 9-stage Qi Condensation -> Foundation Establishment ladder."],
            parent_tropes=["Cultivation", "Xianxia"],
            diagnostic_cues=["Qi Condensation", "Qi Refining", "Dantian"],
            examples=[TropeExample(work="Fast 2021", how_used="Drops Qi Condensation pills in paragraph 1 with zero gloss.")],
        )
        wh.upsert_trope(entry.to_warehouse_dict())
        wiki_files = export_trope_wiki(wh, tmp_path / "wiki")
        assert (tmp_path / "wiki" / "INDEX.md").exists()
        assert len(wiki_files) == 2

        comp = build_comparison_table("Cultivation Lineage", trav, ff)
        assert len(comp) >= 5

        dh = export_all_dh_standards(wh, tmp_path / "dh_exports")
        assert Path(dh["lrmoo_jsonld"]).exists()
        assert Path(dh["skos_tropes_jsonld"]).exists()
        assert Path(dh["web_annotations_jsonld"]).exists()
        assert Path(dh["gephi_gexf"]).exists()
        assert Path(dh["gephi_graphml"]).exists()
        assert Path(dh["palladio_nodes_csv"]).exists()
        assert (tmp_path / "dh_exports" / "tei" / "origin-2010.tei.xml").exists()
        tei_text = (tmp_path / "dh_exports" / "tei" / "origin-2010.tei.xml").read_text(encoding="utf-8")
        assert '<term type="world-mechanic"' in tei_text


def test_dung_argumentation_compossibility_and_xaif(tmp_path: Path) -> None:
    a1 = EdgeArgument(
        arg_id="arg-x-y",
        source_novel_id="x",
        target_novel_id="y",
        ontology_type="vrmmo_near_future_earth",
        claim="x and y coexist in VRMMO Earth",
    )
    a2 = EdgeArgument(
        arg_id="arg-z-y",
        source_novel_id="z",
        target_novel_id="y",
        ontology_type="infinite_flow_abduction",
        claim="z and y coexist in Infinite Flow abduction",
    )
    attacks = build_compossibility_attacks([a1, a2])
    assert len(attacks) == 2  # symmetric mutual rebuttal

    af = ArgumentationFramework([a1, a2], attacks)
    assert af.grounded_extension() == set()  # both UNDEC under pure symmetric rebuttal
    prefs = af.preferred_extensions()
    assert len(prefs) == 2
    assert {"arg-x-y"} in prefs and {"arg-z-y"} in prefs

    # Stable extensions represent the 2 competing complete world-cluster hypotheses
    stables = af.stable_extensions()
    assert len(stables) == 2
    assert af.skeptically_accepted_stable() == set()
    assert af.credulously_accepted_stable() == {"arg-x-y", "arg-z-y"}
    hyps = af.extract_clusters_from_stable_extensions()
    assert len(hyps) == 2
    assert hyps[0]["clusters"][0]["novel_ids"] in (["x", "y"], ["y", "z"])

    # Adding an undefeated undercutting objection against a2 resolves the conflict in favor of a1!
    obj = EdgeArgument(arg_id="obj-a2", arg_kind="undercutting_objection", claim="y is VRMMO, not abduction")
    attacks.append(AttackRelation("ca-u1", "obj-a2", "arg-z-y", "undercutting_attack", "Defeats a2"))
    af2 = ArgumentationFramework([a1, a2, obj], attacks)
    assert af2.grounded_extension() == {"arg-x-y", "obj-a2"}
    assert af2.grounded_labeling()["arg-z-y"] == "OUT"

    xaif = af2.export_xaif_json(tmp_path / "af.xaif.json")
    gexf = af2.export_gephi_gexf(tmp_path / "af.gexf")
    assert xaif.exists() and gexf.exists()
    data = json.loads(xaif.read_text(encoding="utf-8"))
    assert data["metadata"]["semantics"]["groundedExtension"] == ["arg-x-y", "obj-a2"]


def test_reading_list_coreadership_pmi(tmp_path: Path) -> None:
    with Warehouse(tmp_path / "coread.duckdb", tmp_path / "chapters") as wh:
        for nid, title in [("a", "Overgeared"), ("b", "Rebirth of the Thief"), ("c", "Coiling Dragon"), ("d", "Desolate Era")]:
            wh.upsert_novel({"novel_id": nid, "canonical_title": title, "source": "test"})
        wh.insert_comments(
            [
                {"novel_id": "a", "body": "My VRMMO reading list: Overgeared and Rebirth of the Thief are great."},
                {"novel_id": "b", "body": "If you enjoyed Overgeared, definitely try Rebirth of the Thief next!"},
                {"novel_id": "c", "body": "Classic xianxia list: Coiling Dragon and Desolate Era."},
            ]
        )
        pairs = mine_reading_list_cooccurrences(wh, min_co_mentions=2)
        assert len(pairs) == 1
        assert {pairs[0].novel_a, pairs[0].novel_b} == {"a", "b"}
        assert pairs[0].pmi > 0


def test_empirical_serialization_health_and_post_chapter_notes() -> None:
    from datetime import datetime, timedelta, timezone

    base = datetime(2024, 1, 1, tzinfo=timezone.utc)
    # 10 chapters at 1-day cadence, then a 45-day major hiatus, then 200 days silent -> dormant_long_pause
    ts = [base + timedelta(days=i) for i in range(10)]
    ts.append(ts[-1] + timedelta(days=45))
    now = ts[-1] + timedelta(days=200)

    res = compute_serialization_health("test-work", ts, is_formally_completed=False, reference_now=now)
    assert res.baseline_cadence_days == 1.0
    assert res.major_hiatus_count == 1
    assert res.max_gap_days == 45.0
    assert res.empirical_state == "dormant_long_pause"

    notes = extract_post_chapter_pause_notes(
        [
            {
                "chapter_number": 42,
                "text": "The battle ended at dawn. " * 20 + "Author's Note: Sorry, I was in the hospital with wrist pain and will be on hiatus for a month.",
            }
        ]
    )
    assert len(notes) == 1
    assert "health_burnout" in notes[0]["reasons"]
    assert "schedule_hiatus" in notes[0]["reasons"]


def test_comment_supported_trope_mining(tmp_path: Path) -> None:
    from webnovels.tropes.extractor import CANONICAL_4TIER_TROPES, mine_comment_trope_candidates

    with Warehouse(tmp_path / "tropes.duckdb", tmp_path / "chapters") as wh:
        wh.upsert_novel({"novel_id": "n1", "canonical_title": "Regressor Tale", "source": "test"})
        wh.upsert_novel({"novel_id": "n2", "canonical_title": "Demon Murim", "source": "test"})
        wh.insert_comments(
            [
                {"novel_id": "n1", "body": "Love this regressor time loop where he tries to sever fate from a cosmic overlord, great slow burn!"},
                {"novel_id": "n2", "body": "Mount Hua and Heavenly Demon Cult fighting in Murim with a ruthless protagonist and bloodline legacy."},
            ]
        )
        res = mine_comment_trope_candidates(wh, CANONICAL_4TIER_TROPES)
        assert res["total_comments_scanned"] == 2
        by_id = {x["trope_id"]: x for x in res["corroborated_tropes"]}
        assert by_id["time-loop-regression"]["comment_mentions"] >= 1
        assert by_id["fate-overlord-escape-arc"]["comment_mentions"] >= 1
        assert by_id["historic-murim-sects"]["comment_mentions"] >= 1
        emergent_ids = {e["candidate_id"] for e in res["emergent_comment_candidates"]}
        assert "slow-burn-pacing" in emergent_ids
        assert "bloodline-inheritance" in emergent_ids


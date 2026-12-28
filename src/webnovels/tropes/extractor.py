"""Local full-text world-mechanic and emergent trope candidate extractor.

Runs locally across partitioned Parquet chapters to surface:
1. Bracketed System/UI notifications (e.g., [Status], [Ding!], [Skill Acquired]).
2. Power-tier / cultivation realm progressions (e.g., Qi Refining, Foundation Establishment, S-Rank).
3. High-TF-IDF cluster-shared domain n-grams (mechanics shared across >= 2 novels in a cluster).
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer

from webnovels.db.schema import Warehouse


_BRACKET_UI_RE = re.compile(r"\[([A-Za-z][A-Za-z0-9\s\-+:/!]{1,36})\]")
_REALM_TIER_RE = re.compile(
    r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}\s+(?:Realm|Stage|Rank|Tier|Layer|Class|Sequence|Grade|Awakening))\b"
)


def extract_cluster_mechanics(
    warehouse: Warehouse,
    cluster_novel_ids: list[str],
    top_k_terms: int = 30,
    export_batch_path: Path | None = None,
) -> dict[str, Any]:
    """Extract shared world mechanics, UI cues, and power tiers across a cluster's full text."""
    novel_texts: dict[str, str] = {}
    ui_counter: Counter[str] = Counter()
    ui_novel_spread: dict[str, set[str]] = defaultdict(set)
    realm_counter: Counter[str] = Counter()
    realm_novel_spread: dict[str, set[str]] = defaultdict(set)

    for nid in cluster_novel_ids:
        chapters = warehouse.iter_chapters(nid)
        if not chapters:
            continue
        full_text = "\n\n".join(ch["text"] for ch in chapters)
        novel_texts[nid] = full_text

        for m in _BRACKET_UI_RE.finditer(full_text):
            cue = m.group(1).strip()
            ui_counter[cue] += 1
            ui_novel_spread[cue].add(nid)

        for m in _REALM_TIER_RE.finditer(full_text):
            tier = m.group(1).strip()
            realm_counter[tier] += 1
            realm_novel_spread[tier].add(nid)

    shared_ngrams: list[dict[str, Any]] = []
    if len(novel_texts) >= 2:
        nids = list(novel_texts.keys())
        docs = [novel_texts[nid] for nid in nids]
        vec = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 3),
            min_df=2,
            max_features=2000,
        )
        try:
            mat = vec.fit_transform(docs)
            terms = vec.get_feature_names_out()
            scores = mat.mean(axis=0).A1
            doc_freq = (mat > 0).sum(axis=0).A1
            ranked = sorted(
                zip(terms, scores, doc_freq),
                key=lambda x: (-int(x[2]), -float(x[1])),
            )[:top_k_terms]
            for term, score, df in ranked:
                shared_ngrams.append(
                    {"term": str(term), "mean_tfidf": round(float(score), 4), "novel_count": int(df)}
                )
        except ValueError:
            pass

    shared_ui = [
        {"cue": k, "mentions": int(v), "novel_count": len(ui_novel_spread[k])}
        for k, v in ui_counter.most_common(25)
    ]
    shared_realms = [
        {"tier": k, "mentions": int(v), "novel_count": len(realm_novel_spread[k])}
        for k, v in realm_counter.most_common(25)
    ]

    result = {
        "novels_with_fulltext": len(novel_texts),
        "shared_domain_terms": shared_ngrams,
        "bracketed_ui_cues": shared_ui,
        "power_tier_mentions": shared_realms,
    }

    if export_batch_path is not None:
        export_batch_path = Path(export_batch_path)
        export_batch_path.parent.mkdir(parents=True, exist_ok=True)
        export_batch_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    return result


# ---------------------------------------------------------------------------
# 4-Tier Trope Ontology & Comment-Supported Trope Candidate Mining
# ---------------------------------------------------------------------------

CANONICAL_4TIER_TROPES: list[dict[str, Any]] = [
    # Tier 0: Macro-Domain (broad separation only — NO lineage signal)
    {
        "trope_id": "cultivation-domain",
        "canonical_name": "Cultivation / Xianxia Domain",
        "source": "tvtropes",
        "trope_tier": 0,
        "analytical_role": "macro_domain",
        "laconic": "Broad East Asian fantasy macro-genre centered on Daoist spiritual progression toward immortality.",
        "definition": "Macro-domain encompassing Xianxia and Xuanhuan works where characters absorb Qi/spiritual energy to ascend mortal limits. Too broad to establish intertextual lineage on its own.",
        "mechanical_rules": ["Coarse domain separation only; never sufficient for shared-world clustering."],
        "parent_tropes": ["Xianxia", "Wuxia"],
        "diagnostic_cues": ["cultivation", "xianxia", "xuanhuan", "immortal", "dao", "spiritual energy", "cultivator"],
        "mu_categories": ["Cultivation", "Xianxia", "Xuanhuan"],
    },
    {
        "trope_id": "murim-wuxia-domain",
        "canonical_name": "Murim / Wuxia Martial World",
        "source": "tvtropes",
        "trope_tier": 0,
        "analytical_role": "macro_domain",
        "laconic": "Martial arts underworld (Jianghu / Murim) governed by sects, clans, and internal energy.",
        "definition": "Broad Chinese Wuxia and Korean Murim macro-domain centered on martial artists, swordsmanship, and sect politics.",
        "mechanical_rules": ["Coarse domain separation; requires Tier 1 historic institutions or Tier 3 arcs to test coexistence."],
        "parent_tropes": ["Wuxia"],
        "diagnostic_cues": ["murim", "jianghu", "wuxia", "martial world", "martial arts", "internal energy", "martial artist"],
        "mu_categories": ["Martial Arts", "Wuxia", "Murim"],
    },
    {
        "trope_id": "litrpg-gamelit-domain",
        "canonical_name": "LitRPG / GameLit Domain",
        "source": "tvtropes",
        "trope_tier": 0,
        "analytical_role": "macro_domain",
        "laconic": "Narrative structured explicitly around RPG levels, stats, classes, and game mechanics.",
        "definition": "Macro-domain where characters experience quantified stats, experience points, levels, and skill trees.",
        "mechanical_rules": ["Broad domain separator; distinguish VRMMO games from real-world System apocalypses."],
        "parent_tropes": ["RPGMechanicsVerse"],
        "diagnostic_cues": ["litrpg", "gamelit", "level up", "exp", "stats", "skill tree", "mana", "hp"],
        "mu_categories": ["Game Elements", "RPG", "Virtual Reality", "Level System"],
    },
    {
        "trope_id": "portal-isekai-domain",
        "canonical_name": "Portal Fantasy / Transmigration Domain",
        "source": "tvtropes",
        "trope_tier": 0,
        "analytical_role": "macro_domain",
        "laconic": "Protagonist is transported, summoned, or reincarnated into another world or novel.",
        "definition": "Broad portal fantasy / isekai / transmigration domain bridging modern Earth literacy with a secondary world.",
        "mechanical_rules": ["Coarse domain separator; requires specific world mechanics to link lineages."],
        "parent_tropes": ["TrappedInAnotherWorld"],
        "diagnostic_cues": ["isekai", "transmigrat", "reincarnat", "other world", "summoned", "transported to another world"],
        "mu_categories": ["Transported to Another World", "Reincarnation", "Isekai"],
    },
    # Tier 1: Shared World Substrate (enables worldbuilding fast-forwarding)
    {
        "trope_id": "qi-meridian-ladder",
        "canonical_name": "Qi Refining → Golden Core → Nascent Soul Ladder",
        "source": "emergent",
        "trope_tier": 1,
        "analytical_role": "substrate_convention",
        "laconic": "Standardized Daoist cultivation realm hierarchy popularized by Piao Miao Zhi Lu (2003) and RMJI (2008).",
        "definition": "Shared multi-stage power substrate (Qi Condensation/Refining, Foundation Establishment, Golden Core, Nascent Soul, Soul Formation) stored in the Dantian and meridians, allowing later authors to skip exposition.",
        "mechanical_rules": ["Requires Dantian & meridian circulation", "Discrete bottleneck breakthroughs between realms"],
        "parent_tropes": ["Cultivation", "PowerLevels"],
        "diagnostic_cues": ["dantian", "meridian", "qi refining", "qi condensation", "foundation establishment", "golden core", "nascent soul", "soul formation"],
        "mu_categories": ["Cultivation", "Weak to Strong"],
    },
    {
        "trope_id": "historic-murim-sects",
        "canonical_name": "Historic Murim Institutions (Nine Great Sects & Demon Cult)",
        "source": "emergent",
        "trope_tier": 1,
        "analytical_role": "substrate_convention",
        "laconic": "Shared institutional map of Shaolin, Wudang, Mount Hua, Tang Clan, Beggar's Sect, and Heavenly Demon Cult.",
        "definition": "Canonized from Jin Yong and Korean Sin-Muhyeop, this institutional geography allows authors to fast-forward political factions immediately—raising the test of Coexistent Shared History vs. Counterfactual Rewrite.",
        "mechanical_rules": ["Named historical/canonical sects occupy fixed moral alignments (Orthodox, Unorthodox, Demonic)"],
        "parent_tropes": ["Wuxia", "AbsurdlyPowerfulStudentCouncil"],
        "diagnostic_cues": ["wudang", "shaolin", "mount hua", "hua sect", "tang clan", "beggar sect", "heavenly demon", "demon cult", "demonic cult", "orthodox sect", "unorthodox"],
        "mu_categories": ["Martial Arts", "Sects", "Murim"],
    },
    {
        "trope_id": "hunter-gate-awakening",
        "canonical_name": "Dungeon Gates, Hunter Guilds & Rank Awakening",
        "source": "emergent",
        "trope_tier": 1,
        "analytical_role": "substrate_convention",
        "laconic": "Modern Earth invaded by dimensional dungeon gates, producing Awakened Hunters ranked E through S.",
        "definition": "Standardized Korean urban-fantasy substrate where portals/gates open across contemporary cities, managed by Hunter Associations and corporate guilds.",
        "mechanical_rules": ["Dimensional gates spawn monsters & mana crystals", "Awakened individuals are bureaucratically graded (E-rank to S-rank)"],
        "parent_tropes": ["DungeonCrawling", "Masquerade"],
        "diagnostic_cues": ["hunter", "dungeon gate", "awakened", "s-rank", "f-rank", "e-rank", "hunter association", "mana stone", "raid", "gate break"],
        "mu_categories": ["Dungeon", "Hunters", "Monsters", "Modern Knowledge"],
    },
    {
        "trope_id": "vrmmo-capsule-world",
        "canonical_name": "Full-Dive VRMMO Capsule & Global Gaming Economy",
        "source": "tvtropes",
        "trope_tier": 1,
        "analytical_role": "substrate_convention",
        "laconic": "Near-future Earth where billions play a hyper-realistic VRMMO capsule game with real-money exchange.",
        "definition": "Shared diegetic substrate where in-game gold converts to real currency, pro-gamers are celebrities, and AI-run NPCs possess near-sentience (Moonlight Sculptor → Overgeared → Rebirth of the Thief).",
        "mechanical_rules": ["Players log in via physical VR capsules/helmets", "In-game items carry real-world cash value"],
        "parent_tropes": ["VirtualReality", "MMORPG"],
        "diagnostic_cues": ["vrmmo", "capsule", "virtual reality", "in-game", "npc", "guild war", "log in", "login", "mmorpg", "player"],
        "mu_categories": ["Virtual Reality", "MMORPG", "Online Game"],
    },
    {
        "trope_id": "alchemy-artifact-refining",
        "canonical_name": "Pill Alchemy, Spirit Herbs & Artifact Refining",
        "source": "emergent",
        "trope_tier": 1,
        "analytical_role": "substrate_convention",
        "laconic": "Material economy of medicinal pills, spirit stones, cauldrons, and talismans powering cultivation.",
        "definition": "Shared cultivation resource substrate where alchemy grades, pill tribulations, spirit stones, and flying-sword forging anchor economic advancement.",
        "mechanical_rules": ["Cultivation bottlenecks can be accelerated via graded pills & spirit herbs", "Spirit stones function as universal currency"],
        "parent_tropes": ["AlchemyIsMagic", "ItemCrafting"],
        "diagnostic_cues": ["pill", "alchemy", "alchemist", "spirit stone", "cauldron", "talisman", "elixir", "herb", "artifact", "refining"],
        "mu_categories": ["Alchemy", "Crafting", "Magic"],
    },
    {
        "trope_id": "sect-hierarchy-jade-slips",
        "canonical_name": "Outer/Inner/Core Sect Hierarchy & Jade Slips",
        "source": "emergent",
        "trope_tier": 1,
        "analytical_role": "substrate_convention",
        "laconic": "Meritocratic sect ladder (Outer, Inner, Core disciples, Elders) with contribution points and jade-slip manuals.",
        "definition": "Institutional convention inside cultivation worlds governing sect tournaments, forbidden grounds, contribution halls, and spiritual-sense jade slips.",
        "mechanical_rules": ["Strict caste-like promotion from Outer to Core disciple", "Martial/Dao techniques stored in jade slips"],
        "parent_tropes": ["WizardingSchool", "RankInflation"],
        "diagnostic_cues": ["outer disciple", "inner disciple", "core disciple", "sect master", "elder", "jade slip", "sect tournament", "contribution point"],
        "mu_categories": ["Sects", "Academy", "Tournament"],
    },
    {
        "trope_id": "tower-floor-climber",
        "canonical_name": "Dimensional Tower Climbing Substrate",
        "source": "emergent",
        "trope_tier": 1,
        "analytical_role": "substrate_convention",
        "laconic": "Challengers ascend a multi-floor cosmic tower with floor bosses, tutorials, and reward shops.",
        "definition": "Shared vertical progression substrate where humanity or chosen climbers ascend numbered floors (Tutorial → 1st Floor → 99th/100th Floor).",
        "mechanical_rules": ["Discrete floor-clear quests", "Safe zones and point shops between floors"],
        "parent_tropes": ["TowerOfBabel", "DungeonCrawling"],
        "diagnostic_cues": ["tower", "floor", "tutorial", "climber", "boss room", "clear the floor", "99th floor", "100th floor"],
        "mu_categories": ["Tower", "Survival Game", "Dungeon"],
    },
    {
        "trope_id": "magic-academy-nobility",
        "canonical_name": "Imperial Magic Academy & Mana Circles",
        "source": "tvtropes",
        "trope_tier": 1,
        "analytical_role": "substrate_convention",
        "laconic": "Pseudo-European fantasy world with mana-circle mages, sword aura masters, and aristocratic academies.",
        "definition": "Standardized Korean/Western fantasy substrate combining circle-based magic (1st–9th Circle), Aura Blade knights, and noble-house academy politics.",
        "mechanical_rules": ["Mages advance via numbered Mana Circles; knights via Sword Aura"],
        "parent_tropes": ["WizardingSchool", "StandardFantasySetting"],
        "diagnostic_cues": ["academy", "mana circle", "aura", "archmage", "duke", "empire", "noble", "knight", "swordmaster"],
        "mu_categories": ["Academy", "Magic", "Nobility", "Sword and Magic"],
    },
    # Tier 2: Unique World Mechanics (fuzzy closeness signal)
    {
        "trope_id": "time-loop-regression",
        "canonical_name": "Regression / Second-Chance Timeline Loop",
        "source": "tvtropes",
        "trope_tier": 2,
        "analytical_role": "unique_mechanic",
        "laconic": "Protagonist dies or reaches an apocalyptic end and returns to an earlier point with future memories.",
        "definition": "Temporal-reset mechanic allowing the protagonist to monopolize hidden opportunities, prevent betrayals, and speedrun power scaling.",
        "mechanical_rules": ["Retains memories/skills across timeline reset", "Future knowledge decays as butterfly effects diverge"],
        "parent_tropes": ["PeggySue", "GroundhogDayLoop"],
        "diagnostic_cues": ["regress", "regressor", "go back in time", "past life", "previous life", "second chance", "time loop", "reborn", "returned to the past"],
        "mu_categories": ["Time Travel", "Second Chance", "Regression", "Reincarnation"],
    },
    {
        "trope_id": "system-ui-status-screen",
        "canonical_name": "Diegetic System UI & [Status] Notifications",
        "source": "emergent",
        "trope_tier": 2,
        "analytical_role": "unique_mechanic",
        "laconic": "Floating holographic system interface issuing quests, [Ding!] alerts, and stat allocations.",
        "definition": "A diegetic game-like System bound to the protagonist (or all humans), surfacing bracketed notifications and instant skill-leveling.",
        "mechanical_rules": ["Bracketed UI prompts visible to the host", "Quest completion yields immediate stat/item rewards"],
        "parent_tropes": ["GameSystem", "InterfaceScrew"],
        "diagnostic_cues": ["[status", "[system", "[ding", "status window", "system notification", "quest completed", "attribute point", "cheat system"],
        "mu_categories": ["System", "Game Elements", "Level System"],
    },
    {
        "trope_id": "crafting-blacksmith-class",
        "canonical_name": "Legendary Crafting / Blacksmith Class Exploit",
        "source": "emergent",
        "trope_tier": 2,
        "analytical_role": "unique_mechanic",
        "laconic": "Protagonist turns a non-combat production class (blacksmith, sculptor, enchanter) into an apex build.",
        "definition": "Mechanic where crafting mastery grants combat stats, mythic gear, and market dominance over traditional combat classes.",
        "mechanical_rules": ["Production skill proficiency feeds directly into combat stats/items"],
        "parent_tropes": ["UltimateBlacksmith", "ItemCrafting"],
        "diagnostic_cues": ["blacksmith", "forge", "forging", "sculptor", "crafting", "legendary item", "anvil", "hammer", "production class"],
        "mu_categories": ["Blacksmith", "Crafting", "Virtual Reality"],
    },
    {
        "trope_id": "sign-in-checkin-speedrun",
        "canonical_name": "Daily Sign-In / Check-In Location Speedrun",
        "source": "emergent",
        "trope_tier": 2,
        "analytical_role": "unique_mechanic",
        "laconic": "Protagonist gains top-tier cultivation rewards by silently signing in at famous lore locations.",
        "definition": "Sub-genre mechanic that aggressively fast-forwards power scaling by rewarding passive check-ins at sacred sites while avoiding conflict.",
        "mechanical_rules": ["Daily or location-triggered check-in grants high-tier manuals/elixirs", "Encourages low-profile ('gou') survival"],
        "parent_tropes": ["InstantExpert", "StoryBreakerPower"],
        "diagnostic_cues": ["sign-in", "sign in", "check-in", "check in", "signed in", "reward obtained"],
        "mu_categories": ["System", "Overpowered Protagonist"],
    },
    {
        "trope_id": "cheat-artifact-bottle",
        "canonical_name": "Hidden Growth Artifact / Ring Grandpa",
        "source": "emergent",
        "trope_tier": 2,
        "analytical_role": "unique_mechanic",
        "laconic": "A humble or crippled protagonist obtains a secret relic (green bottle, ring spirit, pearl) that accelerates growth.",
        "definition": "Foundational Xianxia equalizer (RMJI's green bottle, BTTH's ring elder Yao Lao, ISSTH's copper mirror) allowing low-talent MCs to outpace geniuses.",
        "mechanical_rules": ["Secret relic duplicates herbs, houses an ancient master, or purifies Qi"],
        "parent_tropes": ["ArtifactOfPower", "MentorOccupationalHazard"],
        "diagnostic_cues": ["mysterious bottle", "green bottle", "ancient ring", "spirit in the ring", "mysterious bead", "copper mirror", "pendant", "treasure"],
        "mu_categories": ["Artifacts", "Weak to Strong", "Cheat"],
    },
    {
        "trope_id": "ai-chip-bio-optimizer",
        "canonical_name": "Implanted AI Chip / Quantitative Bio-Optimizer",
        "source": "emergent",
        "trope_tier": 2,
        "analytical_role": "unique_mechanic",
        "laconic": "A sci-fi bio-chip transmigrates with the MC into a magic/cultivation world, turning mysticism into data.",
        "definition": "Signature mechanic of Warlock of the Magus World and its descendants, scanning spells, bloodlines, and alchemy into exact percentage simulations.",
        "mechanical_rules": ["A.I. Chip scans targets, simulates spell matrices, and optimizes bodily stats"],
        "parent_tropes": ["Magitek", "SmartProtagonist"],
        "diagnostic_cues": ["a.i. chip", "ai chip", "bio-chip", "chip", "scan complete", "simulation", "beep!", "data analysis"],
        "mu_categories": ["Smart Male Lead", "Futuristic", "Magic"],
    },
    {
        "trope_id": "face-slapping-young-master",
        "canonical_name": "Arrogant Young Master & Face-Slapping Loop",
        "source": "emergent",
        "trope_tier": 2,
        "analytical_role": "unique_mechanic",
        "laconic": "Recurring escalation cycle where aristocratic bullies provoke the hidden-power MC and suffer public humiliation.",
        "definition": "Signature serialized pacing engine in Chinese webnovels: 'courting death', broken engagements, auction-house clashes, and escalating clan elders.",
        "mechanical_rules": ["Social hierarchy insult triggers escalating retaliation up the clan seniority ladder"],
        "parent_tropes": ["AsskickingLeadsToLeadership", "LaserGuidedKarma"],
        "diagnostic_cues": ["young master", "courting death", "face-slap", "face slap", "slap", "giving face", "jade beauty", "broken engagement", "trash"],
        "mu_categories": ["Arrogant Characters", "Revenge", "Face-slapping"],
    },
    {
        "trope_id": "ruthless-pragmatic-mc",
        "canonical_name": "Ruthless / Pragmatic / Villainous Protagonist",
        "source": "tvtropes",
        "trope_tier": 2,
        "analytical_role": "unique_mechanic",
        "laconic": "Protagonist rejects heroic morality, acting purely on cold self-interest, schemes, and survival.",
        "definition": "Anti-heroic or villainous protagonist archetype (Reverend Insanity, Warlock of the Magus World, The Devil Butler) driving reader migration when censored.",
        "mechanical_rules": ["Protagonist prioritizes benefits/immortality over loyalty or conventional ethics"],
        "parent_tropes": ["VillainProtagonist", "PragmaticVillainy"],
        "diagnostic_cues": ["ruthless", "cold-blooded", "villain", "pragmatic", "shameless", "scheming", "benefits", "anti-hero", "evil mc"],
        "mu_categories": ["Ruthless Protagonist", "Cunning Protagonist", "Villain", "Antihero Protagonist"],
    },
    {
        "trope_id": "infinite-flow-instance-worlds",
        "canonical_name": "Infinite Flow / Survival Instance Multiverse",
        "source": "emergent",
        "trope_tier": 2,
        "analytical_role": "unique_mechanic",
        "laconic": "Participants are pulled into deadly movie/horror/fantasy instance worlds by a Main God Space.",
        "definition": "Pioneered by Terror Infinity (2007), combining hub-world upgrades with rotating survival scenarios across disparate genre worlds.",
        "mechanical_rules": ["Central hub ('Main God Space') teleports teams into timed survival missions"],
        "parent_tropes": ["DeadlyGame", "MassiveMultiplayerCrossover"],
        "diagnostic_cues": ["infinite flow", "main god", "instance", "survival game", "mission failed", "horror movie", "reincarnator", "points exchange"],
        "mu_categories": ["Survival Game", "Transported to Another World", "Horror"],
    },
    {
        "trope_id": "constellation-sponsor-stream",
        "canonical_name": "Constellation Sponsors & Cosmic Livestream Economy",
        "source": "emergent",
        "trope_tier": 2,
        "analytical_role": "unique_mechanic",
        "laconic": "Transcendent mythological entities ('Constellations') watch mortals survive and donate coins/stigmata.",
        "definition": "Signature Korean webnovel mechanic (Omniscient Reader's Viewpoint lineage) fusing apocalyptic survival scenarios with Twitch-style divine patronage.",
        "mechanical_rules": ["Godlike viewers send indirect messages and donate coins for entertainment"],
        "parent_tropes": ["GodsNeedPrayerBadly", "DeadlyGame"],
        "diagnostic_cues": ["constellation", "sponsor", "scenario", "coins", "dokkaebi", "indirect message", "star stream", "stigma"],
        "mu_categories": ["Gods", "Apocalypse", "Survival Game"],
    },
    {
        "trope_id": "body-possession-transmigration",
        "canonical_name": "Possession into Cannon-Fodder / Novel Extra Body",
        "source": "emergent",
        "trope_tier": 2,
        "analytical_role": "unique_mechanic",
        "laconic": "Reader wakes up inside the body of a minor extra, trash noble, or doomed villain from a novel they read.",
        "definition": "Meta-fictional transmigration mechanic enabling instant plot-knowledge leverage without full time-loop mechanics.",
        "mechanical_rules": ["Protagonist possesses meta-knowledge of the original story's plot and hidden pieces"],
        "parent_tropes": ["TrappedInTVLand", "GenreSavvy"],
        "diagnostic_cues": ["extra", "possessed", "novel i read", "original plot", "cannon fodder", "villainess", "trash of the", "transmigrated into"],
        "mu_categories": ["Transported into a Game World", "Reincarnation", "Aristocracy"],
    },
    {
        "trope_id": "heavenly-tribulation-ascension",
        "canonical_name": "Heavenly Lightning Tribulation & Upper-Realm Ascension",
        "source": "emergent",
        "trope_tier": 2,
        "analytical_role": "unique_mechanic",
        "laconic": "Defying the Heavens triggers divine lightning trials and multi-plane vertical ascension.",
        "definition": "Cosmological escalation mechanic resetting power stakes as the protagonist ascends from a mortal realm to immortal/divine planes.",
        "mechanical_rules": ["Major realm breakthroughs provoke heavenly lightning", "Apex mortals ascend to higher spatial realms"],
        "parent_tropes": ["AscendToAHigherPlaneOfExistence", "PowerCreep"],
        "diagnostic_cues": ["tribulation", "heavenly lightning", "ascend", "ascension", "upper realm", "immortal realm", "defy the heavens", "mortal realm"],
        "mu_categories": ["Cultivation", "Gods", "Xianxia"],
    },
    # Tier 3: Diagnostic Plot-Arc / Root-Cause (sufficient lineage signal)
    {
        "trope_id": "fate-overlord-escape-arc",
        "canonical_name": "Escaping a Cosmic Fate-Controlling Overlord",
        "source": "emergent",
        "trope_tier": 3,
        "analytical_role": "diagnostic_plot_arc",
        "laconic": "Regression/cultivation is not merely power-ups, but a desperate struggle to escape a looming cosmic overlord controlling fate.",
        "definition": "Diagnostic root-cause plot arc linking works where an apex entity (Sage Emperor, Heaven's Will, Seat of Light) manipulates timelines/destiny and the MC uses loops/defiance to break free.",
        "mechanical_rules": ["Looming cosmological antagonist controls fate/reincarnation cycles", "Protagonist's core arc is severing karmic/fate shackles"],
        "parent_tropes": ["ScrewDestiny", "CosmicHorrorStory"],
        "diagnostic_cues": ["heaven's will", "sage emperor", "fate gu", "sever fate", "defy fate", "destiny", "cycle of reincarnation", "overlord", "seat of light", "karma"],
        "mu_categories": ["Time Travel", "Cultivation", "Philosophical"],
    },
    {
        "trope_id": "orthodoxy-vs-demon-cult-war",
        "canonical_name": "Orthodox Murim Alliance vs. Heavenly Demon Cult War",
        "source": "emergent",
        "trope_tier": 3,
        "analytical_role": "diagnostic_plot_arc",
        "laconic": "Macro-historical conflict between the Nine Great Sects / Murim Alliance and the Heavenly Demon Cult.",
        "definition": "Diagnostic institutional plot arc testing whether multiple Murim serials coexist in a shared historical timeline or rewrite the same Demon Cult war counterfactually.",
        "mechanical_rules": ["Bipolar war between Murim Alliance (Shaolin/Wudang/Mount Hua) and Heavenly Demon Divine Cult"],
        "parent_tropes": ["GoodVersusEvil", "Wuxia"],
        "diagnostic_cues": ["murim alliance", "heavenly demon cult", "blood cult", "unorthodox faction", "orthodox alliance", "great war", "heavenly demon"],
        "mu_categories": ["Martial Arts", "Sects", "War"],
    },
    {
        "trope_id": "hidden-class-economy-disruption",
        "canonical_name": "Hidden-Class Disruption of Global VRMMO Economy",
        "source": "emergent",
        "trope_tier": 3,
        "analytical_role": "diagnostic_plot_arc",
        "laconic": "Indebted protagonist exploits a hidden/undervalued VRMMO class to upend mega-guilds and real-world debt.",
        "definition": "Diagnostic structural premise linking Moonlight Sculptor (2007), Rebirth of the Thief (2010), and Overgeared (2014): real-world financial desperation solved by breaking a global VRMMO's economic balance.",
        "mechanical_rules": ["Real-world financial debt drives VRMMO grinding", "Unique/hidden class disrupts corporate guild monopolies"],
        "parent_tropes": ["RagsToRiches", "GameBreaker"],
        "diagnostic_cues": ["hidden class", "legendary class", "debt", "guild monopoly", "auction house", "world message", "satisfy", "real money"],
        "mu_categories": ["Virtual Reality", "MMORPG", "Poor to Rich"],
    },
    {
        "trope_id": "eldritch-sequence-madness-arc",
        "canonical_name": "Eldritch Sequence Ascension & Cosmic Madness",
        "source": "emergent",
        "trope_tier": 3,
        "analytical_role": "diagnostic_plot_arc",
        "laconic": "Advancing through occult potion/pathway sequences risks losing control to Outer Gods and cosmic corruption.",
        "definition": "Diagnostic plot arc fusing Victorian/occult mystery with progression where every power-up brings existential madness (Lord of the Mysteries lineage).",
        "mechanical_rules": ["Power progression requires digesting occult sequences/potions", "Higher knowledge invites cosmic corruption & loss of control"],
        "parent_tropes": ["CosmicHorrorStory", "SanitySlippage"],
        "diagnostic_cues": ["sequence", "potion", "lose control", "outer god", "beyonder", "corruption", "eldritch", "madness", "occult", "tarot"],
        "mu_categories": ["Mystery", "Supernatural", "Horror"],
    },
]

# Emergent reader-slang / community-coined trope candidates to check in comments
_EMERGENT_COMMENT_SLANG: dict[str, list[str]] = {
    "slow-burn-pacing": ["slow burn", "slow pace", "slow start", "takes a while"],
    "info-dump-exposition": ["info dump", "infodump", "exposition", "world building", "worldbuilding"],
    "power-creep-bloat": ["power creep", "power scaling", "powerscaling", "repetitive", "filler"],
    "harem-romance-subplot": ["harem", "romance", "waifu", "female lead", "love interest"],
    "op-mc-power-fantasy": ["op mc", "overpowered", "power fantasy", "wish fulfillment", "curb stomp"],
    "kingdom-sect-building": ["kingdom building", "sect building", "base building", "clan building"],
    "necromancer-summoner": ["necromancer", "undead", "summoner", "shadow monarch", "skeleton"],
    "slice-of-life-cozy": ["slice of life", "comedic", "comedy", "wholesome", "funny"],
    "revenge-betrayal-arc": ["revenge", "betrayal", "betrayed", "vengeance"],
    "bloodline-inheritance": ["bloodline", "inheritance", "legacy", "ancient clan"],
    "translation-quality-note": ["translation", "translator", "mtl", "machine translation", "editing"],
}


def mine_comment_trope_candidates(
    warehouse: Warehouse,
    trope_catalog: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Mine AoIR-anonymized reader comments to corroborate 4-tier tropes and surface emergent candidates.

    Strictly AoIR 3.0 compliant: returns ONLY aggregate mention counts, novel spread, and
    trope-level corroboration — zero commenter handles and zero verbatim user quotes.
    """
    catalog = trope_catalog or CANONICAL_4TIER_TROPES
    comments = warehouse.conn.execute(
        "SELECT comment_id, novel_id, body FROM comments"
    ).fetchall()

    trope_comment_mentions: Counter[str] = Counter()
    trope_comment_novels: dict[str, set[str]] = defaultdict(set)
    novel_trope_comment_hits: dict[tuple[str, str], int] = Counter()

    emergent_mentions: Counter[str] = Counter()
    emergent_novels: dict[str, set[str]] = defaultdict(set)

    for _cid, nid, body in comments:
        low = (body or "").lower()
        if not low:
            continue
        for t in catalog:
            tid = t["trope_id"]
            if any(cue.lower() in low for cue in t.get("diagnostic_cues", [])):
                trope_comment_mentions[tid] += 1
                trope_comment_novels[tid].add(nid)
                novel_trope_comment_hits[(nid, tid)] += 1
        for slug, cues in _EMERGENT_COMMENT_SLANG.items():
            if any(c in low for c in cues):
                emergent_mentions[slug] += 1
                emergent_novels[slug].add(nid)

    corroborated_tropes = [
        {
            "trope_id": t["trope_id"],
            "canonical_name": t["canonical_name"],
            "trope_tier": t["trope_tier"],
            "analytical_role": t["analytical_role"],
            "comment_mentions": int(trope_comment_mentions[t["trope_id"]]),
            "comment_novel_spread": len(trope_comment_novels[t["trope_id"]]),
        }
        for t in catalog
    ]
    corroborated_tropes.sort(key=lambda x: (-x["comment_mentions"], x["trope_tier"]))

    emergent_candidates = [
        {
            "candidate_id": slug,
            "cues": _EMERGENT_COMMENT_SLANG[slug],
            "comment_mentions": int(emergent_mentions[slug]),
            "novel_spread": len(emergent_novels[slug]),
        }
        for slug in _EMERGENT_COMMENT_SLANG
        if emergent_mentions[slug] > 0
    ]
    emergent_candidates.sort(key=lambda x: (-x["comment_mentions"], -x["novel_spread"]))

    return {
        "total_comments_scanned": len(comments),
        "corroborated_tropes": corroborated_tropes,
        "emergent_comment_candidates": emergent_candidates,
        "novel_trope_comment_hits": {f"{nid}::{tid}": cnt for (nid, tid), cnt in novel_trope_comment_hits.items()},
    }


# Research Questions, Data Collection & Analytical Methodology

> **Project**: *Agonistic Collective Works in Serialized Webnovels*
> **Architecture**: Strictly separated into **(1) Research Questions**, **(2) Stratified Data Collection & Provenance**, **(3) Analytical Methods & What Each Serves**, and **(4) Empirical Audit & Known Gaps**.

---

## 1. Re-Arranged Research Questions (RQ1–RQ5)

### Primary Research Questions (Core Literary & Narratological Thesis)
- **RQ1 — Agonistic Collective Works & Compossibility**: Do uncoordinated serialized webnovel authors form identifiable *collective storyworlds* through unattributed borrowing of settings, power systems, and historical martial institutions (e.g., Wudang, Shaolin, Heavenly Demon Cult), and can genuine shared-world lineages be formally separated from parallel counterfactual rewrites or superficial trope overlap?
- **RQ2 — Worldbuilding Fast-Forwarding & Narrative Density**: As a collective lineage matures chronologically, do later authors *fast-forward exposition*—reducing opening worldbuilding **Staging** (Boyd et al., 2020), first-mention latency, and explanatory glosses—by exploiting readers' pre-existing familiarity with the shared substrate? How does this affect scale-invariant **narrative density** (`MATTR`, `zlib` information density)?
- **RQ3 — Comparative Scale vs. Classic Print Fantasy**: When competing serialized traversals of a shared world are aggregated into a single collective work, how do their scale, **author productivity** (words/year/author), **estimated audience reach**, and **narrative density** compare against classic print fantasy storyworlds (e.g., Tolkien, Jordan, Sanderson, Erickson)?

### Secondary Research Questions (Ecosystem, Stratification & Global Outreach)
- **RQ4 — Ecosystem Health, Commercial Survivorship & Stratification (Track A vs. Track B)**: How do lifecycle health metrics (completion, empirical hiatuses/cadence decay, authorial dormancy vs. translation-portal drops, comic adaptation lag, and audience cannibalization) differ between the **high-signal, commercially filtered export canon** (Track A) and the **uncurated self-publishing / informal / minor tier** (Track B)—and how do corporate acquisitions (Qidian/Webnovel 2017, Kakao/Wuxiaworld 2021, Naver/Munpia 2021) reshape the canon?
- **RQ5 — Informal Translation, Piracy & Transnational Outreach Beyond Source Languages**: How do unlicensed fan translations, pirate aggregators, and machine-translated (MTL) redistributions drive cultural outreach and genre diffusion *outside* Chinese and Korean linguistic audiences (English, Spanish, French, Portuguese, Indonesian, Russian, Arabic, etc.) via an English bridge-language cascade?

---

## 2. Data Collection & Provenance Architecture (Strictly Separated from Analysis)

To eliminate survivorship confounding while allowing **non-Chinese/Korean-speaking researchers to inspect every analyzed prose text directly in English**, data collection is stratified into **three tracks** with strict separation between **metadata-only collection** and **English full-text collection**:

### Track A — High-Signal, Commercially Filtered "Export Canon"
- **Source**: Wuxiaworld public catalog API (`/api/novels?page=1..6`, `/api/novels/details/{slug}`) + **free public opening chapters only (Ch. 1–5)**; paywalls strictly respected.
- **Collected Assets (`data/wuxiaworld_top100.duckdb` + `data/chapters/`)**:
  - **$N = 255$ licensed works** (`161` Chinese, median debut `2018`, range `2004–2025`; `94` Korean, median debut `2019`, range `2007–2025`).
  - **$n = 243 / 255$ works (95.3%) with real English opening chapters**: **1,211 chapters** / **2,497,694 words**.
- **Bibliographic Enrichment**:
  - **MangaUpdates REST API v1**: `238 / 255` high-confidence matches (`rapidfuzz.token_set_ratio >= 80`), syncing **238 verified original-language debut years** and community-voted trope categories.
  - **AniList GraphQL API**: `38` cross-media adaptation records (statuses, popularity, recommendation-migration votes, anonymized reviews).
  - **Reader Paratext (`PullPush` / `r/noveltranslations` + AniList)**: `363` AoIR-anonymized comments and multi-work reading lists (`429` circuit-breaker enforced).

### Track B — Self-Publishing, Informal & Minor Tier (`data/track_b_informal/`)
- **Track B-1 (Chinese Self-Published Metadata Only)**: **JJWXC** uncurated chronological stream (`bookbase.php?sortType=3`, `robots.txt: Allow: /`) — **$n = 293$ minor/informal works** (status, character count, points, genre, timestamp; zero text scraped).
- **Track B-2 (Korean & Chinese Minor Metadata Only)**: **MangaUpdates REST API v1** (`type: Novel`, `< 25` votes, strictly excluding Track A Wuxiaworld titles) — **$n = 180$ low-visibility works**.
- **Track B-3 (English Informal/Minor Text Control)**: MIT-licensed **`syuanbo/royalroad-breakout`** HuggingFace research dataset, filtered strictly to **minor/non-breakout works (`followers < 200`, median `8` followers)** — **$n = 172$ English opening excerpts** for direct English prose comparison.

### Track C — Historical Precursors, Classic Benchmarks & Transnational Proxies
- **Classic Print Fantasy Benchmark**: 10 canonical print fantasy storyworlds (`src/webnovels/metrics/classic_benchmark.py`: Tolkien, Jordan, Sanderson, Martin, Erickson, Rowling, Pratchett, Hobb, Le Guin, Sapkowski) with published word counts, author productivity, and estimated audience reach.
- **Pre-Webnovel & Pre-Acquisition Traces**: Documented historical lineage (1932 *Shushan Jianxia Zhuan*, 1957–1967 Jin Yong / SPCNet fan-TLs, 1997 *Dragon Raja*, 2003 *Piao Miao Zhi Lü*, 2007 *The Legendary Moonlight Sculptor*, plus early Wuxiaworld flagships removed after the 2017 Qidian split).
- **Transnational Outreach Proxy (`data/rq2_piracy_outreach/`)**: **CC0 Wikidata API** (`wikidata.org/w/api.php`) multilingual Wikipedia sitelinks across `17 / 20` matched CN/KR flagships + published industry anti-piracy whitepapers (Kakao Entertainment **P.CoK**, Yuewen/Webnovel). **Zero pirate sites are ever scraped or linked.**

### Collection Integrity, Ethics & Legal Provenance
1. **Zero-Fabrication Rule**: Never impute default publication years or diegetic spans. Undated works are segregated explicitly.
2. **AoIR Internet Research Ethics 3.0 (Privacy-by-Construction)**: Commenter handles are irreversibly hashed with a salted SHA-256 on ingest and never stored or exported. Published outputs contain zero verbatim user quotes—only aggregate statistics and paraphrased analytical summaries.
3. **Copyright, Non-Consumptive TDM & Harvest-Time Provenance**: Full chapter Parquet files remain strictly local (`.gitignore`d, never redistributed) under non-consumptive academic TDM (EU DSM Art. 3 / US Fair Use § 107). Timestamped `robots.txt` snapshots (`wuxiaworld`, `anilist`, `mangaupdates`, `tvtropes`, `jjwxc`) are archived in `data/provenance/harvest_provenance.json`. Bot-protected sites (`NovelUpdates`, `Goodreads`, live `Royal Road`, `Scribble Hub`, `AO3`) returning `403`/`202` are never circumvented.

---

## 3. Analytical Methods & What Each Analysis Serves

Every analytical module is mapped explicitly to its input data, operational formalism, and the exact research question it answers:

| # | Analytical Method | Module / Script | Input Track | Operational Metric / Formalism | Serves |
| :---: | :--- | :--- | :--- | :--- | :---: |
| **1** | **Crowdsourced Candidate Discovery & Co-Readership PMI** | `seeding/comment_miner.py`, `seeding/reading_lists.py` | Track A comments & reading lists | Fuzzy title matching + temporal orientation ($t_A < t_B$) + anonymous Co-Readership **Jaccard & PMI** ($\text{PMI} \ge 0.8$) | **RQ1** (generates candidate cross-pollination pairs without formal citations) |
| **2** | **4-Tier Trope Hierarchy & Fuzzy Closeness** | `tropes/schema.py`, `tropes/extractor.py` | Track A synopses, MU voted categories, opening text | Tier 0 (Domain) → Tier 1 (Substrate) → Tier 2 (Mechanic) → Tier 3 (Diagnostic Plot-Arc); separates coarse genres from lineage cues | **RQ1** (filters out false-positive generic tropes like "Cultivation") |
| **3** | **Diegetic Compossibility & Dung Formal Argumentation** | `argumentation/dung.py`, `semantic/batch_io.py`, `clustering/graph.py` | Candidate edges + pairwise semantic justifications | Abstract Argumentation $\langle \mathcal{A}, \mathcal{R} \rangle$ (**Grounded, Preferred, Stable Extensions**); Economy of Plurality; attacks: `single_author_canon`, `non_compossible_world`, `generic_mechanic_only`, `temporal_inversion` | **RQ1** (converts noisy fuzzy clusters into formally consistent collective-work hypotheses; separates shared-history Murim from parallel rewrites) |
| **4** | **Diachronic Fast-Forwarding & Scale-Invariant Narrative Density** | `metrics/fast_forward.py` | Track A EN openings ($n=243$) & Track B-3 EN indie openings ($n=172$) | First-mention latency slope (w/yr), gloss density slope, **Boyd et al. (2020) Staging Ratio**, **MATTR**, **`zlib` info density**, inter-chapter progression | **RQ2 & RQ4** (tests whether later works compress worldbuilding exposition and compares Export Canon vs. Minor Indie prose) |
| **5** | **Scale-Invariant Comparative Benchmarking** | `metrics/traversals.py`, `metrics/classic_benchmark.py` | Live derived Track A clusters + Track C Classic Fantasy | 2D Log-Log Quadrant: **Avg. Author Productivity (w/yr/author)** vs. **Est. Audience Reach (M readers)** + traversal divergence | **RQ3** (prevents raw summed webnovel word counts from trivially overwhelming classic print fantasy) |
| **6** | **Behavioral Serialization Health, Cannibalization & Economics** | `metrics/health.py`, `ingest/crossmedia.py`, `run_track_b_informal_analysis.py` | Track A catalog/notes + Track B-1/B-2 minor meta + AniList | Inter-chapter pause/dormancy thresholds ($\ge 30\text{d}$ hiatus, $\ge 180\text{d}$ dormancy), tail-22% **post-chapter note mining**, AniList recommendation-migration cannibalization, Track A vs. B attrition, hybrid Manga/Doujinshi economics | **RQ4** (replaces misleading `0% HIATUS` checkboxes with behavioral signals; quantifies survivorship distortion) |
| **7** | **Platform Consolidation & Transnational Outreach Analysis** | `run_rq2_piracy_outreach.py`, `build_interactive_presentation.py` (View 6) | Track A debut cohorts + Track C Wikidata CC0 + P.CoK reports | Empirical CN vs. KR debut shift across 2014/2017/2021 acquisitions; non-source Wikipedia sitelink distribution (`EN, ES, FR, ID, IT, UK, VI, AR`); Bridge-Language Cascade model | **RQ4 & RQ5** (measures corporate IP consolidation and informal/pirate outreach beyond ZH/KO) |

### Digital Humanities Interoperability Exports (`data/wuxiaworld_dh_exports/`)
All structured outputs export to standard DH schemas via `src/webnovels/export/dh_standards.py`: **LRMoo / CIDOC-CRM JSON-LD** (`F1_Work`/`F2_Expression`), **W3C SKOS JSON-LD** (trope hierarchy), **W3C Web Annotation JSON-LD** (edge justifications), **Gephi GEXF / GraphML**, **Palladio CSV**, **TEI P5 XML**, and **xAIF JSON** (argumentation graph).

---

## 4. Empirical Audit & Verified Status (Updated 2026-12-28)

### Verified Implemented Assets (All Major Audit Gaps Closed)
- **Track A Warehouse**: `255` novels (`238` verified debut dates), `243` with opening chapters (`1,211` chapters, `2.50M` words; `32` orphan prototype directories pruned so `data/chapters/` matches DuckDB 1:1), `363` anonymized comments (`102` co-readership pairs, `68` with $\text{PMI} \ge 0.8$), `97` mined post-chapter notes (`62` works).
- **Populated Trope & Comment-Support Layer**: `28` canonical 4-tier tropes persisted in DuckDB `tropes` + **`3,521` triangulated `novel_tropes` links** across all `255` works (`49` triple-corroborated `text+tags+comments`, `63` `text+comments`, `12` `tags+comments`, `71` `comments`-only capturing mid/late-story tropes absent from Ch. 1–5) + emergent reader-coined trope candidates (`data/wuxiaworld_full_analysis/trope_comment_support.json`).
- **Expanded Lineage & DH Exports**: `lineage_edges` expanded from `13` to **`58` verified directed edges across `50` unique works**, with all `8` DH interoperability exports (`works_lrmoo.jsonld`, `tropes_skos.jsonld`, `lineage_web_annotations.jsonld`, `lineage_network.gexf/graphml`, `palladio_*.csv`, `tei/`) regenerated.
- **Visual & Machine Provenance**: `5` archived `robots.txt` files **plus `5` headless-Chrome visual PNG ToS/copyright screenshots** (`wuxiaworld_tos.png`, `anilist_terms.png`, `mangaupdates_tos.png`, `tvtropes_tou.png`, `jjwxc_robots_view.png`) with SHA-256 hashes & UTC timestamps in `data/provenance/harvest_provenance.json`.
- **Track B Informal/Minor**: `293` JJWXC CN minor metadata + `180` MangaUpdates minor KR/CN metadata + `172` Royal Road minor EN opening texts (`< 200` followers).
- **RQ5 / Transnational Outreach**: `17 / 20` flagships matched on Wikidata CC0 across 10+ non-source languages.
- **Interactive Portal & Tests**: 6-view white-based Explorer (`data/wuxiaworld_presentation/index.html`) with live View 1 ↔ View 2 dynamic cluster naming and View 4 Comment-Supported Tropes; `8 / 8` passing automated tests (`tests/test_pipeline.py`).

### Remaining Bounded External Scope (Platform-Imposed, Not Code Gaps)
1. **Opening-Window Prose Scope (Ch. 1–5)** & **No Public Chapter-Timestamp Feed on Wuxiaworld REST API**: Empirically verified that `/api/novels/details/{slug}` does not expose per-chapter publication timestamps (chapter lists use gRPC-Web behind VIP gating). Respecting paywalls keeps full-text analysis focused on openings (**RQ2 Staging**) and post-chapter pause notes (`97` notes across `62` works).
2. **Korean Minor-Tier Direct SPA**: Because `novel.munpia.com` is a JS-rendered SPA, Korean minor-tier metadata routes through the official public MangaUpdates REST API v1 (`n = 180`).

---

## 5. Key Methodological & Theoretical References

- **Boyd, R. L., Blackburn, K. G., & Pennebaker, J. W. (2020).** *The narrative arc: Revealing core narrative structures through text analysis.* Science Advances.
- **Piper, A., So, R. J., & Bamman, D. (2021).** *Narrative Theory for Computational Narrative Understanding.* EMNLP 2021 *(and Piper, 2023, ACL Big Picture Workshop)*.
- **Pianzola, F., Rebora, S., & Lauer, G. (2020).** *Wattpad as a resource for literary studies: Quantitative and qualitative examples of the importance of digital social reading and readers' comments in the margins.* PLOS ONE.
- **Milli, S., & Bamman, D. (2016).** *Beyond Canonical Texts: A Computational Analysis of Fanfiction.* EMNLP 2016.
- **Underwood, T. (2016 / 2019).** *The Life Cycles of Genres.* Journal of Cultural Analytics / *Distant Horizons*.
- **Wang & Lyu (2026)** *Beyond Genre Categories: How Narrative Pattern Coherence and Spanning Distance Shape Film Success* (NLP4DH @ ACL 2026) & **Chang et al. (2021)** *Situation and Behavior Understanding by Trope Detection on Films* (*TiMoS*).

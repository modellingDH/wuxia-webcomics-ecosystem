# Agonistic Collective Works: Measuring Worldbuilding Fast-Forwarding, Formal Compossibility, and Platform Stratification in Serialized East Asian Webnovels

**modellingDH** · *Computational Literary Studies & Digital Humanities Short Paper* · December 2026
**Interactive Companion Portal**: https://modellingdh.github.io/wuxia-webcomics-ecosystem/

---

## Abstract

Serialized Chinese and Korean webnovels operate under daily-quota commercial incentives that foster a distinctive mode of uncoordinated literary production: **agonistic collective worldbuilding**. Rather than collaborating or writing explicitly attributed fanfiction (*doujinshi*), competing authors borrow shared world substrates—cultivation realm ladders, historic martial institutions (*Wudang, Shaolin, Mount Hua, Heavenly Demon Cult*), VRMMO economies, and dungeon-gate systems—without formal citation, **fast-forwarding exposition** by relying on readers' pre-existing genre literacy. This study presents an open, zero-API-key Digital Humanities pipeline evaluating five research questions (RQ1–RQ5) across a two-track stratified corpus: **Track A**, the complete commercially licensed Wuxiaworld export canon ($N = 255$ works; $243$ with $1,211$ English opening chapters / $2.50\text{M}$ words), and **Track B**, an uncurated self-publishing/minor tier ($n = 293$ Chinese JJWXC metadata records, $n = 180$ minor MangaUpdates novels, and $n = 172$ MIT-licensed minor English Royal Road openings). Combining anonymous co-readership PMI, 3-channel trope triangulation ($28$ 4-tier tropes, $3,521$ links), **Dung Abstract Argumentation** ($\langle \mathcal{A}, \mathcal{R} \rangle$), **Boyd et al. (2020) Staging Ratios**, and **Wikidata CC0** multilingual sitelinks, we find empirical worldbuilding compression (`-105.3 words/year` latency drop; Staging `0.6526 → 0.5296`), stark commercial survivorship distortion (`71.8%` vs. `3.1%` completion), an abrupt `61.5%` Korean catalog pivot following the 2017 Qidian/Webnovel split, and a robust English bridge-language outreach cascade into Spanish, French, Indonesian, Italian, and Ukrainian fandoms.

---

## 1. Introduction & Research Questions

Classic fantasy storyworlds—Middle-earth, *The Wheel of Time*, or the *Cosmere*—are authored as centrally coordinated intellectual properties in which each opening volume must teach readers the world's cosmology from scratch. By contrast, East Asian serialized webnovels (Qidian/Yuewen in China; Munpia and KakaoPage in South Korea) combine the **zero-gatekeeping volume of self-published *doujinshi*** with a **winner-take-all multimedia IP funnel** (manhwa, anime, and games). Because an explicitly attributed fanwork cannot be licensed for a \$10M adaptation deal, authors instead engage in *agonistic borrowing*: competing over the same world substrate while omitting formal citations.

Because formal references are absent, traces of cross-pollination surface in two places: **reader marginalia and reading lists** (operating as an involuntary crowdsourced close-reading layer; Pianzola et al., 2020) and **diachronic textual compression** inside the narratives themselves. We organize this inquiry into five research questions:

- **RQ1 (Collective Works & Compossibility)**: Can uncoordinated webnovel lineages be identified from reader paratext and shared world mechanics, and formally separated from parallel counterfactual rewrites or superficial genre overlap?
- **RQ2 (Worldbuilding Fast-Forwarding & Narrative Density)**: Do later works in a lineage compress opening exposition (first-mention latency, gloss density, and Boyd Staging Ratio), and how does scale-invariant narrative density (`MATTR`, `zlib`) behave?
- **RQ3 (Comparative Scale vs. Classic Print Fantasy)**: When competing traversals of a shared world are aggregated into a collective work, how do author productivity and estimated audience reach compare against classic print fantasy?
- **RQ4 (Ecosystem Health & Track A vs. Track B Stratification)**: How do lifecycle attrition, empirical pauses, and corporate acquisitions (Qidian 2017, Kakao/Naver 2021) separate the licensed export canon from the uncurated self-publishing tier?
- **RQ5 (Piracy, Informal Translation & Transnational Outreach)**: How do unlicensed fan translations and pirate/MTL cascades diffuse East Asian webnovels beyond Chinese and Korean linguistic audiences (English, Spanish, French, Indonesian, etc.)?

---

## 2. Stratified Data Collection & Ethical Provenance

To isolate commercial survivorship bias while ensuring **non-Chinese/Korean-speaking researchers can inspect all analyzed prose directly in English**, data collection is strictly separated from analysis across three tracks:

1. **Track A — High-Signal, Commercially Filtered Export Canon (`Wuxiaworld`)**: Complete catalog ($N = 255$: `161` Chinese, median debut `2018`, range `2004–2025`; `94` Korean, median debut `2019`, range `2007–2025`), enriched with `1,211` free public opening chapters (`2,497,694` words across `243 / 255` works; paywalls strictly respected), `238` high-confidence MangaUpdates matches (`token_set_ratio >= 80`, syncing `238` verified original debut years), `38` AniList cross-media records, and `363` AoIR-anonymized comments/reading lists.
2. **Track B — Self-Publishing, Informal & Minor Tier**:
   - *Track B-1 (CN Metadata Only)*: `293` works from JJWXC's uncurated chronological stream (`sortType=3`, `robots.txt: Allow: /`; zero text scraped).
   - *Track B-2 (KR/CN Minor Metadata Only)*: `180` low-visibility novels (`< 25` votes, excluding Wuxiaworld) from MangaUpdates REST API v1.
   - *Track B-3 (EN Informal/Minor Text Control)*: `172` minor self-published English openings (`< 200` followers, median `8`) from the MIT-licensed `syuanbo/royalroad-breakout` dataset.
3. **Track C — Benchmarks & Transnational Proxies**: `10` classic print fantasy canons, pre-webnovel historical Ur-texts (1932–2015), and `17 / 20` flagship works matched on the CC0 **Wikidata API** alongside Kakao Entertainment **P.CoK** anti-piracy whitepapers (**zero pirate sites scraped or linked**).

All collection enforces a **Zero-Fabrication Rule** (never imputing missing dates), **AoIR Internet Research Ethics 3.0** (salted SHA-256 commenter hashing on ingest; zero verbatim user quotes in published outputs), and **non-consumptive TDM provenance** (full opening texts remain local and `.gitignore`d; five `robots.txt` snapshots and five headless-Chrome visual ToS PNGs are SHA-256 archived).

---

## 3. Analytical Architecture

Seven modular analyses map directly onto RQ1–RQ5:

1. **Co-Readership PMI & Temporal Seeding (RQ1)**: Mines anonymous multi-work reading lists and comments, orienting candidate pairs chronologically ($t_A < t_B$) and filtering generic bestseller overlap via Pointwise Mutual Information ($\text{PMI} \ge 0.8$).
2. **4-Tier Trope Hierarchy & 3-Channel Triangulation (RQ1)**: Replaces flat genre tags with four diagnostic tiers—*Tier 0 Macro-Domain* (e.g., *Cultivation*; zero lineage signal), *Tier 1 Shared Substrate* (e.g., *Qi Refining → Nascent Soul*, *Nine Great Sects*), *Tier 2 Unique Mechanic* (e.g., *Regression*, *Blacksmith Exploit*), and *Tier 3 Diagnostic Plot-Arc* (e.g., *Escaping a Fate-Controlling Overlord*). All `28` tropes are triangulated across **Opening Text**, **Synopsis/MU Tags**, and **Reader Comments**, alongside emergent reader-slang mining.
3. **Diegetic Compossibility & Dung Formal Argumentation (RQ1)**: Under an *Economy of Plurality* (branching worlds only when ontologically incompatible), candidate edges are coded as arguments in a **Dung Abstract Argumentation Framework** $\langle \mathcal{A}, \mathcal{R} \rangle$ (Dung, 1995) with four attack types (`single_author_canon`, `non_compossible_world`, `generic_mechanic_only`, `temporal_inversion`). Exact **Stable Extensions** yield formally consistent collective-work hypotheses.
4. **Diachronic Fast-Forwarding & Scale-Invariant Density (RQ2, RQ4)**: Measures first-mention word offset, local gloss density, **Boyd et al. (2020) Staging Ratio**, Moving-Average Type-Token Ratio (**MATTR**), and `zlib` information density across both Track A and Track B-3 English openings.
5. **Scale-Invariant Comparative Quadrant (RQ3)**: Compares live collective clusters against 10 classic print fantasy worlds on a 2D log-log plane (**Avg. Author Productivity in w/yr/author** vs. **Estimated Audience Reach in millions**), avoiding raw word-count inflation.
6. **Behavioral Serialization Health & Cannibalization (RQ4)**: Replaces artificial `0% HIATUS` platform checkboxes with inter-chapter pause/dormancy metrics ($\ge 30\text{d}$ hiatus, $\ge 180\text{d}$ dormancy), tail-22% **post-chapter author/translator note mining**, and AniList recommendation-migration tracking.
7. **Platform Consolidation & Bridge-Language Outreach (RQ4, RQ5)**: Quantifies CN vs. KR debut-cohort shifts around 2014/2017/2021 corporate milestones and maps non-source Wikipedia language editions as an ethical proxy for transnational informal outreach.

---

## 4. Key Empirical Findings

### 4.1 Agonistic Lineages, Comment-Supported Tropes & Fast-Forwarding (RQ1–RQ2)
- **3-Channel Trope Triangulation**: Persisting `28` 4-tier tropes yielded **`3,521` novel-trope links** across `255` works (`49` triple-corroborated `text+tags+comments`, `63` `text+comments`, `12` `tags+comments`, and **`71` `comments`-only**—confirming that reader paratext captures mid/late-story tropes absent from Ch. 1–5). Reader comments also surfaced emergent non-TV-Tropes pacing/community cues (`translation-quality-note: 24`, `harem-romance-subplot: 20`, `bloodline-inheritance: 19`, `slice-of-life-cozy: 14`, `power-creep-bloat: 5`).
- **Co-Readership PMI & Expanded Lineages**: Anonymous reading lists surfaced `102` co-readership pairs (`68` with $\text{PMI} \ge 0.8$), cleanly separating niche lineages (`Overgeared ↔ Rebirth of the Thief`: $\text{PMI} = +2.58$) from generic bestsellers (`Coiling Dragon ↔ Renegade Immortal`: $\text{PMI} = -0.02$). Triangulating Tier 1–3 tropes with PMI expanded the verified lineage graph to **`58` directed edges across `50` unique works**.
- **Worldbuilding Fast-Forwarding**: In the dated RMJI Cultivation lineage (2008–2023), first-mention latency drops at **`-105.3 words/year`**, gloss density declines at **`-0.00253/year`**, **Boyd Staging compresses from `0.6526` to `0.5296`**, and narrative traversal divergence reaches **`0.9313`**.

### 4.2 Comparative Scale & Track A vs. Track B Stratification (RQ3–RQ4)

| Dimension | Track A: Export Canon (Wuxiaworld) | Track B: Self-Publishing / Minor Tier | Classic Print Fantasy ($n=10$) |
| :--- | :---: | :---: | :---: |
| **Sample Scope** | $N=255$ ($n=243$ EN text) | CN JJWXC $n=293$ · MU $n=180$ · EN RR $n=172$ | 10 canonical storyworlds |
| **Completion Rate** | **71.8%–80.8%** (survivorship-filtered) | **3.1%** (JJWXC; **99.6%** under 50k chars, med `10,229`) | **90%** (curated print) |
| **Boyd Staging (EN)** | **0.5822** (fast-forwarded) | **0.6206** (Prog/LitRPG `51.2%`: **0.6173** vs. Non-Prog **0.6241**) | High opening staging |
| **MATTR / `zlib` Density** | **0.626** / **0.3719** | **0.6232** / **0.5100** | High editorial density |
| **Author Productivity** | **~1.0M–2.0M w/yr/author** (med `2.0 yrs` to finish) | High early attrition | **35k–350k w/yr/author** |

- **Empirical Pause Notes & Cannibalization**: Mining chapter tails surfaced **`97` author/translator notes across `62 / 243` works (25.5%)**, dominated by `translation_portal_issue` (`39`) over `schedule_hiatus` (`22`) and `health_burnout` (`20`)—confirming that "dropped" flags typically reflect portal/translator handoffs rather than authorial abandonment. When regulatory censorship halted *Reverend Insanity* (`CANCELLED`), AniList migration data recorded immediate audience cannibalization by ruthless-MC successors (*The Devil Butler*: `55` votes, `3.16×` audience; *I Am The Fated Villain*: `36` votes, `1.83×`).
- **Corporate Consolidation Footprint**: Wuxiaworld's catalog shifted from **93.1% Chinese (2004–2013)** and **68.6% Chinese (2014–2016)** to **61.5% Korean (2017–2020)** immediately after China Literature launched Webnovel (2017) and early flagships (*Stellar Transformations*, *Tales of Demons and Gods*) exited Wuxiaworld—culminating in Kakao Entertainment's **\$37.5M acquisition** (Dec 2021). Comic adaptations reach **15.3%** (`39 / 255`) with a median lag of **4.0 years**.

### 4.3 Piracy & Transnational Outreach Beyond Source Languages (RQ5)
Across `17` matched CN/KR flagships on Wikidata CC0 (excluding ZH/KO/JA), non-source Wikipedia editions concentrate heavily in **English (`12`)**, **Spanish (`9`)**, **French (`7`)**, **Indonesian (`7`)**, **Italian (`7`)**, **Ukrainian (`7`)**, **Vietnamese (`6`)**, **Arabic (`5`)**, **Thai (`5`)**, and **German (`4`)**—despite minimal official Spanish, French, Italian, Ukrainian, or Arabic prose licensing. Triangulated with Kakao Entertainment's **P.CoK** anti-piracy whitepapers (**>1 billion** pirated items removed across EN, ES, FR, PT, ID, CN, HR), this supports a **three-stage outreach model**: *Informal Seedbed* (2001–2016) → *English Bridge-Language Cascade* (`CN/KR → EN → ES/FR/ID/RU/AR`) → *Paywall Bifurcation*, where piracy cannibalizes direct chapter subscriptions in high-income markets while subsidizing global IP demand for manhwa, anime, and games in underserved linguistic markets.

---

## 5. Limitations & Open Digital Humanities Standards

Our Track A export canon provides a **conservative test** of worldbuilding fast-forwarding (since licensed hits are more original than uncurated clones) while placing a **lower bound** on true collective cluster size. Respecting commercial paywalls restricts Wuxiaworld full-text analysis to opening chapters (Ch. 1–5), which is optimal for measuring Staging and exposition compression but precludes full-series cadence-decay measurement without source-platform timestamp feeds. All derived graphs and ontologies are exported in standard DH formats (**IFLA LRMoo/CIDOC-CRM JSON-LD**, **W3C SKOS**, **W3C Web Annotations**, **Gephi GEXF/GraphML**, **Palladio CSV**, and **xAIF JSON**) and can be explored interactively via the accompanying six-view web portal.

---

## References

- Boyd, R. L., Blackburn, K. G., & Pennebaker, J. W. (2020). The narrative arc: Revealing core narrative structures through text analysis. *Science Advances*, 6(32).
- Chang, Y.-C., et al. (2021). Situation and Behavior Understanding by Trope Detection on Films (*TiMoS*). *WWW 2021*.
- Dung, P. M. (1995). On the acceptability of arguments and its fundamental role in nonmonotonic reasoning, logic programming and n-person games. *Artificial Intelligence*, 77(2), 321–357.
- Milli, S., & Bamman, D. (2016). Beyond Canonical Texts: A Computational Analysis of Fanfiction. *EMNLP 2016*.
- Pianzola, F., Rebora, S., & Lauer, G. (2020). Wattpad as a resource for literary studies: Quantitative and qualitative examples of the importance of digital social reading and readers' comments in the margins. *PLOS ONE*, 15(1).
- Piper, A., So, R. J., & Bamman, D. (2021). Narrative Theory for Computational Narrative Understanding. *EMNLP 2021*.
- Underwood, T. (2019). *Distant Horizons: Digital Evidence and Literary Change*. University of Chicago Press.

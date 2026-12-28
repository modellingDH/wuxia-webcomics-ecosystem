# Data, Documentation & Research Output Licensing

This repository separates **software code**, **original scholarly outputs / derived data**, and **excluded copyrighted / user-generated source data** to comply strictly with copyright law (EU DSM Directive Art. 3 non-consumptive Text & Data Mining; US Fair Use 17 U.S.C. § 107) and **AoIR Internet Research Ethics 3.0**.

---

## 1. Software Code (`src/`, `scripts/`, `tests/`)
- **License**: **MIT License** (see [`LICENSE`](LICENSE)).

## 2. Original Scholarly Documentation, Reports & Derived Analytical Outputs
- **Scope**: `README.md`, `docs/*.md`, `docs/index.html`, `data/wuxiaworld_full_analysis/`, `data/track_b_informal/`, `data/rq2_piracy_outreach/`, and bibliographic/graph exports (`works_lrmoo.jsonld`, `lineage_web_annotations.jsonld`, `lineage_network.gexf`, `lineage_network.graphml`, `palladio_*.csv`).
- **License**: **Creative Commons Attribution 4.0 International (CC BY 4.0)** — https://creativecommons.org/licenses/by/4.0/
- **Note on Trope Ontology (`tropes_skos.jsonld`)**: Structural trope definitions inspired by **TV Tropes** carry attribution under **Creative Commons Attribution-NonCommercial-ShareAlike 3.0 (CC BY-NC-SA 3.0)** where applicable.

## 3. Upstream Open Data Attributions
- **Wikidata Multilingual Sitelinks (`data/rq2_piracy_outreach/`)**: **CC0 1.0 Universal (Public Domain Dedication)** via Wikidata API.
- **Royal Road Minor-Tier Control (`data/track_b_informal/`)**: Derived aggregate metrics computed from **`syuanbo/royalroad-breakout`** (MIT License, HuggingFace).
- **MangaUpdates & AniList Bibliographic Metadata**: Factual publication metadata and aggregate community vote counts retrieved via official public APIs.

## 4. Prudent Non-Redistribution Policy (Strictly `.gitignore`d)
The following datasets were used strictly for **local, non-consumptive computational analysis** and are **intentionally excluded** from this public repository:
1. **`data/chapters/` & `data/wuxiaworld_dh_exports/tei/`**: Full opening chapters (Ch. 1–5) of commercially licensed Wuxiaworld translations remain under copyright of their respective authors, publishers (Qidian/Yuewen, Munpia/Naver, Kakao Entertainment), and translators.
2. **`*.duckdb` & `data/raw/`**: Raw Reddit (`r/noveltranslations`) and AniList user comments/reviews are excluded under **AoIR 3.0** so individual commenters cannot be re-identified via reverse text search. Only irreversibly hashed, aggregate statistics (co-readership PMI, trope mention counts, paraphrased summaries) are published.
3. **`data/provenance/screenshots/`**: Visual ToS captures are retained locally for compliance verification; cryptographic SHA-256 digests and `robots.txt` snapshots are published in `data/provenance/harvest_provenance.json`.

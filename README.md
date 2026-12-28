# Agonistic Collective Works in Serialized Webnovels

**Interactive Explorer (GitHub Pages)**: **https://modellingdh.github.io/wuxia-webcomics-ecosystem/**
**Short Paper (Web & Print/PDF)**: **https://modellingdh.github.io/wuxia-webcomics-ecosystem/paper.html** (Markdown source: [`docs/short_paper.md`](docs/short_paper.md))

A computational literary studies & Digital Humanities research pipeline investigating **agonistic collective works** in serialized Chinese and Korean webnovels—where uncoordinated authors borrow shared world substrates, power ladders, and historic martial institutions without formal attribution, **fast-forwarding worldbuilding** by relying on readers' pre-existing genre literacy.

---

## Research Architecture (RQ1–RQ5)
See [`docs/methodology_and_ethics.md`](docs/methodology_and_ethics.md) for the complete separation of **Research Questions**, **Stratified Data Collection**, and **7 Analytical Methods**:

- **Track A (High-Signal, Commercially Filtered Export Canon)**: Complete Wuxiaworld catalog ($N = 255$: 161 Chinese, 94 Korean; $n = 243$ analyzed on opening chapters / `2.50M` words; `28` 4-tier tropes & `3,521` triangulated trope links; `58` lineage edges across `50` works; `39` comic adaptations).
- **Track B (Self-Publishing, Informal & Minor Tier)**: Uncurated Chinese JJWXC metadata ($n = 293$, `3.1%` completion, `99.6%` under 50k chars), minor MangaUpdates KR/CN metadata ($n = 180$), and MIT-licensed English Royal Road minor works (`< 200` followers, $n = 172$) so non-speaker researchers can directly verify English prose metrics.
- **RQ5 (Piracy, Informal Translation & Transnational Outreach)**: Ethical, non-scraping measurement via CC0 Wikidata multilingual sitelinks (`EN 12, ES 9, FR 7, ID 7, IT 7, UK 7, VI 6, AR 5`) paired with Kakao Entertainment P.CoK anti-piracy whitepapers (`>1B` removals).

## Interactive 6-View Explorer (`docs/index.html`)
1. **Worlds & Drill-Down**: Parsimonious Possible Worlds map (connected live to View 2 with dynamic cluster naming) + parallel Publication & Auto-Log₁₀ Narrative timelines.
2. **Cluster Builder (Dung Formal Argumentation)**: Live $\langle \mathcal{A}, \mathcal{R} \rangle$ Stable-Extension solver, Fuzzy closeness slider, Split/Aggregate policies, and Co-Readership PMI table.
3. **Comparative Analysis**: Scale-invariant 2D Log-Log Quadrant (Author Productivity vs. Audience Reach) comparing live clusters against 10 Classic Print Fantasy storyworlds.
4. **Tropes & Classification**: 28 4-Tier Tropes with 3-channel triangulation (`Text + Tags + Comments`), Emergent Comment-Mined Trope Candidates, and Historic Murim Sects table.
5. **Health Report & Figures**: Sharable, print-ready Ecosystem Health report with empirical post-chapter pause-note mining (`97` notes / `62` works) and hybrid Manga/Doujinshi economics.
6. **Platforms, IP & Early Traces**: Empirical CN→KR acquisition shift (2014/2017/2021), Pre-Webnovel & Pre-Acquisition traces (1932–2015), Track A vs. Track B split, RQ5 Piracy/Multilingual outreach, and harvest-time provenance.

## Data Publication Ethics (What Is Published vs. `.gitignore`d)
- **Published**: All Python code, tests, scholarly reports, derived numerical aggregates, DH graph/ontology exports (`LRMoo`, `SKOS`, `Web Annotations`, `GEXF/GraphML`, `Palladio CSV`), `robots.txt` provenance, and the interactive viewer.
- **Strictly Excluded (`.gitignore`d)**: Full copyrighted chapter texts (`data/chapters/`, `tei/`), raw user comments (`*.duckdb`, `data/raw/`), and third-party webpage screenshots (`data/provenance/screenshots/`). See [`DATA_LICENSE.md`](DATA_LICENSE.md).

## Reproducibility & Tests
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -v
```

## Licenses & Credits
- **Code**: MIT License ([`LICENSE`](LICENSE))
- **Derived Data & Docs**: CC BY 4.0 / CC BY-NC-SA 3.0 ([`DATA_LICENSE.md`](DATA_LICENSE.md))
- **Credits**: [`CREDITS.md`](CREDITS.md)

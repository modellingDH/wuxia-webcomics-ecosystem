# First-Pass Formal Argumentation Report (Wuxiaworld Top 100)

**Formalism**: Dung's Abstract Argumentation Framework $\langle \mathcal{A}, \mathcal{R} \rangle$ (1995), serialized as standard **xAIF JSON** (`argumentation_xaif.json`) and **Gephi GEXF** (`argumentation_graph.gexf`).

## 1. Evaluated Semantics Summary

- **Total Arguments ($|\mathcal{A}|$)**: 10 (7 lineage claims + 3 undercutting objections)
- **Total Attacks ($|\mathcal{R}|$)**: 5 (2 compossibility rebuttals + 3 undercutting attacks)
- **Grounded Extension (Accepted Lineage Claims, `IN`)**: `['arg-rmji-apte', 'arg-rmji-stargate', 'arg-terror-gate', 'arg-thief-overgeared']`
- **Defeated Lineage Claims (`OUT`)**: `['arg-rmji-desolate', 'arg-thief-gate-conflict', 'arg-ri-issth']`
- **Undecided Lineage Claims (`UNDEC`)**: `[]`
- **Preferred Extensions Count**: 1

## 2. Lineage Arguments & Justifications

### `arg-rmji-apte` — **[IN]** (lineage_claim)
- **Claim**: A Record of a Mortal’s Journey to Immortality (2008) -> An Alchemist's Path to Eternity (2023) belong to the same agonistic collective work.
- **Ontology**: `xianxia_daoist_cultivation`
- **Shared Root Cause**: Daoist spiritual-energy scarcity economy governing mortal-to-immortal ascension
- **Justification**: Passes both necessary and sufficient conditions: diegetically compossible mortal-to-immortal Daoist cultivation cosmology, shared cautious-alchemist survival rules, and explicit reader commentary identifying APTE's plot and rational-cultivator ecology as directly inspired by RMJI.
- **Opening-Chapter Textual Evidence**:
  - A Record of a Mortal’s Journey to Immortality: [Ch.1] "It turned out his Third Uncle’s restaurant had the backing of the Seven Mysteries Sect. This sect was divided into the inner and outer divisions. Not too long ago, Third Uncle had been officially recognized as an outer disciple. That meant..."
  - An Alchemist's Path to Eternity: [Ch.1] "Dahe Market was vast, with an inner city fortified by a three-layered formation, capable of defending against attacks from spirit beasts below the third tier. 0..."

### `arg-rmji-stargate` — **[IN]** (lineage_claim)
- **Claim**: A Record of a Mortal’s Journey to Immortality (2008) -> Star Gate (2021) share a compossible rational-cultivator lineage.
- **Ontology**: `xianxia_daoist_cultivation`
- **Shared Root Cause**: High-realm cultivator political rationality & spiritual-energy stratification
- **Justification**: Reader commentary groups RMJI and Star Gate for sharing strategic, non-petty high-tier cultivator hierarchies rather than cartoonish young-master antagonists.
- **Opening-Chapter Textual Evidence**:
  - Star Gate: [Ch.1] "“Now, we can’t really put things that way, Little Hao,” Brawny Zhou sighed with pity. “Silver City Inspectorate is a fine place and anyone would be doing well to reach third rank after half a year of full time employment. But, you’re here b..."

### `arg-rmji-desolate` — **[OUT]** (lineage_claim)
- **Claim**: A Record of a Mortal’s Journey to Immortality (2008) -> Desolate Era (2012) belong to the same collective work.
- **Ontology**: `xianxia_daoist_cultivation`
- **Shared Root Cause**: Restrained early-stage cultivation accelerator (bottle vs. visualization)
- **Justification**: Reader commentary pairs RMJI and Desolate Era around restrained early-game cultivation cheats (magic bottle vs. Nuwa painting visualization) that reward incremental effort.
- **Opening-Chapter Textual Evidence**:
  - Desolate Era: [Ch.1] "A tall, powerful-looking demonic soldier, his face mean and vicious, snarled angrily as he lashed out with his whip repeatedly. The whip flashed like lightning, striking on the bodies of the souls of the dead. He struck the ghost who had be..."

### `arg-terror-gate` — **[IN]** (lineage_claim)
- **Claim**: Terror Infinity (2007) -> Gate of Revelation (2015) belong to the Infinite Flow collective work.
- **Ontology**: `infinite_flow_abduction`
- **Shared Root Cause**: Transcendent System/Main-God abducting or trapping subjects in lethal game/instance worlds to escape programmed fate
- **Justification**: Passes both necessary and sufficient conditions: readers explicitly identify Gate of Revelation as an agonistic iteration on Terror Infinity's Infinite Flow cosmology—sharing the root cause of subjects awakening inside lethal bounded game-instances and fighting to escape programmed fate.
- **Opening-Chapter Textual Evidence**:
  - Terror Infinity: [Ch.1] "Zheng felt he was rotting. He was going to rot from the age of 24 till the end of his life, then become a part of the earth and leave behind a name. No, not even a name, since no one would remember him. No one would remember a little white..."
  - Gate of Revelation: [Ch.1] "His movements were fairly standard and were the results of him practicing in private. Unfortunately, with his problematic height, he would probably have no chance of being a basketball player...."

### `arg-thief-overgeared` — **[IN]** (lineage_claim)
- **Claim**: Rebirth of the Thief Who Roamed the World (2010) -> Overgeared (2014) coexist in the VRMMO collective world.
- **Ontology**: `vrmmo_near_future_earth`
- **Shared Root Cause**: Near-future Earth commercial full-dive VRMMO economy where in-game wealth converts to real-world status
- **Justification**: Diegetically compossible: both operate on a near-future Earth where players log into commercial full-dive VR capsules (Conviction / Satisfy) and monetize class-progression mastery.
- **Opening-Chapter Textual Evidence**:
  - Rebirth of the Thief Who Roamed the World: [Ch.1] "Once full of longing, Nie Yan was prepared to hew out a piece of the world for himself. However, how could Cao Xu allow the son of his former enemy to make a comeback? With Cao Xu interfering behind the scenes, there wasn’t a single company..."
  - Overgeared: [Ch.1] "‘Indeed... If a user could obtain all of these, Satisfy’s economic balance might crumble. Unfortunately, I understand.’ 0..."

### `arg-thief-gate-conflict` — **[OUT]** (lineage_claim)
- **Claim**: Rebirth of the Thief Who Roamed the World (2010) -> Gate of Revelation (2015) share a literal game-world reality.
- **Ontology**: `infinite_flow_abduction`
- **Shared Root Cause**: Game-world reality overwriting real-world agency
- **Justification**: Hypothetical competing link grouping both works via shared game-mechanics vocabulary; creates a diegetic compossibility conflict with commercial VRMMO pods (arg-thief-overgeared).
- **Opening-Chapter Textual Evidence**:
  - Gate of Revelation: [Ch.1] "His movements were fairly standard and were the results of him practicing in private. Unfortunately, with his problematic height, he would probably have no chance of being a basketball player...."

### `arg-ri-issth` — **[OUT]** (lineage_claim)
- **Claim**: Renegade Immortal (2009) -> I Shall Seal the Heavens (2014) belong to an agonistic collective work.
- **Ontology**: `xianxia_daoist_cultivation`
- **Shared Root Cause**: Shared Er Gen xianxia cosmology (canonical onboarding canon)
- **Justification**: Reader onboarding guide groups Renegade Immortal and ISSTH as canonical texts introducing shared Qi Condensation -> Foundation Establishment realms.
- **Opening-Chapter Textual Evidence**:
  - Renegade Immortal: [Ch.1] "Tie Zhu sat on the side of a little road in the village, looking at the blue sky in a daze. Tie Zhu was not his real name, but a nickname. Due to his poor health as a child his father was afraid he might not live so he was given this nickna..."
  - I Shall Seal the Heavens: [Ch.1] "He was a lean young man, holding a bottle gourd and wearing a clean blue scholar’s robe. He appeared to be about sixteen or seventeen. He was not tall, and his skin was somewhat dark, but his bright eyes sparkled with intelligence. And yet,..."

### `obj-surface-mechanic-desolate` — **[IN]** (undercutting_objection)
- **Claim**: Objection: RMJI <-> Desolate Era fails the sufficient condition (surface cheat mechanic only; distinct cosmologies).
- **Ontology**: `meta_methodological`
- **Justification**: Desolate Era is rooted in primordial Pangu/Nuwa mythological reincarnation realms with cosmic-scale numbers, whereas RMJI is rooted in mortal-sect qi scarcity. Sharing a 'subtle early cheat' is an atomic mechanic, not a shared root cause.

### `obj-same-author-ergen` — **[IN]** (undercutting_objection)
- **Claim**: Objection: Renegade Immortal -> ISSTH is single-author franchise continuity (Er Gen), not agonistic multi-author borrowing.
- **Ontology**: `meta_methodological`
- **Justification**: Both works are written by the same author (Er Gen) inside an intentional shared multiverse, which belongs to the 'planned transfictionality' category (like Sanderson's Cosmere) rather than uncoordinated agonistic collective works.

### `obj-thief-vrmmo-not-abduction` — **[IN]** (undercutting_objection)
- **Claim**: Objection: Rebirth of the Thief uses commercial VR headsets on Earth and cannot coexist with literal game-world abduction.
- **Ontology**: `meta_methodological`
- **Justification**: Defeats arg-thief-gate-conflict: logging out of a VRMMO pod into contemporary Earth directly contradicts Gate of Revelation's premise of subjects trapped inside a literal game ontology.

## 3. Attack Relations ($\mathcal{R}$)

- `ca-001` (`compossibility_rebuttal`): **`arg-thief-overgeared`** ⚔️ **`arg-thief-gate-conflict`** — Diegetic compossibility conflict on ww-rebirth-of-the-thief-who-roamed-the-world: 'vrmmo_near_future_earth' and 'infinite_flow_abduction' cannot coexist in one unified storyworld.
- `ca-002` (`compossibility_rebuttal`): **`arg-thief-gate-conflict`** ⚔️ **`arg-thief-overgeared`** — Diegetic compossibility conflict on ww-rebirth-of-the-thief-who-roamed-the-world: 'vrmmo_near_future_earth' and 'infinite_flow_abduction' cannot coexist in one unified storyworld.
- `ca-003` (`undercutting_attack`): **`obj-surface-mechanic-desolate`** ⚔️ **`arg-rmji-desolate`** — Undercuts sufficiency: shared early cheat is a surface mechanic, not a shared cosmological root cause.
- `ca-004` (`undercutting_attack`): **`obj-same-author-ergen`** ⚔️ **`arg-ri-issth`** — Undercuts agonistic criterion: single-author shared universe (Er Gen), not uncoordinated multi-author borrowing.
- `ca-005` (`undercutting_attack`): **`obj-thief-vrmmo-not-abduction`** ⚔️ **`arg-thief-gate-conflict`** — Undercuts compossibility: commercial VRMMO pod ontology defeats literal game-world abduction claim.

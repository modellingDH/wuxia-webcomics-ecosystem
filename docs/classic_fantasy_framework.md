# Comparative Framework: Agonistic Webnovel Clusters vs. Classic Fantasy

Rather than attempting to assemble copyrighted full-text corpora of modern classic fantasy series, this project anchors its comparison in **established narratology and worldbuilding literature**, designing our quantitative webnovel metrics so they map directly onto canonical analytical dimensions.

---

## 1. Theoretical Anchors in Narratology & Worldbuilding Studies

1. **Mark J.P. Wolf (2012), *Building Imaginary Worlds***:
   Evaluates secondary worlds along three structural axes:
   - **Invention**: Degree of departure from the primary world (magic systems, cosmology, institutions).
   - **Completeness**: Breadth and detail of world documentation (maps, histories, taxonomies).
   - **Consistency**: Internal logical coherence across texts and timelines.
2. **Marie-Laure Ryan (2014), *Storyworlds across Media***:
   Formalizes **storyworlds** as mental models of an ontology (existents, laws, physical/magical rules) and analyzes **transfictionality** (how multiple texts share, expand, or modify a single storyworld).
3. **J.R.R. Tolkien (1947), *On Fairy-Stories***:
   Defines **sub-creation** and **secondary belief**, where an author constructs an internally consistent secondary world through careful, self-contained diegetic immersion.

---

## 2. Translation Table: Narratology Dimensions to Quantitative Webnovel Metrics

| Narratology Dimension | Classic Fantasy Mode (e.g., Tolkien, WoT, Malazan, Cosmere) | Agonistic Webnovel Cluster Mode | Pipeline Metric (`src/webnovels/metrics/`) |
| :--- | :--- | :--- | :--- |
| **Scale & Completeness** (Wolf) | 1M–5M words authored by 1–2 coordinated creators over decades. | 5M–50M+ words authored concurrently by dozens of uncoordinated rivals in 3–7 years. | `total_words`, `total_chapters`, `distinct_authors`, `timespan_years` (`traversals.py`) |
| **Storyworld Ontology / Invention** (Wolf, Ryan) | Centralized world-bible; novel concepts belong to one canonical cosmology. | **Tacitly shared substrate**: core power tiers, System UIs, and institutional rules recur across works while each author adds local variations. | `active_mechanics_union`, `shared_substrate_mechanics`, `shared_substrate_ratio` (`traversals.py`) + Emergent Trope Wiki (`tropes/`) |
| **Exposition & Secondary Belief** (Tolkien, Wolf) | Self-contained onboarding (rustic-start exposition, appendices, or deliberate aesthetic opacity as in *Malazan*). | **Worldbuilding fast-forwarding**: later works drop shared mechanics earlier with declining definitional gloss, outsourcing onboarding to prior works. | `first_word_offset`, `gloss_density`, `gloss_density_slope_per_year` vs. same-era control (`fast_forward.py`) |
| **Transfictionality & Narrative Traversals** (Ryan) | Coordinated multi-POV convergence or planned cross-series universe (*Cosmere*). | **Competing parallel traversals**: divergent protagonist cheats, factions, and plot arcs exploring the same underlying world-rules. | `mean_traversal_divergence` across normalized narrative time bins $t \in [0, 1]$ (`traversals.py`) |

---

## 3. Scale-Invariant Comparability (Preventing Classics from Being Overwhelmed)

Summing raw word counts across dozens of serialized webnovels ($10\text{M}$–$100\text{M}+$ words) inevitably crushes single-author classics like Tolkien's *Legendarium* ($1.1\text{M}$ words) or Le Guin's *Earthsea* ($420\text{k}$ words) on linear charts. To keep comparisons rigorous at any corpus scale, `src/webnovels/metrics/classic_benchmark.py` expands the baseline to **10 classic speculative storyworlds** (*Tolkien, Earthsea, Dune, A Song of Ice and Fire, The Witcher, Discworld, Realm of the Elderlings, Wheel of Time, Malazan, Cosmere*) and normalizes along three axes:

1. **Average Author Productivity (words / year / author)**: Classic fantasy authors average $30\text{k}$–$350\text{k}$ words/year, whereas serialized Chinese/Korean webnovelists sustain $1.0\text{M}$–$2.5\text{M}$ words/year—directly explaining the structural pressure toward worldbuilding fast-forwarding.
2. **Estimated Audience Reach (millions of readers, log-scaled)**: Plotted against author productivity in a 2D log-log quadrant (with sublinear deduplicated overlap $N^{0.72}$ for multi-work webnovel clusters) so concentrated classic audiences ($15\text{M}$–$150\text{M}$) remain cleanly comparable to distributed serialized clusters.
3. **Scale-Invariant Narrative Density**: Length-invariant `MATTR`, `zlib` Information Density, and Inter-Chapter Progression measure conceptual density per unit text rather than raw volume.

---

## 4. Interpretive Lens

When an agonistic webnovel cluster is analyzed as a **single collective work**, it often rivals or exceeds classic epic fantasy in raw scale (*completeness of surface*) and *traversal diversity*, while inverting Tolkien's and Wolf's *consistency* axis: instead of centralized canonical consistency, agonistic clusters achieve **modular interoperability**—a shared set of legible world mechanics that lets authors skip exposition and immediately test new narrative trajectories.

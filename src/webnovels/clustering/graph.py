"""Comment-seeded lineage graph, community detection, and similarity expansion.

Implements the two-phase clustering strategy:
1. Seed phase: Build a directed, original-date-oriented graph from comment-seeded
   `lineage_edges` and detect dense agonistic clusters (Leiden if available, else Louvain).
2. Expansion phase: Represent every novel via TF-IDF (or optional dense embeddings)
   over synopsis + tags + extracted mechanics, and attach unreferenced novels whose
   similarity to a seed cluster centroid exceeds `expansion_threshold`, explicitly
   marking those edges as `mechanic_expansion` for full provenance transparency.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any

import networkx as nx
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from webnovels.argumentation.dung import ArgumentationFramework
from webnovels.db.schema import Warehouse


def _detect_communities(graph: nx.Graph) -> list[set[str]]:
    """Run Leiden if igraph+leidenalg are installed, else NetworkX Louvain."""
    if graph.number_of_nodes() == 0:
        return []
    if graph.number_of_edges() == 0:
        return [{n} for n in graph.nodes()]
    try:
        import igraph as ig
        import leidenalg

        nodes = list(graph.nodes())
        idx_map = {n: i for i, n in enumerate(nodes)}
        edges = [(idx_map[u], idx_map[v]) for u, v in graph.edges()]
        weights = [float(graph[u][v].get("weight", 1.0)) for u, v in graph.edges()]
        ig_g = ig.Graph(n=len(nodes), edges=edges, directed=False)
        part = leidenalg.find_partition(ig_g, leidenalg.RBConfigurationVertexPartition, weights=weights)
        return [{nodes[i] for i in comm} for comm in part if comm]
    except ImportError:
        return [set(c) for c in nx.community.louvain_communities(graph, weight="weight", seed=42)]


def _novel_profile_text(novel: dict[str, Any]) -> str:
    tags = " ".join(novel.get("tags") or [])
    synopsis = novel.get("synopsis") or ""
    title = novel.get("canonical_title") or ""
    return f"{title} {tags} {synopsis}".strip()


def build_and_expand_clusters(
    warehouse: Warehouse,
    min_seed_size: int = 2,
    expansion_threshold: float = 0.22,
) -> list[dict[str, Any]]:
    """Build comment-seeded agonistic clusters and expand them to unreferenced novels."""
    novels = warehouse.list_novels()
    novel_map = {n["novel_id"]: n for n in novels}
    edges = [e for e in warehouse.list_lineage_edges() if e["evidence_type"] != "mechanic_expansion"]

    # Phase 1: Undirected weighted projection of comment-seeded lineage graph
    g = nx.Graph()
    for e in edges:
        u, v = e["source_novel_id"], e["target_novel_id"]
        if u not in novel_map or v not in novel_map or u == v:
            continue
        w = float(e.get("confidence", 0.5))
        if g.has_edge(u, v):
            g[u][v]["weight"] += w
            g[u][v]["count"] += 1
        else:
            g.add_edge(u, v, weight=w, count=1)

    raw_comms = _detect_communities(g)
    seed_clusters = [sorted(c) for c in raw_comms if len(c) >= min_seed_size]
    seed_clusters.sort(key=lambda c: (-len(c), c[0]))

    if not seed_clusters:
        return []

    # Phase 2: TF-IDF similarity expansion for unreferenced novels
    all_ids = [n["novel_id"] for n in novels]
    id_to_row = {nid: i for i, nid in enumerate(all_ids)}
    docs = [_novel_profile_text(novel_map[nid]) for nid in all_ids]
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1)
    matrix = vectorizer.fit_transform(docs)

    assigned_seeds = {nid for comm in seed_clusters for nid in comm}
    unassigned = [nid for nid in all_ids if nid not in assigned_seeds]

    centroids = []
    for comm in seed_clusters:
        idxs = [id_to_row[nid] for nid in comm if nid in id_to_row]
        centroid = np.asarray(matrix[idxs].mean(axis=0))
        centroids.append(centroid)

    expanded_members: dict[int, list[str]] = defaultdict(list)
    expansion_edges: list[dict[str, Any]] = []

    for nid in unassigned:
        vec = matrix[id_to_row[nid]]
        best_c = -1
        best_sim = 0.0
        for c_idx, centroid in enumerate(centroids):
            sim = float(cosine_similarity(vec, centroid)[0, 0])
            if sim > best_sim:
                best_sim = sim
                best_c = c_idx
        if best_c >= 0 and best_sim >= expansion_threshold:
            expanded_members[best_c].append(nid)
            # Connect to earliest seed novel in that cluster
            anchor = _earliest_novel(seed_clusters[best_c], novel_map)
            expansion_edges.append(
                {
                    "source_novel_id": anchor,
                    "target_novel_id": nid,
                    "evidence_type": "mechanic_expansion",
                    "relation_type": "shared_subgenre",
                    "confidence": round(best_sim, 3),
                    "evidence_comment_id": None,
                    "evidence_summary": f"Expanded into cluster via TF-IDF profile similarity ({best_sim:.2f}).",
                    "shared_element": "synopsis_and_tag_mechanics",
                }
            )

    if expansion_edges:
        warehouse.upsert_lineage_edges(expansion_edges)

    # Persist clusters to DuckDB
    results: list[dict[str, Any]] = []
    for idx, seeds in enumerate(seed_clusters, start=1):
        members = sorted(set(seeds) | set(expanded_members[idx - 1]))
        dates = [
            novel_map[nid]["original_publication_date"]
            for nid in members
            if novel_map[nid].get("original_publication_date") is not None
        ]
        anchor = _earliest_novel(seeds, novel_map)
        anchor_title = novel_map[anchor]["canonical_title"]
        cluster_rec = {
            "cluster_id": f"cluster-{idx:02d}",
            "label": f"{anchor_title} Lineage",
            "seed_novel_ids": seeds,
            "member_novel_ids": members,
            "earliest_date": min(dates) if dates else None,
            "latest_date": max(dates) if dates else None,
            "metadata": {
                "seed_count": len(seeds),
                "expanded_count": len(members) - len(seeds),
                "anchor_novel_id": anchor,
            },
        }
        warehouse.upsert_cluster(cluster_rec)
        results.append(cluster_rec)

    return results


def build_argumentation_clusters(
    warehouse: Warehouse,
    af: ArgumentationFramework,
) -> list[dict[str, Any]]:
    """Define collective-work clusters as Stable Extension hypotheses of a Dung AF.

    Each Stable Extension E_k is a conflict-free, complete validity assignment (`IN`/`OUT`)
    over edge-arguments. Connected components of accepted lineage claims in E_k form
    diegetically compossible clusters persisted to DuckDB with full hypothesis provenance.
    """
    novels = {n["novel_id"]: n for n in warehouse.list_novels()}
    hypotheses = af.extract_clusters_from_stable_extensions()
    persisted: list[dict[str, Any]] = []

    for hyp in hypotheses:
        for cl in hyp["clusters"]:
            members = cl["novel_ids"]
            dates = [
                novels[nid]["original_publication_date"]
                for nid in members
                if nid in novels and novels[nid].get("original_publication_date") is not None
            ]
            anchor = _earliest_novel(members, novels) if all(m in novels for m in members) else members[0]
            anchor_title = novels.get(anchor, {}).get("canonical_title", anchor)
            rec = {
                "cluster_id": cl["cluster_id"],
                "label": f"{anchor_title} [{hyp['hypothesis_id']}]",
                "seed_novel_ids": members,
                "member_novel_ids": members,
                "earliest_date": min(dates) if dates else None,
                "latest_date": max(dates) if dates else None,
                "metadata": {
                    "hypothesis_id": hyp["hypothesis_id"],
                    "supporting_arguments": cl["supporting_arguments"],
                    "ontologies": cl["ontologies"],
                    "all_skeptical_core": cl["all_skeptical_core"],
                },
            }
            warehouse.upsert_cluster(rec)
            persisted.append(rec)
    return persisted


def _earliest_novel(novel_ids: list[str], novel_map: dict[str, dict[str, Any]]) -> str:
    def key(nid: str) -> tuple[int, date, str]:
        d = novel_map[nid].get("original_publication_date")
        return (0 if d else 1, d or date(9999, 12, 31), nid)

    return min(novel_ids, key=key)

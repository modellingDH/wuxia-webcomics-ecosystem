"""Interactive Plotly chart builders for the pilot case study and exploration notebook."""

from __future__ import annotations

from typing import Any

import networkx as nx
import plotly.graph_objects as go


def plot_lineage_network(
    novels: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    title: str = "Agonistic Lineage Network (Comment-Seeded + Expanded)",
) -> go.Figure:
    """Build an interactive Plotly network graph distinguishing comment-seeded vs. expanded edges."""
    novel_map = {n["novel_id"]: n for n in novels}
    g = nx.DiGraph()
    for e in edges:
        u, v = e["source_novel_id"], e["target_novel_id"]
        if u in novel_map and v in novel_map:
            g.add_edge(u, v, **e)

    pos = nx.spring_layout(g, seed=42) if g.number_of_nodes() > 0 else {}

    seed_x, seed_y, exp_x, exp_y = [], [], [], []
    for u, v, data in g.edges(data=True):
        x0, y0 = pos[u]
        x1, y1 = pos[v]
        if data.get("evidence_type") == "mechanic_expansion":
            exp_x += [x0, x1, None]
            exp_y += [y0, y1, None]
        else:
            seed_x += [x0, x1, None]
            seed_y += [y0, y1, None]

    fig = go.Figure()
    if seed_x:
        fig.add_trace(
            go.Scatter(
                x=seed_x,
                y=seed_y,
                mode="lines",
                name="Comment-Seeded Lineage",
                line={"width": 2.2, "color": "#2563eb"},
                hoverinfo="none",
            )
        )
    if exp_x:
        fig.add_trace(
            go.Scatter(
                x=exp_x,
                y=exp_y,
                mode="lines",
                name="Mechanic Similarity Expansion",
                line={"width": 1.4, "color": "#94a3b8", "dash": "dot"},
                hoverinfo="none",
            )
        )

    node_x, node_y, labels, hovers = [], [], [], []
    for n in g.nodes():
        x, y = pos[n]
        meta = novel_map[n]
        yr = meta.get("original_publication_date")
        yr_str = str(yr.year) if yr else "?"
        node_x.append(x)
        node_y.append(y)
        labels.append(f"{meta['canonical_title']} ({yr_str})")
        hovers.append(
            f"<b>{meta['canonical_title']}</b><br>"
            f"Original Year: {yr_str}<br>"
            f"Words: {meta.get('word_count') or 'n/a'}<br>"
            f"In-degree: {g.in_degree(n)} | Out-degree: {g.out_degree(n)}"
        )

    fig.add_trace(
        go.Scatter(
            x=node_x,
            y=node_y,
            mode="markers+text",
            text=labels,
            textposition="top center",
            hovertext=hovers,
            hoverinfo="text",
            name="Novels",
            marker={"size": 14, "color": "#0f172a", "line": {"width": 2, "color": "#ffffff"}},
        )
    )
    fig.update_layout(
        title=title,
        showlegend=True,
        template="plotly_white",
        xaxis={"showgrid": False, "zeroline": False, "showticklabels": False},
        yaxis={"showgrid": False, "zeroline": False, "showticklabels": False},
        margin={"l": 20, "r": 20, "t": 50, "b": 20},
    )
    return fig


def plot_fast_forwarding(
    fast_forward_result: dict[str, Any],
    title: str = "Worldbuilding Fast-Forwarding: Gloss Density vs. Original Publication Year",
) -> go.Figure:
    """Plot cluster exposition/gloss density decay vs. same-era control baseline."""
    cluster_obs = [o for o in fast_forward_result.get("cluster_observations", []) if o.get("original_year")]
    control_obs = [o for o in fast_forward_result.get("control_observations", []) if o.get("original_year")]

    fig = go.Figure()
    if cluster_obs:
        fig.add_trace(
            go.Scatter(
                x=[o["original_year"] for o in cluster_obs],
                y=[o["gloss_density"] for o in cluster_obs],
                mode="markers+lines",
                name="Agonistic Cluster (Shared Mechanics)",
                text=[f"{o['canonical_title']} — {o['mechanic_name']}" for o in cluster_obs],
                marker={"size": 11, "color": "#dc2626"},
                line={"color": "#dc2626", "width": 2},
            )
        )
    if control_obs:
        fig.add_trace(
            go.Scatter(
                x=[o["original_year"] for o in control_obs],
                y=[o["gloss_density"] for o in control_obs],
                mode="markers+lines",
                name="Same-Era Control Baseline",
                text=[f"{o['canonical_title']} — {o['mechanic_name']}" for o in control_obs],
                marker={"size": 10, "symbol": "diamond", "color": "#64748b"},
                line={"color": "#64748b", "width": 2, "dash": "dash"},
            )
        )

    fig.update_layout(
        title=title,
        xaxis_title="Original Publication Year (Source Language)",
        yaxis_title="Exposition / Gloss Density (First-k Occurrences)",
        template="plotly_white",
        yaxis={"range": [-0.05, 1.05]},
    )
    return fig

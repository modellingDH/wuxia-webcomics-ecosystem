"""Typer CLI orchestrating all stages of the webnovels research pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from webnovels.clustering.graph import build_and_expand_clusters
from webnovels.config import ProjectPaths
from webnovels.db.schema import Warehouse
from webnovels.export.dh_standards import export_all_dh_standards
from webnovels.ingest.fulltext import ingest_fulltext_directory, ingest_fulltext_jsonl
from webnovels.ingest.public_datasets import ingest_comments_file, ingest_novels_file
from webnovels.ingest.sourcing import (
    source_wuxiaworld_comments,
    source_wuxiaworld_free_chapters,
    source_wuxiaworld_top_catalog,
)
from webnovels.ingest.tvtropes import TVTropesIngestor
from webnovels.ingest.wuxiaworld import WuxiaworldHarvester
from webnovels.seeding.comment_miner import mine_comment_candidates
from webnovels.semantic.batch_io import (
    export_comment_batch,
    import_comment_judgments,
    resolve_comment_candidates_locally,
)
from webnovels.tropes.extractor import extract_cluster_mechanics
from webnovels.tropes.wiki_export import export_trope_wiki

app = typer.Typer(help="Agonistic Collective Works in Webnovels — research pipeline CLI.")
console = Console()


def _open_warehouse(root: Optional[Path] = None) -> tuple[ProjectPaths, Warehouse]:
    paths = ProjectPaths(root=root) if root else ProjectPaths()
    paths.ensure_dirs()
    return paths, Warehouse(paths.db_path, paths.chapters_dir)


@app.command("source-top")
def cmd_source_top(
    limit: int = typer.Option(100, help="Number of top popular Wuxiaworld works to source."),
    with_raw_chapters: bool = typer.Option(True, help="Politely fetch free opening chapters from Wuxiaworld."),
    max_chapters: int = typer.Option(5, help="Max free opening chapters per novel to fetch."),
    with_comments: bool = typer.Option(True, help="Fetch reader comments from r/noveltranslations & r/MartialMemes."),
    comments_per_novel: int = typer.Option(20, help="Max reader comments per novel."),
    db_name: str = typer.Option("wuxiaworld_top100.duckdb", help="DuckDB filename inside data/."),
) -> None:
    """Source top-N popular Wuxiaworld works, free opening chapters, and anonymized reader comments."""
    paths = ProjectPaths()
    paths.ensure_dirs()
    wh = Warehouse(paths.data_dir / db_name, paths.chapters_dir)
    with wh:
        console.print(f"[cyan]1/3 Sourcing top {limit} popular Wuxiaworld works...[/cyan]")
        entries = source_wuxiaworld_top_catalog(wh, paths.raw_dir, top_n=limit)
        console.print(f"[green]Wuxiaworld catalog ingested:[/green] {len(entries)} works")

        if with_raw_chapters:
            console.print(f"[cyan]2/3 Fetching up to {max_chapters} free opening chapters per novel...[/cyan]")
            raw_stats = source_wuxiaworld_free_chapters(wh, entries, max_chapters_per_novel=max_chapters)
            console.print(f"[green]Raw chapters ingested:[/green] {raw_stats}")

        if with_comments:
            console.print(f"[cyan]3/3 Sourcing anonymized reader comments (r/noveltranslations, r/MartialMemes)...[/cyan]")
            comm_stats = source_wuxiaworld_comments(
                wh,
                paths.raw_dir,
                entries,
                comments_per_novel=comments_per_novel,
            )
            console.print(f"[green]Reader comments ingested:[/green] {comm_stats}")


@app.command("ingest-public")
def cmd_ingest_public(
    novels_file: Optional[Path] = typer.Option(None, help="CSV/JSON/JSONL/Parquet file of novel metadata."),
    comments_file: Optional[Path] = typer.Option(None, help="CSV/JSON/JSONL/Parquet file of reader comments/reviews."),
    source: str = typer.Option("public_dataset", help="Source label."),
) -> None:
    """Ingest public webnovel metadata and/or comments into DuckDB."""
    _, wh = _open_warehouse()
    with wh:
        if novels_file:
            n = ingest_novels_file(wh, novels_file, source=source)
            console.print(f"[green]Ingested {n} novels[/green] from {novels_file}")
        if comments_file:
            c = ingest_comments_file(wh, comments_file, source=source)
            console.print(f"[green]Ingested {c} anonymized comments[/green] from {comments_file}")


@app.command("ingest-wuxiaworld")
def cmd_ingest_wuxiaworld(
    urls: list[str] = typer.Argument(..., help="Public Wuxiaworld novel URLs to fetch politely."),
    delay: float = typer.Option(2.0, help="Polite delay between requests (seconds)."),
) -> None:
    """Politely harvest Wuxiaworld catalog metadata, popularity metrics, and accessible comments."""
    paths, wh = _open_warehouse()
    harvester = WuxiaworldHarvester(paths.cache_dir, delay_seconds=delay)
    with wh:
        stats = harvester.ingest_novel_urls(wh, urls)
    console.print(stats)


@app.command("ingest-fulltext")
def cmd_ingest_fulltext(
    jsonl_file: Optional[Path] = typer.Option(None, help="JSONL full-text chapter dump."),
    directory: Optional[Path] = typer.Option(None, help="Directory of per-chapter .txt files."),
    novel_id: Optional[str] = typer.Option(None, help="Novel ID when ingesting a directory."),
) -> None:
    """Stream full-text chapters into partitioned Parquet storage."""
    _, wh = _open_warehouse()
    with wh:
        if jsonl_file:
            totals = ingest_fulltext_jsonl(wh, jsonl_file)
            console.print(f"[green]Ingested full text for {len(totals)} novels[/green]: {totals}")
        if directory:
            if not novel_id:
                raise typer.BadParameter("--novel-id is required when using --directory")
            count = ingest_fulltext_directory(wh, novel_id, directory)
            console.print(f"[green]Ingested {count} chapters[/green] for {novel_id}")


@app.command("ingest-tvtropes")
def cmd_ingest_tvtropes(
    slugs: Optional[list[str]] = typer.Argument(None, help="TV Tropes Main/ slugs (defaults to fantasy/wuxia seeds)."),
) -> None:
    """Fetch and parse TV Tropes blueprint pages into DuckDB."""
    paths, wh = _open_warehouse()
    ing = TVTropesIngestor(paths.cache_dir)
    with wh:
        stats = ing.ingest_slugs(wh, slugs or None)
    console.print(stats)


@app.command("seed-comments")
def cmd_seed_comments(
    fuzzy_threshold: float = typer.Option(88.0, help="Fuzzy title match threshold."),
    resolve_locally: bool = typer.Option(
        False,
        help="Run deterministic local resolver immediately (otherwise export batch for Antigravity semantic pass).",
    ),
) -> None:
    """Mine reader comments for agonistic lineage candidates and export/import semantic batch."""
    paths, wh = _open_warehouse()
    with wh:
        cands = mine_comment_candidates(wh, fuzzy_threshold=fuzzy_threshold)
        in_path = paths.semantic_batches_dir / "comment_edges_in.jsonl"
        export_comment_batch(cands, in_path)
        console.print(f"[cyan]Exported {len(cands)} candidate comment signals[/cyan] -> {in_path}")
        if resolve_locally:
            out_path = paths.semantic_batches_dir / "comment_edges_out.jsonl"
            resolve_comment_candidates_locally(cands, out_path)
            n_edges = import_comment_judgments(wh, out_path)
            console.print(f"[green]Imported {n_edges} temporally-oriented lineage edges[/green]")


@app.command("import-judgments")
def cmd_import_judgments(
    judgments_file: Path = typer.Argument(..., help="JSONL file produced by Antigravity semantic pass."),
) -> None:
    """Import Antigravity-classified comment lineage judgments into DuckDB."""
    _, wh = _open_warehouse()
    with wh:
        n_edges = import_comment_judgments(wh, judgments_file)
    console.print(f"[green]Imported {n_edges} lineage edges[/green]")


@app.command("cluster")
def cmd_cluster(
    min_seed_size: int = typer.Option(2, help="Minimum novels per comment-seeded cluster."),
    expansion_threshold: float = typer.Option(0.22, help="TF-IDF similarity threshold for cluster expansion."),
) -> None:
    """Build comment-seeded agonistic clusters and expand via mechanic/synopsis similarity."""
    _, wh = _open_warehouse()
    with wh:
        clusters = build_and_expand_clusters(
            wh,
            min_seed_size=min_seed_size,
            expansion_threshold=expansion_threshold,
        )
    table = Table(title="Discovered Agonistic Collective-Work Clusters")
    table.add_column("ID")
    table.add_column("Label")
    table.add_column("Seeds", justify="right")
    table.add_column("Total Members", justify="right")
    table.add_column("Original Span")
    for c in clusters:
        span = f"{c['earliest_date']} .. {c['latest_date']}"
        table.add_row(
            c["cluster_id"],
            c["label"],
            str(len(c["seed_novel_ids"])),
            str(len(c["member_novel_ids"])),
            span,
        )
    console.print(table)


@app.command("export-wiki")
def cmd_export_wiki() -> None:
    """Render all canonical & emergent tropes to a TV-Tropes-style Markdown wiki."""
    paths, wh = _open_warehouse()
    with wh:
        files = export_trope_wiki(wh, paths.trope_wiki_dir)
    console.print(f"[green]Exported {len(files)} wiki files[/green] -> {paths.trope_wiki_dir}")


@app.command("export-dh")
def cmd_export_dh(
    out_dir: Optional[Path] = typer.Option(None, help="Output directory for DH standard exports."),
) -> None:
    """Export warehouse to DH standards (LRMoo/CIDOC-CRM, SKOS, W3C Web Annotation, Gephi GEXF/GraphML, Palladio CSV, TEI P5 XML)."""
    paths, wh = _open_warehouse()
    target = out_dir or (paths.data_dir / "dh_exports")
    with wh:
        outputs = export_all_dh_standards(wh, target)
    console.print(json.dumps(outputs, indent=2))


@app.command("extract-mechanics")
def cmd_extract_mechanics(
    cluster_id: str = typer.Argument(..., help="Cluster ID (e.g., cluster-01)."),
) -> None:
    """Extract shared domain terms, bracketed System UI cues, and power tiers for a cluster."""
    paths, wh = _open_warehouse()
    with wh:
        clusters = {c["cluster_id"]: c for c in wh.list_clusters()}
        if cluster_id not in clusters:
            raise typer.BadParameter(f"Unknown cluster_id: {cluster_id}")
        out_path = paths.semantic_batches_dir / f"{cluster_id}_mechanics.json"
        res = extract_cluster_mechanics(wh, clusters[cluster_id]["member_novel_ids"], export_batch_path=out_path)
    console.print(json.dumps(res, indent=2))

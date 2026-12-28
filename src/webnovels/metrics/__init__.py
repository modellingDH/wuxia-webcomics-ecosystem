"""Quantitative metrics for worldbuilding fast-forwarding, narrative traversals, and classic fantasy comparison."""

from webnovels.metrics.classic_benchmark import CLASSIC_FANTASY_BENCHMARKS, build_comparison_table
from webnovels.metrics.fast_forward import (
    MechanicExpositionObservation,
    analyze_cluster_fast_forwarding,
    compute_narrative_density,
    compute_staging_score,
    measure_novel_mechanic_exposition,
)
from webnovels.metrics.health import (
    SerializationHealthMetrics,
    compute_serialization_health,
    extract_post_chapter_pause_notes,
)
from webnovels.metrics.traversals import analyze_cluster_traversals

__all__ = [
    "MechanicExpositionObservation",
    "compute_narrative_density",
    "compute_staging_score",
    "measure_novel_mechanic_exposition",
    "analyze_cluster_fast_forwarding",
    "SerializationHealthMetrics",
    "compute_serialization_health",
    "extract_post_chapter_pause_notes",
    "analyze_cluster_traversals",
    "CLASSIC_FANTASY_BENCHMARKS",
    "build_comparison_table",
]

"""Zero-API-key semantic batch I/O for Antigravity-native LLM stages.

Exports compact, privacy-stripped JSONL batches so Antigravity subagents or
`run_workflow` scripts can classify comment-seeded lineages and codify emergent
tropes without requiring external API keys, then validates and imports results
back into DuckDB.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from webnovels.db.schema import Warehouse
from webnovels.seeding.comment_miner import CommentCandidate


class SemanticEdgeJudgment(BaseModel):
    """Structured output schema for Antigravity comment-lineage classification.

    Separates atomic/surface mechanics (e.g., 'regression', 'cultivation_realms') from
    deeper shared structural/cosmological premises (e.g., 'escaping a looming cosmic
    overlord controlling fate').
    """

    comment_id: str
    commenting_novel_id: str
    matched_novel_id: str
    is_valid_lineage_signal: bool = True
    is_diegetically_compossible: bool = Field(
        default=True,
        description="Necessary condition (Dolezel/Ryan compossibility): both stories could coexist in one unified world without ontological contradiction.",
    )
    meets_necessary_condition: bool = Field(
        default=True,
        description="Necessary condition: diegetically compossible AND shares world setting/core mechanics.",
    )
    sufficient_condition_type: Literal[
        "shared_root_cause",
        "cosmological_conflict_premise",
        "fast_forwarded_rule_dependency",
        "agonistic_counter_writing",
        "none",
    ] = Field(
        default="none",
        description="Candidate sufficient condition elevating compossible genre overlap to an agonistic collective work.",
    )
    shared_root_cause: str = Field(
        default="",
        description="Shared ontological root cause or systemic origin explaining both narratives' world-state.",
    )
    relation_type: Literal["borrowing", "system_clone", "setting_reuse", "shared_subgenre", "homage", "unrelated"]
    kinship_depth: Literal[
        "direct_setting_borrowing",
        "structural_world_premise",
        "surface_mechanic_only",
        "same_author_formula",
        "noise_or_unrelated",
    ] = "structural_world_premise"
    shared_surface_mechanics: list[str] = Field(
        default_factory=list,
        description="Atomic genre mechanics shared (e.g. regression, cultivation_realms, vrmmo).",
    )
    shared_structural_premise: str = Field(
        default="",
        description="Deeper shared world-conflict or cosmological premise beyond atomic mechanics.",
    )
    shared_element: str = Field(
        default="world_mechanics",
        description="Concise summary label combining structural premise & mechanics.",
    )
    abstracted_summary: str = Field(
        default="",
        description="Paraphrased, non-verbatim analytical summary (AoIR 3.0 compliant).",
    )
    confidence: float = Field(ge=0.0, le=1.0, default=0.75)


def export_comment_batch(candidates: list[CommentCandidate], out_path: Path) -> Path:
    """Write candidate comment cross-references to JSONL for Antigravity semantic coding."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for cand in candidates:
            f.write(json.dumps(cand.to_dict(), ensure_ascii=False) + "\n")
    return out_path


def resolve_comment_candidates_locally(
    candidates: list[CommentCandidate],
    out_path: Path,
) -> list[SemanticEdgeJudgment]:
    """Deterministic local baseline resolver (used when running fully offline or before LLM refinement).

    Produces AoIR 3.0 compliant abstracted summaries without copying verbatim comment text.
    """
    judgments: list[SemanticEdgeJudgment] = []
    for c in candidates:
        conf = min(0.95, 0.55 + (c.match_score - 85.0) / 40.0)
        summary = (
            f"Reader paratext flags {c.cue_relation.replace('_', ' ')} link between "
            f"'{c.commenting_novel_title}' and '{c.matched_novel_title}'."
        )
        judgments.append(
            SemanticEdgeJudgment(
                comment_id=c.comment_id,
                commenting_novel_id=c.commenting_novel_id,
                matched_novel_id=c.matched_novel_id,
                is_valid_lineage_signal=True,
                relation_type=c.cue_relation,  # type: ignore[arg-type]
                shared_element=c.cue_relation,
                abstracted_summary=summary,
                confidence=round(conf, 3),
            )
        )
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for j in judgments:
            f.write(j.model_dump_json() + "\n")
    return judgments


def import_comment_judgments(warehouse: Warehouse, judgments_path: Path) -> int:
    """Validate JSONL judgments and upsert temporally-oriented lineage edges into DuckDB.

    Directionality rule (original-publication-date anchoring):
    - Edge always points from EARLIER original_publication_date -> LATER original_publication_date.
    - If dates are missing or equal, points from matched (referenced) novel -> commenting novel.
    """
    novels = {n["novel_id"]: n for n in warehouse.list_novels()}
    edges = []
    for line in Path(judgments_path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        j = SemanticEdgeJudgment.model_validate_json(line)
        if not j.is_valid_lineage_signal or j.relation_type == "unrelated":
            continue

        src_id, tgt_id = _orient_by_original_date(
            j.matched_novel_id,
            j.commenting_novel_id,
            novels,
        )
        edges.append(
            {
                "source_novel_id": src_id,
                "target_novel_id": tgt_id,
                "evidence_type": "comment_explicit",
                "relation_type": j.relation_type,
                "confidence": j.confidence,
                "evidence_comment_id": j.comment_id,
                "evidence_summary": j.abstracted_summary,
                "shared_element": j.shared_element,
            }
        )
    return warehouse.upsert_lineage_edges(edges)


def _orient_by_original_date(
    novel_a: str,
    novel_b: str,
    novels: dict[str, dict],
) -> tuple[str, str]:
    """Orient edge from earlier original_publication_date to later original_publication_date."""
    da: date | None = novels.get(novel_a, {}).get("original_publication_date")
    db: date | None = novels.get(novel_b, {}).get("original_publication_date")
    if da and db and da != db:
        return (novel_a, novel_b) if da < db else (novel_b, novel_a)
    return (novel_a, novel_b)

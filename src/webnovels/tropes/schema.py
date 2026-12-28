"""Pydantic schema modeling the TV Tropes structural blueprint for emergent trope coding."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class TropeExample(BaseModel):
    work: str
    how_used: str
    subversion_or_variation: str = ""


class TropeEntry(BaseModel):
    """Canonical trope entry modeled on TV Tropes wiki depth + 4-tier analytical hierarchy.

    Tiers define what each trope actually informs:
    - tier 0 (macro_domain): Broad separation only (e.g. 'Cultivation', 'Fantasy') — no lineage signal.
    - tier 1 (substrate_convention): Shared institutional/worldbuilding literacy (e.g. Qi ladder, Wudang/Mount Hua).
    - tier 2 (unique_mechanic): Specific distinguishing world mechanic (e.g. Gu refinement, Sign-In speedrun, AI chip).
    - tier 3 (diagnostic_plot_arc): Shared cosmological conflict / root-cause plot arc (sufficient lineage signal).
    """

    trope_id: str
    canonical_name: str
    source: Literal["tvtropes", "emergent"] = "emergent"
    trope_tier: Literal[0, 1, 2, 3] = 2
    analytical_role: Literal[
        "macro_domain",
        "substrate_convention",
        "unique_mechanic",
        "diagnostic_plot_arc",
    ] = "unique_mechanic"
    laconic: str = Field(description="One-sentence TV-Tropes-style Laconic summary.")
    definition: str = Field(description="Detailed narrative & worldbuilding definition.")
    mechanical_rules: list[str] = Field(
        default_factory=list,
        description="Explicit in-world rules/constraints that define how the mechanic operates.",
    )
    parent_tropes: list[str] = Field(
        default_factory=list,
        description="Parent or related canonical TV Tropes entries.",
    )
    diagnostic_cues: list[str] = Field(
        default_factory=list,
        description="Lexical/structural cues & translation variants (handles unofficial TL drift).",
    )
    examples: list[TropeExample] = Field(default_factory=list)

    def to_warehouse_dict(self) -> dict:
        d = self.model_dump()
        d["examples"] = [ex.model_dump() for ex in self.examples]
        return d

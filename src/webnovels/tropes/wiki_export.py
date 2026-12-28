"""Export canonical and emergent tropes from DuckDB to a browsable TV-Tropes-style Markdown wiki."""

from __future__ import annotations

from pathlib import Path

from webnovels.db.schema import Warehouse, slugify_id


def export_trope_wiki(warehouse: Warehouse, out_dir: Path) -> list[Path]:
    """Render every trope in DuckDB into an interlinked Markdown wiki (TV Tropes blueprint)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tropes = warehouse.list_tropes()
    written: list[Path] = []

    index_lines = [
        "# Webnovel Trope & World-Mechanic Wiki",
        "",
        "Modeled on the **TV Tropes** structural blueprint, combining canonical TV Tropes "
        "anchors with inductively codified **emergent webnovel tropes**.",
        "",
        "## Index",
        "",
        "| Trope | Source | Laconic |",
        "| :--- | :--- | :--- |",
    ]

    for t in tropes:
        fname = f"{slugify_id(t['canonical_name'])}.md"
        fpath = out_dir / fname
        badge = "Emergent Webnovel Trope" if t["source"] == "emergent" else "TV Tropes Blueprint"
        index_lines.append(f"| [{t['canonical_name']}]({fname}) | {badge} | {t['laconic']} |")

        lines = [
            f"# {t['canonical_name']}",
            "",
            f"> **Laconic**: {t['laconic']}",
            "",
            f"- **Trope ID**: `{t['trope_id']}`",
            f"- **Origin**: {badge}",
        ]
        if t.get("parent_tropes"):
            lines.append(f"- **Related / Parent Tropes**: {', '.join(t['parent_tropes'])}")
        if t.get("diagnostic_cues"):
            cues = ", ".join(f"`{c}`" for c in t["diagnostic_cues"])
            lines.append(f"- **Diagnostic Cues & Translation Variants**: {cues}")

        lines += ["", "## Definition", "", t["definition"], ""]

        if t.get("mechanical_rules"):
            lines += ["## World-Mechanic Rules", ""]
            for rule in t["mechanical_rules"]:
                lines.append(f"- {rule}")
            lines.append("")

        if t.get("examples"):
            lines += ["## Corpus Examples & Variations", ""]
            for ex in t["examples"]:
                work = ex.get("work", "Unknown Work")
                how = ex.get("how_used", "")
                var = ex.get("subversion_or_variation", "")
                bullet = f"- **{work}**: {how}"
                if var:
                    bullet += f" *(Variation: {var})*"
                lines.append(bullet)
            lines.append("")

        fpath.write_text("\n".join(lines), encoding="utf-8")
        written.append(fpath)

    index_path = out_dir / "INDEX.md"
    index_path.write_text("\n".join(index_lines) + "\n", encoding="utf-8")
    written.append(index_path)
    return written

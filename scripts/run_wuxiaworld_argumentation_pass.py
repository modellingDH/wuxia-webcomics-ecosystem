"""First-pass Formal Argumentation (Dung AF + xAIF) over the real Wuxiaworld Top 100 corpus.

Builds an ArgumentationFramework <A, R> where:
- Each candidate collective-work edge is an Argument (I-node) justified by paraphrased
  reader commentary (AoIR 3.0) + verbatim opening-chapter quotes from the real Wuxiaworld
  chapters in `data/chapters/`.
- Diegetic compossibility conflicts (mutually exclusive world ontologies sharing a novel)
  generate symmetric rebuttal attacks (CA-nodes).
- Explicit undercutting objections challenge surface-mechanic-only or same-author edges.
- Evaluates Grounded and Preferred extensions and exports xAIF JSON, Gephi GEXF, and a
  readable Markdown report in `data/wuxiaworld_argumentation/`.
"""

from __future__ import annotations

import re
from pathlib import Path

from webnovels.argumentation.dung import (
    ArgumentationFramework,
    AttackRelation,
    EdgeArgument,
    build_compossibility_attacks,
)
from webnovels.db.schema import Warehouse


def _extract_quote(wh: Warehouse, novel_id: str, keywords: list[str], max_chars: int = 240) -> str:
    """Pull a short, fair-use verbatim sentence/excerpt from the novel's real opening chapters."""
    chapters = wh.iter_chapters(novel_id)
    if not chapters:
        return "(No local opening chapters available.)"
    kw_re = re.compile(r"\b(?:" + "|".join(re.escape(k) for k in keywords) + r")\b", re.IGNORECASE)
    for ch in chapters[:3]:
        for para in (ch.get("text") or "").split("\n\n"):
            p = " ".join(para.split())
            if len(p) >= 50 and kw_re.search(p):
                return f'[Ch.{ch["chapter_number"]}] "{p[:max_chars].rstrip()}..."'
    # Fallback to first substantial paragraph
    for ch in chapters[:1]:
        for para in (ch.get("text") or "").split("\n\n"):
            p = " ".join(para.split())
            if len(p) >= 60:
                return f'[Ch.{ch["chapter_number"]}] "{p[:max_chars].rstrip()}..."'
    return "(No quote extracted.)"


def main() -> None:
    out_dir = Path("data/wuxiaworld_argumentation")
    out_dir.mkdir(parents=True, exist_ok=True)

    with Warehouse(Path("data/wuxiaworld_top100.duckdb"), Path("data/chapters")) as wh:
        nmap = {n["novel_id"]: n for n in wh.list_novels()}

        def title(nid: str) -> str:
            return nmap.get(nid, {}).get("canonical_title", nid)

        arguments: list[EdgeArgument] = [
            # 1. Strong agonistic collective work (RMJI 2008 -> Alchemist's Path to Eternity 2023)
            EdgeArgument(
                arg_id="arg-rmji-apte",
                source_novel_id="ww-rmji",
                target_novel_id="ww-alchemists-path-to-eternity",
                source_title=title("ww-rmji"),
                target_title=title("ww-alchemists-path-to-eternity"),
                ontology_type="xianxia_daoist_cultivation",
                shared_root_cause="Daoist spiritual-energy scarcity economy governing mortal-to-immortal ascension",
                claim=f"{title('ww-rmji')} (2008) -> {title('ww-alchemists-path-to-eternity')} (2023) belong to the same agonistic collective work.",
                justification_summary=(
                    "Passes both necessary and sufficient conditions: diegetically compossible mortal-to-immortal "
                    "Daoist cultivation cosmology, shared cautious-alchemist survival rules, and explicit reader "
                    "commentary identifying APTE's plot and rational-cultivator ecology as directly inspired by RMJI."
                ),
                textual_quotes=[
                    f"{title('ww-rmji')}: " + _extract_quote(wh, "ww-rmji", ["sect", "martial", "immortal", "qi", "herb"]),
                    f"{title('ww-alchemists-path-to-eternity')}: "
                    + _extract_quote(wh, "ww-alchemists-path-to-eternity", ["alchemy", "pill", "qi", "cultivat", "spirit"]),
                ],
                confidence=0.95,
            ),
            # 2. RMJI (2008) -> Star Gate (2021) (rational cultivator ecology)
            EdgeArgument(
                arg_id="arg-rmji-stargate",
                source_novel_id="ww-rmji",
                target_novel_id="ww-star-gate",
                source_title=title("ww-rmji"),
                target_title=title("ww-star-gate"),
                ontology_type="xianxia_daoist_cultivation",
                shared_root_cause="High-realm cultivator political rationality & spiritual-energy stratification",
                claim=f"{title('ww-rmji')} (2008) -> {title('ww-star-gate')} (2021) share a compossible rational-cultivator lineage.",
                justification_summary=(
                    "Reader commentary groups RMJI and Star Gate for sharing strategic, non-petty high-tier "
                    "cultivator hierarchies rather than cartoonish young-master antagonists."
                ),
                textual_quotes=[
                    f"{title('ww-star-gate')}: " + _extract_quote(wh, "ww-star-gate", ["martial", "energy", "cultivat", "supernatural", "city"]),
                ],
                confidence=0.78,
            ),
            # 3. RMJI (2008) -> Desolate Era (2012) (contested: surface cheat mechanic vs. distinct cosmology)
            EdgeArgument(
                arg_id="arg-rmji-desolate",
                source_novel_id="ww-rmji",
                target_novel_id="ww-desolate-era",
                source_title=title("ww-rmji"),
                target_title=title("ww-desolate-era"),
                ontology_type="xianxia_daoist_cultivation",
                shared_root_cause="Restrained early-stage cultivation accelerator (bottle vs. visualization)",
                claim=f"{title('ww-rmji')} (2008) -> {title('ww-desolate-era')} (2012) belong to the same collective work.",
                justification_summary=(
                    "Reader commentary pairs RMJI and Desolate Era around restrained early-game cultivation cheats "
                    "(magic bottle vs. Nuwa painting visualization) that reward incremental effort."
                ),
                textual_quotes=[
                    f"{title('ww-desolate-era')}: " + _extract_quote(wh, "ww-desolate-era", ["reincarnat", "nuwa", "immortal", "qi", "soul"]),
                ],
                confidence=0.72,
            ),
            # 4. Terror Infinity (2007) -> Gate of Revelation (2015) (Infinite Flow structural premise!)
            EdgeArgument(
                arg_id="arg-terror-gate",
                source_novel_id="ww-terror-infinity",
                target_novel_id="ww-gate-of-revelation",
                source_title=title("ww-terror-infinity"),
                target_title=title("ww-gate-of-revelation"),
                ontology_type="infinite_flow_abduction",
                shared_root_cause="Transcendent System/Main-God abducting or trapping subjects in lethal game/instance worlds to escape programmed fate",
                claim=f"{title('ww-terror-infinity')} (2007) -> {title('ww-gate-of-revelation')} (2015) belong to the Infinite Flow collective work.",
                justification_summary=(
                    "Passes both necessary and sufficient conditions: readers explicitly identify Gate of Revelation "
                    "as an agonistic iteration on Terror Infinity's Infinite Flow cosmology—sharing the root cause "
                    "of subjects awakening inside lethal bounded game-instances and fighting to escape programmed fate."
                ),
                textual_quotes=[
                    f"{title('ww-terror-infinity')}: " + _extract_quote(wh, "ww-terror-infinity", ["god", "world", "game", "survive", "screen"]),
                    f"{title('ww-gate-of-revelation')}: " + _extract_quote(wh, "ww-gate-of-revelation", ["game", "world", "player", "system", "fate"]),
                ],
                confidence=0.92,
            ),
            # 5. Rebirth of the Thief (2010) -> Overgeared (2014) (VRMMO near-future Earth)
            EdgeArgument(
                arg_id="arg-thief-overgeared",
                source_novel_id="ww-rebirth-of-the-thief-who-roamed-the-world",
                target_novel_id="ww-overgeared",
                source_title=title("ww-rebirth-of-the-thief-who-roamed-the-world"),
                target_title=title("ww-overgeared"),
                ontology_type="vrmmo_near_future_earth",
                shared_root_cause="Near-future Earth commercial full-dive VRMMO economy where in-game wealth converts to real-world status",
                claim=f"{title('ww-rebirth-of-the-thief-who-roamed-the-world')} (2010) -> {title('ww-overgeared')} (2014) coexist in the VRMMO collective world.",
                justification_summary=(
                    "Diegetically compossible: both operate on a near-future Earth where players log into commercial "
                    "full-dive VR capsules (Conviction / Satisfy) and monetize class-progression mastery."
                ),
                textual_quotes=[
                    f"{title('ww-rebirth-of-the-thief-who-roamed-the-world')}: "
                    + _extract_quote(wh, "ww-rebirth-of-the-thief-who-roamed-the-world", ["game", "guild", "thief", "level", "virtual"]),
                    f"{title('ww-overgeared')}: " + _extract_quote(wh, "ww-overgeared", ["satisfy", "capsule", "game", "level", "quest"]),
                ],
                confidence=0.82,
            ),
            # 6. COMPETING / CONFLICTING HYPOTHESIS on Rebirth of the Thief:
            #    Linking Rebirth of the Thief to Gate of Revelation (abduction/NPC game-world ontology)
            #    CONFLICTS with arg-thief-overgeared (commercial VRMMO pod on Earth)!
            EdgeArgument(
                arg_id="arg-thief-gate-conflict",
                source_novel_id="ww-rebirth-of-the-thief-who-roamed-the-world",
                target_novel_id="ww-gate-of-revelation",
                source_title=title("ww-rebirth-of-the-thief-who-roamed-the-world"),
                target_title=title("ww-gate-of-revelation"),
                ontology_type="infinite_flow_abduction",
                shared_root_cause="Game-world reality overwriting real-world agency",
                claim=f"{title('ww-rebirth-of-the-thief-who-roamed-the-world')} (2010) -> {title('ww-gate-of-revelation')} (2015) share a literal game-world reality.",
                justification_summary=(
                    "Hypothetical competing link grouping both works via shared game-mechanics vocabulary; "
                    "creates a diegetic compossibility conflict with commercial VRMMO pods (arg-thief-overgeared)."
                ),
                textual_quotes=[
                    f"{title('ww-gate-of-revelation')}: " + _extract_quote(wh, "ww-gate-of-revelation", ["game", "world", "npc", "player"]),
                ],
                confidence=0.45,
            ),
            # 7. Er Gen internal lineage (Renegade Immortal -> ISSTH -> A Will Eternal)
            EdgeArgument(
                arg_id="arg-ri-issth",
                source_novel_id="ww-renegade-immortal",
                target_novel_id="ww-i-shall-seal-the-heavens",
                source_title=title("ww-renegade-immortal"),
                target_title=title("ww-i-shall-seal-the-heavens"),
                ontology_type="xianxia_daoist_cultivation",
                shared_root_cause="Shared Er Gen xianxia cosmology (canonical onboarding canon)",
                claim=f"{title('ww-renegade-immortal')} (2009) -> {title('ww-i-shall-seal-the-heavens')} (2014) belong to an agonistic collective work.",
                justification_summary=(
                    "Reader onboarding guide groups Renegade Immortal and ISSTH as canonical texts introducing "
                    "shared Qi Condensation -> Foundation Establishment realms."
                ),
                textual_quotes=[
                    f"{title('ww-renegade-immortal')}: " + _extract_quote(wh, "ww-renegade-immortal", ["sect", "immortal", "qi", "village"]),
                    f"{title('ww-i-shall-seal-the-heavens')}: " + _extract_quote(wh, "ww-i-shall-seal-the-heavens", ["scholar", "sect", "mountain", "immortal", "qi"]),
                ],
                confidence=0.88,
            ),
            # --- FORMAL UNDERCUTTING OBJECTIONS ---
            EdgeArgument(
                arg_id="obj-surface-mechanic-desolate",
                arg_kind="undercutting_objection",
                ontology_type="meta_methodological",
                claim="Objection: RMJI <-> Desolate Era fails the sufficient condition (surface cheat mechanic only; distinct cosmologies).",
                justification_summary=(
                    "Desolate Era is rooted in primordial Pangu/Nuwa mythological reincarnation realms with cosmic-scale "
                    "numbers, whereas RMJI is rooted in mortal-sect qi scarcity. Sharing a 'subtle early cheat' is "
                    "an atomic mechanic, not a shared root cause."
                ),
                confidence=0.9,
            ),
            EdgeArgument(
                arg_id="obj-same-author-ergen",
                arg_kind="undercutting_objection",
                ontology_type="meta_methodological",
                claim="Objection: Renegade Immortal -> ISSTH is single-author franchise continuity (Er Gen), not agonistic multi-author borrowing.",
                justification_summary=(
                    "Both works are written by the same author (Er Gen) inside an intentional shared multiverse, "
                    "which belongs to the 'planned transfictionality' category (like Sanderson's Cosmere) rather "
                    "than uncoordinated agonistic collective works."
                ),
                confidence=0.95,
            ),
            EdgeArgument(
                arg_id="obj-thief-vrmmo-not-abduction",
                arg_kind="undercutting_objection",
                ontology_type="meta_methodological",
                claim="Objection: Rebirth of the Thief uses commercial VR headsets on Earth and cannot coexist with literal game-world abduction.",
                justification_summary=(
                    "Defeats arg-thief-gate-conflict: logging out of a VRMMO pod into contemporary Earth directly "
                    "contradicts Gate of Revelation's premise of subjects trapped inside a literal game ontology."
                ),
                confidence=0.92,
            ),
        ]

        # Automatic symmetric compossibility rebuttal attacks
        attacks = build_compossibility_attacks(arguments)
        next_idx = len(attacks) + 1

        # Add explicit asymmetric undercutting attacks
        undercuts = [
            (
                "obj-surface-mechanic-desolate",
                "arg-rmji-desolate",
                "Undercuts sufficiency: shared early cheat is a surface mechanic, not a shared cosmological root cause.",
            ),
            (
                "obj-same-author-ergen",
                "arg-ri-issth",
                "Undercuts agonistic criterion: single-author shared universe (Er Gen), not uncoordinated multi-author borrowing.",
            ),
            (
                "obj-thief-vrmmo-not-abduction",
                "arg-thief-gate-conflict",
                "Undercuts compossibility: commercial VRMMO pod ontology defeats literal game-world abduction claim.",
            ),
        ]
        for attacker, target, rationale in undercuts:
            attacks.append(
                AttackRelation(
                    attack_id=f"ca-{next_idx:03d}",
                    attacker_id=attacker,
                    target_id=target,
                    attack_type="undercutting_attack",
                    rationale=rationale,
                )
            )
            next_idx += 1

        af = ArgumentationFramework(arguments, attacks)
        grounded = sorted(af.grounded_extension())
        preferred = [sorted(ext) for ext in af.preferred_extensions()]
        labeling = af.grounded_labeling()

        xaif_path = af.export_xaif_json(out_dir / "argumentation_xaif.json")
        gexf_path = af.export_gephi_gexf(out_dir / "argumentation_graph.gexf")

        # Write readable Markdown report
        lines = [
            "# First-Pass Formal Argumentation Report (Wuxiaworld Top 100)",
            "",
            "**Formalism**: Dung's Abstract Argumentation Framework $\\langle \\mathcal{A}, \\mathcal{R} \\rangle$ (1995), "
            "serialized as standard **xAIF JSON** (`argumentation_xaif.json`) and **Gephi GEXF** (`argumentation_graph.gexf`).",
            "",
            "## 1. Evaluated Semantics Summary",
            "",
            f"- **Total Arguments ($|\\mathcal{{A}}|$)**: {len(arguments)} ({sum(1 for a in arguments if a.arg_kind == 'lineage_claim')} lineage claims + {sum(1 for a in arguments if a.arg_kind == 'undercutting_objection')} undercutting objections)",
            f"- **Total Attacks ($|\\mathcal{{R}}|$)**: {len(attacks)} ({sum(1 for r in attacks if r.attack_type == 'compossibility_rebuttal')} compossibility rebuttals + {sum(1 for r in attacks if r.attack_type == 'undercutting_attack')} undercutting attacks)",
            f"- **Grounded Extension (Accepted Lineage Claims, `IN`)**: `{[a for a in grounded if af.arguments[a].arg_kind == 'lineage_claim']}`",
            f"- **Defeated Lineage Claims (`OUT`)**: `{[a for a, lab in labeling.items() if lab == 'OUT' and af.arguments[a].arg_kind == 'lineage_claim']}`",
            f"- **Undecided Lineage Claims (`UNDEC`)**: `{[a for a, lab in labeling.items() if lab == 'UNDEC' and af.arguments[a].arg_kind == 'lineage_claim']}`",
            f"- **Preferred Extensions Count**: {len(preferred)}",
            "",
            "## 2. Lineage Arguments & Justifications",
            "",
        ]
        for a in arguments:
            lab = labeling[a.arg_id]
            lines += [
                f"### `{a.arg_id}` — **[{lab}]** ({a.arg_kind})",
                f"- **Claim**: {a.claim}",
                f"- **Ontology**: `{a.ontology_type}`",
            ]
            if a.shared_root_cause:
                lines.append(f"- **Shared Root Cause**: {a.shared_root_cause}")
            lines.append(f"- **Justification**: {a.justification_summary}")
            if a.textual_quotes:
                lines.append("- **Opening-Chapter Textual Evidence**:")
                for q in a.textual_quotes:
                    lines.append(f"  - {q}")
            lines.append("")

        lines += ["## 3. Attack Relations ($\\mathcal{R}$)", ""]
        for att in attacks:
            lines.append(f"- `{att.attack_id}` (`{att.attack_type}`): **`{att.attacker_id}`** ⚔️ **`{att.target_id}`** — {att.rationale}")
        lines.append("")

        report_path = out_dir / "first_pass_report.md"
        report_path.write_text("\n".join(lines), encoding="utf-8")

        print("=== First-Pass Formal Argumentation Complete ===")
        print(f"  Arguments: {len(arguments)} | Attacks: {len(attacks)}")
        print(f"  Grounded IN (lineage claims): {[a for a in grounded if af.arguments[a].arg_kind == 'lineage_claim']}")
        print(f"  Grounded OUT (defeated claims): {[a for a, lab in labeling.items() if lab == 'OUT' and af.arguments[a].arg_kind == 'lineage_claim']}")
        print(f"  Preferred extensions: {len(preferred)}")
        print(f"  xAIF JSON: {xaif_path}")
        print(f"  Gephi GEXF: {gexf_path}")
        print(f"  Report: {report_path}")


if __name__ == "__main__":
    main()

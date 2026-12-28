"""Formal Argumentation Framework (Dung, 1995) + xAIF JSON & Gephi GEXF exporters.

Models candidate collective-work lineage edges as formal Arguments A, and diegetic
compossibility conflicts / undercutting objections as Attack Relations R <= A x A:
- If accepting edge (x, y) under Ontology O1 makes edge (z, y) under incompatible
  Ontology O2 ontologically impossible (non-compossible), then (x, y) and (z, y)
  mutually attack each other in R.
- Evaluates exact Dung semantics:
  - Grounded Extension (least fixed point of characteristic function F): unique
    maximally skeptical set of defensible collective-work links.
  - Preferred Extensions (maximal admissible sets): all maximally consistent
    alternative hypotheses when competing world-assignments exist.
- Exports to standard xAIF JSON (Argument Interchange Format) and Gephi GEXF.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

import networkx as nx


# Pairs of world ontologies that cannot diegetically coexist in one unified world
INCOMPATIBLE_ONTOLOGY_PAIRS: set[frozenset[str]] = {
    frozenset({"vrmmo_near_future_earth", "infinite_flow_abduction"}),
    frozenset({"vrmmo_near_future_earth", "xianxia_daoist_cultivation"}),
    frozenset({"vrmmo_near_future_earth", "western_magus_ai_chip"}),
    frozenset({"vrmmo_near_future_earth", "dark_fantasy_bloodline"}),
    frozenset({"xianxia_daoist_cultivation", "western_magus_ai_chip"}),
    frozenset({"xianxia_daoist_cultivation", "dark_fantasy_bloodline"}),
    frozenset({"infinite_flow_abduction", "dark_fantasy_bloodline"}),
}


@dataclass(slots=True)
class EdgeArgument:
    """An argument (AIF I-node) asserting a collective-work link OR a formal objection."""

    arg_id: str
    arg_kind: Literal["lineage_claim", "undercutting_objection"] = "lineage_claim"
    source_novel_id: str | None = None
    target_novel_id: str | None = None
    source_title: str | None = None
    target_title: str | None = None
    ontology_type: str = "unspecified"
    shared_root_cause: str = ""
    claim: str = ""
    justification_summary: str = ""
    textual_quotes: list[str] = field(default_factory=list)
    confidence: float = 0.8

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class AttackRelation:
    """A directed attack (attacker -> target) represented as an AIF CA-node."""

    attack_id: str
    attacker_id: str
    target_id: str
    attack_type: Literal["compossibility_rebuttal", "undercutting_attack"]
    rationale: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_compossibility_attacks(
    arguments: list[EdgeArgument],
    incompatible_pairs: set[frozenset[str]] | None = None,
) -> list[AttackRelation]:
    """Automatically derive symmetric rebuttal attacks when two lineage claims share a novel
    but assign it to diegetically incompatible world ontologies.
    """
    incompat = incompatible_pairs or INCOMPATIBLE_ONTOLOGY_PAIRS
    claims = [a for a in arguments if a.arg_kind == "lineage_claim"]
    attacks: list[AttackRelation] = []
    counter = 1

    for i in range(len(claims)):
        for j in range(i + 1, len(claims)):
            a1, a2 = claims[i], claims[j]
            novels_1 = {a1.source_novel_id, a1.target_novel_id} - {None}
            novels_2 = {a2.source_novel_id, a2.target_novel_id} - {None}
            shared = novels_1 & novels_2
            if not shared:
                continue
            pair = frozenset({a1.ontology_type, a2.ontology_type})
            if pair in incompat:
                pivot = ", ".join(sorted(shared))
                rationale = (
                    f"Diegetic compossibility conflict on {pivot}: "
                    f"'{a1.ontology_type}' and '{a2.ontology_type}' cannot coexist in one unified storyworld."
                )
                attacks.append(
                    AttackRelation(
                        attack_id=f"ca-{counter:03d}",
                        attacker_id=a1.arg_id,
                        target_id=a2.arg_id,
                        attack_type="compossibility_rebuttal",
                        rationale=rationale,
                    )
                )
                counter += 1
                attacks.append(
                    AttackRelation(
                        attack_id=f"ca-{counter:03d}",
                        attacker_id=a2.arg_id,
                        target_id=a1.arg_id,
                        attack_type="compossibility_rebuttal",
                        rationale=rationale,
                    )
                )
                counter += 1

    return attacks


class ArgumentationFramework:
    """Dung's Abstract Argumentation Framework <A, R> with Grounded & Preferred semantics."""

    def __init__(self, arguments: list[EdgeArgument], attacks: list[AttackRelation]) -> None:
        self.arguments: dict[str, EdgeArgument] = {a.arg_id: a for a in arguments}
        self.attacks: list[AttackRelation] = list(attacks)
        self._attackers_of: dict[str, set[str]] = {aid: set() for aid in self.arguments}
        self._targets_of: dict[str, set[str]] = {aid: set() for aid in self.arguments}
        for att in self.attacks:
            if att.attacker_id in self.arguments and att.target_id in self.arguments:
                self._attackers_of[att.target_id].add(att.attacker_id)
                self._targets_of[att.attacker_id].add(att.target_id)

    def is_conflict_free(self, subset: set[str]) -> bool:
        return all(not (self._targets_of[a] & subset) for a in subset)

    def is_defended(self, arg_id: str, subset: set[str]) -> bool:
        """An argument is defended by S iff every attacker of arg_id is attacked by some b in S."""
        for attacker in self._attackers_of[arg_id]:
            if not (self._attackers_of[attacker] & subset):
                return False
        return True

    def characteristic_function(self, subset: set[str]) -> set[str]:
        """Dung's characteristic function F(S) = {a in A | a is defended by S}."""
        return {aid for aid in self.arguments if self.is_defended(aid, subset)}

    def grounded_extension(self) -> set[str]:
        """Compute the unique Grounded Extension via least fixed point of F."""
        curr: set[str] = set()
        while True:
            nxt = self.characteristic_function(curr)
            if nxt == curr:
                return curr
            curr = nxt

    def grounded_labeling(self) -> dict[str, Literal["IN", "OUT", "UNDEC"]]:
        """Standard Caminada 3-valued labeling for the Grounded Extension."""
        in_set = self.grounded_extension()
        out_set = {aid for aid in self.arguments if self._attackers_of[aid] & in_set}
        labels: dict[str, Literal["IN", "OUT", "UNDEC"]] = {}
        for aid in self.arguments:
            if aid in in_set:
                labels[aid] = "IN"
            elif aid in out_set:
                labels[aid] = "OUT"
            else:
                labels[aid] = "UNDEC"
        return labels

    def preferred_extensions(self) -> list[set[str]]:
        """Compute all Preferred Extensions (maximal admissible sets) component-by-component."""
        return self._solve_by_components(mode="preferred")

    def stable_extensions(self) -> list[set[str]]:
        """Compute all Stable Extensions: conflict-free sets E attacking every argument outside E.

        Each Stable Extension represents a complete, conflict-free hypothesis configuration
        (zero UNDEC arguments) over which lineage edges are valid.
        """
        return self._solve_by_components(mode="stable")

    def skeptically_accepted_stable(self) -> set[str]:
        """Arguments accepted in EVERY stable extension (core consensus)."""
        stables = self.stable_extensions()
        if not stables:
            return set()
        return set.intersection(*stables)

    def credulously_accepted_stable(self) -> set[str]:
        """Arguments accepted in AT LEAST ONE stable extension (plausible hypotheses)."""
        stables = self.stable_extensions()
        if not stables:
            return set()
        return set.union(*stables)

    def extract_clusters_from_stable_extensions(self) -> list[dict[str, Any]]:
        """Project each Stable Extension onto the novel graph to obtain compossible cluster hypotheses."""
        stables = self.stable_extensions()
        skeptical = self.skeptically_accepted_stable()
        hypotheses: list[dict[str, Any]] = []

        for idx, ext in enumerate(stables, start=1):
            g = nx.Graph()
            accepted_claims = []
            for aid in sorted(ext):
                arg = self.arguments[aid]
                if arg.arg_kind == "lineage_claim" and arg.source_novel_id and arg.target_novel_id:
                    accepted_claims.append(aid)
                    g.add_edge(
                        arg.source_novel_id,
                        arg.target_novel_id,
                        arg_id=aid,
                        ontology_type=arg.ontology_type,
                        is_skeptical_core=(aid in skeptical),
                    )

            clusters = []
            for c_idx, comp in enumerate(sorted(nx.connected_components(g), key=lambda c: (-len(c), sorted(c))), start=1):
                comp_edges = [
                    g[u][v]["arg_id"] for u, v in g.edges() if u in comp and v in comp
                ]
                ontologies = sorted({g[u][v]["ontology_type"] for u, v in g.edges() if u in comp and v in comp})
                clusters.append(
                    {
                        "cluster_id": f"stable-{idx:02d}-c{c_idx:02d}",
                        "novel_ids": sorted(comp),
                        "supporting_arguments": sorted(comp_edges),
                        "ontologies": ontologies,
                        "all_skeptical_core": all(eid in skeptical for eid in comp_edges),
                    }
                )

            hypotheses.append(
                {
                    "hypothesis_id": f"stable-hypothesis-{idx:02d}",
                    "stable_extension": sorted(ext),
                    "accepted_lineage_claims": accepted_claims,
                    "defeated_lineage_claims": sorted(
                        aid
                        for aid, a in self.arguments.items()
                        if a.arg_kind == "lineage_claim" and aid not in ext
                    ),
                    "clusters": clusters,
                }
            )
        return hypotheses

    def _solve_by_components(self, mode: Literal["preferred", "stable"]) -> list[set[str]]:
        """Decompose into undirected connected components of the attack graph for scalability."""
        ug = nx.Graph()
        ug.add_nodes_from(self.arguments.keys())
        for att in self.attacks:
            if att.attacker_id in self.arguments and att.target_id in self.arguments:
                ug.add_edge(att.attacker_id, att.target_id)

        comp_results: list[list[set[str]]] = []
        for comp_nodes in nx.connected_components(ug):
            sub_args = [self.arguments[n] for n in comp_nodes]
            sub_atts = [
                att for att in self.attacks if att.attacker_id in comp_nodes and att.target_id in comp_nodes
            ]
            sub_af = ArgumentationFramework(sub_args, sub_atts)
            if mode == "preferred":
                comp_results.append(sub_af._preferred_exact_small())
            else:
                res = sub_af._stable_exact_small()
                if not res:
                    return []  # If any component has no stable extension, the whole AF has none
                comp_results.append(res)

        combined: list[set[str]] = [set()]
        for c_list in comp_results:
            combined = [acc | part for acc in combined for part in c_list]
        combined.sort(key=lambda s: (-len(s), sorted(s)))
        return combined

    def _stable_exact_small(self) -> list[set[str]]:
        """Exact backtracking search for all Stable Extensions on one connected component."""
        nodes = sorted(self.arguments.keys())
        all_nodes = set(nodes)
        stables: list[set[str]] = []

        def backtrack(idx: int, current: set[str]) -> None:
            if idx == len(nodes):
                outside = all_nodes - current
                if all(bool(self._attackers_of[o] & current) for o in outside):
                    stables.append(set(current))
                return
            cand = nodes[idx]
            if cand not in self._attackers_of[cand] and not (
                (self._targets_of[cand] & current) or (self._attackers_of[cand] & current)
            ):
                current.add(cand)
                backtrack(idx + 1, current)
                current.remove(cand)
            backtrack(idx + 1, current)

        backtrack(0, set())
        return stables

    def _preferred_exact_small(self) -> list[set[str]]:
        """Exact backtracking search for maximal admissible sets on one connected component."""
        nodes = sorted(self.arguments.keys())
        if len(nodes) == 1:
            n = nodes[0]
            return [set()] if n in self._attackers_of[n] else [{n}]

        admissible_sets: list[set[str]] = []

        def backtrack(idx: int, current: set[str]) -> None:
            if idx == len(nodes):
                if all(self.is_defended(a, current) for a in current):
                    admissible_sets.append(set(current))
                return
            cand = nodes[idx]
            # Branch 1: include cand if conflict-free with current and not self-attacking
            if cand not in self._attackers_of[cand] and not (
                (self._targets_of[cand] & current) or (self._attackers_of[cand] & current)
            ):
                current.add(cand)
                backtrack(idx + 1, current)
                current.remove(cand)
            # Branch 2: exclude cand
            backtrack(idx + 1, current)

        backtrack(0, set())

        # Keep only maximal admissible sets w.r.t. set inclusion
        maximal: list[set[str]] = []
        for s in admissible_sets:
            if not any(s < other for other in admissible_sets):
                maximal.append(s)
        return maximal or [set()]

    def export_xaif_json(self, out_path: Path) -> Path:
        """Export the argumentation framework & evaluated semantics to standard xAIF JSON."""
        grounded = sorted(self.grounded_extension())
        preferred = [sorted(ext) for ext in self.preferred_extensions()]
        stable = [sorted(ext) for ext in self.stable_extensions()]
        stable_clusters = self.extract_clusters_from_stable_extensions()
        labeling = self.grounded_labeling()

        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []

        for aid, arg in self.arguments.items():
            nodes.append(
                {
                    "nodeID": aid,
                    "type": "I",
                    "text": arg.claim,
                    "argKind": arg.arg_kind,
                    "ontologyType": arg.ontology_type,
                    "sharedRootCause": arg.shared_root_cause,
                    "justificationSummary": arg.justification_summary,
                    "textualQuotes": arg.textual_quotes,
                    "groundedLabel": labeling[aid],
                    "confidence": arg.confidence,
                }
            )

        edge_counter = 1
        for att in self.attacks:
            nodes.append(
                {
                    "nodeID": att.attack_id,
                    "type": "CA",
                    "text": att.rationale,
                    "attackType": att.attack_type,
                }
            )
            edges.append({"edgeID": f"e{edge_counter}", "fromID": att.attacker_id, "toID": att.attack_id})
            edge_counter += 1
            edges.append({"edgeID": f"e{edge_counter}", "fromID": att.attack_id, "toID": att.target_id})
            edge_counter += 1

        payload = {
            "AIF": {"nodes": nodes, "edges": edges},
            "metadata": {
                "formalism": "Dung Abstract Argumentation Framework (1995) serialized as xAIF",
                "semantics": {
                    "groundedExtension": grounded,
                    "groundedLabeling": labeling,
                    "preferredExtensions": preferred,
                    "stableExtensions": stable,
                    "stableClusterHypotheses": stable_clusters,
                },
            },
        }
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return out_path

    def export_gephi_gexf(self, out_path: Path) -> Path:
        """Export the Dung AF (arguments as nodes, attacks as directed edges) to Gephi GEXF."""
        labeling = self.grounded_labeling()
        g = nx.DiGraph()
        for aid, arg in self.arguments.items():
            g.add_node(
                aid,
                label=f"{aid} [{labeling[aid]}]",
                arg_kind=arg.arg_kind,
                ontology_type=arg.ontology_type,
                grounded_label=labeling[aid],
                claim=arg.claim,
                confidence=float(arg.confidence),
            )
        for att in self.attacks:
            if att.attacker_id in g and att.target_id in g:
                g.add_edge(
                    att.attacker_id,
                    att.target_id,
                    attack_type=att.attack_type,
                    rationale=att.rationale,
                )
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        nx.write_gexf(g, out_path)
        return out_path

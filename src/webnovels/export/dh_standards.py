"""Standard Digital Humanities (DH) ontology, corpus, and visualization exporters.

Aligns the research warehouse with canonical DH / Linked Open Data standards:
1. LRMoo (IFLA) & CIDOC-CRM (ISO 21127) JSON-LD:
   - Separates `lrmoo:F1_Work` (original-language webnovel, anchored on original_publication_date)
     from `lrmoo:F2_Expression` (English translation / Wuxiaworld expression).
2. SKOS (W3C Simple Knowledge Organization System) JSON-LD:
   - Encodes canonical TV Tropes and emergent webnovel tropes with `skos:prefLabel`,
     `skos:altLabel` (translation lexical drift variants), `skos:definition`, and `skos:broader`.
3. W3C Web Annotation Data Model (`oa:Annotation`) JSON-LD:
   - Encodes privacy-stripped paratextual lineage links (`oa:linking`) without commenter PII.
4. Gephi (`GEXF` with dynamic temporal attributes + `GraphML`) & Stanford `Palladio` CSVs:
   - Ready to open directly in Gephi, Cytoscape, R/igraph, or Palladio.
5. TEI P5 XML:
   - Exports full-text chapters with `<div type="chapter">` and `<term>`/`<rs>` mechanic markup.
"""

from __future__ import annotations

import csv
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import networkx as nx

from webnovels.db.schema import Warehouse, slugify_id


def export_lrmoo_jsonld(warehouse: Warehouse, out_path: Path) -> Path:
    """Export novels as Linked Open Data using LRMoo (F1_Work / F2_Expression) & CIDOC-CRM."""
    novels = warehouse.list_novels()
    graph_nodes: list[dict[str, Any]] = []

    for n in novels:
        nid = n["novel_id"]
        work_uri = f"urn:webnovels:work:{nid}"
        expr_uri = f"urn:webnovels:expression:{nid}:en"

        work_node: dict[str, Any] = {
            "@id": work_uri,
            "@type": "lrmoo:F1_Work",
            "rdfs:label": n["canonical_title"],
            "skos:altLabel": n.get("aliases") or [],
            "dcterms:creator": n.get("author") or "Unknown",
            "dcterms:language": n.get("original_language") or "und",
            "dcterms:created": str(n["original_publication_date"]) if n.get("original_publication_date") else None,
            "dcterms:subject": n.get("tags") or [],
            "lrmoo:R3_is_realised_in": {"@id": expr_uri},
        }
        expr_node: dict[str, Any] = {
            "@id": expr_uri,
            "@type": "lrmoo:F2_Expression",
            "rdfs:label": f"{n['canonical_title']} (English Expression)",
            "dcterms:language": "en",
            "dcterms:issued": str(n["translation_date"]) if n.get("translation_date") else None,
            "dcterms:source": n.get("source"),
            "schema:url": n.get("url"),
            "schema:wordCount": n.get("word_count"),
            "lrmoo:R3i_realises": {"@id": work_uri},
        }
        graph_nodes.append({k: v for k, v in work_node.items() if v is not None})
        graph_nodes.append({k: v for k, v in expr_node.items() if v is not None})

    doc = {
        "@context": {
            "lrmoo": "http://iflastandards.info/ns/lrm/lrmoo/",
            "crm": "http://www.cidoc-crm.org/cidoc-crm/",
            "dcterms": "http://purl.org/dc/terms/",
            "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
            "skos": "http://www.w3.org/2004/02/skos/core#",
            "schema": "https://schema.org/",
        },
        "@graph": graph_nodes,
    }
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_path


def export_skos_tropes_jsonld(warehouse: Warehouse, out_path: Path) -> Path:
    """Export canonical TV Tropes and emergent webnovel tropes as a W3C SKOS ConceptScheme."""
    tropes = warehouse.list_tropes()
    scheme_uri = "urn:webnovels:scheme:tropes"
    graph_nodes: list[dict[str, Any]] = [
        {
            "@id": scheme_uri,
            "@type": "skos:ConceptScheme",
            "dcterms:title": "Webnovel World-Mechanics & Emergent Tropes Taxonomy (TV Tropes Blueprint)",
        }
    ]
    for t in tropes:
        graph_nodes.append(
            {
                "@id": f"urn:webnovels:trope:{t['trope_id']}",
                "@type": ["skos:Concept", "crm:E55_Type"],
                "skos:inScheme": {"@id": scheme_uri},
                "skos:prefLabel": t["canonical_name"],
                "skos:altLabel": t.get("diagnostic_cues") or [],
                "skos:scopeNote": t["laconic"],
                "skos:definition": t["definition"],
                "skos:broader": [f"urn:tvtropes:main:{slugify_id(p)}" for p in (t.get("parent_tropes") or [])],
                "dcterms:source": t["source"],
            }
        )

    doc = {
        "@context": {
            "skos": "http://www.w3.org/2004/02/skos/core#",
            "crm": "http://www.cidoc-crm.org/cidoc-crm/",
            "dcterms": "http://purl.org/dc/terms/",
        },
        "@graph": graph_nodes,
    }
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_path


def export_web_annotations_jsonld(warehouse: Warehouse, out_path: Path) -> Path:
    """Export AoIR 3.0 privacy-stripped lineage edges as W3C Web Annotations (`oa:Annotation`)."""
    edges = warehouse.list_lineage_edges()
    annotations = []
    for e in edges:
        annotations.append(
            {
                "@id": f"urn:webnovels:annotation:{e['edge_id']}",
                "@type": "Annotation",
                "motivation": "linking",
                "body": {
                    "type": "TextualBody",
                    "value": e.get("evidence_summary") or f"{e['relation_type']} link",
                    "purpose": "classifying",
                    "relationType": e["relation_type"],
                    "evidenceType": e["evidence_type"],
                    "confidence": e["confidence"],
                },
                "target": [
                    f"urn:webnovels:work:{e['source_novel_id']}",
                    f"urn:webnovels:work:{e['target_novel_id']}",
                ],
            }
        )
    doc = {
        "@context": "http://www.w3.org/ns/anno.jsonld",
        "type": "AnnotationCollection",
        "total": len(annotations),
        "items": annotations,
    }
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_path


def export_gephi_gexf_and_graphml(warehouse: Warehouse, out_dir: Path) -> tuple[Path, Path]:
    """Export the temporally-oriented lineage graph to Gephi GEXF and GraphML."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    novels = {n["novel_id"]: n for n in warehouse.list_novels()}
    clusters = warehouse.list_clusters()
    novel_to_cluster = {}
    for c in clusters:
        for nid in c.get("member_novel_ids") or []:
            novel_to_cluster[nid] = c["cluster_id"]

    g = nx.DiGraph()
    for nid, n in novels.items():
        pub = n.get("original_publication_date")
        g.add_node(
            nid,
            label=n["canonical_title"],
            author=str(n.get("author") or "Unknown"),
            original_language=str(n.get("original_language") or "und"),
            original_year=int(pub.year) if pub else 0,
            word_count=int(n.get("word_count") or 0),
            popularity_rank=int(n.get("popularity_rank") or 0),
            cluster_id=str(novel_to_cluster.get(nid, "control_or_unassigned")),
        )

    for e in warehouse.list_lineage_edges():
        u, v = e["source_novel_id"], e["target_novel_id"]
        if u in g and v in g:
            g.add_edge(
                u,
                v,
                weight=float(e["confidence"]),
                evidence_type=str(e["evidence_type"]),
                relation_type=str(e["relation_type"]),
                shared_element=str(e.get("shared_element") or ""),
            )

    gexf_path = out_dir / "lineage_network.gexf"
    graphml_path = out_dir / "lineage_network.graphml"
    nx.write_gexf(g, gexf_path)
    nx.write_graphml(g, graphml_path)
    return gexf_path, graphml_path


def export_palladio_csv(warehouse: Warehouse, out_dir: Path) -> tuple[Path, Path]:
    """Export nodes.csv and edges.csv ready for Stanford DH's Palladio visualization tool."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    nodes_path = out_dir / "palladio_nodes.csv"
    edges_path = out_dir / "palladio_edges.csv"

    novels = warehouse.list_novels()
    with nodes_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "title", "author", "original_language", "original_publication_date", "word_count", "source"])
        for n in novels:
            w.writerow(
                [
                    n["novel_id"],
                    n["canonical_title"],
                    n.get("author") or "",
                    n.get("original_language") or "",
                    str(n.get("original_publication_date") or ""),
                    n.get("word_count") or 0,
                    n.get("source") or "",
                ]
            )

    edges = warehouse.list_lineage_edges()
    with edges_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["source", "target", "evidence_type", "relation_type", "confidence", "shared_element"])
        for e in edges:
            w.writerow(
                [
                    e["source_novel_id"],
                    e["target_novel_id"],
                    e["evidence_type"],
                    e["relation_type"],
                    e["confidence"],
                    e.get("shared_element") or "",
                ]
            )
    return nodes_path, edges_path


def export_tei_xml(
    warehouse: Warehouse,
    novel_id: str,
    out_path: Path,
    mechanic_cues: dict[str, list[str]] | None = None,
) -> Path:
    """Export a novel's full text as TEI P5 XML with optional `<term>` mechanic markup."""
    novels = {n["novel_id"]: n for n in warehouse.list_novels()}
    meta = novels.get(novel_id, {"canonical_title": novel_id, "author": "Unknown"})
    chapters = warehouse.iter_chapters(novel_id)

    tei_ns = "http://www.tei-c.org/ns/1.0"
    ET.register_namespace("", tei_ns)
    root = ET.Element(f"{{{tei_ns}}}TEI")

    header = ET.SubElement(root, f"{{{tei_ns}}}teiHeader")
    file_desc = ET.SubElement(header, f"{{{tei_ns}}}fileDesc")
    title_stmt = ET.SubElement(file_desc, f"{{{tei_ns}}}titleStmt")
    ET.SubElement(title_stmt, f"{{{tei_ns}}}title").text = str(meta.get("canonical_title") or novel_id)
    ET.SubElement(title_stmt, f"{{{tei_ns}}}author").text = str(meta.get("author") or "Unknown")

    pub_stmt = ET.SubElement(file_desc, f"{{{tei_ns}}}publicationStmt")
    ET.SubElement(pub_stmt, f"{{{tei_ns}}}p").text = (
        f"Original publication date: {meta.get('original_publication_date') or 'unknown'}; "
        f"Source: {meta.get('source') or 'unknown'}."
    )
    source_desc = ET.SubElement(file_desc, f"{{{tei_ns}}}sourceDesc")
    ET.SubElement(source_desc, f"{{{tei_ns}}}p").text = "Exported from webnovels-research DuckDB warehouse."

    text_el = ET.SubElement(root, f"{{{tei_ns}}}text")
    body_el = ET.SubElement(text_el, f"{{{tei_ns}}}body")

    # Build simple cue pattern for inline <term> annotation if cues provided
    cue_to_id: dict[str, str] = {}
    if mechanic_cues:
        for tid, cues in mechanic_cues.items():
            for c in cues:
                if c.strip():
                    cue_to_id[c.lower()] = tid
    cue_pattern = (
        re.compile(r"\b(" + "|".join(re.escape(k) for k in sorted(cue_to_id, key=len, reverse=True)) + r")\b", re.IGNORECASE)
        if cue_to_id
        else None
    )

    for ch in chapters:
        div = ET.SubElement(
            body_el,
            f"{{{tei_ns}}}div",
            {"type": "chapter", "n": str(ch["chapter_number"])},
        )
        ET.SubElement(div, f"{{{tei_ns}}}head").text = str(ch.get("title") or f"Chapter {ch['chapter_number']}")
        for para in [p.strip() for p in (ch.get("text") or "").split("\n\n") if p.strip()]:
            p_el = ET.SubElement(div, f"{{{tei_ns}}}p")
            if not cue_pattern:
                p_el.text = para
            else:
                _populate_tei_paragraph_with_terms(p_el, para, cue_pattern, cue_to_id, tei_ns)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(out_path, encoding="utf-8", xml_declaration=True)
    return out_path


def _populate_tei_paragraph_with_terms(
    p_el: ET.Element,
    text: str,
    pattern: re.Pattern[str],
    cue_to_id: dict[str, str],
    tei_ns: str,
) -> None:
    last_idx = 0
    last_child: ET.Element | None = None
    for m in pattern.finditer(text):
        prefix = text[last_idx : m.start()]
        if last_child is None:
            p_el.text = (p_el.text or "") + prefix
        else:
            last_child.tail = (last_child.tail or "") + prefix
        tid = cue_to_id.get(m.group(0).lower(), "mechanic")
        term_el = ET.SubElement(p_el, f"{{{tei_ns}}}term", {"type": "world-mechanic", "ref": f"#{tid}"})
        term_el.text = m.group(0)
        last_child = term_el
        last_idx = m.end()
    remainder = text[last_idx:]
    if last_child is None:
        p_el.text = (p_el.text or "") + remainder
    else:
        last_child.tail = (last_child.tail or "") + remainder


def export_all_dh_standards(warehouse: Warehouse, out_dir: Path) -> dict[str, str]:
    """Run all standard DH exports (LRMoo, SKOS, Web Annotation, Gephi GEXF/GraphML, Palladio CSV, TEI XML)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    lrmoo = export_lrmoo_jsonld(warehouse, out_dir / "works_lrmoo.jsonld")
    skos = export_skos_tropes_jsonld(warehouse, out_dir / "tropes_skos.jsonld")
    anno = export_web_annotations_jsonld(warehouse, out_dir / "lineage_web_annotations.jsonld")
    gexf, graphml = export_gephi_gexf_and_graphml(warehouse, out_dir)
    p_nodes, p_edges = export_palladio_csv(warehouse, out_dir)

    # Export TEI P5 XML for every novel that has full-text chapters
    tei_dir = out_dir / "tei"
    tei_dir.mkdir(parents=True, exist_ok=True)
    tropes = warehouse.list_tropes()
    cues_map = {t["trope_id"]: t.get("diagnostic_cues") or [] for t in tropes}
    tei_count = 0
    for n in warehouse.list_novels():
        if warehouse.iter_chapters(n["novel_id"]):
            export_tei_xml(warehouse, n["novel_id"], tei_dir / f"{slugify_id(n['novel_id'])}.tei.xml", cues_map)
            tei_count += 1

    return {
        "lrmoo_jsonld": str(lrmoo),
        "skos_tropes_jsonld": str(skos),
        "web_annotations_jsonld": str(anno),
        "gephi_gexf": str(gexf),
        "gephi_graphml": str(graphml),
        "palladio_nodes_csv": str(p_nodes),
        "palladio_edges_csv": str(p_edges),
        "tei_xml_files": f"{tei_count} files in {tei_dir}",
    }

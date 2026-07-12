"""M4 — 知识图谱构建器：节点生成 + CO_OCCURS_IN 边生成 + 全局合并

导出函数：
    build_kg(pages, annotated_docs, source_doc_id) → (nodes, edges)
    extractions_to_records(pages, annotated_docs, doc_id) → records[]
    merge_with_global(new_nodes, new_edges, existing_nodes, existing_edges) → (merged_nodes, merged_edges)
"""

from __future__ import annotations

from typing import Any, Optional


# ─── Type prefix mapping ─────────────────────────────────────────────────────

TYPE_PREFIX: dict[str, str] = {
    "TECHNOLOGY": "tech",
    "ORGANIZATION": "org",
    "PERSON": "pers",
    "LOCATION": "loc",
    "CONCEPT": "conc",
}


# ─── Public: build_kg ────────────────────────────────────────────────────────

def build_kg(
    pages: list[Any],
    annotated_docs: list[Any],
    source_doc_id: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """从 PageText 和 AnnotatedDocument 构建去重后的 KG 节点和边。

    Args:
        pages: TextAssembler.PageText 列表（按页码排序）
        annotated_docs: EntityExtractor.AnnotatedDocument 列表（与 pages 一一对应）
        source_doc_id: 来源文档 ID

    Returns:
        (nodes, edges):
            nodes: [{id, name, type, source_doc, char_start, char_end, confidence, page}]
            edges: [{source, target, relation, doc_id, page}]
    """
    # 1. 从 annotated_docs 中提取所有通过 alignment 过滤的实体
    raw_entities = _collect_entities(annotated_docs, source_doc_id)

    # 2. 按 (name.lower(), type) 去重，生成节点
    nodes = _make_nodes(raw_entities)

    # 3. 按 page 分组，生成 CO_OCCURS_IN 边
    edges = _make_edges(raw_entities, nodes)

    return nodes, edges


# ─── Public: extractions_to_records ──────────────────────────────────────────

def extractions_to_records(
    pages: list[Any],
    annotated_docs: list[Any],
    doc_id: str,
) -> list[dict[str, Any]]:
    """生成 extractions.json 所需的原始提取记录（alignment 过滤后的）。

    记录字段: {text, type, char_start, char_end, alignment, page, doc_id}

    Args:
        pages: PageText 列表
        annotated_docs: AnnotatedDocument 列表
        doc_id: 文档 ID

    Returns:
        提取记录字典列表
    """
    records: list[dict[str, Any]] = []
    for doc in annotated_docs:
        page_num = getattr(doc, "page_num", 0)
        for ext in doc.extractions:
            records.append({
                "text": ext.extraction_text,
                "type": ext.extraction_class,
                "char_start": ext.char_interval.start if ext.char_interval else None,
                "char_end": ext.char_interval.end if ext.char_interval else None,
                "alignment": ext.alignment_status.value,
                "page": page_num,
                "doc_id": doc_id,
            })
    return records


# ─── Public: merge_with_global ───────────────────────────────────────────────

def merge_with_global(
    new_nodes: list[dict[str, Any]],
    new_edges: list[dict[str, Any]],
    existing_nodes: list[dict[str, Any]],
    existing_edges: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """将新构建的节点边与全局 KG 合并（去重）。

    节点去重: 按 ``(name, type)`` 为主键（大小写不敏感）
    边去重:   按 ``(source, target, relation)`` 无向三元组

    Returns:
        (merged_nodes, merged_edges)
    """
    # ── Nodes ──────────────────────────────────────────────────────────
    seen_name_type: set[tuple[str, str]] = set()
    merged_nodes: list[dict[str, Any]] = []

    for n in existing_nodes + new_nodes:
        nkey = (n.get("name", ""), n.get("type", ""))
        if nkey in seen_name_type:
            continue
        seen_name_type.add(nkey)
        merged_nodes.append(n)

    # ── Edges ──────────────────────────────────────────────────────────
    seen_edge: set[tuple[str, str, str]] = set()
    merged_edges: list[dict[str, Any]] = []

    for e in existing_edges + new_edges:
        src, tgt, rel = e.get("source", ""), e.get("target", ""), e.get("relation", "")
        # Undirected dedup: sort source/target
        ekey = (min(src, tgt), max(src, tgt), rel)
        if ekey not in seen_edge:
            seen_edge.add(ekey)
            merged_edges.append(e)

    return merged_nodes, merged_edges


# ─── Internal helpers ────────────────────────────────────────────────────────

def _collect_entities(
    annotated_docs: list[Any],
    source_doc_id: str,
) -> list[dict[str, Any]]:
    """Flatten AnnotatedDocument extractions into raw_entity dicts.

    Alignment status is preserved as ``confidence`` field (string).
    """
    raw: list[dict[str, Any]] = []
    for doc in annotated_docs:
        page_num = getattr(doc, "page_num", 0)
        for ext in doc.extractions:
            raw.append({
                "name": ext.extraction_text,
                "type": ext.extraction_class,
                "page": page_num,
                "char_start": ext.char_interval.start if ext.char_interval else None,
                "char_end": ext.char_interval.end if ext.char_interval else None,
                "alignment_status": ext.alignment_status.value,
                "source_doc": source_doc_id,
            })
    return raw


def _make_nodes(
    raw_entities: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """从 raw_entities 构建去重后的节点列表。

    去重键: ``(name.lower(), type)`` — 首次出现保留。
    节点 ID: ``{type_prefix}_{name_slug}_{node_idx}``
    """
    seen: dict[tuple[str, str], dict[str, Any]] = {}
    # Per-(type_prefix, name_slug) counter for unique IDs
    slug_counters: dict[str, int] = {}

    for ent in raw_entities:
        key = (ent["name"].lower(), ent["type"])

        if key not in seen:
            type_prefix = TYPE_PREFIX.get(ent["type"], "conc")
            name_slug = ent["name"].lower().replace(" ", "")[:12]
            slug_key = f"{type_prefix}_{name_slug}"
            idx = slug_counters.get(slug_key, 0)
            slug_counters[slug_key] = idx + 1

            node_id = f"{type_prefix}_{name_slug}_{idx}"

            seen[key] = {
                "id": node_id,
                "name": ent["name"],
                "type": ent["type"],
                "source_doc": ent.get("source_doc", ""),
                "char_start": ent.get("char_start"),
                "char_end": ent.get("char_end"),
                "confidence": ent.get("alignment_status", "match_exact"),
                "page": ent.get("page", 0),
            }
        else:
            # Update source_doc if new doc contributes
            existing = seen[key]
            existing_doc = existing.get("source_doc", "")
            new_doc = ent.get("source_doc", "")
            if new_doc and new_doc not in existing_doc:
                existing["source_doc"] = f"{existing_doc},{new_doc}" if existing_doc else new_doc

    return list(seen.values())


def _make_edges(
    raw_entities: list[dict[str, Any]],
    nodes: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """从 raw_entities 生成 CO_OCCURS_IN 边。

    对同一 (doc_id, page) 的所有实体枚举两两组合 (O(N²))，
    生成无向边，去重键: ``(min(source), max(source), doc_id, page)``。
    """
    # Build lookup: entity_name → node_id (prefer exact match, then case-insensitive)
    name_to_id: dict[str, str] = {}
    for n in nodes:
        name_to_id[n["name"]] = n["id"]
        name_to_id[n["name"].lower()] = n["id"]

    def _resolve(name: str) -> str | None:
        return name_to_id.get(name) or name_to_id.get(name.lower())

    # Group raw entities by (doc_id, page)
    page_groups: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for ent in raw_entities:
        key = (ent.get("source_doc", ""), ent.get("page", 0))
        page_groups.setdefault(key, []).append(ent)

    seen_edges: set[tuple[str, str, str, int]] = set()
    edges: list[dict[str, Any]] = []

    for (doc_id, page), group in page_groups.items():
        # Get node IDs for all entities on this page
        page_node_ids: list[str] = []
        for ent in group:
            nid = _resolve(ent["name"])
            if nid:
                page_node_ids.append(nid)

        # Dedup node IDs within the page (same entity may appear multiple times)
        unique_ids = list(dict.fromkeys(page_node_ids))  # preserve order, dedup

        # O(N²): all pairs
        for i in range(len(unique_ids)):
            for j in range(i + 1, len(unique_ids)):
                n1, n2 = unique_ids[i], unique_ids[j]
                # Undirected dedup key: sorted source/target + doc_id + page
                edge_key = (min(n1, n2), max(n1, n2), doc_id, page)
                if edge_key not in seen_edges:
                    seen_edges.add(edge_key)
                    edges.append({
                        "source": n1,
                        "target": n2,
                        "relation": "CO_OCCURS_IN",
                        "doc_id": doc_id,
                        "page": page,
                    })

    return edges

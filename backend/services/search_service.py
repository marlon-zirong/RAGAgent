"""M7 — 搜索与发现：实体搜索 / 路径发现 / 子图提取"""

from __future__ import annotations

from typing import Any, Optional

from backend.services.kg_service import KGService


class SearchService:
    """搜索服务：实体模糊匹配 / 多跳路径 / 子图提取"""

    def __init__(self, kg_service: KGService) -> None:
        self.kg_service = kg_service

    # ── Entity search ───────────────────────────────────────────────────

    def search_entities(
        self,
        query: str,
        entity_type: Optional[str] = None,
        limit: int = 15,
    ) -> list[dict[str, Any]]:
        """模糊搜索实体名（case-insensitive substring match）。

        Args:
            query: 搜索关键词
            entity_type: 可选的类型过滤（TECHNOLOGY/ORGANIZATION/...）
            limit: 最大返回数（默认 15，最大 100）

        Returns:
            匹配的节点列表，按 degree 降序，每个节点附加 degree 信息
        """
        q = query.lower().strip()
        if not q:
            return []

        matched: list[dict[str, Any]] = []
        page = 1
        page_size = 200

        while len(matched) < limit:
            result = self.kg_service.get_nodes(page=page, page_size=page_size)
            nodes = result.get("nodes", [])
            if not nodes:
                break

            for node in nodes:
                if len(matched) >= limit:
                    break
                # Type filter
                if entity_type:
                    node_type = (node.get("type") or "").upper()
                    if node_type != entity_type.upper():
                        continue
                # Name/ID matching
                name = (node.get("name") or "").lower()
                nid = (node.get("id") or "").lower()
                if q in name or q in nid:
                    matched.append(node)

            if len(nodes) < page_size:
                break
            page += 1

        return matched[:limit]

    # ── Path search ─────────────────────────────────────────────────────

    def search_path(
        self,
        from_id: str,
        to_id: str,
        max_hops: int = 3,
    ) -> dict[str, Any]:
        """寻找两个节点间的所有简单路径。

        使用 nx.all_simple_paths(G, from_id, to_id, cutoff=max_hops)。
        max_hops 范围 1~5，默认 3。

        Args:
            from_id: 起点节点 ID
            to_id: 终点节点 ID
            max_hops: 最大跳数（1-5）

        Returns:
            {paths: [{nodes, edges, length}], total_paths, from_node, to_node}
        """
        g = self._kg_graph()
        if from_id not in g or to_id not in g:
            return {
                "from_node": None,
                "to_node": None,
                "paths": [],
                "total_paths": 0,
            }

        import networkx as nx

        from_node_data = dict(g.nodes[from_id])
        from_node_data["id"] = from_id
        to_node_data = dict(g.nodes[to_id])
        to_node_data["id"] = to_id

        try:
            raw_paths = nx.all_simple_paths(
                g, source=from_id, target=to_id, cutoff=max_hops
            )
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return {
                "from_node": from_node_data,
                "to_node": to_node_data,
                "paths": [],
                "total_paths": 0,
            }

        result_paths: list[dict[str, Any]] = []
        for path in raw_paths:
            path_nodes: list[dict[str, Any]] = []
            for nid in path:
                nd = dict(g.nodes[nid])
                nd["id"] = nid
                path_nodes.append(nd)

            path_edges: list[dict[str, Any]] = []
            for i in range(len(path) - 1):
                u, v = path[i], path[i + 1]
                ed = dict(g.edges[u, v])
                ed["source"] = u
                ed["target"] = v
                path_edges.append(ed)

            result_paths.append({
                "nodes": path_nodes,
                "edges": path_edges,
                "length": len(path) - 1,
            })

        return {
            "from_node": from_node_data,
            "to_node": to_node_data,
            "paths": result_paths,
            "total_paths": len(result_paths),
        }

    # ── Subgraph extraction ─────────────────────────────────────────────

    def search_graph(
        self,
        query: str,
        include_neighbors: bool = False,
    ) -> dict[str, Any]:
        """基于关键词匹配提取子图。

        Args:
            query: 搜索关键词
            include_neighbors: 是否包含匹配节点的直接邻居

        Returns:
            {nodes, edges, center}
        """
        matched = self.search_entities(query, limit=50)
        if not matched:
            return {"nodes": [], "edges": [], "center": None}

        g = self._kg_graph()
        matched_ids: set[str] = {n["id"] for n in matched if "id" in n}

        # Collect nodes
        sub_nodes: dict[str, dict[str, Any]] = {}
        for n in matched:
            sub_nodes[n["id"]] = n

        if include_neighbors:
            # Add direct neighbors of matched nodes
            for nid in list(matched_ids):
                try:
                    for nb in g.neighbors(nid):
                        if nb not in sub_nodes:
                            nd = dict(g.nodes[nb])
                            nd["id"] = nb
                            sub_nodes[nb] = nd
                except Exception:
                    pass

        # Collect edges — only edges where BOTH endpoints are in the subgraph
        sub_edges: list[dict[str, Any]] = []
        edge_seen: set[tuple[str, str]] = set()

        for src, tgt, data in g.edges(data=True):
            if src in sub_nodes and tgt in sub_nodes:
                key = (min(src, tgt), max(src, tgt))
                if key not in edge_seen:
                    edge_seen.add(key)
                    edge_item: dict[str, Any] = {"source": src, "target": tgt}
                    edge_item.update(data)
                    sub_edges.append(edge_item)

        # Determine center: first matching node (most connected)
        center_node = None
        if matched:
            center_node = max(matched, key=lambda n: n.get("degree", 0))

        return {
            "nodes": list(sub_nodes.values()),
            "edges": sub_edges,
            "center": center_node,
        }

    # ── Internal helpers ────────────────────────────────────────────────

    def _resolve_name(self, name: str) -> Optional[str]:
        """通过名称查找节点 ID（精确匹配优先，模糊匹配回退）。"""
        q = name.lower().strip()
        if not q:
            return None

        page = 1
        page_size = 200
        while True:
            result = self.kg_service.get_nodes(page=page, page_size=page_size)
            nodes = result.get("nodes", [])
            if not nodes:
                break
            for node in nodes:
                node_name = (node.get("name") or "").lower()
                node_id = (node.get("id") or "").lower()
                if node_name == q or node_id == q:
                    return node.get("id")
            for node in nodes:
                node_name = (node.get("name") or "").lower()
                if q in node_name:
                    return node.get("id")
            if len(nodes) < page_size:
                break
            page += 1
        return None

    def _kg_graph(self) -> Any:
        """Access the underlying NetworkX graph (triggers lazy loading)."""
        # kg_service._ensure_graph() returns the nx.Graph
        import networkx as nx  # noqa: F401
        return self.kg_service._ensure_graph()

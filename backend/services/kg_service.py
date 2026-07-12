"""M5 — 知识图谱查询服务：NetworkX 图算法 + 多维过滤 + 分页"""

from __future__ import annotations

from typing import Any, Optional

from backend.storage.file_store import FileStore


class KGService:
    """知识图谱查询服务

    通过懒加载的 NetworkX Graph 提供：
        - 节点/边多维过滤查询
        - 图算法（度/中心性/路径/密度/N-hop 邻居）
        - 分页与导出
    """

    def __init__(self, file_store: FileStore) -> None:
        self.file_store = file_store
        self._graph: Any = None  # networkx.Graph

    # ── Lazy graph loading ──────────────────────────────────────────────

    def _ensure_graph(self) -> Any:
        """懒加载 NetworkX Graph 实例。"""
        if self._graph is not None:
            return self._graph

        import networkx as nx

        g: Any = nx.Graph()

        for node in self.file_store.load_kg_nodes():
            nid = node.get("id", "")
            if nid:
                attrs = {k: v for k, v in node.items() if k != "id"}
                g.add_node(nid, **attrs)

        for edge in self.file_store.load_kg_edges():
            src = edge.get("source", "")
            tgt = edge.get("target", "")
            if src and tgt:
                attrs = {k: v for k, v in edge.items() if k not in ("source", "target")}
                g.add_edge(src, tgt, **attrs)

        self._graph = g
        return g

    def invalidate_cache(self) -> None:
        """强制下次查询重新加载图（当 KG 文件变更时调用）。"""
        self._graph = None

    # ── Nodes ───────────────────────────────────────────────────────────

    def get_node(self, node_id: str) -> Optional[dict[str, Any]]:
        """获取单个节点详情，包含计算字段：
            - degree: 节点度数
            - degree_centrality: 度中心性
            - neighbor_count: 邻居数
        """
        g = self._ensure_graph()
        if node_id not in g:
            return None

        attrs = dict(g.nodes[node_id])
        attrs["id"] = node_id
        attrs["degree"] = g.degree(node_id)
        attrs["neighbor_count"] = len(list(g.neighbors(node_id)))
        try:
            attrs["degree_centrality"] = round(nx.degree_centrality(g).get(node_id, 0), 4)
        except Exception:
            attrs["degree_centrality"] = 0.0

        return attrs

    def get_nodes(
        self,
        page: int = 1,
        page_size: int = 20,
        type_filter: Optional[str] = None,
        doc_id_filter: Optional[str] = None,
        confidence_filter: Optional[str] = None,
    ) -> dict[str, Any]:
        """分页查询节点，支持 type / doc_id / confidence 过滤。

        Returns:
            {total, page, page_size, nodes: [{id, name, type, ... degree, neighbor_count}]}
        """
        g = self._ensure_graph()

        # Collect and filter nodes
        all_nodes: list[dict[str, Any]] = []
        for nid in g.nodes:
            attrs = dict(g.nodes[nid])
            attrs["id"] = nid

            # Apply filters
            if type_filter and attrs.get("type", "") != type_filter:
                continue
            if doc_id_filter:
                sd = attrs.get("source_doc", "")
                if doc_id_filter not in sd.split(","):
                    continue
            if confidence_filter and attrs.get("confidence", "") != confidence_filter:
                continue

            attrs["degree"] = g.degree(nid)
            all_nodes.append(attrs)

        # Sort by degree descending
        all_nodes.sort(key=lambda n: n.get("degree", 0), reverse=True)

        total = len(all_nodes)
        start = (page - 1) * page_size
        end = start + page_size

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "nodes": all_nodes[start:end],
        }

    # ── Edges ───────────────────────────────────────────────────────────

    def get_edges(
        self,
        page: int = 1,
        page_size: int = 20,
        doc_id_filter: Optional[str] = None,
        relation_filter: Optional[str] = None,
    ) -> dict[str, Any]:
        """分页查询边，支持 doc_id / relation 过滤。"""
        g = self._ensure_graph()

        all_edges: list[dict[str, Any]] = []
        for src, tgt, data in g.edges(data=True):
            edge: dict[str, Any] = {"source": src, "target": tgt}
            edge.update(data)

            if doc_id_filter and edge.get("doc_id", "") != doc_id_filter:
                continue
            if relation_filter and edge.get("relation", "") != relation_filter:
                continue

            all_edges.append(edge)

        total = len(all_edges)
        start = (page - 1) * page_size
        end = start + page_size

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "edges": all_edges[start:end],
        }

    # ── Neighbors (N-hop) ───────────────────────────────────────────────

    def get_neighbors(
        self, node_id: str, hops: int = 1
    ) -> Optional[dict[str, Any]]:
        """获取 N-hop 邻居。

        Args:
            node_id: 中心节点 ID
            hops: 跳数 (1-3)

        Returns:
            {node, neighbors: [{id, name, type, distance}], edges}
            如果节点不存在返回 None
        """
        g = self._ensure_graph()
        if node_id not in g:
            return None

        center = dict(g.nodes[node_id])
        center["id"] = node_id

        import networkx as nx

        # BFS-based N-hop neighbor discovery
        distances = nx.single_source_shortest_path_length(g, node_id, cutoff=hops)

        neighbors: list[dict[str, Any]] = []
        neighbor_ids: set[str] = set()
        for nid, dist in distances.items():
            if nid == node_id or dist < 1:
                continue
            ndata = dict(g.nodes[nid])
            ndata["id"] = nid
            ndata["distance"] = dist
            neighbors.append(ndata)
            neighbor_ids.add(nid)

        neighbors.sort(key=lambda n: (n.get("distance", 0), n.get("id", "")))

        # Collect edges between center and neighbors (and among neighbors)
        edge_set: set[tuple[str, str, str]] = set()
        edges_out: list[dict[str, Any]] = []
        all_ids = neighbor_ids | {node_id}

        for src, tgt, data in g.edges(data=True):
            if src in all_ids and tgt in all_ids:
                ekey = (min(src, tgt), max(src, tgt), data.get("relation", ""))
                if ekey not in edge_set:
                    edge_set.add(ekey)
                    edge_item: dict[str, Any] = {"source": src, "target": tgt}
                    edge_item.update(data)
                    edges_out.append(edge_item)

        return {
            "node": center,
            "neighbors": neighbors,
            "edges": edges_out,
        }

    # ── Path finding ────────────────────────────────────────────────────

    def find_path(
        self, source_id: str, target_id: str, max_depth: int = 6
    ) -> list[dict[str, Any]]:
        """寻找两节点间的最短路径。"""
        g = self._ensure_graph()
        if source_id not in g or target_id not in g:
            return []

        import networkx as nx

        try:
            path = nx.shortest_path(g, source=source_id, target=target_id)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return []

        if len(path) - 1 > max_depth:
            return []

        result: list[dict[str, Any]] = []
        for i in range(len(path) - 1):
            u, v = path[i], path[i + 1]
            data = dict(g.edges[u, v])
            result.append({"source": u, "target": v, **data})
        return result

    # ── Stats ───────────────────────────────────────────────────────────

    def get_stats(self) -> dict[str, Any]:
        """KG 全局统计（含节点类型分布、Top 节点、图密度）。"""
        g = self._ensure_graph()

        import networkx as nx

        total_nodes = g.number_of_nodes()
        total_edges = g.number_of_edges()

        # Node type distribution
        node_types: dict[str, int] = {}
        for _, data in g.nodes(data=True):
            t = data.get("type", "UNKNOWN")
            node_types[t] = node_types.get(t, 0) + 1

        # Top nodes by degree
        sorted_nodes = sorted(g.nodes(data=True), key=lambda x: g.degree(x[0]), reverse=True)[:20]
        top_nodes = []
        for nid, data in sorted_nodes:
            top_nodes.append({
                "id": nid,
                "name": data.get("name", nid),
                "type": data.get("type", ""),
                "degree": g.degree(nid),
            })

        # Density
        try:
            density = round(nx.density(g), 6)
        except Exception:
            density = 0.0

        return {
            "total_nodes": total_nodes,
            "total_edges": total_edges,
            "node_types": node_types,
            "top_nodes": top_nodes,
            "density": density,
        }

    # ── Export ──────────────────────────────────────────────────────────

    def export_graph(
        self,
        doc_id_filter: Optional[str] = None,
    ) -> dict[str, Any]:
        """导出 KG，支持按 doc_id 过滤。"""
        g = self._ensure_graph()

        nodes_out: list[dict[str, Any]] = []
        node_ids: set[str] = set()

        for nid, data in g.nodes(data=True):
            if doc_id_filter:
                sd = data.get("source_doc", "")
                if doc_id_filter not in sd.split(","):
                    continue
            node = dict(data)
            node["id"] = nid
            nodes_out.append(node)
            node_ids.add(nid)

        edges_out: list[dict[str, Any]] = []
        for src, tgt, data in g.edges(data=True):
            if doc_id_filter:
                if data.get("doc_id", "") != doc_id_filter:
                    continue
            edge = dict(data)
            edge["source"] = src
            edge["target"] = tgt
            edges_out.append(edge)

        return {"nodes": nodes_out, "edges": edges_out, "total_nodes": len(nodes_out), "total_edges": len(edges_out)}

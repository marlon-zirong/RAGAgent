"""智能体服务 — 文档分析 / 知识库报告 / 实体对比"""

from __future__ import annotations

import json
import os
from typing import Any, Optional

from backend.storage.file_store import FileStore
from backend.services.kg_service import KGService


class AgentService:
    """任务型自主智能体：接受复杂任务，多步执行，输出结构化报告"""

    def __init__(self, file_store: FileStore, kg_service: KGService):
        self.file_store = file_store
        self.kg_service = kg_service

    # ── Public API ───────────────────────────────────────────────────────

    def analyze_document(self, doc_id: str) -> dict[str, Any]:
        """分析单篇文档：主题、关键实体、KG 关联"""
        # 1. Get document info
        idx = self.file_store.read_json("docs_index.json")
        doc = idx.get("documents", {}).get(doc_id)
        if not doc:
            return {"error": f"文档 {doc_id} 不存在"}

        # 2. Get related entities from KG
        kg_nodes = self.file_store.load_kg_nodes()
        doc_entities = [n for n in kg_nodes if n.get("source_doc", "") == doc_id or doc_id in n.get("source_doc", "").split(",")]

        # 3. Build overview
        type_dist: dict[str, int] = {}
        for n in doc_entities:
            t = n.get("type", "UNKNOWN")
            type_dist[t] = type_dist.get(t, 0) + 1

        # 4. Get top connected entities
        kg_edges = self.file_store.load_kg_edges()
        doc_edge_ids = set()
        for e in kg_edges:
            if e.get("doc_id") == doc_id:
                doc_edge_ids.add(e["source"])
                doc_edge_ids.add(e["target"])

        connected_nodes = [n for n in kg_nodes if n["id"] in doc_edge_ids and n["id"] not in {e["id"] for e in doc_entities}]

        # 5. Generate report
        report = self._llm_report("document", {
            "filename": doc.get("filename", "unknown"),
            "format": doc.get("format", ""),
            "size": doc.get("size_bytes", 0),
            "status": doc.get("status", ""),
            "entity_count": len(doc_entities),
            "entity_types": type_dist,
            "top_entities": sorted(doc_entities, key=lambda n: n.get("confidence", "") or "")[:10],
            "connected_docs": list(set(
                n.get("source_doc", "") for n in connected_nodes
                if n.get("source_doc") and n["source_doc"] != doc_id
            ))[:5],
        })

        return {
            "type": "document_analysis",
            "doc_id": doc_id,
            "filename": doc.get("filename", ""),
            "summary": report,
            "entity_count": len(doc_entities),
            "entity_types": type_dist,
            "top_entities": [
                {"name": n.get("name", ""), "type": n.get("type", ""), "confidence": n.get("confidence", "")}
                for n in sorted(doc_entities, key=lambda x: x.get("confidence", "") or "")[:10]
            ],
        }

    def analyze_knowledge_base(self, kb_id: str) -> dict[str, Any]:
        """分析知识库：领域覆盖、实体分布、关联网络"""
        idx = self.file_store.read_json("kb_index.json")
        kb = idx.get("knowledge_bases", {}).get(kb_id)
        if not kb:
            return {"error": f"知识库 {kb_id} 不存在"}

        doc_ids = kb.get("document_ids", [])
        kg_nodes = self.file_store.load_kg_nodes()
        kg_edges = self.file_store.load_kg_edges()

        # Collect all entities from all docs in this KB
        kb_entities: list[dict] = []
        for n in kg_nodes:
            sd = n.get("source_doc", "")
            if any(did in sd for did in doc_ids):
                kb_entities.append(n)

        # Type distribution
        type_dist: dict[str, int] = {}
        for n in kb_entities:
            t = n.get("type", "UNKNOWN")
            type_dist[t] = type_dist.get(t, 0) + 1

        # Top nodes by degree
        g = self.kg_service._ensure_graph()
        top = sorted(kb_entities, key=lambda n: g.degree(n["id"]) if g.has_node(n["id"]) else 0, reverse=True)[:10]

        report = self._llm_report("knowledge_base", {
            "name": kb.get("name", ""),
            "description": kb.get("description", ""),
            "document_count": len(doc_ids),
            "entity_count": len(kb_entities),
            "entity_types": type_dist,
            "top_entities": [{"name": n.get("name", ""), "type": n.get("type", "")} for n in top],
        })

        return {
            "type": "kb_analysis",
            "kb_id": kb_id,
            "kb_name": kb.get("name", ""),
            "summary": report,
            "document_count": len(doc_ids),
            "entity_count": len(kb_entities),
            "entity_types": type_dist,
            "top_entities": [{"name": n.get("name", ""), "type": n.get("type", "")} for n in top],
        }

    def compare_entities(self, entity_a: str, entity_b: str) -> dict[str, Any]:
        """对比两个实体：属性、关系、共现文档"""
        g = self.kg_service._ensure_graph()
        kg_nodes = self.file_store.load_kg_nodes()

        def find_entity(name_or_id: str) -> Optional[dict]:
            for n in kg_nodes:
                if n["id"] == name_or_id or n.get("name", "") == name_or_id:
                    return n
            return None

        ea = find_entity(entity_a)
        eb = find_entity(entity_b)
        if not ea or not eb:
            missing = entity_a if not ea else entity_b
            return {"error": f"实体不存在: {missing}"}

        # Get neighbors
        na = list(g.neighbors(ea["id"])) if g.has_node(ea["id"]) else []
        nb = list(g.neighbors(eb["id"])) if g.has_node(eb["id"]) else []
        common = [n for n in na if n in nb]

        common_data = []
        for nid in common[:10]:
            nd = dict(g.nodes[nid])
            nd["id"] = nid
            common_data.append(nd)

        report = self._llm_report("comparison", {
            "entity_a": {"name": ea.get("name", ""), "type": ea.get("type", ""), "degree": g.degree(ea["id"]) if g.has_node(ea["id"]) else 0},
            "entity_b": {"name": eb.get("name", ""), "type": eb.get("type", ""), "degree": g.degree(eb["id"]) if g.has_node(eb["id"]) else 0},
            "common_neighbors": [{"name": n.get("name", ""), "type": n.get("type", "")} for n in common_data],
            "common_count": len(common),
        })

        return {
            "type": "comparison",
            "entity_a": {"name": ea.get("name", ""), "type": ea.get("type", ""), "degree": g.degree(ea["id"]) if g.has_node(ea["id"]) else 0},
            "entity_b": {"name": eb.get("name", ""), "type": eb.get("type", ""), "degree": g.degree(eb["id"]) if g.has_node(eb["id"]) else 0},
            "summary": report,
            "common_neighbors": [{"name": n.get("name", ""), "type": n.get("type", "")} for n in common_data],
            "common_count": len(common),
        }

    def list_documents(self) -> list[dict]:
        """获取文档列表（供前端选择）"""
        idx = self.file_store.read_json("docs_index.json")
        docs = idx.get("documents", {})
        return [{"doc_id": k, "filename": v.get("filename", ""), "format": v.get("format", "")}
                for k, v in docs.items()]

    def list_knowledge_bases(self) -> list[dict]:
        """获取知识库列表（供前端选择）"""
        idx = self.file_store.read_json("kb_index.json")
        kbs = idx.get("knowledge_bases", {})
        return [{"id": k, "name": v.get("name", ""), "doc_count": len(v.get("document_ids", []))}
                for k, v in kbs.items()]

    # ── LLM Report Generation ───────────────────────────────────────────

    def _llm_report(self, task_type: str, data: dict) -> str:
        """使用 LLM 生成结构化分析报告"""
        try:
            from langchain_openai import ChatOpenAI
            from langchain_core.messages import HumanMessage, SystemMessage

            api_key = os.environ.get("DEEPSEEK_API_KEY", "")
            if not api_key:
                return self._fallback_report(task_type, data)

            llm = ChatOpenAI(
                model=os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
                api_key=api_key,
                base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
                temperature=0.3,
                max_tokens=1024,
            )

            prompts = {
                "document": "你是一个文档分析专家。请分析这份文档的核心内容、关键实体和技术主题。用中文回答，分点列出。",
                "knowledge_base": "你是一个知识库分析专家。请分析这个知识库的领域覆盖、研究方向和核心概念。用中文回答，分点列出。",
                "comparison": "你是一个实体对比专家。请对比这两个实体，分析它们的异同和关系。用中文回答，分点列出。",
            }

            messages = [
                SystemMessage(content=prompts.get(task_type, "请分析以下数据并生成结构化报告。用中文回答。")),
                HumanMessage(content=json.dumps(data, ensure_ascii=False, indent=2)),
            ]
            response = llm.invoke(messages)
            return response.content.strip()

        except Exception as e:
            return self._fallback_report(task_type, data)

    @staticmethod
    def _fallback_report(task_type: str, data: dict) -> str:
        """LLM 不可用时的降级报告"""
        if task_type == "document":
            return (
                f"文档分析报告:\n"
                f"- 文件名: {data.get('filename', '未知')}\n"
                f"- 格式: {data.get('format', '未知')}\n"
                f"- 实体数量: {data.get('entity_count', 0)} 个\n"
                f"- 实体类型分布: {json.dumps(data.get('entity_types', {}), ensure_ascii=False)}"
            )
        elif task_type == "knowledge_base":
            return (
                f"知识库分析报告:\n"
                f"- 名称: {data.get('name', '未知')}\n"
                f"- 文档数量: {data.get('document_count', 0)} 篇\n"
                f"- 实体数量: {data.get('entity_count', 0)} 个\n"
                f"- 实体类型分布: {json.dumps(data.get('entity_types', {}), ensure_ascii=False)}"
            )
        else:
            return (
                f"实体对比报告:\n"
                f"- 实体A: {data.get('entity_a', {}).get('name', '?')} ({data.get('entity_a', {}).get('type', '?')})\n"
                f"- 实体B: {data.get('entity_b', {}).get('name', '?')} ({data.get('entity_b', {}).get('type', '?')})\n"
                f"- 共同邻居数: {data.get('common_count', 0)}"
            )

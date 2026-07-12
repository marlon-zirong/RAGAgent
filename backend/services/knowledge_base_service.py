"""关联知识库服务 — 将文档组合为知识库，用于智能问答关联匹配"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from backend.storage.file_store import FileStore


class KnowledgeBaseService:
    """知识库管理服务：创建 / 查询 / 更新 / 删除 / 文档关联"""

    def __init__(self, file_store: FileStore):
        self.file_store = file_store

    # ── CRUD ────────────────────────────────────────────────────────────

    def create(self, name: str, description: str = "") -> dict[str, Any]:
        """创建知识库"""
        kb_id = uuid.uuid4().hex[:8]
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        kb = {
            "id": kb_id,
            "name": name,
            "description": description,
            "document_ids": [],
            "created_at": now,
            "updated_at": now,
        }
        idx = self._load_index()
        idx["knowledge_bases"][kb_id] = kb
        self._save_index(idx)
        return kb

    def list_all(self) -> list[dict[str, Any]]:
        """列出所有知识库（含文档数量）"""
        idx = self._load_index()
        kbs = list(idx.get("knowledge_bases", {}).values())
        # Enrich with doc count and preview doc names
        docs_idx = self.file_store.read_json("docs_index.json").get("documents", {})
        for kb in kbs:
            doc_ids = kb.get("document_ids", [])
            kb["document_count"] = len(doc_ids)
            kb["documents"] = []
            for did in doc_ids:
                doc = docs_idx.get(did)
                if doc:
                    kb["documents"].append({
                        "doc_id": did,
                        "filename": doc.get("filename", ""),
                        "format": doc.get("format", ""),
                    })
        return kbs

    def get(self, kb_id: str) -> Optional[dict[str, Any]]:
        """获取单个知识库详情"""
        idx = self._load_index()
        kb = idx.get("knowledge_bases", {}).get(kb_id)
        if kb is None:
            return None
        # Enrich with document details
        docs_idx = self.file_store.read_json("docs_index.json").get("documents", {})
        doc_ids = kb.get("document_ids", [])
        kb["document_count"] = len(doc_ids)
        kb["documents"] = []
        for did in doc_ids:
            doc = docs_idx.get(did)
            if doc:
                kb["documents"].append({
                    "doc_id": did,
                    "filename": doc.get("filename", ""),
                    "format": doc.get("format", ""),
                    "status": doc.get("status", ""),
                })
        return kb

    def update(self, kb_id: str, name: Optional[str] = None, description: Optional[str] = None) -> Optional[dict[str, Any]]:
        """更新知识库名称或描述"""
        idx = self._load_index()
        kb = idx.get("knowledge_bases", {}).get(kb_id)
        if kb is None:
            return None
        if name is not None:
            kb["name"] = name
        if description is not None:
            kb["description"] = description
        kb["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._save_index(idx)
        return kb

    def delete(self, kb_id: str) -> bool:
        """删除知识库"""
        idx = self._load_index()
        if kb_id not in idx.get("knowledge_bases", {}):
            return False
        del idx["knowledge_bases"][kb_id]
        self._save_index(idx)
        return True

    # ── Document association ────────────────────────────────────────────

    def add_documents(self, kb_id: str, doc_ids: list[str]) -> Optional[dict[str, Any]]:
        """向知识库添加文档"""
        idx = self._load_index()
        kb = idx.get("knowledge_bases", {}).get(kb_id)
        if kb is None:
            return None
        existing = set(kb.get("document_ids", []))
        for did in doc_ids:
            if did not in existing:
                existing.add(did)
        kb["document_ids"] = list(existing)
        kb["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._save_index(idx)
        return kb

    def remove_document(self, kb_id: str, doc_id: str) -> Optional[dict[str, Any]]:
        """从知识库移除文档"""
        idx = self._load_index()
        kb = idx.get("knowledge_bases", {}).get(kb_id)
        if kb is None:
            return None
        kb["document_ids"] = [d for d in kb.get("document_ids", []) if d != doc_id]
        kb["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._save_index(idx)
        return kb

    # ── Internal ────────────────────────────────────────────────────────

    def _load_index(self) -> dict:
        idx = self.file_store.read_json("kb_index.json")
        if "knowledge_bases" not in idx:
            idx["knowledge_bases"] = {}
        return idx

    def _save_index(self, idx: dict) -> None:
        self.file_store.write_json("kb_index.json", idx)

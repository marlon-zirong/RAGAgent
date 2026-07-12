"""M6 — QA 问答编排服务：单题 / 批量 / 历史 / 环境变量加载"""

from __future__ import annotations

import json
import os
import threading
import uuid
from typing import Any, Optional

from backend.storage.file_store import FileStore
from backend.services.kg_service import KGService

# ─── Environment variable keys ──────────────────────────────────────────────

ENV_API_KEY = "DEEPSEEK_API_KEY"
ENV_BASE_URL = "DEEPSEEK_BASE_URL"
ENV_MODEL = "DEEPSEEK_MODEL"

_DEFAULT_BASE_URL = "https://api.deepseek.com/v1"
_DEFAULT_MODEL = "deepseek-chat"


class QAService:
    """QA 问答编排服务

    职责:
        - 单题问答（调用 QAAgent）
        - 批量问答（后台线程逐题执行，上限 20）
        - 问答历史（JSONL 持久化，分页查询）
    """

    def __init__(self, file_store: FileStore, kg_service: KGService) -> None:
        self.file_store = file_store
        self.kg_service = kg_service
        self._batches: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    # ── Single query ────────────────────────────────────────────────────

    def run_query(
        self,
        question: str,
        history: Optional[list[dict[str, Any]]] = None,
        kb_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """执行单题问答。

        1. 从环境变量读取 DeepSeek 配置
        2. 如果指定 kb_id，加载关联文档 ID 列表
        3. 创建 LLM 实例
        4. 实例化 QAAgent → run_qa(doc_ids=...)
        5. 记录到历史

        Returns:
            {id, question, answer, tool_calls, cited_nodes, duration_seconds, timestamp}
        """
        llm = self._create_llm()

        # Load KB document filters if specified
        doc_ids: Optional[list[str]] = None
        if kb_id:
            try:
                from backend.services.knowledge_base_service import KnowledgeBaseService
                kb_svc = KnowledgeBaseService(self.file_store)
                kb = kb_svc.get(kb_id)
                if kb:
                    doc_ids = kb.get("document_ids", [])
            except Exception:
                pass

        agent = self._create_agent(llm)
        result = agent.run_qa(question=question, history=history, doc_ids=doc_ids)

        # Log to history
        self._append_history(result)

        return result

    # ── Batch queries ───────────────────────────────────────────────────

    def run_batch(self, questions: list[str]) -> str:
        """提交批量问答任务（异步执行）。

        Args:
            questions: 问题字符串列表（上限 20）

        Returns:
            batch_id
        """
        if len(questions) > 20:
            questions = questions[:20]

        batch_id = uuid.uuid4().hex[:12]

        batch_data: dict[str, Any] = {
            "batch_id": batch_id,
            "status": "running",
            "total": len(questions),
            "completed": 0,
            "results": [],
            "error": None,
        }

        with self._lock:
            self._batches[batch_id] = batch_data

        # Launch background thread
        thread = threading.Thread(
            target=self._run_batch_worker,
            args=(batch_id, questions),
            daemon=True,
        )
        thread.start()

        return batch_id

    def get_batch_status(self, batch_id: str) -> Optional[dict[str, Any]]:
        """查询批量任务状态。"""
        with self._lock:
            return self._batches.get(batch_id)

    # ── History ─────────────────────────────────────────────────────────

    def get_history(self, limit: int = 20) -> list[dict[str, Any]]:
        """获取问答历史（默认最近 20 条）。"""
        records = self.file_store.read_jsonl("query_history.jsonl")
        return records[-limit:]

    # ── Internal ────────────────────────────────────────────────────────

    def _create_llm(self) -> Any:
        """创建 DeepSeek LLM 实例。

        Raises ImportError if langchain-openai is not installed.
        """
        try:
            from langchain_openai import ChatOpenAI
        except ImportError:
            raise ImportError(
                "langchain-openai is required for QA. Install: pip install langchain-openai"
            )

        api_key = os.environ.get(ENV_API_KEY, "")
        if not api_key:
            raise ValueError(
                f"{ENV_API_KEY} environment variable not set. "
                "Set it in your .env file or environment."
            )

        base_url = os.environ.get(ENV_BASE_URL, _DEFAULT_BASE_URL)
        model = os.environ.get(ENV_MODEL, _DEFAULT_MODEL)

        return ChatOpenAI(
            model=model,
            api_key=api_key,
            base_url=base_url,
            temperature=0.1,
            max_tokens=4096,
        )

    def _create_agent(self, llm: Any) -> Any:
        """创建 QAAgent 实例。"""
        from backend.pipeline.qa_agent import QAAgent

        return QAAgent(llm=llm, kg_service=self.kg_service)

    def _run_batch_worker(self, batch_id: str, questions: list[str]) -> None:
        """后台批量执行线程：逐题问答。"""
        llm = None
        results: list[dict[str, Any]] = []

        for q in questions:
            try:
                if llm is None:
                    llm = self._create_llm()
                agent = self._create_agent(llm)
                result = agent.run_qa(question=q)
                results.append(result)
            except Exception as e:
                results.append({
                    "id": f"q_{uuid.uuid4().hex[:12]}",
                    "question": q,
                    "answer": f"Error: {e}",
                    "tool_calls": [],
                    "cited_nodes": [],
                    "duration_seconds": 0,
                    "timestamp": _now_iso(),
                })

            with self._lock:
                batch = self._batches.get(batch_id)
                if batch:
                    batch["completed"] = len(results)
                    batch["results"] = results

        # Mark complete
        with self._lock:
            batch = self._batches.get(batch_id)
            if batch:
                batch["status"] = "completed"
                batch["results"] = results

        # Save to disk
        try:
            batches_dir = os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "data", "batches",
            )
            os.makedirs(batches_dir, exist_ok=True)
            with open(os.path.join(batches_dir, f"{batch_id}.json"), "w", encoding="utf-8") as f:
                json.dump(batch, f, ensure_ascii=False, indent=2)
        except Exception:
            pass  # best-effort

        # Log each result to history
        for r in results:
            try:
                self._append_history(r)
            except Exception:
                pass

    def _append_history(self, record: dict[str, Any]) -> None:
        """Append a QA record to the JSONL history file."""
        entry = {
            "id": record.get("id", ""),
            "question": record.get("question", ""),
            "answer": record.get("answer", ""),
            "tool_calls": record.get("tool_calls", []),
            "cited_nodes": record.get("cited_nodes", []),
            "duration_seconds": record.get("duration_seconds", 0),
            "timestamp": record.get("timestamp", _now_iso()),
        }
        self.file_store.append_jsonl("query_history.jsonl", entry)


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

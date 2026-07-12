"""M2 — 索引 Pipeline 编排：Job 生命周期 + 三阶段流水线"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import uuid
from typing import Any, Optional

from backend.storage.file_store import FileStore


# ─── Environment variable keys ──────────────────────────────────────────────

ENV_MINERU_PYTHON = "MINERU_PYTHON"
ENV_MINERU_PIPELINE = "MINERU_PIPELINE"

_DEFAULT_MINERU_PYTHON = "mineru_mvp/.venv/bin/python"
_DEFAULT_MINERU_PIPELINE = "mineru_mvp/pipeline.py"


class IndexingService:
    """索引 Pipeline 编排服务

    管理 Job 生命周期（start → status → cancel），在后台 daemon 线程中
    依次执行 parsing → extracting → indexing 三个阶段。
    """

    def __init__(self, file_store: FileStore, data_dir: str, kg_service: Optional[Any] = None) -> None:
        self.file_store = file_store
        self.data_dir = data_dir
        self.kg_service = kg_service
        self.jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    # ── Public API ──────────────────────────────────────────────────────

    def start_indexing(self, doc_id: str, file_path: str) -> dict[str, Any]:
        """启动一个异步索引 Job。

        创建 Job 目录 → 更新文档状态为 indexing → 启动 daemon 线程。
        立即返回 job 元信息。
        """
        job_id = uuid.uuid4().hex[:12]
        job_dir = os.path.join(self.data_dir, "jobs", job_id)
        os.makedirs(job_dir, exist_ok=True)

        now = _now_iso()
        meta: dict[str, Any] = {
            "job_id": job_id,
            "doc_id": doc_id,
            "file_path": file_path,
            "status": "pending",
            "progress": 0.0,
            "error": None,
            "created_at": now,
            "completed_at": None,
            "stats": None,
        }
        self._write_meta(job_dir, meta)

        with self._lock:
            self.jobs[job_id] = meta

        # Mark document as indexing
        self.file_store.update_doc_status(doc_id, "indexing")

        thread = threading.Thread(
            target=self._run_pipeline,
            args=(job_id, doc_id, file_path),
            daemon=True,
        )
        thread.start()

        return meta

    def get_job_status(self, job_id: str) -> dict[str, Any] | None:
        """查询 Job 当前状态，支持内存缓存 + 磁盘后备。"""
        with self._lock:
            meta = self.jobs.get(job_id)
        if meta is not None:
            return meta
        # Fallback: read from disk
        job_dir = os.path.join(self.data_dir, "jobs", job_id)
        meta_path = os.path.join(job_dir, "meta.json")
        if os.path.isfile(meta_path):
            with open(meta_path, encoding="utf-8") as fh:
                disk_meta = json.load(fh)
            with self._lock:
                self.jobs[job_id] = disk_meta
            return disk_meta
        return None

    def get_job_result(self, job_id: str) -> dict[str, Any] | None:
        """获取完成的 Job 结果（仅 completed 状态返回）。"""
        meta = self.get_job_status(job_id)
        if meta is None or meta.get("status") != "completed":
            return None
        return meta

    def cancel_job(self, job_id: str) -> bool:
        """取消一个 pending / in-progress 的 Job。"""
        with self._lock:
            meta = self.jobs.get(job_id)
            if meta is None:
                return False
            if meta["status"] in ("completed", "failed", "cancelled"):
                return False
            meta["status"] = "cancelled"
            meta["progress"] = 0.0
            self._write_meta(os.path.join(self.data_dir, "jobs", job_id), meta)
        return True

    # ── Pipeline orchestration ──────────────────────────────────────────

    def _run_pipeline(self, job_id: str, doc_id: str, file_path: str) -> None:
        """按顺序执行三阶段流水线。"""
        job_dir = os.path.join(self.data_dir, "jobs", job_id)

        try:
            # ── Stage 1: Parsing（MinerU） ──────────────────────────────
            self._update_meta(job_id, job_dir, "parsing", 0.15)
            mineru_path = self._run_mineru(file_path, job_dir)
            self.file_store.update_doc_status(doc_id, "parsing")

            # ── Stage 2: Extracting（实体提取） ─────────────────────────
            self._update_meta(job_id, job_dir, "extracting", 0.45)
            pages, annotated_docs = self._run_extraction(
                mineru_path or os.path.join(job_dir, "mineru_output"),
                job_dir,
                doc_id,
            )
            self.file_store.update_doc_status(doc_id, "extracting")

            # ── Stage 3: Indexing（KG 构建） ────────────────────────────
            self._update_meta(job_id, job_dir, "indexing", 0.75)
            nodes, edges = self._run_indexing(
                pages, annotated_docs, job_dir, doc_id,
            )

            # ── Complete ────────────────────────────────────────────────
            total_extractions = sum(len(d.extractions) for d in annotated_docs) if annotated_docs else 0
            self._update_meta(
                job_id,
                job_dir,
                "completed",
                1.0,
                stats={
                    "extraction_count": total_extractions,
                    "node_count": len(nodes),
                    "edge_count": len(edges),
                },
                completed_at=_now_iso(),
            )
            self.file_store.update_doc_status(doc_id, "indexed")

        except Exception as exc:
            self._update_meta(
                job_id, job_dir, "failed", 0.0, error=str(exc),
                completed_at=_now_iso(),
            )
            self.file_store.update_doc_status(doc_id, "failed")

    # ── Stage 1: MinerU Parsing ─────────────────────────────────────────

    def _run_mineru(self, file_path: str, job_dir: str) -> str:
        """调用 MinerU 子进程解析文档。

        从环境变量读取 MinerU 的 Python 解释器和 Pipeline 脚本路径。
        subprocess.run() 超时 600 秒。

        Returns:
            MinerU 输出目录路径（包含 minu_output/content_list.json）

        Raises:
            RuntimeError: 子进程超时 / 返回码非 0 / 输出文件未找到
        """
        mineru_python = os.environ.get(ENV_MINERU_PYTHON, _DEFAULT_MINERU_PYTHON)
        mineru_script = os.environ.get(ENV_MINERU_PIPELINE, _DEFAULT_MINERU_PIPELINE)

        # Resolve relative paths relative to project root
        project_root = self._find_project_root()
        python_exe = mineru_python if os.path.isabs(mineru_python) else \
            os.path.join(project_root, mineru_python)
        script_path = mineru_script if os.path.isabs(mineru_script) else \
            os.path.join(project_root, mineru_script)

        # Verify the interpreter exists
        if not os.path.isfile(python_exe):
            # Fall back to system python
            python_exe = "python" if os.name == "nt" else "python3"
        if not os.path.isfile(script_path):
            raise RuntimeError(f"MinerU pipeline script not found: {script_path}")

        # Output goes into job_dir/mineru_output/
        mineru_output_dir = os.path.join(job_dir, "mineru_output")
        os.makedirs(mineru_output_dir, exist_ok=True)

        cmd = [python_exe, script_path, file_path, mineru_output_dir]
        print(f"[Indexing] Running MinerU: {' '.join(cmd)}")

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=600,
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError("MinerU timeout (600s exceeded)")

        # Print logs for debugging
        if result.stdout:
            print(f"[MinerU stdout]\n{result.stdout[:2000]}")
        if result.stderr:
            print(f"[MinerU stderr]\n{result.stderr[:2000]}")

        if result.returncode != 0:
            raise RuntimeError(f"MinerU failed (exit {result.returncode}): {result.stderr[:500]}")

        # Locate the content_list.json
        content_list = self._find_content_list(mineru_output_dir)
        if content_list is None:
            raise RuntimeError("MinerU output not found: content_list.json missing")

        # Copy artifacts to job_dir root for convenient access
        for fn in os.listdir(mineru_output_dir):
            src = os.path.join(mineru_output_dir, fn)
            if os.path.isfile(src):
                shutil.copy2(src, os.path.join(job_dir, fn))

        print(f"[Indexing] MinerU complete → {content_list}")
        return mineru_output_dir

    @staticmethod
    def _find_content_list(directory: str) -> Optional[str]:
        """Recursively search *directory* for a *content_list.json file."""
        for root, _dirs, files in os.walk(directory):
            for fn in files:
                if fn.endswith("_content_list.json"):
                    return os.path.join(root, fn)
        return None

    # ── Stage 2: Entity Extraction ──────────────────────────────────────

    def _run_extraction(
        self, mineru_output_dir: str, job_dir: str, doc_id: str = ""
    ) -> tuple[list[Any], list[Any]]:
        """阶段 2: 从 MinerU 解析结果中提取命名实体。

        流程：
            1. 定位 content_list.json → TextAssembler 解析为 PageText[]
            2. 创建 EntityExtractor（读取 DEEPSEEK_API_KEY 环境变量）
            3. 对每页调用 extract_entities() → AnnotatedDocument
            4. Alignment 过滤（保留 match_exact/match_greater/match_lesser）

        Returns:
            (pages, annotated_docs):
                pages: TextAssembler.PageText 列表
                annotated_docs: EntityExtractor.AnnotatedDocument 列表（与 pages 一一对应）
        """
        # 1. Find content_list
        content_list_path = self._find_content_list(mineru_output_dir)
        if content_list_path is None:
            print("[Indexing] No content_list found, using job_dir fallback")
            content_list_path = self._find_content_list(job_dir)
        if content_list_path is None:
            raise RuntimeError("No content_list.json found for extraction")

        # 2. Parse into PageText objects
        from backend.pipeline.text_assembler import TextAssembler
        assembler = TextAssembler()
        blocks = assembler.load_content_list(content_list_path)
        pages = assembler.assemble_pages(blocks)
        print(f"[Indexing] Assembled {len(pages)} pages from content_list")

        if not pages:
            print("[Indexing] WARNING: no pages extracted")
            return [], []

        # 3. Create EntityExtractor
        from backend.pipeline.entity_extractor import EntityExtractor, extractor_from_env
        try:
            extractor = extractor_from_env()
            model = extractor.create_model()
        except ImportError as e:
            raise RuntimeError(f"Entity extraction model unavailable: {e}")
        except Exception as e:
            raise RuntimeError(f"Failed to initialise entity extractor: {e}")

        # 4. Extract entities page by page
        annotated_docs: list[Any] = []
        for pt in pages:
            try:
                annotated = extractor.extract_entities(pt, model)
            except Exception as e:
                print(f"[Indexing] Extraction failed for page {pt.page_num}: {e}")
                # Return an empty AnnotatedDocument for this page so alignment is preserved
                from backend.pipeline.entity_extractor import AnnotatedDocument
                annotated = AnnotatedDocument(
                    text=getattr(pt, "text", ""),
                    extractions=[],
                    page_num=getattr(pt, "page_num", 0),
                )
            annotated_docs.append(annotated)

        total_entities = sum(len(doc.extractions) for doc in annotated_docs)
        print(f"[Indexing] Extracted {total_entities} entities from {len(pages)} pages")

        return pages, annotated_docs

    @staticmethod
    def _save_extractions(job_dir: str, records: list[dict[str, Any]]) -> None:
        """Save extraction records to disk (JSON + JSONL)."""
        path = os.path.join(job_dir, "extractions.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=2)
        pathl = os.path.join(job_dir, "extractions.jsonl")
        with open(pathl, "w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    def _run_indexing(
        self, pages: list[Any], annotated_docs: list[Any], job_dir: str, doc_id: str = ""
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """阶段 3: KG 索引 — 从 AnnotatedDocument 构建节点和边。

        流程：
            1. kg_builder.build_kg(pages, annotated_docs, doc_id) → nodes, edges
            2. kg_builder.extractions_to_records() → 保存 extractions.json
            3. 保存 nodes/edges 到 job_dir
            4. 合并到全局 KG（merge_with_global + file_store.write_json）

        Returns:
            (nodes, edges) 本 Job 构建的节点和边
        """
        if not annotated_docs:
            print("[Indexing] No annotated docs to index")
            return [], []

        from backend.pipeline.kg_builder import build_kg, extractions_to_records

        # 1. Build KG
        nodes, edges = build_kg(pages, annotated_docs, doc_id)
        print(f"[Indexing] Built {len(nodes)} nodes, {len(edges)} edges")

        # 2. Save extractions records to job dir
        records = extractions_to_records(pages, annotated_docs, doc_id)
        self._save_extractions(job_dir, records)
        print(f"[Indexing] Saved {len(records)} extraction records")

        # 3. Save nodes/edges to job dir
        with open(os.path.join(job_dir, "kg_nodes.json"), "w", encoding="utf-8") as f:
            json.dump(nodes, f, ensure_ascii=False, indent=2)
        with open(os.path.join(job_dir, "kg_edges.json"), "w", encoding="utf-8") as f:
            json.dump(edges, f, ensure_ascii=False, indent=2)

        # 4. Merge into global KG
        try:
            self.file_store.merge_kg(doc_id, nodes, edges)
            if self.kg_service:
                self.kg_service.invalidate_cache()
            print(f"[Indexing] Merged {len(nodes)} nodes + {len(edges)} edges into global KG")
        except Exception as e:
            print(f"[Indexing] WARNING: global KG merge failed: {e}")

        return nodes, edges

    # ── Internal helpers ────────────────────────────────────────────────

    def _update_meta(
        self,
        job_id: str,
        job_dir: str,
        status: str,
        progress: float,
        error: str | None = None,
        stats: dict[str, Any] | None = None,
        completed_at: str | None = None,
    ) -> None:
        with self._lock:
            meta = self.jobs.get(job_id, {})
            meta["status"] = status
            meta["progress"] = progress
            if error is not None:
                meta["error"] = error
            if stats is not None:
                meta["stats"] = stats
            if completed_at is not None:
                meta["completed_at"] = completed_at
            self._write_meta(job_dir, meta)

    @staticmethod
    def _write_meta(job_dir: str, meta: dict[str, Any]) -> None:
        meta_path = os.path.join(job_dir, "meta.json")
        with open(meta_path, "w", encoding="utf-8") as fh:
            json.dump(meta, fh, ensure_ascii=False, indent=2)

    @staticmethod
    def _find_project_root() -> str:
        """Walk up from ``backend/`` to find the project root (where CLAUDE.md lives)."""
        # Start from this file's location
        here = os.path.dirname(os.path.abspath(__file__))  # backend/services/
        # Go up to project root (RAGAgent/)
        for candidate in (here, os.path.dirname(here), os.path.dirname(os.path.dirname(here))):
            if os.path.isfile(os.path.join(candidate, "CLAUDE.md")):
                return candidate
        return os.path.dirname(os.path.dirname(here))  # fallback


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

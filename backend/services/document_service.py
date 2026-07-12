"""M1 — 文档管理服务：上传校验、CRUD、级联删除"""

from __future__ import annotations

import os
import shutil
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from backend.storage.file_store import FileStore
from backend.models.schemas import (
    DocumentInfo,
    DocumentUploadResponse,
    DocumentListResponse,
    EXTENSION_WHITELIST,
    LANGUAGE_CODES,
    MAX_UPLOAD_SIZE,
)


# ─── Validation helpers ──────────────────────────────────────────────────────

def _validate_filename(filename: str) -> str:
    """Check filename safety and extract extension.

    Raises ValueError on invalid names (path traversal, bad extension).
    Returns the lower-case extension without dot.
    """
    if not filename:
        raise ValueError("文件名不能为空")

    # Reject path separators
    for ch in ("/", "\\", "\0"):
        if ch in filename:
            raise ValueError(f"文件名不能包含「{ch}」字符")

    # Reject path-traversal patterns
    name = os.path.basename(filename)       # strip any remaining dir components
    if name != filename:
        raise ValueError("文件名不能包含路径分隔符")
    if ".." in filename:
        raise ValueError("文件名不能包含「..」")

    # Extract and validate extension
    if "." not in name:
        raise ValueError("文件缺少扩展名")
    ext = name.rsplit(".", 1)[-1].lower()
    if ext not in EXTENSION_WHITELIST:
        raise ValueError(f"不支持的文件格式「.{ext}」, 允许: {', '.join(sorted(EXTENSION_WHITELIST))}")
    return ext


def _validate_upload_size(content: bytes) -> None:
    if len(content) > MAX_UPLOAD_SIZE:
        raise ValueError(
            f"文件大小超过上限 ({len(content) / 1024 / 1024:.1f} MB > {MAX_UPLOAD_SIZE / 1024 / 1024:.0f} MB)"
        )


def _validate_language(language: str) -> str:
    lang = language.strip().lower()
    if lang not in LANGUAGE_CODES:
        raise ValueError(f"不支持的语言代码「{language}」, 允许: {', '.join(sorted(LANGUAGE_CODES))}")
    return lang


# ─── MIME map ────────────────────────────────────────────────────────────────

EXTENSION_MIME: dict[str, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "doc": "application/msword",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "ppt": "application/vnd.ms-powerpoint",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "html": "text/html",
}

IMAGE_FORMATS: set = {"png", "jpg", "jpeg"}


# ─── Service ─────────────────────────────────────────────────────────────────

class DocumentService:
    """文档管理服务 — 上传 / 查询 / 列表 / 删除（含 KG + Job 级联）"""

    def __init__(self, file_store: FileStore, data_dir: str, kg_service: Any = None) -> None:
        self.file_store = file_store
        self.data_dir = data_dir
        self.kg_service = kg_service
        self.upload_dir = os.path.join(data_dir, "uploads")
        self.jobs_dir = os.path.join(data_dir, "jobs")
        os.makedirs(self.upload_dir, exist_ok=True)

    # ── Upload ──────────────────────────────────────────────────────────

    def save_upload(
        self,
        filename: str,
        content: bytes,
        language: str = "ch",
        enable_formula: bool = False,
        enable_table: bool = False,
    ) -> DocumentUploadResponse:
        """Validate and save an uploaded file, returning its metadata."""
        ext = _validate_filename(filename)
        _validate_upload_size(content)
        lang = _validate_language(language)
        if ext in IMAGE_FORMATS:
            enable_formula = False
            enable_table = False

        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        doc_id = _generate_id()

        # Write to uploads/{doc_id}_{filename}
        safe_name = f"{doc_id}_{filename}"
        file_path = os.path.join(self.upload_dir, safe_name)
        with open(file_path, "wb") as fh:
            fh.write(content)

        record: dict[str, Any] = {
            "doc_id": doc_id,
            "filename": filename,
            "format": ext,
            "size_bytes": len(content),
            "pages": None if ext not in IMAGE_FORMATS else 1,
            "uploaded_at": now,
            "status": "uploaded",
            "language": lang,
            "enable_formula": enable_formula,
            "enable_table": enable_table,
            "file_path": file_path,
        }

        idx = self.file_store.read_json("docs_index.json")
        docs = idx.setdefault("documents", {})
        docs[doc_id] = record
        self.file_store.write_json("docs_index.json", idx)

        return DocumentUploadResponse(
            doc_id=doc_id,
            filename=filename,
            format=ext,
            size_bytes=len(content),
            pages=record["pages"],
            uploaded_at=now,
            status="uploaded",
            language=lang,
            enable_formula=enable_formula,
            enable_table=enable_table,
        )

    # ── Get ─────────────────────────────────────────────────────────────

    def get_document(self, doc_id: str) -> Optional[DocumentInfo]:
        """Return metadata for a single document, or None."""
        record = self._get_record(doc_id)
        if record is None:
            return None
        return self._record_to_info(record)

    # ── List ────────────────────────────────────────────────────────────

    def list_documents(
        self,
        status: Optional[str] = None,
        format: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> DocumentListResponse:
        """Return paginated, optionally-filtered document list."""
        idx = self.file_store.read_json("docs_index.json")
        docs = list(idx.get("documents", {}).values())

        # Filter
        if status:
            docs = [d for d in docs if d.get("status") == status]
        if format:
            docs = [d for d in docs if d.get("format") == format]

        # Sort by uploaded_at descending (newest first)
        docs.sort(key=lambda d: d.get("uploaded_at", ""), reverse=True)

        total = len(docs)
        start = (page - 1) * page_size
        end = start + page_size
        page_docs = docs[start:end]

        return DocumentListResponse(
            total=total,
            documents=[self._record_to_info(d) for d in page_docs],
            page=page,
            page_size=page_size,
        )

    # ── Delete ──────────────────────────────────────────────────────────

    def delete_document(self, doc_id: str) -> bool:
        """Delete a document and cascade to file, KG, and jobs.

        Returns True if the document existed and was removed.
        """
        record = self._get_record(doc_id)
        if record is None:
            return False

        # 1. Remove from index
        idx = self.file_store.read_json("docs_index.json")
        idx["documents"].pop(doc_id, None)
        self.file_store.write_json("docs_index.json", idx)

        # 2. Delete uploaded binary
        file_path = record.get("file_path")
        if file_path and os.path.isfile(file_path):
            os.unlink(file_path)

        # 3. Remove from global KG
        self.file_store.remove_doc_from_kg(doc_id)
        if self.kg_service:
            self.kg_service.invalidate_cache()

        # 4. Remove associated job directories
        if os.path.isdir(self.jobs_dir):
            for job_name in os.listdir(self.jobs_dir):
                job_dir = os.path.join(self.jobs_dir, job_name)
                if not os.path.isdir(job_dir):
                    continue
                meta_path = os.path.join(job_dir, "meta.json")
                if os.path.isfile(meta_path):
                    try:
                        import json
                        with open(meta_path, encoding="utf-8") as fh:
                            meta = json.load(fh)
                        if meta.get("doc_id") == doc_id:
                            shutil.rmtree(job_dir, ignore_errors=True)
                    except Exception:
                        pass   # best-effort cleanup

        return True

    # ── Internal helpers ────────────────────────────────────────────────

    def _get_record(self, doc_id: str) -> Optional[dict]:
        idx = self.file_store.read_json("docs_index.json")
        return idx.get("documents", {}).get(doc_id)

    @staticmethod
    def _record_to_info(record: dict) -> DocumentInfo:
        return DocumentInfo(
            doc_id=record.get("doc_id", ""),
            filename=record.get("filename", ""),
            format=record.get("format", ""),
            size_bytes=record.get("size_bytes", 0),
            pages=record.get("pages"),
            uploaded_at=record.get("uploaded_at", ""),
            status=record.get("status", "uploaded"),
            language=record.get("language", "ch"),
            enable_formula=record.get("enable_formula", False),
            enable_table=record.get("enable_table", False),
        )


def _generate_id() -> str:
    """8-character hex id from uuid4."""
    return uuid.uuid4().hex[:8]

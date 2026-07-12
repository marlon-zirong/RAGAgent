"""B组: 索引 Pipeline — 启动 / 状态 / 结果 / 取消"""

from __future__ import annotations

import os

from fastapi import APIRouter, Depends, HTTPException
from starlette.requests import Request

from backend.models.schemas import (
    ApiResponse,
    IndexJobStatus,
    IndexResult,
    IndexStartResponse,
)

router = APIRouter(prefix="/index", tags=["Indexing"])


# ── Dependencies ─────────────────────────────────────────────────────────────

def _get_idx_svc(request: Request):
    svc = getattr(request.app.state, "indexing_service", None)
    if svc is None:
        raise HTTPException(503, "Indexing service not initialised")
    return svc


def _get_doc_svc(request: Request):
    svc = getattr(request.app.state, "document_service", None)
    if svc is None:
        raise HTTPException(503, "Document service not initialised")
    return svc


# ── Helpers ─────────────────────────────────────────────────────────────────

STATUS_MAP = {
    "pending": IndexJobStatus.PENDING,
    "parsing": IndexJobStatus.PARSING,
    "extracting": IndexJobStatus.EXTRACTING,
    "indexing": IndexJobStatus.INDEXING,
    "completed": IndexJobStatus.COMPLETED,
    "failed": IndexJobStatus.FAILED,
    "cancelled": IndexJobStatus.CANCELLED,
}


def _meta_to_result(meta: dict) -> IndexResult:
    """Convert internal meta dict to IndexResult response model."""
    return IndexResult(
        job_id=meta.get("job_id", ""),
        doc_id=meta.get("doc_id", ""),
        status=STATUS_MAP.get(meta.get("status", "pending"), IndexJobStatus.PENDING),
        progress=meta.get("progress", 0.0),
        stats=meta.get("stats"),
        error=meta.get("error"),
        created_at=meta.get("created_at"),
        completed_at=meta.get("completed_at"),
        extraction_count=(meta.get("stats") or {}).get("extraction_count", 0),
        node_count=(meta.get("stats") or {}).get("node_count", 0),
        edge_count=(meta.get("stats") or {}).get("edge_count", 0),
    )


# ── Endpoints ───────────────────────────────────────────────────────────────

@router.post("/start/{doc_id}", response_model=ApiResponse[IndexStartResponse])
async def start_indexing(
    doc_id: str,
    idx_svc=Depends(_get_idx_svc),
    doc_svc=Depends(_get_doc_svc),
):
    """启动文档的索引 Pipeline（异步后台任务）

    需要文档已上传且状态为 "uploaded"。会在 daemon 线程中依次执行
    parsing → extracting → indexing 三个阶段。
    """
    # Look up the document to get its file_path
    doc = doc_svc.get_document(doc_id)
    if doc is None:
        return ApiResponse[IndexStartResponse](
            code=404, msg=f"Document {doc_id} not found"
        )

    # Find the binary path from the raw record
    record = doc_svc._get_record(doc_id)
    file_path = (record or {}).get("file_path", "")
    if not file_path or not os.path.isfile(file_path):
        return ApiResponse[IndexStartResponse](
            code=400, msg=f"File not found on disk for document {doc_id}"
        )

    meta = idx_svc.start_indexing(doc_id, file_path)
    return ApiResponse[IndexStartResponse](
        data=IndexStartResponse(
            job_id=meta["job_id"],
            doc_id=doc_id,
            status=IndexJobStatus.PENDING,
            created_at=meta.get("created_at", ""),
        )
    )


@router.get("/status/{job_id}", response_model=ApiResponse[IndexResult])
async def get_index_status(
    job_id: str,
    idx_svc=Depends(_get_idx_svc),
):
    """查询索引 Job 当前状态"""
    meta = idx_svc.get_job_status(job_id)
    if meta is None:
        return ApiResponse[IndexResult](
            code=404, msg=f"Job {job_id} not found",
        )
    return ApiResponse[IndexResult](data=_meta_to_result(meta))


@router.get("/result/{job_id}", response_model=ApiResponse[IndexResult])
async def get_index_result(
    job_id: str,
    idx_svc=Depends(_get_idx_svc),
):
    """获取已完成的索引 Job 结果（仅 completed 状态）"""
    meta = idx_svc.get_job_result(job_id)
    if meta is None:
        # Check if job exists at all
        status = idx_svc.get_job_status(job_id)
        if status is None:
            return ApiResponse[IndexResult](
                code=404, msg=f"Job {job_id} not found",
            )
        return ApiResponse[IndexResult](
            code=400, msg=f"Job {job_id} is {status.get('status')}, not completed yet",
        )
    return ApiResponse[IndexResult](data=_meta_to_result(meta))


@router.post("/cancel/{job_id}", response_model=ApiResponse[dict])
async def cancel_indexing(
    job_id: str,
    idx_svc=Depends(_get_idx_svc),
):
    """取消正在运行的索引 Job"""
    ok = idx_svc.cancel_job(job_id)
    if not ok:
        return ApiResponse[dict](
            code=404, msg=f"Job {job_id} not found or already finished",
            data={"cancelled": False, "job_id": job_id},
        )
    return ApiResponse[dict](data={"cancelled": True, "job_id": job_id})

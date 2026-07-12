"""A组: 文档管理 — 上传 / 查询 / 列表 / 删除"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi import HTTPException
from starlette.requests import Request

from backend.models.schemas import (
    ApiResponse,
    DocumentInfo,
    DocumentListResponse,
    DocumentUploadResponse,
)

router = APIRouter(prefix="/documents", tags=["Documents"])


# ── Dependency: resolve DocumentService from app state ───────────────────────

def _get_doc_service(request: Request):
    """FastAPI dependency that returns the DocumentService instance."""
    svc = getattr(request.app.state, "document_service", None)
    if svc is None:
        raise HTTPException(status_code=503, detail="Document service not initialised")
    return svc


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.post("/upload", response_model=ApiResponse[DocumentUploadResponse])
async def upload_document(
    file: UploadFile = File(..., description="Upload file (PDF/DOCX/PPTX/PNG/JPG/HTML)"),
    language: str = Form(default="ch", description="OCR language code"),
    enable_formula: bool = Form(default=False, description="Enable formula parsing"),
    enable_table: bool = Form(default=False, description="Enable table parsing"),
    svc=Depends(_get_doc_service),
):
    """上传文档文件（multipart/form-data）

    支持格式: pdf, docx, doc, pptx, ppt, png, jpg, jpeg, html
    大小上限: 200 MB
    """
    content = await file.read()
    result = svc.save_upload(
        filename=file.filename or "untitled",
        content=content,
        language=language,
        enable_formula=enable_formula,
        enable_table=enable_table,
    )
    return ApiResponse[DocumentUploadResponse](data=result)


@router.get("", response_model=ApiResponse[DocumentListResponse])
async def list_documents(
    status: Optional[str] = Query(None, description="Filter by status: uploaded|indexing|indexed|failed"),
    format: Optional[str] = Query(None, alias="format", description="Filter by format extension"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    svc=Depends(_get_doc_service),
):
    """分页列出已上传文档（支持 status / format 过滤）"""
    result = svc.list_documents(
        status=status,
        format=format,
        page=page,
        page_size=page_size,
    )
    return ApiResponse[DocumentListResponse](data=result)


@router.get("/{doc_id}", response_model=ApiResponse[DocumentInfo])
async def get_document(
    doc_id: str,
    svc=Depends(_get_doc_service),
):
    """获取单个文档的元数据"""
    result = svc.get_document(doc_id)
    if result is None:
        return ApiResponse[DocumentInfo](
            code=404,
            msg=f"Document {doc_id} not found",
        )
    return ApiResponse[DocumentInfo](data=result)


@router.delete("/{doc_id}", response_model=ApiResponse[dict])
async def delete_document(
    doc_id: str,
    svc=Depends(_get_doc_service),
):
    """删除文档及其关联数据（KG 节点/边 + Job 目录 + 二进制文件）"""
    ok = svc.delete_document(doc_id)
    if not ok:
        return ApiResponse[dict](
            code=404,
            msg=f"Document {doc_id} not found",
            data={"deleted": False, "doc_id": doc_id},
        )
    return ApiResponse[dict](data={"deleted": True, "doc_id": doc_id})

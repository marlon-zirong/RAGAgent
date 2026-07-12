"""G组: 关联知识库 — 创建 / 查询 / 更新 / 删除 / 文档关联"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from starlette.requests import Request

from backend.models.schemas import ApiResponse

router = APIRouter(prefix="/kb", tags=["Knowledge Base"])


def _get_kb_svc(request: Request):
    svc = getattr(request.app.state, "knowledge_base_service", None)
    if svc is None:
        raise HTTPException(503, "Knowledge base service not initialised")
    return svc


@router.post("", response_model=ApiResponse[dict])
async def create_kb(request: Request, svc=Depends(_get_kb_svc)):
    """创建知识库"""
    body = await request.json()
    name = body.get("name", "").strip()
    if not name:
        return ApiResponse[dict](code=400, msg="知识库名称不能为空")
    kb = svc.create(name=name, description=body.get("description", ""))
    return ApiResponse[dict](data=kb)


@router.get("", response_model=ApiResponse[List[dict]])
async def list_kbs(
    svc=Depends(_get_kb_svc),
):
    """列出所有知识库"""
    kbs = svc.list_all()
    return ApiResponse[List[dict]](data=kbs)


@router.get("/{kb_id}", response_model=ApiResponse[dict])
async def get_kb(
    kb_id: str,
    svc=Depends(_get_kb_svc),
):
    """获取知识库详情"""
    kb = svc.get(kb_id)
    if kb is None:
        return ApiResponse[dict](code=404, msg="知识库不存在")
    return ApiResponse[dict](data=kb)


@router.put("/{kb_id}", response_model=ApiResponse[dict])
async def update_kb(kb_id: str, request: Request, svc=Depends(_get_kb_svc)):
    """更新知识库"""
    body = await request.json()
    kb = svc.update(kb_id, name=body.get("name"), description=body.get("description"))
    if kb is None:
        return ApiResponse[dict](code=404, msg="知识库不存在")
    return ApiResponse[dict](data=kb)


@router.delete("/{kb_id}", response_model=ApiResponse[dict])
async def delete_kb(
    kb_id: str,
    svc=Depends(_get_kb_svc),
):
    """删除知识库"""
    ok = svc.delete(kb_id)
    if not ok:
        return ApiResponse[dict](code=404, msg="知识库不存在")
    return ApiResponse[dict](data={"deleted": True})


@router.post("/{kb_id}/documents", response_model=ApiResponse[dict])
async def add_documents(kb_id: str, request: Request, svc=Depends(_get_kb_svc)):
    """向知识库添加文档"""
    body = await request.json()
    doc_ids = body.get("document_ids", [])
    if not doc_ids:
        return ApiResponse[dict](code=400, msg="请提供 document_ids")
    kb = svc.add_documents(kb_id, doc_ids)
    if kb is None:
        return ApiResponse[dict](code=404, msg="知识库不存在")
    return ApiResponse[dict](data=kb)


@router.delete("/{kb_id}/documents/{doc_id}", response_model=ApiResponse[dict])
async def remove_document(
    kb_id: str,
    doc_id: str,
    svc=Depends(_get_kb_svc),
):
    """从知识库移除文档"""
    kb = svc.remove_document(kb_id, doc_id)
    if kb is None:
        return ApiResponse[dict](code=404, msg="知识库不存在")
    return ApiResponse[dict](data=kb)

"""H组: 智能体 — 文档分析 / 知识库报告 / 实体对比"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from starlette.requests import Request

from backend.models.schemas import ApiResponse

router = APIRouter(prefix="/agent", tags=["Agent"])


def _get_agent_svc(request: Request):
    svc = getattr(request.app.state, "agent_service", None)
    if svc is None:
        raise HTTPException(503, "Agent service not initialised")
    return svc


@router.get("/documents", response_model=ApiResponse[list])
async def list_documents(svc=Depends(_get_agent_svc)):
    """获取文档列表（供智能体选择）"""
    docs = svc.list_documents()
    return ApiResponse[list](data=docs)


@router.get("/knowledge-bases", response_model=ApiResponse[list])
async def list_kbs(svc=Depends(_get_agent_svc)):
    """获取知识库列表（供智能体选择）"""
    kbs = svc.list_knowledge_bases()
    return ApiResponse[list](data=kbs)


@router.post("/analyze-document", response_model=ApiResponse[dict])
async def analyze_document(body: dict, svc=Depends(_get_agent_svc)):
    """分析单篇文档"""
    doc_id = body.get("doc_id", "")
    if not doc_id:
        return ApiResponse[dict](code=400, msg="请提供 doc_id")
    result = svc.analyze_document(doc_id)
    if "error" in result:
        return ApiResponse[dict](code=404, msg=result["error"])
    return ApiResponse[dict](data=result)


@router.post("/analyze-kb", response_model=ApiResponse[dict])
async def analyze_kb(body: dict, svc=Depends(_get_agent_svc)):
    """分析知识库"""
    kb_id = body.get("kb_id", "")
    if not kb_id:
        return ApiResponse[dict](code=400, msg="请提供 kb_id")
    result = svc.analyze_knowledge_base(kb_id)
    if "error" in result:
        return ApiResponse[dict](code=404, msg=result["error"])
    return ApiResponse[dict](data=result)


@router.post("/compare", response_model=ApiResponse[dict])
async def compare_entities(body: dict, svc=Depends(_get_agent_svc)):
    """对比两个实体"""
    a = body.get("entity_a", "")
    b = body.get("entity_b", "")
    if not a or not b:
        return ApiResponse[dict](code=400, msg="请提供 entity_a 和 entity_b")
    result = svc.compare_entities(a, b)
    if "error" in result:
        return ApiResponse[dict](code=404, msg=result["error"])
    return ApiResponse[dict](data=result)

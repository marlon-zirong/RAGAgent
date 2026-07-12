"""C组: 知识图谱 — 节点 / 边 / 详情 / 邻居 / 统计 / 导出

所有端点均通过 Depends 注入 KGService 实例。
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from starlette.requests import Request

from backend.models.schemas import (
    ApiResponse,
    KGStats,
)

router = APIRouter(prefix="/kg", tags=["Knowledge Graph"])


# ── Dependency ───────────────────────────────────────────────────────────────

def _get_kg_svc(request: Request):
    svc = getattr(request.app.state, "kg_service", None)
    if svc is None:
        raise HTTPException(503, "KG service not initialised")
    return svc


# ── Endpoints ────────────────────────────────────────────────────────────────


@router.get("/nodes", response_model=ApiResponse[dict])
async def get_nodes(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    type: Optional[str] = Query(None, description="Filter by entity type"),
    doc_id: Optional[str] = Query(None, alias="doc_id", description="Filter by source document ID"),
    confidence: Optional[str] = Query(None, description="Filter by alignment confidence (match_exact / match_greater / match_lesser)"),
    svc=Depends(_get_kg_svc),
):
    """分页查询节点，支持 type / doc_id / confidence 多维过滤

    返回节点按 degree（度数）降序排列，每个节点包含:
        id, name, type, source_doc, char_start, char_end, confidence,
        page, degree, neighbor_count
    """
    result = svc.get_nodes(
        page=page,
        page_size=page_size,
        type_filter=type,
        doc_id_filter=doc_id,
        confidence_filter=confidence,
    )
    return ApiResponse[dict](data=result)


@router.get("/edges", response_model=ApiResponse[dict])
async def get_edges(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    doc_id: Optional[str] = Query(None, alias="doc_id", description="Filter by source document ID"),
    relation: Optional[str] = Query(None, description="Filter by relation type"),
    svc=Depends(_get_kg_svc),
):
    """分页查询边，支持 doc_id / relation 过滤"""
    result = svc.get_edges(
        page=page,
        page_size=page_size,
        doc_id_filter=doc_id,
        relation_filter=relation,
    )
    return ApiResponse[dict](data=result)


@router.get("/nodes/{node_id}", response_model=ApiResponse[dict])
async def get_node(
    node_id: str,
    svc=Depends(_get_kg_svc),
):
    """获取单个节点详情（含 degree、degree_centrality、neighbor_count）"""
    result = svc.get_node(node_id)
    if result is None:
        return ApiResponse[dict](code=404, msg=f"Node {node_id} not found")
    return ApiResponse[dict](data=result)


@router.get("/nodes/{node_id}/neighbors", response_model=ApiResponse[dict])
async def get_node_neighbors(
    node_id: str,
    hops: int = Query(1, ge=1, le=3, description="N-hop distance (1-3)"),
    svc=Depends(_get_kg_svc),
):
    """获取指定节点的 N-hop 邻居

    返回中心节点信息、邻居列表（含 distance 字段）以及关联边。
    """
    result = svc.get_neighbors(node_id, hops=hops)
    if result is None:
        return ApiResponse[dict](code=404, msg=f"Node {node_id} not found")
    return ApiResponse[dict](data=result)


@router.get("/stats", response_model=ApiResponse[KGStats])
async def get_kg_stats(
    svc=Depends(_get_kg_svc),
):
    """获取知识图谱全局统计

    包括总节点/边数、各类型节点分布、Top N 节点（按 degree）、图密度。
    """
    result = svc.get_stats()
    return ApiResponse[KGStats](
        data=KGStats(
            total_nodes=result["total_nodes"],
            total_edges=result["total_edges"],
            node_types=result["node_types"],
            top_nodes=result["top_nodes"],
        )
    )


@router.get("/export", response_model=ApiResponse[dict])
async def export_kg(
    doc_id: Optional[str] = Query(None, alias="doc_id", description="Export only nodes/edges from this document"),
    svc=Depends(_get_kg_svc),
):
    """导出知识图谱（JSON），支持按 doc_id 过滤"""
    result = svc.export_graph(doc_id_filter=doc_id)
    return ApiResponse[dict](data=result)

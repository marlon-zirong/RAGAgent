"""E组: 搜索 — 实体搜索 / 路径发现 / 子图提取"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from starlette.requests import Request

from backend.models.schemas import (
    ApiResponse,
    SearchEntityResult,
    SearchGraphResult,
    SearchPathResult,
)

router = APIRouter(prefix="/search", tags=["Search"])


# ── Dependency ───────────────────────────────────────────────────────────────

def _get_search_svc(request: Request):
    svc = getattr(request.app.state, "search_service", None)
    if svc is None:
        raise HTTPException(503, "Search service not initialised")
    return svc


# ── Endpoints ────────────────────────────────────────────────────────────────


@router.get("/entities", response_model=ApiResponse[SearchEntityResult])
async def search_entities(
    q: str = Query(..., min_length=1, description="Search query"),
    type: Optional[str] = Query(None, description="Filter by entity type (TECHNOLOGY/ORGANIZATION/PERSON/LOCATION/CONCEPT)"),
    limit: int = Query(15, ge=1, le=100, description="Max results"),
    svc=Depends(_get_search_svc),
):
    """模糊搜索实体节点（case-insensitive substring match）

    支持按类型过滤，返回结果按 degree（关联数）降序排列。
    """
    matches = svc.search_entities(query=q, entity_type=type, limit=limit)
    return ApiResponse[SearchEntityResult](
        data=SearchEntityResult(
            query=q,
            matches=matches,
            total=len(matches),
        )
    )


@router.get("/path", response_model=ApiResponse[dict])
async def search_path(
    from_: str = Query(..., alias="from", min_length=1, description="Source node ID or name"),
    to: str = Query(..., min_length=1, description="Target node ID or name"),
    max_hops: int = Query(3, ge=1, le=5, description="Max path length (1-5)"),
    svc=Depends(_get_search_svc),
):
    """查找两个节点之间的所有简单路径

    使用 NetworkX all_simple_paths 算法，返回多条路径。
    可按名称或节点 ID 查询（自动解析）。
    """
    # Resolve names to IDs if needed
    src_id = svc._resolve_name(from_) if not from_.startswith(("n_", "org_", "tech_", "pers_", "loc_", "conc_")) else from_
    tgt_id = svc._resolve_name(to) if not to.startswith(("n_", "org_", "tech_", "pers_", "loc_", "conc_")) else to

    if src_id is None or tgt_id is None:
        return ApiResponse[dict](
            code=404,
            msg=f"Could not resolve entity: '{from_ if src_id is None else to}' not found",
            data={"paths": [], "total_paths": 0},
        )

    result = svc.search_path(src_id, tgt_id, max_hops=max_hops)
    return ApiResponse[dict](data=result)


@router.get("/graph", response_model=ApiResponse[dict])
async def search_graph(
    q: str = Query(..., min_length=1, description="Search query for central entities"),
    include_neighbors: bool = Query(False, description="Include direct neighbors of matched entities"),
    svc=Depends(_get_search_svc),
):
    """基于关键词提取子图

    返回名称匹配的节点及之间的边。
    当 include_neighbors=true 时，额外包含匹配节点的直接邻居。
    """
    result = svc.search_graph(query=q, include_neighbors=include_neighbors)
    return ApiResponse[dict](data=result)

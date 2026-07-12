"""D组: QA 问答 — 单题 / 批量 / 结果 / 历史"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from starlette.requests import Request

from backend.models.schemas import (
    ApiResponse,
    BatchQueryRequest,
    BatchQueryResult,
    BatchQueryStatus,
    QueryHistoryItem,
    QueryRequest,
    QueryResponse,
)

router = APIRouter(tags=["Query"])


# ── Dependencies ─────────────────────────────────────────────────────────────

def _get_qa_svc(request: Request):
    svc = getattr(request.app.state, "qa_service", None)
    if svc is None:
        raise HTTPException(503, "QA service not initialised")
    return svc


# ── Helpers ──────────────────────────────────────────────────────────────────

def _result_to_response(result: dict) -> QueryResponse:
    """Convert internal result dict to QueryResponse model."""
    return QueryResponse(
        answer=result.get("answer", ""),
        tool_calls=result.get("tool_calls", []),
        cited_nodes=[],
        processing_time=result.get("duration_seconds"),
    )


# ── Endpoints ────────────────────────────────────────────────────────────────


@router.post("/query/ask", response_model=ApiResponse[QueryResponse])
async def ask_question(
    body: QueryRequest,
    svc=Depends(_get_qa_svc),
):
    """单题问答：基于知识图谱调用 Agent 回答问题

    支持多轮对话 —— 通过 ``history`` 字段传入前 8 轮对话历史。
    """
    try:
        result = svc.run_query(question=body.question, history=body.history, kb_id=body.kb_id)
        return ApiResponse[QueryResponse](data=_result_to_response(result))
    except ValueError as e:
        return ApiResponse[QueryResponse](code=400, msg=str(e))
    except ImportError as e:
        return ApiResponse[QueryResponse](code=503, msg=str(e))


@router.post("/query/batch", response_model=ApiResponse[dict])
async def batch_ask(
    body: BatchQueryRequest,
    svc=Depends(_get_qa_svc),
):
    """批量问答（异步）：同时提交多题，后台逐题执行

    上限 20 题。使用返回的 batch_id 查询进度与结果。
    """
    questions = [q.question for q in body.questions if q.question.strip()]
    if not questions:
        return ApiResponse[dict](code=400, msg="No questions provided")

    batch_id = svc.run_batch(questions)
    return ApiResponse[dict](data={
        "batch_id": batch_id,
        "total": len(questions),
        "status": "running",
    })


@router.get("/query/batch/{batch_id}", response_model=ApiResponse[BatchQueryStatus])
async def get_batch_result(
    batch_id: str,
    svc=Depends(_get_qa_svc),
):
    """查询批量问答任务的执行状态与结果（完成后返回全部结果）"""
    status = svc.get_batch_status(batch_id)
    if status is None:
        return ApiResponse[BatchQueryStatus](
            code=404,
            msg=f"Batch {batch_id} not found",
        )

    return ApiResponse[BatchQueryStatus](
        data=BatchQueryStatus(
            batch_id=batch_id,
            total=status.get("total", 0),
            completed=status.get("completed", 0),
            status=status.get("status", "unknown"),
        )
    )


@router.get("/query/history", response_model=ApiResponse[List[QueryHistoryItem]])
async def get_query_history(
    limit: int = Query(20, ge=1, le=200, description="Number of recent records"),
    svc=Depends(_get_qa_svc),
):
    """获取问答历史记录（JSONL 存储，最近记录在前）"""
    records = svc.get_history(limit=limit)
    items = []
    for r in reversed(records):
        items.append(QueryHistoryItem(
            question=r.get("question", ""),
            answer=r.get("answer", ""),
            tool_calls=r.get("tool_calls", []),
            cited_nodes=[],
            timestamp=r.get("timestamp", ""),
        ))
    return ApiResponse[List[QueryHistoryItem]](data=items)

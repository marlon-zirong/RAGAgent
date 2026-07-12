"""F组: 系统管理 — 健康 / 统计 / 格式 / 演示"""

from __future__ import annotations

import os

from fastapi import APIRouter, Depends, HTTPException
from starlette.requests import Request

from backend.models.schemas import (
    ApiResponse,
    ComponentHealth,
    DemoData,
    HealthStatus,
    SupportedFormatItem,
    SupportedFormats,
    SystemStats,
)

router = APIRouter(prefix="/system", tags=["System"])


# ── Dependencies ─────────────────────────────────────────────────────────────

def _get_file_store(request: Request):
    return getattr(request.app.state, "file_store", None)


def _get_doc_svc(request: Request):
    return getattr(request.app.state, "document_service", None)


def _get_kg_svc(request: Request):
    return getattr(request.app.state, "kg_service", None)


def _get_idx_svc(request: Request):
    return getattr(request.app.state, "indexing_service", None)


# ── Constants ────────────────────────────────────────────────────────────────

FORMATS_DATA = [
    SupportedFormatItem(
        extension=".pdf", mime_type="application/pdf",
        description="PDF 文档（含扫描件 OCR）", max_size_mb=200,
        max_pages=500, needs_ocr=False,
    ),
    SupportedFormatItem(
        extension=".docx", mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        description="Word 文档", max_size_mb=200, max_pages=None, needs_ocr=False,
    ),
    SupportedFormatItem(
        extension=".doc", mime_type="application/msword",
        description="Word 文档（旧版）", max_size_mb=200, max_pages=None, needs_ocr=False,
    ),
    SupportedFormatItem(
        extension=".pptx", mime_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        description="PowerPoint 演示文稿", max_size_mb=200, max_pages=None, needs_ocr=False,
    ),
    SupportedFormatItem(
        extension=".ppt", mime_type="application/vnd.ms-powerpoint",
        description="PowerPoint 演示文稿（旧版）", max_size_mb=200, max_pages=None, needs_ocr=False,
    ),
    SupportedFormatItem(
        extension=".png", mime_type="image/png",
        description="PNG 图片（OCR 解析）", max_size_mb=50,
        max_pages=1, needs_ocr=True,
    ),
    SupportedFormatItem(
        extension=".jpg", mime_type="image/jpeg",
        description="JPEG 图片（OCR 解析）", max_size_mb=50,
        max_pages=1, needs_ocr=True,
    ),
    SupportedFormatItem(
        extension=".jpeg", mime_type="image/jpeg",
        description="JPEG 图片（OCR 解析）", max_size_mb=50,
        max_pages=1, needs_ocr=True,
    ),
    SupportedFormatItem(
        extension=".html", mime_type="text/html",
        description="HTML 网页文件", max_size_mb=50, max_pages=None, needs_ocr=False,
    ),
]

OCR_LANGUAGES = ["ch", "en", "japan", "korean", "french", "german"]

PROJECT_ROOT = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
)


# ── Endpoints ────────────────────────────────────────────────────────────────


@router.get("/health", response_model=ApiResponse[HealthStatus])
async def health_check(
    file_store=Depends(_get_file_store),
):
    """系统健康检查 — 检查 4 类组件运行状态

    组件:
        - api: API 服务本身（始终 ok）
        - deepseek_api: 是否配置了 DEEPSEEK_API_KEY
        - storage: KG 文件和上传目录是否可访问
        - mineru_venv: MinerU 虚拟环境是否就绪
        - langextract_venv: LangExtract 虚拟环境是否就绪
    总体状态: healthy（全部 OK）/ degraded（部分失败）
    """
    components: list[ComponentHealth] = [
        ComponentHealth(name="api", status="ok", detail="FastAPI running"),
    ]

    # DeepSeek API Key
    api_key = os.environ.get("DEEPSEEK_API_KEY", "")
    if api_key:
        components.append(ComponentHealth(
            name="deepseek_api", status="ok",
            detail="DEEPSEEK_API_KEY configured",
        ))
    else:
        components.append(ComponentHealth(
            name="deepseek_api", status="error",
            detail="DEEPSEEK_API_KEY not set",
        ))

    # Storage
    storage_ok = True
    storage_details: list[str] = []
    if file_store:
        data_dir = file_store.data_dir
        # Check uploads/
        uploads_dir = os.path.join(data_dir, "uploads")
        if os.path.isdir(uploads_dir):
            storage_details.append("uploads/ OK")
        else:
            storage_details.append("uploads/ missing")
            storage_ok = False
        # Check kg_nodes.json
        kg_nodes = os.path.join(data_dir, "kg", "kg_nodes.json")
        if os.path.isfile(kg_nodes):
            storage_details.append("kg_nodes.json OK")
        else:
            storage_details.append("kg_nodes.json absent (expected if empty)")
        # Check kg_edges.json
        kg_edges = os.path.join(data_dir, "kg", "kg_edges.json")
        if os.path.isfile(kg_edges):
            storage_details.append("kg_edges.json OK")
        else:
            storage_details.append("kg_edges.json absent (expected if empty)")
    else:
        storage_ok = False
        storage_details.append("FileStore not initialised")

    components.append(ComponentHealth(
        name="storage", status="ok" if storage_ok else "error",
        detail="; ".join(storage_details),
    ))

    # MinerU venv
    mineru_python = os.environ.get(
        "MINERU_PYTHON",
        os.path.join(PROJECT_ROOT, "mineru_mvp", ".venv", "bin", "python"),
    )
    mineru_path = mineru_python if os.path.isabs(mineru_python) else \
        os.path.join(PROJECT_ROOT, mineru_python)
    if os.path.isfile(mineru_path):
        components.append(ComponentHealth(
            name="mineru_venv", status="ok",
            detail=f"MinerU Python: {mineru_path}",
        ))
    else:
        components.append(ComponentHealth(
            name="mineru_venv", status="error",
            detail=f"MinerU Python not found: {mineru_path}",
        ))

    # LangExtract venv
    le_python = os.environ.get(
        "LANGEXTRACT_PYTHON",
        os.path.join(PROJECT_ROOT, "langextract_src", ".venv", "bin", "python"),
    )
    le_path = le_python if os.path.isabs(le_python) else \
        os.path.join(PROJECT_ROOT, le_python)
    if os.path.isfile(le_path):
        components.append(ComponentHealth(
            name="langextract_venv", status="ok",
            detail=f"LangExtract Python: {le_path}",
        ))
    else:
        components.append(ComponentHealth(
            name="langextract_venv", status="error",
            detail=f"LangExtract Python not found: {le_path}",
        ))

    # Overall status
    all_ok = all(c.status == "ok" for c in components)
    overall = "healthy" if all_ok else "degraded"

    return ApiResponse[HealthStatus](
        data=HealthStatus(
            status=overall,
            components=components,
            version="0.1.0",
        )
    )


@router.get("/stats", response_model=ApiResponse[SystemStats])
async def system_stats(
    doc_svc=Depends(_get_doc_svc),
    kg_svc=Depends(_get_kg_svc),
    idx_svc=Depends(_get_idx_svc),
    file_store=Depends(_get_file_store),
):
    """获取系统全局统计快照

    包括文档数、KG 规模、类型分布、活跃 Job、存储用量等。
    """
    # Document stats
    total_documents = 0
    indexed_documents = 0
    failed_documents = 0
    if doc_svc:
        try:
            # Iterate pages to count all documents
            page = 1
            while True:
                page_result = doc_svc.list_documents(page=page, page_size=100)
                docs = page_result.documents
                if not docs or total_documents >= page_result.total:
                    total_documents = page_result.total
                    break
                total_documents = page_result.total
                indexed_documents += sum(1 for d in docs if d.status == "indexed")
                failed_documents += sum(1 for d in docs if d.status == "failed")
                if len(docs) < 100:
                    break
                page += 1
        except Exception:
            pass

    # KG stats
    total_nodes = 0
    total_edges = 0
    type_distribution: dict[str, int] = {}
    kg_density = None
    if kg_svc:
        try:
            stats = kg_svc.get_stats()
            total_nodes = stats["total_nodes"]
            total_edges = stats["total_edges"]
            type_distribution = stats.get("node_types", {})
            kg_density = stats.get("density")
        except Exception:
            pass

    # Query history count
    total_queries = 0
    if file_store:
        try:
            total_queries = len(file_store.read_jsonl("query_history.jsonl"))
        except Exception:
            pass

    # Active jobs
    active_jobs = 0
    if idx_svc:
        try:
            # Scan job directories for non-terminal statuses
            jobs_dir = os.path.join(idx_svc.data_dir, "jobs")
            if os.path.isdir(jobs_dir):
                for job_name in os.listdir(jobs_dir):
                    job_dir = os.path.join(jobs_dir, job_name)
                    meta_path = os.path.join(job_dir, "meta.json")
                    if os.path.isfile(meta_path):
                        try:
                            import json
                            with open(meta_path) as f:
                                meta = json.load(f)
                            if meta.get("status") in ("pending", "parsing", "extracting", "indexing"):
                                active_jobs += 1
                        except Exception:
                            pass
        except Exception:
            pass

    # Storage usage
    storage_used_mb = 0.0
    if file_store:
        try:
            storage_used_mb = _dir_size_mb(file_store.data_dir)
        except Exception:
            pass

    return ApiResponse[SystemStats](
        data=SystemStats(
            total_documents=total_documents,
            indexed_documents=indexed_documents,
            failed_documents=failed_documents,
            total_nodes=total_nodes,
            total_edges=total_edges,
            type_distribution=type_distribution,
            total_queries=total_queries,
            active_jobs=active_jobs,
            storage_used_mb=round(storage_used_mb, 2),
            kg_density=kg_density,
        )
    )


@router.get("/formats", response_model=ApiResponse[SupportedFormats])
async def supported_formats():
    """列出系统支持的所有文件格式、大小限制、OCR 语言

    支持 9 种格式 / 6 种 OCR 语言
    """
    return ApiResponse[SupportedFormats](
        data=SupportedFormats(
            formats=FORMATS_DATA,
            ocr_languages=OCR_LANGUAGES,
        )
    )


@router.get("/demo", response_model=ApiResponse[DemoData])
async def demo_data(
    kg_svc=Depends(_get_kg_svc),
    file_store=Depends(_get_file_store),
):
    """获取示例知识图谱数据

    优先从当前全局 KG 加载；若 KG 为空则返回 KG_EMPTY 错误。
    """
    total_nodes = 0
    total_edges = 0
    labels: list[str] = []

    if kg_svc:
        try:
            stats = kg_svc.get_stats()
            total_nodes = stats["total_nodes"]
            total_edges = stats["total_edges"]
            type_dist = stats.get("node_types", {})
            labels = [f"{t}: {c}" for t, c in sorted(type_dist.items(), key=lambda x: -x[1])]
        except Exception:
            pass

    # Fallback: try to load from file directly
    if total_nodes == 0 and file_store:
        try:
            nodes = file_store.load_kg_nodes()
            edges = file_store.load_kg_edges()
            total_nodes = len(nodes)
            total_edges = len(edges)
        except Exception:
            pass

    if total_nodes == 0:
        return ApiResponse[DemoData](
            code=404,
            msg="KG_EMPTY",
            data=DemoData(
                available=False,
                description="知识图谱为空。请先上传文档并建立索引。",
                labels=["KG 为空"],
            ),
        )

    return ApiResponse[DemoData](
        data=DemoData(
            available=True,
            description=f"当前知识图谱包含 {total_nodes} 个节点和 {total_edges} 条边。",
            labels=labels[:10],
            total_nodes=total_nodes,
            total_edges=total_edges,
        )
    )


# ── Helper ───────────────────────────────────────────────────────────────────

def _dir_size_mb(path: str) -> float:
    """Calculate the total size of a directory in megabytes."""
    total = 0
    for root, dirs, files in os.walk(path):
        for fname in files:
            try:
                total += os.path.getsize(os.path.join(root, fname))
            except Exception:
                pass
    return total / (1024 * 1024)

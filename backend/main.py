"""RAGAgent — FastAPI 应用入口

基于知识图谱的多模态 RAG 问答系统后端。
使用 uvicorn 启动：uvicorn backend.main:app --reload
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI

# Load .env from backend directory
_env_path = os.path.join(os.path.dirname(__file__), ".env")
load_dotenv(_env_path)
from fastapi.middleware.cors import CORSMiddleware

from backend.routers import (
    agent,
    documents,
    indexing,
    kg,
    knowledge_base,
    query,
    search,
    system,
)

# ─── Lifespan ────────────────────────────────────────────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时初始化服务依赖，关闭时清理"""
    from backend.storage.file_store import FileStore
    from backend.services.document_service import DocumentService
    from backend.services.indexing_service import IndexingService
    from backend.services.kg_service import KGService
    from backend.services.qa_service import QAService
    from backend.services.search_service import SearchService
    from backend.services.knowledge_base_service import KnowledgeBaseService
    from backend.services.agent_service import AgentService

    data_dir = os.path.join(os.path.dirname(__file__), "data")
    file_store = FileStore(data_dir)
    kg_svc = KGService(file_store)
    doc_svc = DocumentService(file_store, data_dir, kg_service=kg_svc)
    idx_svc = IndexingService(file_store, data_dir, kg_service=kg_svc)
    qa_svc = QAService(file_store, kg_svc)
    search_svc = SearchService(kg_svc)
    kb_svc = KnowledgeBaseService(file_store)
    agent_svc = AgentService(file_store, kg_svc)

    app.state.file_store = file_store
    app.state.document_service = doc_svc
    app.state.indexing_service = idx_svc
    app.state.kg_service = kg_svc
    app.state.qa_service = qa_svc
    app.state.search_service = search_svc
    app.state.knowledge_base_service = kb_svc
    app.state.agent_service = agent_svc

    yield

    # Cleanup: close connections, stop background threads, etc.
    # TODO: implement graceful shutdown (cancel running index jobs, etc.)


# ─── App Factory ─────────────────────────────────────────────────────────────

app = FastAPI(
    title="RAGAgent",
    description="多模态 RAG 问答系统后端 — 基于知识图谱的 Agentic RAG",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ─── CORS ────────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # TODO: restrict in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Routers ─────────────────────────────────────────────────────────────────

app.include_router(documents.router, prefix="/api/v1")
app.include_router(indexing.router, prefix="/api/v1")
app.include_router(agent.router, prefix="/api/v1")
app.include_router(knowledge_base.router, prefix="/api/v1")
app.include_router(kg.router, prefix="/api/v1")
app.include_router(query.router, prefix="/api/v1")
app.include_router(search.router, prefix="/api/v1")
app.include_router(system.router, prefix="/api/v1")


# ─── Root health check ───────────────────────────────────────────────────────

@app.get("/")
async def root():
    return {"app": "RAGAgent", "version": "0.1.0", "status": "running", "docs": "/docs"}

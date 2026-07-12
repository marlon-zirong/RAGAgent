"""Unified Pydantic v2 data models for all RAGAgent endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Generic, List, Optional, TypeVar

from pydantic import BaseModel, Field


# ─── Generic Response Wrapper ────────────────────────────────────────────────

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """Unified API response envelope for all endpoints."""

    code: int = Field(default=0, description="0 = success, non-zero = error code")
    msg: str = Field(default="success", description="Human-readable status message")
    request_id: str = Field(
        default_factory=lambda: str(uuid.uuid4()), description="Unique request ID (UUID v4)"
    )
    data: Optional[T] = Field(default=None, description="Response payload")

    model_config = {"json_schema_extra": {"example": {"code": 0, "msg": "success", "request_id": "uuid-v4", "data": {}}}}


# ─── Documents ───────────────────────────────────────────────────────────────

EXTENSION_WHITELIST: set = {
    "pdf", "docx", "doc", "pptx", "ppt", "png", "jpg", "jpeg", "html",
}
MAX_UPLOAD_SIZE: int = 200 * 1024 * 1024  # 200 MB
LANGUAGE_CODES: set = {"ch", "en", "japan", "korean", "french", "german"}


class DocumentUploadRequest(BaseModel):
    """Extra form fields accepted alongside the file upload."""

    language: str = Field(default="ch", description="OCR language code")
    enable_formula: bool = Field(default=False, description="Enable formula parsing")
    enable_table: bool = Field(default=False, description="Enable table parsing")


class DocumentInfo(BaseModel):
    """Metadata for a single uploaded document."""

    doc_id: str = Field(description="Unique document identifier (uuid hex[:8])")
    filename: str = Field(description="Original upload filename")
    format: str = Field(description="Lower-case extension: pdf / docx / pptx / png / jpg / html")
    size_bytes: int = Field(description="File size in bytes")
    pages: int | None = Field(default=None, description="Page count (filled after indexing)")
    uploaded_at: str = Field(description="ISO-8601 UTC upload timestamp")
    status: str = Field(default="uploaded", description="Document status: uploaded | indexing | indexed | failed")
    language: str = Field(default="ch", description="OCR language code")
    enable_formula: bool = Field(default=False, description="Parse formulas")
    enable_table: bool = Field(default=False, description="Parse tables")


class DocumentUploadResponse(BaseModel):
    """Returned after a successful upload."""

    doc_id: str
    filename: str
    format: str
    size_bytes: int
    pages: int | None = None
    uploaded_at: str
    status: str = "uploaded"
    language: str = "ch"
    enable_formula: bool = False
    enable_table: bool = False


class DocumentListResponse(BaseModel):
    """Paginated list of documents (with optional status/format filters)."""

    total: int
    documents: List[DocumentInfo]
    page: int = 1
    page_size: int = 20


# ─── Indexing / Pipeline ─────────────────────────────────────────────────────

class IndexJobStatus(str, Enum):
    """Lifecycle states of an indexing job."""

    PENDING = "pending"
    PARSING = "parsing"
    EXTRACTING = "extracting"
    INDEXING = "indexing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class IndexStartResponse(BaseModel):
    """Returned when an indexing job is launched."""

    job_id: str
    doc_id: str
    status: IndexJobStatus = IndexJobStatus.PENDING
    created_at: str


class IndexResult(BaseModel):
    """Full result payload for a completed/failed index job."""

    job_id: str
    doc_id: str
    status: IndexJobStatus
    progress: float = Field(default=0.0, ge=0.0, le=1.0)
    stats: Optional[dict] = None
    error: Optional[str] = None
    created_at: Optional[str] = None
    completed_at: Optional[str] = None
    extraction_count: int = 0
    node_count: int = 0
    edge_count: int = 0


# ─── Knowledge Graph ─────────────────────────────────────────────────────────

class KGNode(BaseModel):
    """A node (entity) in the knowledge graph."""

    id: str = Field(description="Unique node ID")
    name: str = Field(description="Entity name / label")
    type: str = Field(description="Entity type: TECHNOLOGY|ORGANIZATION|PERSON|LOCATION|CONCEPT")
    source_doc: str = Field(default="", description="Source document ID")
    char_start: Optional[int] = None
    char_end: Optional[int] = None
    confidence: Optional[str] = None
    page: Optional[int] = None


class KGEdge(BaseModel):
    """An edge (relationship) in the knowledge graph."""

    source: str = Field(description="Source node ID")
    target: str = Field(description="Target node ID")
    relation: str = Field(default="CO_OCCURS_IN", description="Relationship type")
    doc_id: str = Field(description="Document that contributes this co-occurrence")
    page: Optional[int] = None


class KGStats(BaseModel):
    """Aggregate statistics about the knowledge graph."""

    total_nodes: int
    total_edges: int
    node_types: dict = Field(default_factory=dict, description="Type → count")
    top_nodes: List[dict] = Field(default_factory=list)


class KGNeighborsResponse(BaseModel):
    """A node and its immediate neighbors."""

    node: KGNode
    neighbors: List[KGNode]
    edges: List[KGEdge]


class KGPathResponse(BaseModel):
    """A path between two nodes (may be empty if none found)."""

    path_nodes: List[KGNode]
    path_edges: List[KGEdge]
    length: int


# ─── Query / QA ──────────────────────────────────────────────────────────────

class QueryRequest(BaseModel):
    """Single-turn or multi-turn QA request."""

    question: str = Field(description="Natural-language question")
    history: Optional[List[dict]] = Field(
        default=None, description="Previous conversation turns: [{\"role\": \"user\"|\"assistant\", \"content\": \"...\"}]"
    )
    kb_id: Optional[str] = Field(default=None, description="Knowledge base ID to scope QA within")


class QueryResponse(BaseModel):
    """Single query answer with provenance."""

    answer: str
    tool_calls: List[dict] = Field(default_factory=list)
    cited_nodes: List[KGNode] = Field(default_factory=list)
    processing_time: Optional[float] = None


class BatchQueryRequest(BaseModel):
    """Batch-mode QA: up to 20 questions at once."""

    questions: List[QueryRequest] = Field(max_length=20)


class BatchQueryStatus(BaseModel):
    """Status of a batch processing job."""

    batch_id: str
    total: int
    completed: int
    status: str
    results: Optional[List[QueryResponse]] = None


class BatchQueryResult(BaseModel):
    """Final result of a completed batch."""

    batch_id: str
    results: List[QueryResponse]


class QueryHistoryItem(BaseModel):
    """One entry in the QA history log."""

    question: str
    answer: str
    tool_calls: List[dict] = Field(default_factory=list)
    cited_nodes: List[KGNode] = Field(default_factory=list)
    timestamp: str


# ─── Search ──────────────────────────────────────────────────────────────────

class SearchEntityResult(BaseModel):
    """Fuzzy-matched entity search result."""

    query: str
    matches: List[KGNode]
    total: int


class SearchPathResult(BaseModel):
    """Result of a path-finding query between two entities."""

    from_entity: Optional[KGNode]
    to_entity: Optional[KGNode]
    paths: List[KGPathResponse]
    total_paths: int


class SearchGraphResult(BaseModel):
    """Extracted subgraph around a query entity."""

    center: Optional[KGNode]
    nodes: List[KGNode]
    edges: List[KGEdge]
    total_nodes: int
    total_edges: int


# ─── System ──────────────────────────────────────────────────────────────────

class ComponentHealth(BaseModel):
    """Health status of a single system component."""

    name: str
    status: str  # "ok" | "error"
    detail: Optional[str] = None


class HealthStatus(BaseModel):
    """Overall system health."""

    status: str = "ok"
    components: List[ComponentHealth] = Field(default_factory=list)
    version: str = "0.1.0"


class SystemStats(BaseModel):
    """Global system statistics snapshot."""

    total_documents: int
    indexed_documents: int = 0
    failed_documents: int = 0
    total_nodes: int
    total_edges: int
    type_distribution: dict = Field(default_factory=dict)
    total_queries: int
    active_jobs: int = 0
    storage_used_mb: float = 0.0
    kg_density: Optional[float] = None


class SupportedFormatItem(BaseModel):
    """Description of one supported file format."""

    extension: str
    mime_type: str
    description: str
    max_size_mb: int = 200
    max_pages: Optional[int] = None
    needs_ocr: bool = False


class SupportedFormats(BaseModel):
    """List of supported upload formats & OCR languages."""

    formats: List[SupportedFormatItem]
    ocr_languages: List[str] = Field(
        default_factory=lambda: ["ch", "en", "japan", "korean", "french", "german"]
    )


class DemoData(BaseModel):
    """Pre-packaged demonstration data info."""

    available: bool
    description: Optional[str] = None
    labels: List[str] = Field(default_factory=list)
    total_nodes: int = 0
    total_edges: int = 0

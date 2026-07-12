# RAGAgent — Project Guide

Multi-Modal RAG Q&A system with Knowledge Graph construction and Agentic RAG.

## Quick Start

### Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env          # Edit DEEPSEEK_API_KEY
uvicorn backend.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
# Use pnpm (preferred) or npm
pnpm install
pnpm dev
```

## Project Structure

```
RAGAgent/
├── backend/          # FastAPI backend (Python 3.11+)
│   ├── main.py       # App entry point
│   ├── routers/      # 6 router modules (25 endpoints)
│   ├── services/     # 5 service modules
│   ├── pipeline/     # Pipeline core (assembler, extractor, builder, agent)
│   ├── storage/      # FileStore (JSON/JSONL)
│   └── models/       # Pydantic v2 schemas
├── frontend/         # React + Vite + TypeScript
│   └── src/
│       └── app/
│           ├── components/{layout,pages,ui}
│           ├── routes.tsx
│           └── store.tsx
├── mineru_mvp/       # MinerU document parser (separate venv)
└── langextract_src/  # LangExtract entity extractor (separate venv)
```

## API Endpoints (25 total)

| Group | Prefix | Endpoints |
|-------|--------|-----------|
| A — Documents | /documents | upload, list, get, delete |
| B — Indexing | /index | start, status, result, cancel |
| C — KG | /kg | nodes, edges, node, neighbors, stats, export |
| D — Query | /query | ask, batch, batch/{id}, history |
| E — Search | /search | entities, path, graph |
| F — System | /system | health, stats, formats, demo |

## Key Design Decisions

- **MinerU** runs as an independent subprocess (separate venv at `mineru_mvp/.venv/`)
- **LangExtract** runs as an independent subprocess (separate venv at `langextract_src/.venv/`)
- **DeepSeek API** used for both entity extraction and QA (via langchain-openai, DeepSeek-compatible endpoint)
- **NetworkX** for in-memory KG graph algorithms (no external graph DB needed for MVP)
- **LangGraph** `create_react_agent` for ReAct-powered QA Agent
- All index jobs run in daemon threads with JSON-based state persistence
- Frontend uses shadcn/ui style components with Tailwind CSS

## Status

🚧 **Under active development** — most backend services and pipeline modules are stubs with placeholder implementations. See the service TODO markers for next steps.

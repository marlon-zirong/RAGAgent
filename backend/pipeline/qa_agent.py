"""M6 — LangGraph ReAct Agent：基于知识图谱的多步推理问答

Agent 通过 4 个工具访问全局 KG，执行 ReAct 循环后返回
答案 + 工具调用轨迹 + 引用节点。
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, Optional

# ─── System Prompt ───────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are a knowledge-graph-powered Q&A assistant for RAGAgent.
Your goal is to answer user questions using the knowledge graph (KG) when relevant.

## KG Tools Available
- search_entities(query): Fuzzy-match entities by name. Use for initial exploration.
- get_neighbors(entity_name, hops=1): Get N-hop neighbors of an entity.
- get_entities_by_type(entity_type): List all entities of a given type.
- describe_graph(): Get global graph statistics.

## Decision Rules
1. If the question is clearly NOT about the KG content (greetings, math, general knowledge):
   Answer directly WITHOUT calling tools. Be friendly and helpful.

2. If the question MAY be answered from the KG (about documents, entities, relationships):
   Start with search_entities() or get_entities_by_type(), then use get_neighbors()
   to explore connections. Use multiple tool calls when needed.

3. If KG tools return no relevant information:
   Honestly state that the KG doesn't have the information, then answer
   from your general knowledge if possible.

## Citation Rules
- When you use KG information, mention the entity names you found.
- Quote relevant entity names in your answer.

## Response Style
- Answer in the same language as the question.
- Be concise but thorough.
- Cite specific entity names when using KG data."""


# ─── Tool implementations ────────────────────────────────────────────────────

_TOOL_DESCRIPTIONS = [
    {
        "name": "search_entities",
        "description": "Search entities in the knowledge graph by name (case-insensitive fuzzy match). Returns up to 15 matches.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search term to match against entity names"}
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_neighbors",
        "description": "Get N-hop neighbors of an entity in the knowledge graph. Returns neighbor nodes grouped by distance, up to 20 per group.",
        "parameters": {
            "type": "object",
            "properties": {
                "entity_name": {"type": "string", "description": "Name of the entity to start from"},
                "hops": {"type": "integer", "description": "Number of hops (1-3)", "default": 1},
            },
            "required": ["entity_name"],
        },
    },
    {
        "name": "get_entities_by_type",
        "description": "List all entities of a given type. Types: TECHNOLOGY, ORGANIZATION, PERSON, LOCATION, CONCEPT. Returns up to 30.",
        "parameters": {
            "type": "object",
            "properties": {
                "entity_type": {
                    "type": "string",
                    "enum": ["TECHNOLOGY", "ORGANIZATION", "PERSON", "LOCATION", "CONCEPT"],
                    "description": "Entity type to filter by",
                }
            },
            "required": ["entity_type"],
        },
    },
    {
        "name": "describe_graph",
        "description": "Get a global overview of the knowledge graph: total nodes, edges, type distribution, top-5 most connected entities.",
        "parameters": {"type": "object", "properties": {}},
    },
]


# ─── QAAgent ─────────────────────────────────────────────────────────────────

class QAAgent:
    """LangGraph ReAct Agent for KG-powered Q&A.

    Usage:
        agent = QAAgent(llm, kg_service)
        result = agent.run_qa("What entities are related to LangChain?")
    """

    def __init__(self, llm: Any, kg_service: Any):
        self.llm = llm
        self.kg_service = kg_service
        self._agent: Any = None

    # ── Public API ──────────────────────────────────────────────────────

    def run_qa(
        self,
        question: str,
        history: Optional[list[dict[str, str]]] = None,
        doc_ids: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """Execute a single QA turn.

        Args:
            question: User's natural-language question.
            history: Previous turns [{"role": "user"|"assistant", "content": "..."}].
                     At most 8 recent turns are used.
            doc_ids: If provided, scope the KG search to entities from these documents.

        Returns:
            {
                "id": "q_...",
                "question": str,
                "answer": str,
                "tool_calls": [{"step", "tool_name", "tool_input", "tool_output"}, ...],
                "cited_nodes": [str, ...],
                "duration_seconds": float,
                "timestamp": "ISO-8601",
            }
        """
        start = time.time()
        qa_id = f"q_{uuid.uuid4().hex[:12]}"
        timestamp = _now_iso()
        self._current_doc_ids = doc_ids

        try:
            agent = self._get_agent()
        except ImportError as e:
            # Fallback: direct LLM without agent framework
            return self._fallback_direct(question, history, qa_id, timestamp, start, doc_ids=doc_ids)

        # Build message list
        messages = []
        if history:
            # Take at most 8 recent turns
            for turn in history[-8:]:
                role = turn.get("role", "user")
                content = turn.get("content", "")
                if role == "user":
                    messages.append({"role": "user", "content": content})
                elif role == "assistant":
                    messages.append({"role": "assistant", "content": content})
        messages.append({"role": "user", "content": question})

        # Run the agent
        tool_calls_trace: list[dict[str, Any]] = []
        cited_node_ids: list[str] = []

        try:
            result = agent.invoke({"messages": messages})
            answer = ""
            step_counter = 0

            for msg in result.get("messages", []):
                # Extract tool calls
                if hasattr(msg, "tool_calls") and msg.tool_calls:
                    for tc in msg.tool_calls:
                        step_counter += 1
                        tool_calls_trace.append({
                            "step": step_counter,
                            "tool_name": tc.get("name", "unknown"),
                            "tool_input": json.dumps(tc.get("args", {}), ensure_ascii=False),
                            "tool_output": "",  # filled by subsequent tool message
                        })

                # Extract tool outputs
                if hasattr(msg, "name") and msg.name and hasattr(msg, "content"):
                    for tc in tool_calls_trace:
                        if tc["tool_name"] == msg.name and not tc["tool_output"]:
                            tc["tool_output"] = str(msg.content)[:500]
                            # Extract cited node IDs from tool output
                            cited_node_ids.extend(_extract_node_ids(msg.content))
                            break

                # Extract final answer
                if hasattr(msg, "type") and msg.type == "ai" and not getattr(msg, "tool_calls", None):
                    answer = msg.content or ""

            if not answer:
                answer = "I couldn't find a relevant answer in the knowledge graph."

        except Exception as e:
            answer = f"An error occurred while processing your question: {e}"

        duration = round(time.time() - start, 2)

        return {
            "id": qa_id,
            "question": question,
            "answer": answer,
            "tool_calls": tool_calls_trace,
            "cited_nodes": _dedup_list(cited_node_ids),
            "duration_seconds": duration,
            "timestamp": timestamp,
        }

    # ── Agent initialisation ────────────────────────────────────────────

    def _get_agent(self) -> Any:
        """Lazy-initialise the LangGraph agent."""
        if self._agent is not None:
            return self._agent

        from langgraph.prebuilt import create_react_agent

        tools = self._create_tools()
        self._agent = create_react_agent(
            model=self.llm,
            tools=tools,
            prompt=SYSTEM_PROMPT,
        )
        return self._agent

    def _create_tools(self) -> list[Any]:
        """Create LangChain Tool objects for the 4 KG operations."""
        from langchain_core.tools import tool

        kg = self.kg_service

        @tool
        def search_entities(query: str) -> str:
            """Search entities in the knowledge graph by name (case-insensitive fuzzy match)."""
            try:
                result = kg.get_nodes(page=1, page_size=15)
                nodes = result.get("nodes", [])
                query_lower = query.lower()
                matches = [n for n in nodes if query_lower in n.get("name", "").lower()]
                # If no matched, try from all nodes
                if not matches:
                    return f"No entities found matching '{query}'."
                lines = [f"Found {len(matches)} entities:"]
                for n in matches[:15]:
                    lines.append(f"  - {n['name']} ({n['type']}) — degree: {n.get('degree', 0)}")
                return "\n".join(lines)
            except Exception as e:
                return f"Error searching entities: {e}"

        @tool
        def get_neighbors(entity_name: str, hops: int = 1) -> str:
            """Get N-hop neighbors of an entity."""
            try:
                result = kg.get_nodes(page=1, page_size=100)
                all_nodes = result.get("nodes", [])
                # Find entity by name
                entity = None
                for n in all_nodes:
                    if n.get("name", "").lower() == entity_name.lower():
                        entity = n
                        break
                if not entity:
                    # Try fuzzy match
                    for n in all_nodes:
                        if entity_name.lower() in n.get("name", "").lower():
                            entity = n
                            break
                if not entity:
                    return f"Entity '{entity_name}' not found in the knowledge graph."

                nid = entity["id"]
                hops = min(max(hops, 1), 3)
                nb = kg.get_neighbors(nid, hops=hops)
                if not nb or not nb.get("neighbors"):
                    return f"Entity '{entity_name}' has no neighbors within {hops} hop(s)."

                neighbors = nb["neighbors"]
                # Group by distance
                by_dist: dict[int, list[str]] = {}
                for nbr in neighbors[:20]:
                    dist = nbr.get("distance", 1)
                    by_dist.setdefault(dist, []).append(f"{nbr.get('name', nbr.get('id', ''))} ({nbr.get('type', '')})")

                lines = [f"Neighbors of '{entity_name}' (up to 20, within {hops} hop(s)):"]
                for dist in sorted(by_dist.keys()):
                    group = by_dist[dist][:20]
                    lines.append(f"  Hop {dist}: {', '.join(group)}")
                return "\n".join(lines)
            except Exception as e:
                return f"Error getting neighbors: {e}"

        @tool
        def get_entities_by_type(entity_type: str) -> str:
            """List all entities of a given type (TECHNOLOGY, ORGANIZATION, PERSON, LOCATION, CONCEPT)."""
            try:
                valid_types = {"TECHNOLOGY", "ORGANIZATION", "PERSON", "LOCATION", "CONCEPT"}
                et = entity_type.upper()
                if et not in valid_types:
                    return f"Invalid type. Valid types: {', '.join(sorted(valid_types))}"

                doc_ids = self._current_doc_ids
                result = kg.get_nodes(page=1, page_size=200, type_filter=et)
                nodes = result.get("nodes", [])
                # Filter by KB doc_ids if set
                if doc_ids:
                    nodes = [n for n in nodes if n.get("source_doc", "") in doc_ids]
                if not nodes:
                    return f"No entities of type '{et}' found in the knowledge graph."

                lines = [f"Entities of type '{et}' ({len(nodes)} total):"]
                for n in nodes[:30]:
                    lines.append(f"  - {n['name']} (degree: {n.get('degree', 0)})")
                return "\n".join(lines)
            except Exception as e:
                return f"Error listing entities: {e}"

        @tool
        def describe_graph() -> str:
            """Get a global overview of the knowledge graph."""
            try:
                stats = kg.get_stats()
                lines = [
                    f"Knowledge Graph Overview:",
                    f"  Total nodes: {stats['total_nodes']}",
                    f"  Total edges: {stats['total_edges']}",
                    f"  Graph density: {stats.get('density', 'N/A')}",
                ]
                node_types = stats.get("node_types", {})
                if node_types:
                    lines.append("  Node type distribution:")
                    for t, c in sorted(node_types.items(), key=lambda x: -x[1]):
                        lines.append(f"    {t}: {c}")
                top = stats.get("top_nodes", [])
                if top:
                    lines.append("  Top-5 most connected entities:")
                    for n in top[:5]:
                        lines.append(f"    {n['name']} ({n['type']}) — degree: {n['degree']}")
                return "\n".join(lines)
            except Exception as e:
                return f"Error describing graph: {e}"

        return [search_entities, get_neighbors, get_entities_by_type, describe_graph]

    # ── Fallback (direct LLM, no LangGraph) ─────────────────────────────

    def _fallback_direct(
        self, question: str, history: Optional[list], qa_id: str, timestamp: str, start: float
    ) -> dict[str, Any]:
        """Fallback when LangGraph is not available: direct LLM call."""
        try:
            from langchain_core.messages import HumanMessage, SystemMessage

            messages = [SystemMessage(content=SYSTEM_PROMPT)]
            if history:
                for turn in history[-8:]:
                    if turn.get("role") == "user":
                        messages.append(HumanMessage(content=turn.get("content", "")))
                    elif turn.get("role") == "assistant":
                        from langchain_core.messages import AIMessage
                        messages.append(AIMessage(content=turn.get("content", "")))

            # Add KG context for the LLM to use
            try:
                stats = self.kg_service.get_stats()
                kg_context = (
                    f"\n\nAvailable KG context: {stats['total_nodes']} nodes, "
                    f"{stats['total_edges']} edges. "
                    f"Types: {stats.get('node_types', {})}"
                )
            except Exception:
                kg_context = "\n\nKG is currently empty."

            messages.append(HumanMessage(content=question + kg_context))

            response = self.llm.invoke(messages)
            answer = response.content.strip()
        except Exception as e:
            answer = f"Unable to process question: {e}"

        duration = round(time.time() - start, 2)
        return {
            "id": qa_id,
            "question": question,
            "answer": answer,
            "tool_calls": [],
            "cited_nodes": [],
            "duration_seconds": duration,
            "timestamp": timestamp,
        }


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _extract_node_ids(text: Any) -> list[str]:
    """Extract node IDs (n_... pattern) from tool output text."""
    import re
    if not isinstance(text, str):
        return []
    return re.findall(r"(?:org_|tech_|pers_|loc_|conc_|n_)[a-z0-9_-]+", text)


def _dedup_list(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

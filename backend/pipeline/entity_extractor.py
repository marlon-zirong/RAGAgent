"""M3 — LangExtract + DeepSeek 实体提取器

从 PageText 中提取 5 类命名实体（TECHNOLOGY / ORGANIZATION / PERSON /
LOCATION / CONCEPT），通过 alignment 验证确保提取结果与原文对齐。
"""

from __future__ import annotations

import json
import os
import re
from enum import Enum
from typing import Any, Optional


# ─── Alignment Types ─────────────────────────────────────────────────────────

class AlignmentStatus(str, Enum):
    """实体对齐状态，表示提取的实体与原文的匹配程度。"""
    MATCH_EXACT = "match_exact"
    MATCH_GREATER = "match_greater"
    MATCH_LESSER = "match_lesser"
    NULL = "null"


# ─── Data classes ───────────────────────────────────────────────────────────

class CharInterval:
    """字符区间（半开区间 [start, end)）"""

    def __init__(self, start: int, end: int):
        self.start = start
        self.end = end

    def to_dict(self) -> dict[str, Any]:
        return {"start": self.start, "end": self.end}

    @classmethod
    def from_dict(cls, data: dict) -> "CharInterval":
        return cls(data["start"], data["end"])


class Extraction:
    """单个实体提取结果"""

    def __init__(
        self,
        extraction_text: str,
        extraction_class: str,
        char_interval: Optional[CharInterval] = None,
        alignment_status: AlignmentStatus = AlignmentStatus.NULL,
        confidence: float = 0.0,
    ):
        self.extraction_text = extraction_text
        self.extraction_class = extraction_class
        self.char_interval = char_interval
        self.alignment_status = alignment_status
        self.confidence = confidence

    def to_dict(self) -> dict[str, Any]:
        return {
            "extraction_text": self.extraction_text,
            "extraction_class": self.extraction_class,
            "char_interval": self.char_interval.to_dict() if self.char_interval else None,
            "alignment_status": self.alignment_status.value,
            "confidence": self.confidence,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Extraction":
        return cls(
            extraction_text=data["extraction_text"],
            extraction_class=data["extraction_class"],
            char_interval=CharInterval.from_dict(data["char_interval"]) if data.get("char_interval") else None,
            alignment_status=AlignmentStatus(data.get("alignment_status", "null")),
            confidence=data.get("confidence", 0.0),
        )


class AnnotatedDocument:
    """实体提取后的标注文档，包含原文和提取出的实体列表"""

    def __init__(
        self,
        text: str,
        extractions: Optional[list[Extraction]] = None,
        page_num: Optional[int] = None,
    ):
        self.text = text
        self.extractions = extractions or []
        self.page_num = page_num

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "extractions": [e.to_dict() for e in self.extractions],
            "page_num": self.page_num,
        }


# ─── Prompt Design ──────────────────────────────────────────────────────────

PROMPT_DESCRIPTION = (
    "Extract named entities from the text in order of appearance. "
    "Entity types: TECHNOLOGY, ORGANIZATION, PERSON, LOCATION, CONCEPT."
)

FEW_SHOT_EXAMPLES = [
    {
        "role": "user",
        "content": (
            "OpenAI released GPT-4, a large language model developed by "
            "their research team in San Francisco."
        ),
    },
    {
        "role": "assistant",
        "content": json.dumps([
            {"entity": "OpenAI", "type": "ORGANIZATION", "start_char": 0, "end_char": 6},
            {"entity": "GPT-4", "type": "TECHNOLOGY", "start_char": 16, "end_char": 21},
            {"entity": "large language model", "type": "CONCEPT", "start_char": 25, "end_char": 45},
            {"entity": "San Francisco", "type": "LOCATION", "start_char": 90, "end_char": 103},
        ], ensure_ascii=False),
    },
]

SYSTEM_PROMPT = """
You are a named-entity recognition system for academic documents.
Extract only meaningful named entities (real models, people, organizations).
Valid types: TECHNOLOGY, ORGANIZATION, PERSON, LOCATION, CONCEPT.

Guidelines:
- DO extract: specific models (Transformer, BERT, ResNet), people (Vaswani),
  organizations (Google, Stanford), locations (Beijing), key technical concepts.
- DO NOT extract: code variables, parameter names, generic metrics (accuracy, batch).
- DO NOT extract: data preprocessing steps (resize, normalize, randomflip).
- DO NOT extract: single common words that are not proper names.

Return a JSON array of objects with keys: entity, type, start_char, end_char.
Return [] if none found.
"""




# ─── EntityExtractor ────────────────────────────────────────────────────────

class EntityExtractor:
    """基于 LLM（DeepSeek）的结构化实体提取器

    用法:
        extractor = EntityExtractor(api_key="sk-...")
        model = extractor.create_model()
        doc = extractor.extract_entities(page_text, model)

    提取结果包含 alignment 验证：
        - match_exact  / match_greater / match_lesser → 保留
        - null → 丢弃
    """

    def __init__(
        self,
        api_key: str,
        model_name: str = "deepseek-chat",
        base_url: str = "https://api.deepseek.com/v1",
    ):
        self.api_key = api_key
        self.model_name = model_name
        self.base_url = base_url

    # ── Model creation ──────────────────────────────────────────────────

    def create_model(self):
        """创建 langchain ChatOpenAI 实例（配置为 DeepSeek API）。

        Returns:
            langchain_openai.ChatOpenAI

        Raises:
            ImportError: langchain-openai not installed.
        """
        try:
            from langchain_openai import ChatOpenAI
        except ImportError:
            raise ImportError(
                "langchain-openai is required. Install: pip install langchain-openai"
            )

        return ChatOpenAI(
            model=self.model_name,
            api_key=self.api_key,
            base_url=self.base_url,
            temperature=0.0,  # deterministic extraction
            max_tokens=4096,
        )

    # ── Single-page extraction ──────────────────────────────────────────

    def extract_entities(
        self,
        page_text: Any,
        model: Any = None,
    ) -> AnnotatedDocument:
        """从一页文本中提取命名实体。

        Args:
            page_text: PageText 对象（具备 .text / .tables / .formulas / .page_num）
            model: LangChain LLM 实例；为 None 时调用 create_model()

        Returns:
            包含 alignment 过滤后实体列表的 AnnotatedDocument
        """
        if model is None:
            model = self.create_model()

        # 1. Assemble input from page_text
        input_text = self._assemble_input(page_text)
        page_num = getattr(page_text, "page_num", 0)

        # 2. Call LLM
        raw_entities = self._call_llm(model, input_text)

        # 3. Compute alignment for each entity
        extractions = []
        for raw in raw_entities:
            entity_name = raw.get("entity", "").strip()
            entity_type = raw.get("type", "").strip().upper()
            confidence = raw.get("confidence", 1.0)

            if not entity_name or entity_type not in _VALID_TYPES:
                continue

            # Determine character interval from LLM output OR by searching
            start_char = raw.get("start_char")
            end_char = raw.get("end_char")
            char_interval, alignment = self._align_entity(
                entity_name, input_text, start_char, end_char
            )

            # Filter: keep only match_exact / match_greater / match_lesser
            if alignment in (AlignmentStatus.NULL,):
                continue

            extractions.append(Extraction(
                extraction_text=entity_name,
                extraction_class=entity_type,
                char_interval=char_interval,
                alignment_status=alignment,
                confidence=confidence,
            ))

        return AnnotatedDocument(
            text=input_text,
            extractions=extractions,
            page_num=page_num,
        )

    # ── Batch extraction ────────────────────────────────────────────────

    def extract_batch(
        self,
        page_texts: list[Any],
        model: Any = None,
    ) -> list[AnnotatedDocument]:
        """批量提取多页文本中的实体。"""
        if model is None:
            model = self.create_model()
        return [self.extract_entities(pt, model) for pt in page_texts]

    # ── Internal ────────────────────────────────────────────────────────

    @staticmethod
    def _assemble_input(page_text: Any) -> str:
        """将 PageText 的 text + tables + formulas 拼接为单一输入文本。"""
        text = getattr(page_text, "text", "") or ""
        tables = getattr(page_text, "tables", None) or []
        formulas = getattr(page_text, "formulas", None) or []

        parts = [f"# Text\n{text}"] if text.strip() else []
        if tables:
            table_block = "\n".join(
                f"[Table {i}]\n{t}" for i, t in enumerate(tables)
            )
            parts.append(f"# Tables\n{table_block}")
        if formulas:
            formula_block = "\n".join(
                f"[Formula {i}]\n{f}" for i, f in enumerate(formulas)
            )
            parts.append(f"# Formulas\n{formula_block}")

        return "\n\n".join(parts) if parts else ""

    @staticmethod
    def _call_llm(model: Any, text: str) -> list[dict[str, Any]]:
        """调用 LLM 并解析返回的 JSON 实体数组（失败自动重试 2 次）。"""
        if not text.strip():
            return []

        from langchain_core.messages import HumanMessage, SystemMessage
        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            *_build_few_shot_messages(),
            HumanMessage(content=text),
        ]

        last_error = None
        for attempt in range(3):
            try:
                response = model.invoke(messages)
                content = response.content.strip()
                entities = _parse_json_response(content)
                if entities:
                    return entities
                if attempt < 2:
                    import time
                    time.sleep(1)
                    continue
            except Exception as e:
                last_error = e
                if attempt < 2:
                    import time
                    time.sleep(2)
                    continue

        if last_error:
            print(f"[EntityExtractor] LLM call failed after 3 attempts: {last_error}")
        return []

    @staticmethod
    def _align_entity(
        entity_name: str,
        full_text: str,
        llm_start: Optional[int],
        llm_end: Optional[int],
    ) -> tuple[Optional[CharInterval], AlignmentStatus]:
        """确定实体在原文中的字符区间和对齐状态。

        策略:
        1. 如果 LLM 提供了合理的 start/end → 用 LLM 的
        2. 否则在原文中搜索实体文本 → 用搜索到的区间
        3. 找不到 → null
        """
        text_len = len(full_text)

        # Try LLM-provided interval first
        if llm_start is not None and llm_end is not None:
            start, end = int(llm_start), int(llm_end)
            if 0 <= start < end <= text_len:
                snippet = full_text[start:end]
                if snippet.strip() == entity_name:
                    return CharInterval(start, end), AlignmentStatus.MATCH_EXACT
                # If the LLM interval overlaps correctly but text differs
                if entity_name in snippet:
                    # Adjust to exact match within snippet
                    inner_start = snippet.index(entity_name)
                    return (
                        CharInterval(start + inner_start, start + inner_start + len(entity_name)),
                        AlignmentStatus.MATCH_GREATER,
                    )
                return CharInterval(start, end), AlignmentStatus.MATCH_GREATER

        # Search for exact match in full text (leftmost occurrence)
        pos = full_text.find(entity_name)
        if pos != -1:
            return (
                CharInterval(pos, pos + len(entity_name)),
                AlignmentStatus.MATCH_EXACT if len(entity_name) == len(entity_name.strip()) else AlignmentStatus.MATCH_LESSER,
            )

        # Try case-insensitive
        lower_text = full_text.lower()
        lower_name = entity_name.lower()
        pos = lower_text.find(lower_name)
        if pos != -1:
            return (
                CharInterval(pos, pos + len(entity_name)),
                AlignmentStatus.MATCH_LESSER,
            )

        return None, AlignmentStatus.NULL


# ─── Module-level helpers ────────────────────────────────────────────────────

_VALID_TYPES = {"TECHNOLOGY", "ORGANIZATION", "PERSON", "LOCATION", "CONCEPT"}


def _build_few_shot_messages() -> list:
    """Build few-shot example messages from FEW_SHOT_EXAMPLES."""
    from langchain_core.messages import HumanMessage, AIMessage
    msgs = []
    for ex in FEW_SHOT_EXAMPLES:
        if ex["role"] == "user":
            msgs.append(HumanMessage(content=ex["content"]))
        elif ex["role"] == "assistant":
            msgs.append(AIMessage(content=ex["content"]))
    return msgs


def _parse_json_response(content: str) -> list[dict[str, Any]]:
    """Extract JSON array from LLM response (handles markdown fences)."""
    if not content:
        return []

    # Strip markdown code fences if present
    content = content.strip()
    if content.startswith("```"):
        # Remove ```json ... ``` or similar
        content = re.sub(r"^```\w*\s*", "", content)
        content = re.sub(r"\s*```$", "", content)
        content = content.strip()

    try:
        data = json.loads(content)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return data.get("entities", data.get("extractions", []))
    except json.JSONDecodeError:
        pass

    # Fallback: try to find [...] pattern
    try:
        idx = content.index("[")
        end = content.rindex("]") + 1
        data = json.loads(content[idx:end])
        return data if isinstance(data, list) else []
    except (ValueError, json.JSONDecodeError):
        return []


def extractor_from_env() -> EntityExtractor:
    """从环境变量创建 EntityExtractor 实例的便捷工厂函数。"""
    api_key = os.environ.get("DEEPSEEK_API_KEY", "")
    base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
    model_name = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
    return EntityExtractor(api_key=api_key, model_name=model_name, base_url=base_url)

"""M2 — MinerU content_list → PageText 文本组装器

将 MinerU pipeline 输出的归一化 content_list.json（block 数组）
按 page_idx 分组，组装为 PageText 对象列表供实体提取器使用。
"""

from __future__ import annotations

import json
from typing import Any, Optional

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None  # type: ignore[assignment]


class PageText:
    """组装后的一页文本内容，包含文本/表格/公式块"""

    def __init__(
        self,
        page_num: int,
        text: str,
        tables: Optional[list[str]] = None,
        formulas: Optional[list[str]] = None,
    ):
        self.page_num = page_num
        self.text = text
        self.tables = tables or []
        self.formulas = formulas or []

    def to_dict(self) -> dict[str, Any]:
        return {
            "page_num": self.page_num,
            "text": self.text,
            "tables": self.tables,
            "formulas": self.formulas,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PageText":
        return cls(
            page_num=data["page_num"],
            text=data.get("text", ""),
            tables=data.get("tables", []),
            formulas=data.get("formulas", []),
        )

    def __repr__(self) -> str:
        return (
            f"PageText(page={self.page_num}, text_len={len(self.text)}, "
            f"tables={len(self.tables)}, formulas={len(self.formulas)})"
        )


class TextAssembler:
    """将 MinerU 的 content_list block 数组组装为 PageText 列表"""

    def load_content_list(self, content_list_path: str) -> list[dict[str, Any]]:
        """从 MinerU 输出的 *_content_list.json 加载归一化 block 数据

        Args:
            content_list_path: 归一化后的 content_list.json 路径

        Returns:
            block 字典列表，每个 block 包含:
                type, page_idx, text, table_body, bbox
        """
        with open(content_list_path, encoding="utf-8") as f:
            data = json.load(f)

        # data 应为 block 列表（归一化后）
        if not isinstance(data, list):
            # 尝试从嵌套结构中提取
            if isinstance(data, dict):
                data = data.get("blocks", data.get("content_list", []))
            if not isinstance(data, list):
                raise ValueError(
                    f"Unexpected content_list format: expected list, got {type(data).__name__}"
                )

        # Validate basic structure
        if len(data) == 0:
            return []

        # If first element looks like a page (has "blocks" key), flatten it
        if isinstance(data[0], dict) and "blocks" in data[0]:
            flat: list[dict[str, Any]] = []
            for page in data:
                page_idx = page.get("page_idx", page.get("page_num", 0))
                for blk in page.get("blocks", []):
                    blk["page_idx"] = page_idx
                    flat.append(blk)
            return flat

        return data

    def assemble_pages(self, blocks: list[dict[str, Any]]) -> list[PageText]:
        """将 block 列表按 page_idx 分组组装为 PageText 列表

        Block 类型映射:
            "text"    → text 追加
            "table"   → table_body HTML 转纯文本后加入 tables 列表
            "formula" → 文本加入 formulas 列表
            "image"   → 跳过（由 MinerU 处理图片）

        Args:
            blocks: load_content_list() 返回的 block 列表

        Returns:
            按 page_idx 升序排列的 PageText 列表
        """
        # Group blocks by page
        pages: dict[int, dict[str, Any]] = {}

        for blk in blocks:
            page_idx = int(blk.get("page_idx", 0))
            if page_idx not in pages:
                pages[page_idx] = {"text": [], "tables": [], "formulas": []}

            block_type = blk.get("type", "text")
            block_text = blk.get("text", blk.get("content", "")).strip()

            if block_type == "text":
                if block_text:
                    pages[page_idx]["text"].append(block_text)

            elif block_type == "formula":
                if block_text:
                    pages[page_idx]["formulas"].append(block_text)

            elif block_type == "table":
                # Prefer table_body HTML; fall back to text field
                table_html = blk.get("table_body", blk.get("text", "")).strip()
                plain = self._table_html_to_text(table_html)
                if plain:
                    pages[page_idx]["tables"].append(plain)

            # "image" blocks are intentionally skipped

        # Build sorted PageText list
        result: list[PageText] = []
        for page_num in sorted(pages.keys()):
            page_data = pages[page_num]
            result.append(
                PageText(
                    page_num=page_num,
                    text="\n".join(page_data["text"]),
                    tables=page_data["tables"],
                    formulas=page_data["formulas"],
                )
            )

        return result

    # ── Table HTML → plain text ─────────────────────────────────────────

    @staticmethod
    def _table_html_to_text(html: str) -> str:
        """Convert HTML table markup to a plain-text representation.

        Uses BeautifulSoup when available, otherwise simple tag stripping.
        """
        if not html:
            return ""

        if BeautifulSoup is not None:
            try:
                soup = BeautifulSoup(html, "html.parser")
                # Extract rows as pipe-separated values
                rows: list[str] = []
                for tr in soup.find_all("tr"):
                    cells: list[str] = []
                    for cell in tr.find_all(["td", "th"]):
                        cells.append(cell.get_text(strip=True))
                    if cells:
                        rows.append(" | ".join(cells))
                return "\n".join(rows)
            except Exception:
                pass

        # Fallback: basic HTML tag removal
        text = html.replace("<tr>", "").replace("</tr>", "\n")
        text = text.replace("<td>", " | ").replace("</td>", "")
        text = text.replace("<th>", " | ").replace("</th>", "")
        text = text.replace("<table>", "").replace("</table>", "")
        # Strip remaining tags
        import re
        return re.sub(r"<[^>]+>", "", text).strip()

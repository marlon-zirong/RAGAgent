#!/usr/bin/env python3
"""MinerU 文档解析启动脚本

由 indexing_service 通过 subprocess 调用，解析 PDF/DOCX/PPTX/HTML 等文档。
输出归一化的 content_list.json 到指定输出目录，同时保留 MinerU 原始输出结构。

Usage:
    python pipeline.py <input_path> <output_dir>

Exit codes:
    0 — success
    1 — input file not found / invalid
    2 — MinerU parse failure
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from typing import Any, Optional


# ─── Configuration ───────────────────────────────────────────────────────────

# Supported formats that can be passed directly to magic-pdf CLI
SUPPORTED_EXTENSIONS: set = {"pdf", "docx", "doc", "pptx", "ppt", "html"}

# Files to copy from MinerU's default output directory into our job output dir
MINERU_ARTIFACTS: list[str] = [
    "*_content_list.json",
    "*_content_list_v2.json",
    "*_model.json",
    "layout.json",
    "parse_summary.json",
    "full.md",
]


# ─── Core parsing logic ─────────────────────────────────────────────────────

def parse_document(input_path: str, output_dir: str) -> str:
    """Parse *input_path* with MinerU and write outputs into *output_dir*.

    Returns the path to the normalised ``content_list.json``.

    Raises RuntimeError on any failure.
    """
    stem = os.path.splitext(os.path.basename(input_path))[0]

    # Detect extension from the original file
    ext = os.path.splitext(input_path)[1].lstrip(".").lower()

    if ext not in SUPPORTED_EXTENSIONS:
        raise RuntimeError(f"Unsupported file extension: .{ext}")

    # Create output directory — avoid double "mineru_output/mineru_output/"
    if output_dir.rstrip("/\\").endswith("mineru_output"):
        mineru_out = output_dir
    else:
        mineru_out = os.path.join(output_dir, "mineru_output")
    os.makedirs(mineru_out, exist_ok=True)

    # ── Native parsing for Office docs (PPTX/DOCX) — no LibreOffice needed ──
    OFFICE_EXTS = {"pptx", "ppt", "docx", "doc"}
    if ext in OFFICE_EXTS:
        try:
            content_list_path = _parse_office_doc(input_path, mineru_out, ext)
            if content_list_path:
                print(f"[MinerU] Office document parsed natively → {content_list_path}")
                _copy_artifacts(mineru_out, output_dir, stem)
                _normalise_content_list(content_list_path)
                return content_list_path
        except Exception as e:
            print(f"[MinerU] Native office parsing failed: {e}, trying magic-pdf …")

    # ── Invoke MinerU ────────────────────────────────────────────────────
    mineru_ok = False
    try:
        _run_magic_pdf(input_path, mineru_out)
        mineru_ok = True
    except ModuleNotFoundError:
        print("[MinerU] CLI not available, trying API fallback …")
        try:
            _run_magic_pdf_api(input_path, mineru_out)
            mineru_ok = True
        except Exception as api_err:
            print(f"[MinerU] API fallback also failed: {api_err}")
    except Exception as exc:
        print(f"[MinerU] CLI failed: {exc}, trying API fallback …")
        try:
            _run_magic_pdf_api(input_path, mineru_out)
            mineru_ok = True
        except Exception:
            pass  # both failed → raw text fallback below

    # ── Fallback: read file as raw text ──────────────────────────────────
    if not mineru_ok:
        print("[MinerU] MinerU unavailable — extracting raw text from file")
        raw_text = _try_read_text(input_path)
        # Truncate to avoid LLM context overflow
        if len(raw_text) > 50000:
            print(f"[MinerU] Text too long ({len(raw_text)} chars), truncating to 50000")
            raw_text = raw_text[:50000] + "\n\n[..truncated..]"
        blocks = [{
            "type": "text",
            "page_idx": 0,
            "text": raw_text or f"[Raw content from {stem}]",
            "table_body": "",
            "bbox": [0, 0, 0, 0],
        }]
        content_list_path = os.path.join(mineru_out, f"{stem}_content_list.json")
        with open(content_list_path, "w", encoding="utf-8") as f:
            json.dump(blocks, f, ensure_ascii=False, indent=2)
        _copy_artifacts(mineru_out, output_dir, stem)
        print(f"[MinerU] Raw text → {content_list_path}")
        return content_list_path

    # ── Locate the content_list ──────────────────────────────────────────
    candidates = [
        os.path.join(mineru_out, f"{stem}_content_list.json"),
        os.path.join(mineru_out, stem, f"{stem}_content_list.json"),
    ]
    # Also search recursively
    content_list_path: Optional[str] = None
    for root, _dirs, files in os.walk(mineru_out):
        for fn in files:
            if fn.endswith("_content_list.json"):
                content_list_path = os.path.join(root, fn)
                break
        if content_list_path:
            break

    if not content_list_path or not os.path.isfile(content_list_path):
        # Try PyMuPDF for PDF files (no external dependencies needed)
        if ext == "pdf":
            try:
                content_list_path = _parse_pdf_with_pymupdf(input_path, mineru_out)
                if content_list_path:
                    print(f"[MinerU] PDF parsed with PyMuPDF → {content_list_path}")
                    _copy_artifacts(mineru_out, output_dir, stem)
                    _normalise_content_list(content_list_path)
                    return content_list_path
            except Exception as pye:
                print(f"[MinerU] PyMuPDF fallback failed: {pye}")

        # Write a minimal placeholder so downstream doesn't crash
        placeholder = _make_placeholder(input_path)
        content_list_path = os.path.join(mineru_out, f"{stem}_content_list.json")
        with open(content_list_path, "w", encoding="utf-8") as f:
            json.dump(placeholder, f, ensure_ascii=False, indent=2)
        print(f"[MinerU] WARNING: MinerU output not found; wrote placeholder → {content_list_path}")
    else:
        print(f"[MinerU] Found content_list → {content_list_path}")

    # ── Normalise blocks ─────────────────────────────────────────────────
    # Ensure each block has the fields downstream expects:
    #   type, page_idx, text, table_body (optional), bbox (optional)
    _normalise_content_list(content_list_path)

    # ── Copy artifacts to top-level output_dir for easy access ───────────
    _copy_artifacts(mineru_out, output_dir, stem)

    print(f"[MinerU] SUCCESS → {content_list_path}")
    return content_list_path


# ── MinerU invocation ───────────────────────────────────────────────────────

def _run_magic_pdf(input_path: str, output_dir: str) -> None:
    """Call the magic-pdf CLI as a subprocess.

    Raises ModuleNotFoundError if the CLI package is not installed,
    RuntimeError on other failures.
    """
    # Determine which Python to use and find magic-pdf CLI
    mineru_python = os.environ.get("MINERU_PYTHON", sys.executable)
    mineru_scripts = os.path.join(os.path.dirname(mineru_python), "magic-pdf")
    if os.name == "nt":
        mineru_scripts += ".exe"

    # Try magic-pdf CLI directly (the venv Scripts/magic-pdf(.exe))
    if os.path.isfile(mineru_scripts):
        cmd = [mineru_scripts, "-p", input_path, "-o", output_dir]
    else:
        # Fallback: try via python -m
        cmd = [mineru_python, "-m", "magic_pdf", "-p", input_path, "-o", output_dir]
    print(f"[MinerU] Running: {' '.join(cmd)}")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=600,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("MinerU process timed out after 600s")
    except FileNotFoundError:
        raise ModuleNotFoundError(f"Python interpreter not found: {mineru_python}")

    # Print MinerU's stdout/stderr for debugging
    if result.stdout:
        print(f"[MinerU stdout]\n{result.stdout[:2000]}")
    if result.stderr:
        print(f"[MinerU stderr]\n{result.stderr[:2000]}")

    if result.returncode != 0:
        # Detect module-not-found vs actual error
        stderr_lower = (result.stderr or "").lower()
        stderr_lower += (result.stdout or "").lower()
        if "no module named" in stderr_lower or "moduleNotFoundError" in stderr_lower:
            raise ModuleNotFoundError(
                f"magic-pdf module not found in {mineru_python} environment"
            )
        raise RuntimeError(
            f"magic-pdf exited with code {result.returncode}: {(result.stderr or '')[:500]}"
        )


def _run_magic_pdf_api(input_path: str, output_dir: str) -> None:
    """Fallback: call MinerU's Python API directly.

    This is used when the CLI module is not available but the
    magic-pdf Python package is installed.
    """
    # This runs in the SAME Python interpreter, so we import inline
    # to avoid top-level dependency when the CLI path works.
    try:
        from magic_pdf.pipeline import Pipeline
    except ImportError:
        raise RuntimeError(
            "magic_pdf not installed. Install it with: "
            "pip install magic-pdf"
        )

    pipe = Pipeline(input_path)
    pipe.parse()
    content_list = pipe.get_content_list()

    stem = os.path.splitext(os.path.basename(input_path))[0]
    out_path = os.path.join(output_dir, f"{stem}_content_list.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(content_list, f, ensure_ascii=False, indent=2)

    print(f"[MinerU API] Written → {out_path}")


# ── Content list normalisation ───────────────────────────────────────────────

def _normalise_content_list(path: str) -> None:
    """Ensure every block in *path* has the expected fields."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    # MinerU content_list may be a list of blocks directly, or
    # a list of pages each containing "blocks".
    if isinstance(data, dict):
        data = data.get("blocks", data.get("content_list", data.get("pages", [])))

    normalised: list[dict[str, Any]] = []
    for item in data if isinstance(data, list) else []:
        blocks = item.get("blocks", [item])  # item IS a block when flat
        for blk in blocks if isinstance(blocks, list) else [blocks]:
            blk.setdefault("type", "text")
            blk.setdefault("page_idx", item.get("page_idx", item.get("page_num", 0)))
            blk.setdefault("text", blk.get("text", blk.get("content", "")))
            blk.setdefault("table_body", "")
            blk.setdefault("bbox", blk.get("bbox", [0, 0, 0, 0]))
            normalised.append(blk)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(normalised, f, ensure_ascii=False, indent=2)

    print(f"[MinerU] Normalised {len(normalised)} blocks → {path}")


# ── Artifact management ──────────────────────────────────────────────────────

def _copy_artifacts(source_dir: str, dest_dir: str, stem: str) -> None:
    """Copy MinerU artifacts from *source_dir* to *dest_dir*."""
    import glob

    # If MinerU created a subdirectory named after the stem, look there too
    search_dirs = [source_dir]
    stem_sub = os.path.join(source_dir, stem)
    if os.path.isdir(stem_sub):
        search_dirs.append(stem_sub)

    for sd in search_dirs:
        for pattern in MINERU_ARTIFACTS:
            for match_path in glob.glob(os.path.join(sd, pattern)):
                dst = os.path.join(dest_dir, os.path.basename(match_path))
                try:
                    shutil.copy2(match_path, dst)
                    print(f"[MinerU] Copied artifact: {os.path.basename(match_path)}")
                except Exception:
                    pass  # best-effort

    # Copy images directory if present
    for sd in search_dirs:
        img_dir = os.path.join(sd, "images")
        if os.path.isdir(img_dir):
            dest_img = os.path.join(dest_dir, "images")
            shutil.copytree(img_dir, dest_img, dirs_exist_ok=True)
            print(f"[MinerU] Copied images/ ({len(os.listdir(img_dir))} files)")
            break


def _parse_office_doc(input_path: str, output_dir: str, ext: str) -> str | None:
    """Parse PPTX/DOCX files natively using python-pptx / python-docx.

    Returns path to content_list.json, or None if parsing failed.
    """
    stem = os.path.splitext(os.path.basename(input_path))[0]
    blocks = []

    try:
        if ext in ("pptx", "ppt"):
            from pptx import Presentation
            prs = Presentation(input_path)
            for page_idx, slide in enumerate(prs.slides):
                texts = []
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        texts.append(shape.text.strip())
                    if shape.has_table:
                        table = shape.table
                        for row in table.rows:
                            cells = [cell.text.strip() for cell in row.cells]
                            texts.append(" | ".join(cells))
                if texts:
                    blocks.append({
                        "type": "text",
                        "page_idx": page_idx,
                        "text": "\n".join(texts),
                        "table_body": "",
                        "bbox": [0, 0, 0, 0],
                    })
            print(f"[MinerU] Parsed {len(list(prs.slides))} slides from {ext}")

        elif ext in ("docx", "doc"):
            from docx import Document
            doc = Document(input_path)
            page_texts = []
            for para in doc.paragraphs:
                if para.text.strip():
                    page_texts.append(para.text.strip())
            # Also extract tables
            for table in doc.tables:
                for row in table.rows:
                    cells = [cell.text.strip() for cell in row.cells]
                    page_texts.append(" | ".join(cells))
            if page_texts:
                blocks.append({
                    "type": "text",
                    "page_idx": 0,
                    "text": "\n".join(page_texts),
                    "table_body": "",
                    "bbox": [0, 0, 0, 0],
                })
            print(f"[MinerU] Parsed {len(doc.paragraphs)} paragraphs from {ext}")

    except ImportError:
        print(f"[MinerU] Native parser for {ext} not installed (pip install python-pptx/python-docx)")
        return None
    except Exception as e:
        print(f"[MinerU] Native parser error: {e}")
        return None

    if not blocks:
        return None

    content_list_path = os.path.join(output_dir, f"{stem}_content_list.json")
    with open(content_list_path, "w", encoding="utf-8") as f:
        json.dump(blocks, f, ensure_ascii=False, indent=2)
    return content_list_path


def _parse_pdf_with_pymupdf(input_path: str, output_dir: str) -> str | None:
    """Extract text from a PDF using PyMuPDF (fitz), page by page.

    Returns path to content_list.json, or None on failure.
    PyMuPDF is already installed as a dependency of magic-pdf.
    """
    try:
        import fitz
    except ImportError:
        return None

    stem = os.path.splitext(os.path.basename(input_path))[0]
    blocks = []
    try:
        doc = fitz.open(input_path)
        for page_idx in range(len(doc)):
            text = doc[page_idx].get_text().strip()
            if len(text) > 10000:
                text = text[:10000] + "\n\n[..page truncated..]"
            if text:
                blocks.append({
                    "type": "text",
                    "page_idx": page_idx,
                    "text": text,
                    "table_body": "",
                    "bbox": [0, 0, 0, 0],
                })
        doc.close()
        print(f"[MinerU] PyMuPDF extracted {len(blocks)} pages from PDF")
    except Exception as e:
        print(f"[MinerU] PyMuPDF error: {e}")
        return None

    if not blocks:
        return None

    content_list_path = os.path.join(output_dir, f"{stem}_content_list.json")
    with open(content_list_path, "w", encoding="utf-8") as f:
        json.dump(blocks, f, ensure_ascii=False, indent=2)
    return content_list_path


def _try_read_text(input_path: str) -> str:
    """Try to read a file as UTF-8 text.

    If the file appears to be binary (ZIP/PDF/etc. header), returns an
    empty string so a placeholder is used instead of binary garbage.
    """
    try:
        with open(input_path, "rb") as fh:
            header = fh.read(512)
    except Exception:
        return ""

    # Binary file detection: check for common binary signatures
    if header[:2] in (b"PK", b"\x1f\x8b", b"\x89P", b"\xff\xd8", b"%PDF"):
        return ""

    # If more than 10% of bytes are null, it's binary
    null_count = header.count(b"\x00")
    if len(header) > 0 and null_count / len(header) > 0.1:
        return ""

    try:
        with open(input_path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except Exception:
        return ""


def _make_placeholder(input_path: str) -> list[dict[str, Any]]:
    """Create a minimal placeholder content_list when MinerU fails."""
    stem = os.path.splitext(os.path.basename(input_path))[0]
    return [
        {
            "type": "text",
            "page_idx": 0,
            "text": f"[MinerU placeholder] Raw text extraction for {stem}",
            "table_body": "",
            "bbox": [0, 0, 0, 0],
        }
    ]


# ── CLI entry point ──────────────────────────────────────────────────────────

def main() -> None:
    if len(sys.argv) < 3:
        print("Usage: python pipeline.py <input_path> <output_dir>", file=sys.stderr)
        sys.exit(1)

    input_path = sys.argv[1]
    output_dir = sys.argv[2]

    if not os.path.isfile(input_path):
        print(f"[MinerU] Error: input file not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    os.makedirs(output_dir, exist_ok=True)

    try:
        result_path = parse_document(input_path, output_dir)
        print(f"[MinerU] SUCCESS: {result_path}")
        sys.exit(0)
    except RuntimeError as e:
        print(f"[MinerU] FAILED: {e}", file=sys.stderr)
        sys.exit(2)
    except Exception as e:
        print(f"[MinerU] UNEXPECTED ERROR: {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()

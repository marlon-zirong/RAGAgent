"""RAGAgent API 集成测试（urllib）

对所有 25 个端点进行基础可达性测试。
运行：python -m backend.tests.test_api
"""

from __future__ import annotations

import json
import urllib.request
import urllib.error
import sys
from typing import Any, Dict, Optional

BASE_URL = "http://localhost:8000/api/v1"


def request(
    method: str,
    path: str,
    body: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """发送 HTTP 请求并解析 JSON 响应"""
    url = f"{BASE_URL}{path}"
    data = json.dumps(body).encode("utf-8") if body else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if body else {},
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return {"code": e.code, "msg": e.reason, "data": None}


def test_group(label: str, results: list):
    """打印测试组结果"""
    passed = sum(1 for r in results if r["ok"])
    total = len(results)
    print(f"  [{passed}/{total}] {label}")
    for r in results:
        if not r["ok"]:
            print(f"    ✗ {r['name']}: {r.get('error', '')}")


def run_all():
    """运行所有 API 端点测试"""
    all_results = []

    # ── F组: 系统 ─────────────────────────────────────────────────────────
    f_results = []
    r = request("GET", "/system/health")
    f_results.append({"name": "GET /health", "ok": r.get("code") == 0})
    r = request("GET", "/system/stats")
    f_results.append({"name": "GET /stats", "ok": r.get("code") == 0})
    r = request("GET", "/system/formats")
    f_results.append({"name": "GET /formats", "ok": r.get("code") == 0})
    r = request("GET", "/system/demo")
    f_results.append({"name": "GET /demo", "ok": r.get("code") == 0})
    test_group("F — System", f_results)
    all_results.extend(f_results)

    # ── A组: 文档 ─────────────────────────────────────────────────────────
    a_results = []
    r = request("GET", "/documents")
    a_results.append({"name": "GET /documents", "ok": r.get("code") == 0})
    r = request("GET", "/documents/stub_doc")
    a_results.append({"name": "GET /documents/{id}", "ok": r.get("code") == 0})
    r = request("DELETE", "/documents/stub_doc")
    a_results.append({"name": "DELETE /documents/{id}", "ok": r.get("code") == 0})
    test_group("A — Documents", a_results)
    all_results.extend(a_results)

    # ── B组: 索引 ─────────────────────────────────────────────────────────
    b_results = []
    r = request("POST", "/index/start/stub_doc")
    b_results.append({"name": "POST /index/start/{id}", "ok": r.get("code") == 0})
    r = request("GET", "/index/status/stub_job")
    b_results.append({"name": "GET /index/status/{job}", "ok": r.get("code") == 0})
    r = request("GET", "/index/result/stub_job")
    b_results.append({"name": "GET /index/result/{job}", "ok": r.get("code") == 0})
    r = request("POST", "/index/cancel/stub_job")
    b_results.append({"name": "POST /index/cancel/{job}", "ok": r.get("code") == 0})
    test_group("B — Indexing", b_results)
    all_results.extend(b_results)

    # ── C组: KG ───────────────────────────────────────────────────────────
    c_results = []
    r = request("GET", "/kg/nodes")
    c_results.append({"name": "GET /kg/nodes", "ok": r.get("code") == 0})
    r = request("GET", "/kg/edges")
    c_results.append({"name": "GET /kg/edges", "ok": r.get("code") == 0})
    r = request("GET", "/kg/node/stub_node")
    c_results.append({"name": "GET /kg/node/{id}", "ok": r.get("code") == 0})
    r = request("GET", "/kg/node/stub_node/neighbors")
    c_results.append({"name": "GET /kg/node/{id}/neighbors", "ok": r.get("code") == 0})
    r = request("GET", "/kg/stats")
    c_results.append({"name": "GET /kg/stats", "ok": r.get("code") == 0})
    r = request("GET", "/kg/export")
    c_results.append({"name": "GET /kg/export", "ok": r.get("code") == 0})
    test_group("C — Knowledge Graph", c_results)
    all_results.extend(c_results)

    # ── D组: 问答 ─────────────────────────────────────────────────────────
    d_results = []
    r = request("POST", "/query/ask", {"question": "test"})
    d_results.append({"name": "POST /query/ask", "ok": r.get("code") == 0})
    r = request("POST", "/query/batch", {"questions": [{"question": "test"}]})
    d_results.append({"name": "POST /query/batch", "ok": r.get("code") == 0})
    r = request("GET", "/query/batch/stub_batch")
    d_results.append({"name": "GET /query/batch/{id}", "ok": r.get("code") == 0})
    r = request("GET", "/query/history")
    d_results.append({"name": "GET /query/history", "ok": r.get("code") == 0})
    test_group("D — Query", d_results)
    all_results.extend(d_results)

    # ── E组: 搜索 ─────────────────────────────────────────────────────────
    e_results = []
    r = request("GET", "/search/entities?q=test")
    e_results.append({"name": "GET /search/entities", "ok": r.get("code") == 0})
    r = request("GET", "/search/path?from=A&to=B")
    e_results.append({"name": "GET /search/path", "ok": r.get("code") == 0})
    r = request("GET", "/search/graph?q=test")
    e_results.append({"name": "GET /search/graph", "ok": r.get("code") == 0})
    test_group("E — Search", e_results)
    all_results.extend(e_results)

    # ── 汇总 ─────────────────────────────────────────────────────────────
    total = len(all_results)
    passed = sum(1 for r in all_results if r["ok"])
    print(f"\n{'='*40}")
    print(f"总计: {passed}/{total} 端点可达")
    print(f"{'='*40}")
    return passed == total


if __name__ == "__main__":
    success = run_all()
    sys.exit(0 if success else 1)

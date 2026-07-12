import { useEffect, useState, useCallback, useRef } from "react";
import { apiFetch, formatBytes, formatDate } from "@/lib/utils";
import { Button } from "@/app/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/app/components/ui/card";
import { Badge } from "@/app/components/ui/badge";
import {
  Upload, FileText, Trash2, Play, Loader2, CheckCircle2, XCircle,
  AlertCircle, FileWarning, Clock, Network, Layers, Hash, ArrowRight,
  RotateCcw, Info
} from "lucide-react";
import { toast } from "sonner";

// ── Types ───────────────────────────────────────────────────────────────────

interface Document {
  doc_id: string; filename: string; format: string; size_bytes: number;
  pages: number | null; uploaded_at: string; status: string;
  language: string; enable_formula: boolean; enable_table: boolean;
}

interface ListResponse { total: number; documents: Document[]; page: number; page_size: number; }

interface IndexResult {
  job_id: string; doc_id: string; status: string; progress: number;
  stats?: { extraction_count?: number; node_count?: number; edge_count?: number };
  error?: string; created_at?: string; completed_at?: string;
}

const ALLOWED_EXTS = new Set(["pdf", "docx", "doc", "pptx", "ppt", "png", "jpg", "jpeg", "html"]);
const MAX_SIZE = 200 * 1024 * 1024;
const ACCEPT_STRING = ".pdf,.docx,.doc,.pptx,.ppt,.png,.jpg,.jpeg,.html";

const STAGE_LABELS: Record<string, string> = {
  pending: "排队中…", parsing: "解析文档页面…", extracting: "提取实体…",
  indexing: "构建知识图谱…", completed: "完成", failed: "失败", cancelled: "已取消",
};

const STATUS_COLOR: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
  indexed: "default", indexing: "secondary", failed: "destructive", parsing: "secondary",
  extracting: "secondary", pending: "outline", cancelled: "outline",
};

// ── Client-side validation ──────────────────────────────────────────────────

function validateFile(file: File): string | null {
  const ext = file.name.split(".").pop()?.toLowerCase() || "";
  if (!ALLOWED_EXTS.has(ext)) return `不支持的文件格式 .${ext}`;
  if (file.size > MAX_SIZE) return `文件超过 200MB 上限 (${(file.size / 1024 / 1024).toFixed(1)}MB)`;
  return null;
}

// ── Upload queue item ───────────────────────────────────────────────────────

interface QueueItem {
  file: File; docId?: string; jobId?: string; error?: string;
  status: "pending" | "uploading" | "uploaded" | "confirming" | "indexing" | "completed" | "failed";
  stage?: string; progress?: number;
  result?: { nodes: number; edges: number; extractions: number; time: number };
}

// ── Component ───────────────────────────────────────────────────────────────

export function Documents() {
  const [docs, setDocs] = useState<Document[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const pollTimers = useRef<Map<string, ReturnType<typeof setInterval>>>(new Map());
  const fileInputRef = useRef<HTMLInputElement>(null);

  const fetchDocs = useCallback(async () => {
    try {
      const data = await apiFetch<ListResponse>("/documents");
      setDocs(data.documents); setTotal(data.total);
    } catch { /* ignore */ } finally { setLoading(false); }
  }, []);

  useEffect(() => { fetchDocs(); }, [fetchDocs]);
  useEffect(() => { return () => { pollTimers.current.forEach((t) => clearInterval(t)); }; }, []);

  // ── File selection ──────────────────────────────────────────────────────

  const handleFiles = (files: FileList | null) => {
    if (!files) return;
    const items: QueueItem[] = [];
    for (let i = 0; i < files.length; i++) {
      const err = validateFile(files[i]);
      if (err) { toast.error(`${files[i].name}: ${err}`); continue; }
      items.push({ file: files[i], status: "pending" });
    }
    if (items.length === 0) return;
    setQueue((prev) => [...prev, ...items]);
    // Process first file immediately
    processNext(items[0]);
  };

  // ── Upload + Index pipeline for one file ────────────────────────────────

  const processNext = async (item: QueueItem) => {
    // Stage 1: Upload
    item.status = "uploading";
    setQueue((prev) => [...prev]);
    try {
      const fd = new FormData();
      fd.append("file", item.file);
      fd.append("language", "ch");
      const res = await fetch("/api/v1/documents/upload", { method: "POST", body: fd });
      const json = await res.json();
      if (json.code !== 0) throw new Error(json.msg);
      item.docId = json.data.doc_id;
      item.status = "uploaded";
      setQueue((prev) => [...prev]);
      fetchDocs();
    } catch (err: any) {
      item.status = "failed";
      item.error = err.message || "上传失败";
      setQueue((prev) => [...prev]);
      toast.error(`${item.file.name}: 上传失败`);
      return;
    }

    // Stage 1.5: Confirm — short delay then auto-start
    item.status = "confirming";
    setQueue((prev) => [...prev]);
    await new Promise((r) => setTimeout(r, 800));

    // Stage 2: Start indexing
    item.status = "indexing";
    item.stage = "pending";
    setQueue((prev) => [...prev]);
    try {
      const startRes = await apiFetch<{ job_id: string }>(`/index/start/${item.docId}`, { method: "POST" });
      item.jobId = startRes.job_id;
      setQueue((prev) => [...prev]);
      fetchDocs();

      // Stage 3-6: Poll
      startPolling(item);
    } catch (err: any) {
      item.status = "failed";
      item.error = err.message || "启动索引失败";
      setQueue((prev) => [...prev]);
      toast.error(`${item.file.name}: 启动索引失败`);
    }
  };

  const startPolling = (item: QueueItem) => {
    const interval = setInterval(async () => {
      try {
        const res = await apiFetch<IndexResult>(`/index/status/${item.jobId}`);
        item.stage = res.status;
        item.progress = res.progress;
        if (res.status === "completed") {
          clearInterval(interval);
          pollTimers.current.delete(item.jobId!);
          item.status = "completed";
          item.result = {
            nodes: res.stats?.node_count || 0,
            edges: res.stats?.edge_count || 0,
            extractions: res.stats?.extraction_count || 0,
            time: 0,
          };
          // Calculate elapsed time
          if (res.created_at && res.completed_at) {
            const t = new Date(res.completed_at).getTime() - new Date(res.created_at).getTime();
            item.result.time = Math.round(t / 1000);
          }
          setQueue((prev) => [...prev]);
          fetchDocs();
          toast.success(`${item.file.name} 索引完成: ${item.result.nodes} 节点, ${item.result.edges} 边`);
        } else if (res.status === "failed") {
          clearInterval(interval);
          pollTimers.current.delete(item.jobId!);
          item.status = "failed";
          item.error = res.error || "索引失败";
          setQueue((prev) => [...prev]);
          fetchDocs();
          toast.error(`${item.file.name}: ${res.error?.slice(0, 100) || "索引失败"}`);
        } else {
          setQueue((prev) => [...prev]);
        }
      } catch { /* ignore polling errors */ }
    }, 3000);
    pollTimers.current.set(item.jobId!, interval);
  };

  // ── Manual index ─────────────────────────────────────────────────────────

  const handleIndex = async (docId: string, filename: string) => {
    try {
      const res = await apiFetch<{ job_id: string }>(`/index/start/${docId}`, { method: "POST" });
      const item: QueueItem = {
        file: new File([], filename), docId, jobId: res.job_id,
        status: "indexing", stage: "pending",
      };
      setQueue((prev) => [...prev, item]);
      fetchDocs();
      startPolling(item);
      toast.success("索引任务已启动");
    } catch { toast.error("启动索引失败"); }
  };

  // ── Delete ───────────────────────────────────────────────────────────────

  const handleDelete = async (docId: string) => {
    try {
      await apiFetch(`/documents/${docId}`, { method: "DELETE" });
      toast.success("已删除");
      fetchDocs();
    } catch { toast.error("删除失败"); }
  };

  // ── Retry ────────────────────────────────────────────────────────────────

  const handleRetry = async (item: QueueItem) => {
    if (item.docId) { handleIndex(item.docId, item.file.name); }
    else { handleFilesFromItem(item); }
  };

  const handleFilesFromItem = (item: QueueItem) => {
    const dt = new DataTransfer();
    dt.items.add(item.file);
    if (fileInputRef.current) { fileInputRef.current.files = dt.files; }
  };

  // ── Helpers ──────────────────────────────────────────────────────────────

  const getStagePercent = (item: QueueItem): number => {
    if (!item.stage) return 0;
    if (item.stage === "parsing") return 25 + (item.progress || 0) * 30;
    if (item.stage === "extracting") return 55 + (item.progress || 0) * 20;
    if (item.stage === "indexing") return 75 + (item.progress || 0) * 20;
    if (item.stage === "completed") return 100;
    return item.progress ? item.progress * 100 : 10;
  };

  // ── Render ───────────────────────────────────────────────────────────────

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">文档管理</h1>
          <p className="text-sm text-muted-foreground mt-1">上传和管理待索引的文档</p>
        </div>
        <div className="relative">
          <Button className="relative" disabled={queue.some((q) => q.status === "uploading" || q.status === "indexing")}>
            <input ref={fileInputRef} type="file" multiple
              className="absolute inset-0 opacity-0 cursor-pointer z-10"
              accept={ACCEPT_STRING}
              onChange={(e) => handleFiles(e.target.files)}
            />
            <Upload className="mr-2 h-4 w-4" /> 上传文档
          </Button>
        </div>
      </div>

      {/* Upload queue */}
      {queue.length > 0 && (
        <Card>
          <CardHeader><CardTitle className="text-sm">处理队列</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            {queue.map((item, i) => (
              <div key={i} className="border rounded-lg p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 min-w-0">
                    <FileText className="h-4 w-4 shrink-0 text-muted-foreground" />
                    <span className="text-sm font-medium truncate">{item.file.name}</span>
                    <span className="text-xs text-muted-foreground shrink-0">{formatBytes(item.file.size)}</span>
                  </div>
                  <Badge variant={item.status === "failed" ? "destructive" : item.status === "completed" ? "default" : "secondary"}
                    className="text-[10px] shrink-0">
                    {item.status === "uploading" ? "上传中" :
                     item.status === "confirming" ? "等待确认" :
                     item.status === "indexing" ? "索引中" :
                     item.status === "completed" ? "已完成" :
                     item.status === "failed" ? "失败" : "等待中"}
                  </Badge>
                </div>

                {/* Progress bar */}
                {item.status === "indexing" && (
                  <div className="space-y-1">
                    <div className="flex justify-between text-xs text-muted-foreground">
                      <span>{STAGE_LABELS[item.stage || "pending"] || item.stage}</span>
                      <span>{Math.round(getStagePercent(item))}%</span>
                    </div>
                    <div className="w-full h-2 bg-muted rounded-full overflow-hidden">
                      <div className="h-full bg-primary rounded-full transition-all duration-500"
                        style={{ width: `${getStagePercent(item)}%` }} />
                    </div>
                  </div>
                )}

                {/* Result summary */}
                {item.status === "completed" && item.result && (
                  <div className="flex flex-wrap gap-3 text-xs">
                    <span className="flex items-center gap-1 text-muted-foreground">
                      <Network className="h-3 w-3" /> {item.result.nodes} 节点
                    </span>
                    <span className="flex items-center gap-1 text-muted-foreground">
                      <Layers className="h-3 w-3" /> {item.result.edges} 边
                    </span>
                    <span className="flex items-center gap-1 text-muted-foreground">
                      <Hash className="h-3 w-3" /> {item.result.extractions} 提取
                    </span>
                    <span className="flex items-center gap-1 text-muted-foreground">
                      <Clock className="h-3 w-3" /> {item.result.time}s
                    </span>
                  </div>
                )}

                {/* Error */}
                {item.status === "failed" && item.error && (
                  <div className="flex items-start gap-2 text-xs text-red-500 bg-red-50 dark:bg-red-950/30 rounded p-2">
                    <AlertCircle className="h-3.5 w-3.5 mt-0.5 shrink-0" />
                    <span className="flex-1">{item.error.slice(0, 200)}</span>
                    <Button variant="ghost" size="sm" className="h-6 text-xs" onClick={() => handleRetry(item)}>
                      <RotateCcw className="h-3 w-3 mr-1" /> 重试
                    </Button>
                  </div>
                )}

                {/* Confirm message */}
                {item.status === "confirming" && (
                  <div className="flex items-center gap-2 text-xs text-muted-foreground bg-muted/50 rounded p-2">
                    <Loader2 className="h-3 w-3 animate-spin" />
                    即将启动索引…
                  </div>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {/* Document list */}
      <Card>
        <CardHeader><CardTitle>已上传文档 ({total})</CardTitle></CardHeader>
        <CardContent>
          {loading ? (
            <div className="flex justify-center py-8"><Loader2 className="h-5 w-5 animate-spin" /></div>
          ) : docs.length === 0 ? (
            <div className="text-center py-8 text-muted-foreground">
              <FileText className="mx-auto h-12 w-12 mb-3 opacity-50" />
              <p>暂无文档</p>
              <p className="text-xs mt-1">点击右上角按钮上传文件</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b text-left text-muted-foreground">
                    <th className="pb-3 font-medium">文件名</th>
                    <th className="pb-3 font-medium">格式</th>
                    <th className="pb-3 font-medium">大小</th>
                    <th className="pb-3 font-medium">页数</th>
                    <th className="pb-3 font-medium">状态</th>
                    <th className="pb-3 font-medium">上传时间</th>
                    <th className="pb-3 font-medium">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {docs.map((doc) => {
                    const isActive = queue.some((q) => q.docId === doc.doc_id && q.status === "indexing");
                    return (
                      <tr key={doc.doc_id} className="border-b last:border-0">
                        <td className="py-3 max-w-[200px] truncate" title={doc.filename}>
                          {doc.filename}
                          {isActive && <Loader2 className="inline h-3 w-3 animate-spin ml-1" />}
                        </td>
                        <td className="py-3"><Badge variant="outline" className="text-[10px]">{doc.format}</Badge></td>
                        <td className="py-3 text-xs">{formatBytes(doc.size_bytes)}</td>
                        <td className="py-3 text-xs">{doc.pages ?? "—"}</td>
                        <td className="py-3">
                          <Badge variant={STATUS_COLOR[doc.status] || "outline"}>{doc.status}</Badge>
                        </td>
                        <td className="py-3 text-xs">{formatDate(doc.uploaded_at)}</td>
                        <td className="py-3 flex gap-1">
                          <Button variant="ghost" size="icon" onClick={() => handleIndex(doc.doc_id, doc.filename)}
                            title="启动索引" disabled={doc.status === "indexing"}>
                            <Play className="h-4 w-4" />
                          </Button>
                          <Button variant="ghost" size="icon" onClick={() => handleDelete(doc.doc_id)} title="删除">
                            <Trash2 className="h-4 w-4" />
                          </Button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

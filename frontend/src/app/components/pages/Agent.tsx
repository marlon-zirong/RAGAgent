import { useEffect, useState, useCallback } from "react";
import { apiFetch } from "@/lib/utils";
import { Button } from "@/app/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/app/components/ui/card";
import { Badge } from "@/app/components/ui/badge";
import { Bot, FileText, BookOpen, GitCompare, Loader2, Sparkles } from "lucide-react";
import { NodeSearchSelector } from "@/app/components/ui/NodeSearchSelector";
import { toast } from "sonner";

interface DocItem { doc_id: string; filename: string; format: string; }
interface KBItem { id: string; name: string; doc_count: number; }

export function Agent() {
  const [docs, setDocs] = useState<DocItem[]>([]);
  const [kbs, setKbs] = useState<KBItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTask, setActiveTask] = useState<string | null>(null);
  const [selectedDoc, setSelectedDoc] = useState("");
  const [selectedKb, setSelectedKb] = useState("");
  const [entityA, setEntityA] = useState("");
  const [entityB, setEntityB] = useState("");
  const [result, setResult] = useState<any>(null);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    Promise.all([
      apiFetch<DocItem[]>("/agent/documents").then(setDocs).catch(() => {}),
      apiFetch<KBItem[]>("/agent/knowledge-bases").then(setKbs).catch(() => {}),
    ]).finally(() => setLoading(false));
  }, []);

  const runTask = useCallback(async () => {
    setRunning(true); setResult(null);
    try {
      let data: any;
      if (activeTask === "document") {
        if (!selectedDoc) { toast.error("请选择文档"); setRunning(false); return; }
        data = await apiFetch("/agent/analyze-document", { method: "POST", body: JSON.stringify({ doc_id: selectedDoc }) });
      } else if (activeTask === "kb") {
        if (!selectedKb) { toast.error("请选择知识库"); setRunning(false); return; }
        data = await apiFetch("/agent/analyze-kb", { method: "POST", body: JSON.stringify({ kb_id: selectedKb }) });
      } else if (activeTask === "compare") {
        if (!entityA.trim() || !entityB.trim()) { toast.error("请输入两个实体名称"); setRunning(false); return; }
        data = await apiFetch("/agent/compare", { method: "POST", body: JSON.stringify({ entity_a: entityA.trim(), entity_b: entityB.trim() }) });
      }
      setResult(data);
    } catch (e: any) { toast.error(e.message || "分析失败"); }
    finally { setRunning(false); }
  }, [activeTask, selectedDoc, selectedKb, entityA, entityB]);

  const tasks = [
    { id: "document", icon: FileText, label: "文档分析", desc: "分析文档主题、关键实体、KG 关联" },
    { id: "kb", icon: BookOpen, label: "知识库报告", desc: "知识库领域覆盖、实体分布、关联网络" },
    { id: "compare", icon: GitCompare, label: "实体对比", desc: "对比两个实体的属性、关系、共现" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <Bot className="h-7 w-7 text-primary" />
        <div>
          <h1 className="text-2xl font-bold tracking-tight">智能体</h1>
          <p className="text-sm text-muted-foreground">任务型自主分析 — 选择任务，智能体自动执行并生成报告</p>
        </div>
      </div>

      {/* Task selection */}
      <div className="grid gap-3 md:grid-cols-3">
        {tasks.map((t) => (
          <button key={t.id}
            className={`text-left rounded-lg border p-4 transition-colors hover:bg-accent ${activeTask === t.id ? "ring-2 ring-primary bg-accent" : ""}`}
            onClick={() => { setActiveTask(t.id); setResult(null); }}
          >
            <t.icon className="h-5 w-5 mb-2 text-primary" />
            <p className="font-medium text-sm">{t.label}</p>
            <p className="text-xs text-muted-foreground mt-0.5">{t.desc}</p>
          </button>
        ))}
      </div>

      {/* Task params */}
      {activeTask && (
        <Card>
          <CardHeader><CardTitle className="text-sm flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-amber-500" />
            {tasks.find((t) => t.id === activeTask)?.label}
          </CardTitle></CardHeader>
          <CardContent className="space-y-3">
            {activeTask === "document" && (
              <select value={selectedDoc} onChange={(e) => setSelectedDoc(e.target.value)}
                className="w-full h-9 rounded-md border bg-background px-3 text-sm">
                <option value="">选择要分析的文档…</option>
                {docs.map((d) => <option key={d.doc_id} value={d.doc_id}>{d.filename}</option>)}
              </select>
            )}
            {activeTask === "kb" && (
              <select value={selectedKb} onChange={(e) => setSelectedKb(e.target.value)}
                className="w-full h-9 rounded-md border bg-background px-3 text-sm">
                <option value="">选择要分析的知识库…</option>
                {kbs.map((kb) => <option key={kb.id} value={kb.id}>{kb.name} ({kb.doc_count} 文档)</option>)}
              </select>
            )}
            {activeTask === "compare" && (
              <div className="space-y-2">
                <NodeSearchSelector placeholder="搜索并选择实体A…" value={entityA} onChange={(n) => setEntityA(n ? n.id : "")} />
                <NodeSearchSelector placeholder="搜索并选择实体B…" value={entityB} onChange={(n) => setEntityB(n ? n.id : "")} />
              </div>
            )}
            <Button onClick={runTask} disabled={running} className="w-full">
              {running ? <Loader2 className="h-4 w-4 animate-spin mr-1" /> : <Sparkles className="h-4 w-4 mr-1" />}
              {running ? "分析中…" : "开始分析"}
            </Button>
          </CardContent>
        </Card>
      )}

      {/* Results */}
      {running && (
        <Card><CardContent className="py-8 text-center text-muted-foreground">
          <Loader2 className="h-6 w-6 animate-spin mx-auto mb-2" />
          <p className="text-sm">智能体正在分析数据并生成报告…</p>
        </CardContent></Card>
      )}

      {result && (
        <div className="space-y-4">
          {/* Summary */}
          <Card>
            <CardHeader><CardTitle className="text-sm">分析报告</CardTitle></CardHeader>
            <CardContent>
              <div className="prose prose-sm max-w-none whitespace-pre-wrap text-sm leading-relaxed">
                {result.summary || "无报告内容"}
              </div>
            </CardContent>
          </Card>

          {/* Stats */}
          {"entity_count" in result && (
            <div className="grid gap-3 grid-cols-2 sm:grid-cols-4">
              <Card><CardContent className="py-3 text-center">
                <p className="text-xs text-muted-foreground">实体数</p>
                <p className="text-lg font-bold">{result.entity_count}</p>
              </CardContent></Card>
              {result.entity_types && Object.entries(result.entity_types).map(([t, c]) => (
                <Card key={t}><CardContent className="py-3 text-center">
                  <p className="text-xs text-muted-foreground">{t}</p>
                  <p className="text-lg font-bold">{c as number}</p>
                </CardContent></Card>
              ))}
            </div>
          )}

          {"document_count" in result && (
            <div className="grid gap-3 grid-cols-2 sm:grid-cols-3">
              <Card><CardContent className="py-3 text-center">
                <p className="text-xs text-muted-foreground">文档数</p>
                <p className="text-lg font-bold">{result.document_count}</p>
              </CardContent></Card>
              <Card><CardContent className="py-3 text-center">
                <p className="text-xs text-muted-foreground">实体数</p>
                <p className="text-lg font-bold">{result.entity_count}</p>
              </CardContent></Card>
            </div>
          )}

          {/* Entity comparison */}
          {"entity_a" in result && (
            <div className="grid gap-3 md:grid-cols-3">
              <Card><CardContent className="py-3">
                <p className="text-xs text-muted-foreground">实体A</p>
                <p className="font-medium">{result.entity_a.name}</p>
                <Badge variant="outline" className="text-[10px]">{result.entity_a.type}</Badge>
                <p className="text-xs text-muted-foreground mt-1">度: {result.entity_a.degree}</p>
              </CardContent></Card>
              <Card><CardContent className="py-3 text-center">
                <p className="text-xs text-muted-foreground">共同邻居</p>
                <p className="text-lg font-bold">{result.common_count}</p>
              </CardContent></Card>
              <Card><CardContent className="py-3">
                <p className="text-xs text-muted-foreground">实体B</p>
                <p className="font-medium">{result.entity_b.name}</p>
                <Badge variant="outline" className="text-[10px]">{result.entity_b.type}</Badge>
                <p className="text-xs text-muted-foreground mt-1">度: {result.entity_b.degree}</p>
              </CardContent></Card>
            </div>
          )}

          {result.common_neighbors && result.common_neighbors.length > 0 && (
            <Card>
              <CardHeader><CardTitle className="text-xs">共同关联实体</CardTitle></CardHeader>
              <CardContent>
                <div className="flex flex-wrap gap-1">
                  {result.common_neighbors.map((n: any, i: number) => (
                    <Badge key={i} variant="secondary" className="text-[10px]">{n.name} ({n.type})</Badge>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}

          {/* Top entities */}
          {result.top_entities && result.top_entities.length > 0 && (
            <Card>
              <CardHeader><CardTitle className="text-xs">Top 实体</CardTitle></CardHeader>
              <CardContent>
                <div className="space-y-1">
                  {result.top_entities.map((n: any, i: number) => (
                    <div key={i} className="flex items-center justify-between text-xs py-1 border-b last:border-0">
                      <span>{n.name}</span>
                      <Badge variant="outline" className="text-[9px]">{n.type}</Badge>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}

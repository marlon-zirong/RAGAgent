import { useEffect, useState, useCallback, useRef } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { apiFetch, getTypeLabel } from "@/lib/utils";
import { Button } from "@/app/components/ui/button";
import { Input } from "@/app/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "@/app/components/ui/card";
import { Badge } from "@/app/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/app/components/ui/tabs";
import { NodeSearchSelector } from "@/app/components/ui/NodeSearchSelector";
import { Search, Route, GitBranch, Loader2, AlertCircle, ExternalLink, MessageSquare, Network } from "lucide-react";
import { toast } from "sonner";
import * as d3 from "d3";

// ── Types ───────────────────────────────────────────────────────────────────

interface EntityNode {
  id: string; name: string; type: string; degree?: number; source_doc?: string;
}

interface PathResult {
  from_node: { name: string; id: string } | null;
  to_node: { name: string; id: string } | null;
  paths: { nodes: { name: string; type: string }[]; edges: unknown[]; length: number }[];
  total_paths: number;
}

const TYPE_COLORS: Record<string, string> = {
  TECHNOLOGY: "#3b82f6", ORGANIZATION: "#f59e0b", PERSON: "#ef4444",
  LOCATION: "#10b981", CONCEPT: "#8b5cf6",
};
const TYPE_OPTIONS = ["All", "TECHNOLOGY", "ORGANIZATION", "PERSON", "LOCATION", "CONCEPT"];

// ── Mini Preview Graph ──────────────────────────────────────────────────────

function PreviewGraph({ nodeId }: { nodeId: string }) {
  const svgRef = useRef<SVGSVGElement>(null);
  const doneRef = useRef(false);

  useEffect(() => {
    if (!nodeId || !svgRef.current) return;
    doneRef.current = false;
    const svg = d3.select(svgRef.current);
    svg.selectAll("*").remove();
    const w = svgRef.current.parentElement?.clientWidth || 400;
    const h = 250;
    svg.attr("width", w).attr("height", h);

    apiFetch<{ node: EntityNode; neighbors: EntityNode[]; edges: { source: string; target: string }[] }>(
      "/kg/nodes/" + nodeId + "/neighbors?hops=1"
    ).then((data) => {
      if (doneRef.current) return;
      doneRef.current = true;
      if (!svgRef.current) return;

      const all = [data.node, ...(data.neighbors || [])].filter(Boolean);
      all.forEach((n, i) => {
        if (i === 0) return;
        const angle = (2 * Math.PI * i) / all.length;
        const cx = w / 2 + 85 * Math.cos(angle - Math.PI / 2);
        const cy = h / 2 + 85 * Math.sin(angle - Math.PI / 2);
        svg.append("line")
          .attr("x1", w / 2).attr("y1", h / 2)
          .attr("x2", cx).attr("y2", cy)
          .attr("stroke", "#d1d5db").attr("stroke-width", 1).attr("stroke-opacity", 0.6);
      });
      all.forEach((n, i) => {
        const angle = (2 * Math.PI * i) / all.length;
        const r = i === 0 ? 0 : 85;
        const cx = w / 2 + r * Math.cos(angle - Math.PI / 2);
        const cy = h / 2 + r * Math.sin(angle - Math.PI / 2);
        const g = svg.append("g").attr("transform", "translate(" + cx + "," + cy + ")");
        g.append("circle").attr("r", i === 0 ? 10 : 7)
          .attr("fill", TYPE_COLORS[n.type] || "#6b7280")
          .attr("stroke", i === 0 ? "#f59e0b" : "#fff")
          .attr("stroke-width", i === 0 ? 3 : 1.5);
        g.append("text").text(n.name.length > 10 ? n.name.substring(0, 9) + "..." : n.name)
          .attr("x", 0).attr("y", i === 0 ? 22 : 18).attr("text-anchor", "middle")
          .attr("font-size", i === 0 ? "10px" : "8px").attr("fill", "#374151")
          .attr("pointer-events", "none");
      });
    }).catch(() => {});
    return () => { doneRef.current = true; if (svgRef.current) d3.select(svgRef.current).selectAll("*").remove(); };
  }, [nodeId]);

  return (
    <div className="border rounded-lg bg-muted/10 overflow-hidden" style={{ minHeight: 250 }}>
      <svg ref={svgRef} className="w-full" style={{ minHeight: 250 }} />
    </div>
  );
}
export function SearchPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState(searchParams.get("tab") || "entities");

  // Entity search state
  const [entityQuery, setEntityQuery] = useState(searchParams.get("q") || "");
  const [entityType, setEntityType] = useState(searchParams.get("type") || "All");
  const [entityResult, setEntityResult] = useState<{ matches: EntityNode[]; total: number } | null>(null);
  const [entityLoading, setEntityLoading] = useState(false);
  const [selectedEntity, setSelectedEntity] = useState<EntityNode | null>(null);
  const [entityError, setEntityError] = useState<string | null>(null);

  // Path search state
  const [pathFrom, setPathFrom] = useState<EntityNode | null>(null);
  const [pathTo, setPathTo] = useState<EntityNode | null>(null);
  const [maxHops, setMaxHops] = useState(3);
  const [pathResult, setPathResult] = useState<PathResult | null>(null);
  const [pathLoading, setPathLoading] = useState(false);
  const [pathError, setPathError] = useState<string | null>(null);

  // Graph search state
  const [graphQuery, setGraphQuery] = useState("");
  const [graphIncludeNeighbors, setGraphIncludeNeighbors] = useState(false);
  const [graphResult, setGraphResult] = useState<{ nodes: EntityNode[]; edges: unknown[] } | null>(null);
  const [graphLoading, setGraphLoading] = useState(false);
  const [graphError, setGraphError] = useState<string | null>(null);

  // Auto-search from URL params
  useEffect(() => {
    const q = searchParams.get("q");
    const type = searchParams.get("type");
    const tab = searchParams.get("tab");
    if (tab) setActiveTab(tab);
    if (q && activeTab === "entities") {
      setEntityQuery(q);
      if (type && type !== "All") setEntityType(type);
      setTimeout(() => doEntitySearch(q, type || undefined), 100);
    }
  }, []);

  // ── Entity Search ─────────────────────────────────────────────────────

  const doEntitySearch = useCallback(async (q?: string, type?: string) => {
    const query = q ?? entityQuery;
    if (!query.trim()) return;
    setEntityLoading(true);
    setEntityError(null);
    setSelectedEntity(null);
    try {
      const url = `/search/entities?q=${encodeURIComponent(query)}${type && type !== "All" ? `&type=${type}` : ""}`;
      const data = await apiFetch<{ matches: EntityNode[]; total: number }>(url);
      setEntityResult(data);
      setSearchParams({ q: query, type: type || "All", tab: "entities" }, { replace: true });
      if (data.total === 0) setEntityError("EMPTY");
    } catch (e) {
      setEntityError("API_ERROR");
      toast.error("搜索失败，请稍后重试");
    } finally { setEntityLoading(false); }
  }, [entityQuery, entityType]);

  // ── Path Search ───────────────────────────────────────────────────────

  const doPathSearch = useCallback(async () => {
    if (!pathFrom || !pathTo) { toast.error("请选择起点和终点实体"); return; }
    setPathLoading(true);
    setPathError(null);
    setPathResult(null);
    try {
      const data = await apiFetch<PathResult>(
        `/search/path?from=${pathFrom.id}&to=${pathTo.id}&max_hops=${maxHops}`
      );
      setPathResult(data);
      if (data.total_paths === 0) setPathError("NO_PATH");
    } catch {
      setPathError("API_ERROR");
      toast.error("路径搜索失败");
    } finally { setPathLoading(false); }
  }, [pathFrom, pathTo, maxHops]);

  // ── Graph Search ──────────────────────────────────────────────────────

  const doGraphSearch = useCallback(async () => {
    if (!graphQuery.trim()) return;
    setGraphLoading(true);
    setGraphError(null);
    setGraphResult(null);
    try {
      const data = await apiFetch<{ nodes: EntityNode[]; edges: unknown[] }>(
        `/search/graph?q=${encodeURIComponent(graphQuery)}&include_neighbors=${graphIncludeNeighbors}`
      );
      setGraphResult(data);
      if (data.nodes.length === 0) setGraphError("EMPTY");
    } catch {
      setGraphError("API_ERROR");
      toast.error("子图搜索失败");
    } finally { setGraphLoading(false); }
  }, [graphQuery, graphIncludeNeighbors]);

  // ── Mini D3 graph for subgraph results ────────────────────────────────

  const graphSvgRef = useRef<SVGSVGElement>(null);
  const graphContainerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!graphResult || graphResult.nodes.length === 0 || !graphSvgRef.current) return;
    const svg = d3.select(graphSvgRef.current);
    svg.selectAll("*").remove();
    const w = graphContainerRef.current?.clientWidth || 600;
    const h = 350;
    svg.attr("width", w).attr("height", h);

    const nd3 = graphResult.nodes.map((n) => ({ id: n.id, name: n.name, type: n.type }));
    const ids = new Set(nd3.map((n) => n.id));
    const links = (graphResult.edges as { source: string; target: string }[])
      .filter((e) => ids.has(e.source) && ids.has(e.target))
      .map((e) => ({ source: e.source, target: e.target }));

    const sim = d3.forceSimulation(nd3 as any)
      .force("link", d3.forceLink(links).id((d: any) => d.id).distance(100))
      .force("charge", d3.forceManyBody().strength(-200))
      .force("center", d3.forceCenter(w / 2, h / 2));

    const g = svg.append("g");
    svg.call(d3.zoom<any, any>().scaleExtent([0.3, 3]).on("zoom", (e) => g.attr("transform", e.transform)) as any);

    g.append("g").selectAll("line").data(links).join("line")
      .attr("stroke", "#d1d5db").attr("stroke-width", 1).attr("stroke-opacity", 0.6);

    const node = g.append("g").selectAll("g").data(nd3).join("g");
    node.append("circle").attr("r", 7)
      .attr("fill", (d: any) => TYPE_COLORS[d.type] || "#6b7280")
      .attr("stroke", "#fff").attr("stroke-width", 1.5);
    node.append("text").text((d: any) => d.name.length > 10 ? d.name.slice(0, 9) + "…" : d.name)
      .attr("x", 0).attr("y", 16).attr("text-anchor", "middle").attr("font-size", "8px").attr("fill", "#374151");

    sim.on("tick", () => {
      g.selectAll("line").attr("x1", (d: any) => d.source.x).attr("y1", (d: any) => d.source.y)
        .attr("x2", (d: any) => d.target.x).attr("y2", (d: any) => d.target.y);
      node.attr("transform", (d: any) => `translate(${d.x},${d.y})`);
    });
  }, [graphResult]);

  // ── Render ────────────────────────────────────────────────────────────

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">搜索</h1>
        <p className="text-sm text-muted-foreground mt-1">多模式实体搜索 — 实体 / 路径 / 子图</p>
      </div>

      <Tabs value={activeTab} onValueChange={(v) => { setActiveTab(v); setSearchParams({ tab: v }, { replace: true }); }} className="space-y-4">
        <TabsList>
          <TabsTrigger value="entities" className="flex items-center gap-1"><Search className="h-4 w-4" /> 实体搜索</TabsTrigger>
          <TabsTrigger value="paths" className="flex items-center gap-1"><Route className="h-4 w-4" /> 路径发现</TabsTrigger>
          <TabsTrigger value="graph" className="flex items-center gap-1"><GitBranch className="h-4 w-4" /> 子图提取</TabsTrigger>
        </TabsList>

        {/* ══════════════════ Tab 1: Entity Search ══════════════════ */}
        <TabsContent value="entities">
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="space-y-4">
              <Card>
                <CardHeader><CardTitle className="text-sm">搜索实体</CardTitle></CardHeader>
                <CardContent className="space-y-3">
                  <form onSubmit={(e) => { e.preventDefault(); doEntitySearch(); }} className="flex gap-2">
                    <Input value={entityQuery} onChange={(e) => setEntityQuery(e.target.value)} placeholder="输入实体名称..." className="flex-1" />
                    <Button type="submit" disabled={entityLoading}>
                      {entityLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
                    </Button>
                  </form>
                  <div className="flex gap-1.5 flex-wrap">
                    {TYPE_OPTIONS.map((t) => (
                      <button key={t}
                        className={`text-xs px-2 py-1 rounded-full border transition-colors ${entityType === t ? "bg-primary text-primary-foreground border-primary" : "bg-background hover:bg-accent"}`}
                        onClick={() => setEntityType(t)}
                      >{t === "All" ? "全部" : t}</button>
                    ))}
                  </div>
                </CardContent>
              </Card>

              {/* Results */}
              {entityLoading ? (
                <div className="flex justify-center py-8"><Loader2 className="h-5 w-5 animate-spin" /></div>
              ) : entityError === "EMPTY" ? (
                <Card><CardContent className="py-8 text-center text-sm text-muted-foreground space-y-2">
                  <AlertCircle className="mx-auto h-8 w-8 opacity-40" />
                  <p>未找到匹配的实体</p>
                  <p className="text-xs">试试其他关键词，或前往 <button className="text-primary underline" onClick={() => navigate("/kg")}>知识图谱</button> 浏览</p>
                </CardContent></Card>
              ) : entityError === "API_ERROR" ? (
                <Card><CardContent className="py-6 text-center text-sm text-red-500">
                  <p>搜索请求失败</p>
                  <Button variant="outline" size="sm" className="mt-2" onClick={() => doEntitySearch()}>重试</Button>
                </CardContent></Card>
              ) : entityResult && (
                <div className="space-y-2">
                  <p className="text-xs text-muted-foreground">找到 {entityResult.total} 个匹配</p>
                  {entityResult.matches.map((m) => (
                    <button key={m.id}
                      className={`w-full text-left rounded-lg border p-3 text-sm transition-colors hover:bg-accent ${selectedEntity?.id === m.id ? "ring-2 ring-primary" : ""}`}
                      onClick={() => setSelectedEntity(m)}
                    >
                      <div className="flex items-center justify-between mb-1">
                        <span className="font-medium flex items-center gap-1.5">
                          <span className="w-2 h-2 rounded-full inline-block" style={{ backgroundColor: TYPE_COLORS[m.type] || "#6b7280" }} />
                          {m.name}
                        </span>
                        <Badge variant="outline" className="text-[10px]">{getTypeLabel(m.type)}</Badge>
                      </div>
                      <div className="text-[10px] text-muted-foreground flex gap-3">
                        {m.degree != null && <span>度 {m.degree}</span>}
                        {m.source_doc && <span>来源 {m.source_doc.slice(0, 8)}</span>}
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Preview panel */}
            <div className="space-y-4">
              {selectedEntity ? (
                <>
                  <Card>
                    <CardHeader className="pb-2"><CardTitle className="text-sm flex items-center gap-2">
                      <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: TYPE_COLORS[selectedEntity.type] || "#6b7280" }} />
                      {selectedEntity.name}
                      <Badge variant="outline" className="text-[10px] ml-1">{getTypeLabel(selectedEntity.type)}</Badge>
                    </CardTitle></CardHeader>
                    <CardContent className="space-y-3">
                      <p className="text-xs text-muted-foreground">ID: {selectedEntity.id}</p>
                      <PreviewGraph nodeId={selectedEntity.id} />
                      <div className="flex gap-2">
                        <Button variant="outline" size="sm" className="text-xs" onClick={() => navigate(`/kg`)}>
                          <Network className="h-3 w-3 mr-1" /> 图谱中查看
                        </Button>
                        <Button variant="outline" size="sm" className="text-xs" onClick={() => navigate(`/qa?q=什么是${encodeURIComponent(selectedEntity.name)}`)}>
                          <MessageSquare className="h-3 w-3 mr-1" /> 询问详情
                        </Button>
                      </div>
                    </CardContent>
                  </Card>
                </>
              ) : (
                <Card><CardContent className="py-12 text-center text-sm text-muted-foreground">
                  <Network className="mx-auto h-10 w-10 mb-2 opacity-30" />
                  <p>点击左侧实体查看预览</p>
                  <p className="text-xs mt-1">将显示 1-hop 邻居子图</p>
                </CardContent></Card>
              )}
            </div>
          </div>
        </TabsContent>

        {/* ══════════════════ Tab 2: Path Search ══════════════════ */}
        <TabsContent value="paths">
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="space-y-4">
              <Card>
                <CardHeader><CardTitle className="text-sm">路径发现</CardTitle></CardHeader>
                <CardContent className="space-y-4">
                  <div className="space-y-2">
                    <label className="text-xs text-muted-foreground">起点实体</label>
                    <NodeSearchSelector placeholder="搜索起点…" value={pathFrom?.name || ""} onChange={(n) => setPathFrom(n)} />
                  </div>
                  <div className="space-y-2">
                    <label className="text-xs text-muted-foreground">终点实体</label>
                    <NodeSearchSelector placeholder="搜索终点…" value={pathTo?.name || ""} onChange={(n) => setPathTo(n)} />
                  </div>
                  <div className="space-y-2">
                    <label className="text-xs text-muted-foreground">最大跳数: {maxHops}</label>
                    <input type="range" min={1} max={5} value={maxHops} onChange={(e) => setMaxHops(Number(e.target.value))}
                      className="w-full accent-primary" />
                    <div className="flex justify-between text-[10px] text-muted-foreground"><span>1</span><span>2</span><span>3</span><span>4</span><span>5</span></div>
                  </div>
                  <Button onClick={doPathSearch} disabled={pathLoading || !pathFrom || !pathTo} className="w-full">
                    {pathLoading ? <Loader2 className="h-4 w-4 animate-spin mr-1" /> : <Route className="h-4 w-4 mr-1" />}
                    查找路径
                  </Button>
                </CardContent>
              </Card>

              {pathError === "NO_PATH" && (
                <Card><CardContent className="py-6 text-center text-sm text-muted-foreground">
                  <AlertCircle className="mx-auto h-8 w-8 mb-2 opacity-40" />
                  <p>未找到这两个实体之间的路径</p>
                  <p className="text-xs mt-1">尝试增大跳数，或选择其他实体</p>
                </CardContent></Card>
              )}
            </div>

            {/* Path results */}
            <div className="space-y-2">
              {pathLoading ? (
                <div className="flex justify-center py-12"><Loader2 className="h-5 w-5 animate-spin" /></div>
              ) : pathResult && pathResult.total_paths > 0 ? (
                <>
                  <p className="text-xs text-muted-foreground mb-2">找到 {pathResult.total_paths} 条路径（显示前 20 条）</p>
                  <div className="space-y-2 max-h-[600px] overflow-y-auto">
                    {pathResult.paths.slice(0, 20).map((path, i) => (
                      <Card key={i}>
                        <CardContent className="p-3 text-sm">
                          <p className="text-[10px] text-muted-foreground mb-1">路径 {i + 1} (长度: {path.length})</p>
                          <p className="flex flex-wrap gap-1 items-center text-xs">
                            {path.nodes.map((n, j) => (
                              <span key={j} className="inline-flex items-center gap-1">
                                <Badge variant="secondary" className="text-[10px]">{n.name}</Badge>
                                {j < path.nodes.length - 1 && <span className="text-muted-foreground">→</span>}
                              </span>
                            ))}
                          </p>
                        </CardContent>
                      </Card>
                    ))}
                  </div>
                </>
              ) : pathResult && pathResult.total_paths === 0 ? null : (
                <Card><CardContent className="py-12 text-center text-sm text-muted-foreground">
                  <Route className="mx-auto h-10 w-10 mb-2 opacity-30" />
                  <p>选择起点和终点后查找路径</p>
                </CardContent></Card>
              )}
            </div>
          </div>
        </TabsContent>

        {/* ══════════════════ Tab 3: Graph Search ══════════════════ */}
        <TabsContent value="graph">
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="space-y-4">
              <Card>
                <CardHeader><CardTitle className="text-sm">子图提取</CardTitle></CardHeader>
                <CardContent className="space-y-3">
                  <form onSubmit={(e) => { e.preventDefault(); doGraphSearch(); }} className="flex gap-2">
                    <Input value={graphQuery} onChange={(e) => setGraphQuery(e.target.value)} placeholder="输入关键词…" className="flex-1" />
                    <Button type="submit" disabled={graphLoading}>
                      {graphLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <GitBranch className="h-4 w-4" />}
                    </Button>
                  </form>
                  <label className="flex items-center gap-2 text-sm cursor-pointer">
                    <input type="checkbox" checked={graphIncludeNeighbors} onChange={(e) => setGraphIncludeNeighbors(e.target.checked)}
                      className="rounded border-gray-300" />
                    包含直接邻居
                  </label>
                </CardContent>
              </Card>

              {/* Result summary */}
              {graphResult && graphResult.nodes.length > 0 && (
                <Card>
                  <CardHeader><CardTitle className="text-sm">匹配节点 ({graphResult.nodes.length})</CardTitle></CardHeader>
                  <CardContent className="max-h-60 overflow-y-auto space-y-1">
                    {graphResult.nodes.map((n) => (
                      <div key={n.id} className="flex items-center justify-between text-xs py-1.5 border-b last:border-0">
                        <div className="flex items-center gap-1.5">
                          <span className="w-2 h-2 rounded-full" style={{ backgroundColor: TYPE_COLORS[n.type] || "#6b7280" }} />
                          <span>{n.name}</span>
                        </div>
                        <Badge variant="outline" className="text-[9px] px-1">{n.type}</Badge>
                      </div>
                    ))}
                  </CardContent>
                </Card>
              )}
              {graphError === "EMPTY" && (
                <Card><CardContent className="py-6 text-center text-sm text-muted-foreground">
                  <AlertCircle className="mx-auto h-8 w-8 mb-2 opacity-40" />
                  <p>未找到匹配的节点</p>
                </CardContent></Card>
              )}
            </div>

            {/* Graph visualization */}
            <div ref={graphContainerRef} className="border rounded-lg bg-muted/5 overflow-hidden" style={{ minHeight: 350 }}>
              {graphLoading ? (
                <div className="flex items-center justify-center h-[350px]"><Loader2 className="h-5 w-5 animate-spin" /></div>
              ) : graphResult && graphResult.nodes.length > 0 ? (
                <svg ref={graphSvgRef} className="w-full" style={{ cursor: "grab" }} />
              ) : (
                <div className="flex items-center justify-center h-[350px] text-sm text-muted-foreground">
                  <GitBranch className="h-8 w-8 mr-2 opacity-30" /> 输入关键词搜索子图
                </div>
              )}
            </div>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}

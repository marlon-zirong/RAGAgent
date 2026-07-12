import { useEffect, useState, useCallback } from "react";
import { useSearchParams } from "react-router-dom";
import { apiFetch, getTypeLabel, getTypeColor, TYPE_LABELS, TYPE_COLORS } from "@/lib/utils";
import { Card, CardContent, CardHeader, CardTitle } from "@/app/components/ui/card";
import { Badge } from "@/app/components/ui/badge";
import { Button } from "@/app/components/ui/button";
import { Input } from "@/app/components/ui/input";
import { Network, Loader2, RefreshCw, Search, Filter } from "lucide-react";
import { toast } from "sonner";
import { GraphVisualization } from "@/app/components/ui/GraphVisualization";

interface KGStats {
  total_nodes: number; total_edges: number;
  node_types: Record<string, number>;
  top_nodes: { id: string; name: string; type: string; degree: number }[];
  density?: number;
}

const TYPE_OPTIONS = Object.keys(TYPE_COLORS);

export function KGExplorer() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [stats, setStats] = useState<KGStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshKey, setRefreshKey] = useState(0);
  const [filterTypes, setFilterTypes] = useState<Set<string>>(new Set(TYPE_OPTIONS));
  const [searchQuery, setSearchQuery] = useState("");
  const [highlightNode, setHighlightNode] = useState<string | null>(searchParams.get("node") || null);
  const [searching, setSearching] = useState(false);

  const fetchStats = useCallback(() => {
    setLoading(true);
    apiFetch<KGStats>("/kg/stats").then(setStats).catch(() => {}).finally(() => setLoading(false));
  }, []);

  useEffect(() => { fetchStats(); }, [refreshKey, fetchStats]);

  const toggleType = (t: string) => {
    const next = new Set(filterTypes);
    if (next.has(t)) next.delete(t); else next.add(t);
    setFilterTypes(next);
  };

  const handleNodeSearch = async () => {
    const q = searchQuery.trim();
    if (!q) { toast.error("请输入节点名称"); return; }
    setSearching(true);
    try {
      const data = await apiFetch<{ matches: { id: string; name: string; type: string }[] }>(
        `/search/entities?q=${encodeURIComponent(q)}&limit=5`
      );
      if (data.matches && data.matches.length > 0) {
        const match = data.matches[0];
        setHighlightNode(match.id);
        setSearchParams({ node: match.id }, { replace: true });
        if (match.type && !filterTypes.has(match.type)) {
          setFilterTypes(new Set([...Array.from(filterTypes), match.type]));
        }
        toast.success(`已定位到「${match.name}」`);
      } else {
        toast.error("未找到匹配的节点");
      }
    } catch {
      toast.error("搜索失败");
    } finally { setSearching(false); }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">知识图谱</h1>
          <p className="text-sm text-muted-foreground mt-1">浏览与探索自动构建的知识图谱</p>
        </div>
        <Button variant="outline" size="sm" onClick={() => setRefreshKey((k) => k + 1)}>
          <RefreshCw className="h-4 w-4 mr-1" /> 刷新
        </Button>
      </div>

      <div className="grid gap-3 grid-cols-2 sm:grid-cols-4">
        {[
          { label: "节点总数", value: stats?.total_nodes ?? 0 },
          { label: "边总数", value: stats?.total_edges ?? 0 },
          { label: "图密度", value: stats?.density?.toFixed(4) ?? "—" },
          { label: "类型数", value: Object.keys(stats?.node_types ?? {}).length },
        ].map((s) => (
          <Card key={s.label}>
            <CardHeader className="pb-1"><CardTitle className="text-xs text-muted-foreground">{s.label}</CardTitle></CardHeader>
            <CardContent><div className="text-xl font-bold">{loading ? "…" : s.value}</div></CardContent>
          </Card>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-4">
        {/* Filter panel */}
        <div className="space-y-4 lg:col-span-1">
          <Card>
            <CardHeader className="pb-2"><CardTitle className="text-xs">搜索节点</CardTitle></CardHeader>
            <CardContent>
              <form onSubmit={(e) => { e.preventDefault(); handleNodeSearch(); }} className="flex gap-1">
                <Input value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="名称搜索…" className="h-8 text-xs" />
                <Button type="submit" size="sm" className="h-8" disabled={searching}>
                  {searching ? <Loader2 className="h-3 w-3 animate-spin" /> : <Search className="h-3 w-3" />}
                </Button>
              </form>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2"><CardTitle className="text-xs flex items-center gap-1">
              <Filter className="h-3 w-3" /> 实体类型
            </CardTitle></CardHeader>
            <CardContent className="space-y-1">
              {TYPE_OPTIONS.map((t) => (
                <label key={t} className="flex items-center gap-2 text-xs py-1 cursor-pointer hover:bg-accent rounded px-1">
                  <input type="checkbox" checked={filterTypes.has(t)} onChange={() => toggleType(t)} className="rounded" />
                  <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: getTypeColor(t) }} />
                  {getTypeLabel(t)}
                  <span className="ml-auto text-muted-foreground">{stats?.node_types?.[t] ?? 0}</span>
                </label>
              ))}
              <button className="text-xs text-primary mt-1 hover:underline" onClick={() => setFilterTypes(new Set(TYPE_OPTIONS))}>全选</button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2"><CardTitle className="text-xs">类型分布</CardTitle></CardHeader>
            <CardContent className="space-y-2">
              {TYPE_OPTIONS.map((t) => {
                const total = stats?.total_nodes || 1;
                const cnt = stats?.node_types?.[t] || 0;
                const pct = ((cnt / total) * 100).toFixed(0);
                return (
                  <div key={t} className="text-xs">
                    <div className="flex justify-between text-muted-foreground mb-0.5">
                      <span>{getTypeLabel(t)}</span><span>{cnt} ({pct}%)</span>
                    </div>
                    <div className="w-full h-1.5 bg-muted rounded-full overflow-hidden">
                      <div className="h-full rounded-full transition-all" style={{ width: `${pct}%`, backgroundColor: getTypeColor(t) }} />
                    </div>
                  </div>
                );
              })}
            </CardContent>
          </Card>
        </div>

        {/* Graph */}
        <div className="lg:col-span-2">
          <Card>
            <CardContent className="p-2">
              <GraphVisualization
                key={`${refreshKey}-${Array.from(filterTypes).join(",")}`}
                filterTypes={filterTypes}
                highlightNodeId={highlightNode}
                onNodeSelect={(node) => { setSearchParams({ node: node.id }, { replace: true }); }}
              />
            </CardContent>
          </Card>
        </div>

        {/* Top nodes */}
        <div className="space-y-4">
          <Card>
            <CardHeader><CardTitle className="text-xs">Top 节点</CardTitle></CardHeader>
            <CardContent>
              {loading ? (
                <div className="flex justify-center py-4"><Loader2 className="h-4 w-4 animate-spin" /></div>
              ) : stats?.top_nodes?.length ? (
                <div className="space-y-1 max-h-[400px] overflow-y-auto">
                  {stats.top_nodes.slice(0, 15).map((node, i) => (
                    <button key={i}
                      className="w-full flex items-center justify-between text-xs py-1.5 px-2 rounded hover:bg-accent transition-colors"
                      onClick={() => { setHighlightNode(node.id); setSearchParams({ node: node.id }, { replace: true }); }}
                    >
                      <div className="flex items-center gap-1.5 truncate mr-2">
                        <span className="text-muted-foreground shrink-0 w-4">{i + 1}</span>
                        <span className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: getTypeColor(node.type) }} />
                        <span className="truncate">{node.name}</span>
                      </div>
                      <Badge variant="outline" className="text-[9px] px-1 shrink-0">{getTypeLabel(node.type)}</Badge>
                    </button>
                  ))}
                </div>
              ) : (
                <div className="text-center py-6 text-sm text-muted-foreground">
                  <Network className="mx-auto h-8 w-8 mb-1 opacity-30" />图谱为空
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}

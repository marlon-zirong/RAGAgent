import { useEffect, useRef, useState, useCallback } from "react";
import * as d3 from "d3";
import { apiFetch, getTypeLabel, TYPE_COLORS } from "@/lib/utils";
import { Loader2 } from "lucide-react";

export interface GraphNode { id: string; name: string; type: string; degree?: number; source_doc?: string; [k: string]: unknown; }
interface GraphEdge { source: string; target: string; relation?: string; [k: string]: unknown; }
interface GraphData { nodes: GraphNode[]; edges: GraphEdge[]; }
interface Props {
  filterTypes?: Set<string>;
  highlightNodeId?: string | null;
  onNodeSelect?: (node: GraphNode) => void;
}

export function GraphVisualization({ filterTypes, highlightNodeId, onNodeSelect }: Props) {
  const svgRef = useRef<SVGSVGElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const dataRef = useRef<GraphData | null>(null);

  // Load graph
  const loadGraph = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const data = await apiFetch<GraphData>("/kg/export");
      dataRef.current = data;
      if (!data.nodes || data.nodes.length === 0) { setLoading(false); return; }
      renderGraph(data);
    } catch { setError("无法加载知识图谱"); }
    finally { setLoading(false); }
  }, [filterTypes]);

  useEffect(() => {
    loadGraph();
    return () => { if (svgRef.current) d3.select(svgRef.current).selectAll("*").remove(); };
  }, [loadGraph]);

  // Highlight effect (runs AFTER graph is rendered)
  useEffect(() => {
    if (!highlightNodeId || !dataRef.current || !svgRef.current) return;
    try {
      const svg = d3.select(svgRef.current);
      // Wait for the graph to be fully rendered (nodes need data binding)
      setTimeout(() => {
        try {
          // Find node groups: individual <g> elements that have bound data with .id
          const allGroups = svg.selectAll<SVGGElement, any>("g").filter(function() {
            return d3.select(this).datum() && (d3.select(this).datum() as any).id;
          });
          if (allGroups.empty()) return;

          const target = allGroups.filter((d: any) =>
            d.id === highlightNodeId || d.name === highlightNodeId
          );
          if (target.empty()) return;

          // Dim all
          allGroups.select("circle").attr("opacity", 0.08);
          // Highlight target
          target.select("circle").attr("opacity", 1).attr("stroke", "#f59e0b").attr("stroke-width", 4);
          // Highlight edges
          svg.selectAll<SVGLineElement, any>("line").attr("stroke-opacity", (d: any) => {
            const s = typeof d.source === "object" ? d.source.id : d.source;
            const t = typeof d.target === "object" ? d.target.id : d.target;
            return (s === highlightNodeId || t === highlightNodeId) ? 0.8 : 0.02;
          });
          // Center
          const node = target.node();
          if (node && containerRef.current) {
            const bbox = node.getBBox();
            const cw = containerRef.current.clientWidth;
            const tx = cw / 2 - bbox.x - bbox.width / 2;
            const ty = 550 / 2 - bbox.y - bbox.height / 2;
            svg.select("g").attr("transform", `translate(${tx},${ty})scale(1.5)`);
          }
        } catch (e) { /* highlight failed silently */ }
      }, 300);
    } catch (e) { /* highlight failed silently */ }
  }, [highlightNodeId]);

  const renderGraph = (data: GraphData) => {
    if (!svgRef.current || !containerRef.current) return;
    const width = containerRef.current.clientWidth || 700;
    const height = 550;
    const svg = d3.select(svgRef.current);
    svg.selectAll("*").remove();
    svg.attr("width", width).attr("height", height);

    const g = svg.append("g");
    // @ts-ignore
    svg.call(d3.zoom().scaleExtent([0.1, 4]).on("zoom", (e: any) => g.attr("transform", e.transform)));

    const visibleTypes = filterTypes && filterTypes.size > 0 ? filterTypes : new Set(Object.keys(TYPE_COLORS));
    const filteredNodes = data.nodes.filter((n) => visibleTypes.has(n.type));
    const filteredIds = new Set(filteredNodes.map((n) => n.id));
    const filteredEdges = data.edges.filter((e) => filteredIds.has(e.source) && filteredIds.has(e.target));

    type ND3 = d3.SimulationNodeDatum & { id: string; name: string; type: string; degree: number; _orig: GraphNode; };
    const simNodes: ND3[] = filteredNodes.map((n) => ({
      id: n.id, name: n.name, type: n.type, degree: n.degree || 1, _orig: n,
      x: width / 2 + (Math.random() - 0.5) * width * 0.6,
      y: height / 2 + (Math.random() - 0.5) * height * 0.6,
    }));
    const nodeById = new Map(simNodes.map((n) => [n.id, n]));
    const links = filteredEdges.filter((e) => nodeById.has(e.source) && nodeById.has(e.target))
      .map((e) => ({ source: e.source, target: e.target }));

    const sim = d3.forceSimulation(simNodes)
      .force("link", d3.forceLink<any, any>(links).id((d: any) => d.id).distance(80))
      .force("charge", d3.forceManyBody().strength(-200))
      .force("center", d3.forceCenter(width / 2, height / 2))
      .force("collision", d3.forceCollide().radius(25));

    const link = g.append("g").selectAll("line").data(links).join("line")
      .attr("stroke", "#d1d5db").attr("stroke-width", 0.8).attr("stroke-opacity", 0.5);

    const nodeG = g.append("g").selectAll("g").data(simNodes).join("g")
      // @ts-ignore
      .call(d3.drag()
        .on("start", (e: any, d: any) => { if (!e.active) sim.alphaTarget(0.3).restart(); d.fx = d.x; d.fy = d.y; })
        .on("drag", (e: any, d: any) => { d.fx = e.x; d.fy = e.y; })
        .on("end", (e: any, d: any) => { if (!e.active) sim.alphaTarget(0); d.fx = null; d.fy = null; })
      )
      .on("click", (_e: any, d: ND3) => { onNodeSelect?.(d._orig); })
      .on("mouseenter", function (_e: any, d: ND3) {
        const connected = new Set([d.id]);
        links.forEach((l: any) => {
          const s = typeof l.source === "object" ? l.source.id : l.source;
          const t = typeof l.target === "object" ? l.target.id : l.target;
          if (s === d.id) connected.add(t);
          if (t === d.id) connected.add(s);
        });
        nodeG.selectAll("circle").attr("opacity", (n: any) => connected.has(n.id) ? 1 : 0.12);
        link.attr("stroke-opacity", (l: any) => {
          const s = typeof l.source === "object" ? l.source.id : l.source;
          const t = typeof l.target === "object" ? l.target.id : l.target;
          return (s === d.id || t === d.id) ? 0.8 : 0.03;
        });
      })
      .on("mouseleave", () => {
        nodeG.selectAll("circle").attr("opacity", 1);
        link.attr("stroke-opacity", 0.5);
      });

    nodeG.append("circle")
      .attr("r", (d) => Math.max(5, Math.min(16, (d.degree || 1) * 2.5)))
      .attr("fill", (d) => TYPE_COLORS[d.type] || "#6b7280")
      .attr("stroke", "#fff").attr("stroke-width", 1.5);

    nodeG.append("text")
      .text((d) => d.name.length > 10 ? d.name.slice(0, 9) + "…" : d.name)
      .attr("x", 0).attr("y", (d) => Math.max(5, Math.min(16, (d.degree || 1) * 2.5)) + 11)
      .attr("text-anchor", "middle").attr("font-size", "8px").attr("fill", "#374151")
      .attr("pointer-events", "none").style("text-shadow", "0 1px 2px white");

    sim.on("tick", () => {
      link.attr("x1", (d: any) => d.source.x).attr("y1", (d: any) => d.source.y)
          .attr("x2", (d: any) => d.target.x).attr("y2", (d: any) => d.target.y);
      nodeG.attr("transform", (d: any) => `translate(${d.x},${d.y})`);
    });
  };

  return (
    <div ref={containerRef} className="w-full overflow-hidden rounded-lg" style={{ minHeight: 550 }}>
      {loading ? (
        <div className="flex items-center justify-center h-[550px] text-muted-foreground">
          <Loader2 className="h-5 w-5 animate-spin mr-2" /> 加载中…
        </div>
      ) : error ? (
        <div className="flex items-center justify-center h-[550px] text-red-500">{error}</div>
      ) : (
        <svg ref={svgRef} className="w-full" style={{ cursor: "grab" }} />
      )}
      <div className="flex flex-wrap gap-2 px-2 py-1.5 border-t">
        {Object.entries(TYPE_COLORS).map(([type, color]) => (
          <span key={type} className="flex items-center gap-1 text-[10px] text-muted-foreground">
            <span className="w-2 h-2 rounded-full" style={{ backgroundColor: color }} />{getTypeLabel(type)}
          </span>
        ))}
      </div>
    </div>
  );
}

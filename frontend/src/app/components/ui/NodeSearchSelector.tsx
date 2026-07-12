import { useState, useRef, useEffect } from "react";
import { apiFetch } from "@/lib/utils";
import { Input } from "@/app/components/ui/input";
import { Badge } from "@/app/components/ui/badge";
import { Loader2, Search } from "lucide-react";

interface NodeResult {
  id: string;
  name: string;
  type: string;
  degree?: number;
}

interface Props {
  placeholder?: string;
  value: string;
  onChange: (node: NodeResult | null) => void;
}

const TYPE_COLORS: Record<string, string> = {
  TECHNOLOGY: "#3b82f6",
  ORGANIZATION: "#f59e0b",
  PERSON: "#ef4444",
  LOCATION: "#10b981",
  CONCEPT: "#8b5cf6",
};

export function NodeSearchSelector({ placeholder = "搜索实体…", value, onChange }: Props) {
  const [query, setQuery] = useState(value);
  const [results, setResults] = useState<NodeResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<NodeResult | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>();

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  const search = (q: string) => {
    setQuery(q);
    if (timer.current) clearTimeout(timer.current);
    if (!q.trim()) { setResults([]); return; }
    setLoading(true);
    timer.current = setTimeout(async () => {
      try {
        const data = await apiFetch<{ query: string; matches: NodeResult[]; total: number }>(
          `/search/entities?q=${encodeURIComponent(q)}&limit=10`
        );
        setResults(data.matches || []);
        setOpen(true);
      } catch { setResults([]); }
      finally { setLoading(false); }
    }, 300);
  };

  const select = (node: NodeResult) => {
    setSelected(node);
    setQuery(node.name);
    setOpen(false);
    onChange(node);
  };

  const clear = () => {
    setSelected(null);
    setQuery("");
    setResults([]);
    onChange(null);
  };

  return (
    <div ref={ref} className="relative">
      <div className="relative">
        <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
        <Input
          value={query}
          onChange={(e) => search(e.target.value)}
          onFocus={() => results.length > 0 && setOpen(true)}
          placeholder={placeholder}
          className="pl-8 pr-8"
        />
        {selected && (
          <button
            className="absolute right-2 top-2 text-xs text-muted-foreground hover:text-foreground"
            onClick={clear}
          >
            ✕
          </button>
        )}
        {loading && <Loader2 className="absolute right-2 top-2.5 h-4 w-4 animate-spin text-muted-foreground" />}
      </div>

      {open && results.length > 0 && (
        <div className="absolute z-50 mt-1 w-full rounded-lg border bg-card shadow-lg max-h-60 overflow-y-auto">
          {results.map((n) => (
            <button
              key={n.id}
              className="w-full flex items-center gap-2 px-3 py-2 text-sm hover:bg-accent text-left"
              onClick={() => select(n)}
            >
              <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: TYPE_COLORS[n.type] || "#6b7280" }} />
              <span className="flex-1 truncate">{n.name}</span>
              <Badge variant="outline" className="text-[9px] px-1 shrink-0">{n.type}</Badge>
              {n.degree != null && <span className="text-[10px] text-muted-foreground shrink-0">度 {n.degree}</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

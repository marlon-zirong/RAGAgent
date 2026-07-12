import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/utils";
import { Badge } from "@/app/components/ui/badge";

interface HealthData {
  status: string;
  components: { name: string; status: string }[];
  version: string;
}

export function StatusBar() {
  const [health, setHealth] = useState<HealthData | null>(null);

  useEffect(() => {
    apiFetch<HealthData>("/system/health")
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  return (
    <footer className="fixed bottom-0 left-0 right-0 z-40 flex h-7 items-center gap-3 border-t bg-background px-4 text-xs text-muted-foreground">
      <span className="hidden sm:inline">RAGAgent v{health?.version || "0.1"}</span>
      <span className="hidden md:inline">·</span>
      {health ? (
        <Badge
          variant={health.status === "ok" || health.status === "healthy" ? "secondary" : "destructive"}
          className="h-5 px-1.5 text-[10px]"
        >
          {health.status === "ok" || health.status === "healthy" ? "运行中" : "异常"}
        </Badge>
      ) : (
        <Badge variant="outline" className="h-5 px-1.5 text-[10px]">
          未连接
        </Badge>
      )}
      <div className="ml-auto flex items-center gap-2">
        {health?.components.map((c) => (
          <span key={c.name} className="flex items-center gap-1">
            <span
              className={`inline-block h-1.5 w-1.5 rounded-full ${
                c.status === "ok" ? "bg-green-500" : "bg-red-500"
              }`}
            />
            <span className="hidden sm:inline">{c.name}</span>
          </span>
        ))}
      </div>
    </footer>
  );
}

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/utils";
import { Card, CardContent, CardHeader, CardTitle } from "@/app/components/ui/card";
import { Badge } from "@/app/components/ui/badge";
import { getTypeLabel } from "@/lib/utils";
import { FileText, Network, MessageSquare, Database, Activity, CheckCircle, XCircle } from "lucide-react";

interface Stats {
  total_documents: number;
  total_jobs: number;
  total_nodes: number;
  total_edges: number;
  total_queries: number;
  kg_density?: number;
}

interface HealthComp {
  name: string;
  status: string;
  detail?: string;
}

interface HealthData {
  status: string;
  components: HealthComp[];
  version: string;
}

const COMP_LABELS: Record<string, string> = {
  api: "API 服务",
  deepseek_api: "DeepSeek API",
  storage: "存储服务",
  mineru_venv: "MinerU 解析引擎",
  langextract_venv: "LangExtract 提取引擎",
};

export function Dashboard() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [health, setHealth] = useState<HealthData | null>(null);

  useEffect(() => {
    apiFetch<Stats>("/system/stats").then(setStats).catch(() => {});
    apiFetch<HealthData>("/system/health").then(setHealth).catch(() => {});
  }, []);

  const cards = [
    { title: "文档总数", value: stats?.total_documents ?? 0, icon: FileText },
    { title: "知识图谱节点", value: stats?.total_nodes ?? 0, icon: Network },
    { title: "知识图谱边", value: stats?.total_edges ?? 0, icon: Database },
    { title: "问答次数", value: stats?.total_queries ?? 0, icon: MessageSquare },
  ];

  const isHealthy = health?.status === "ok" || health?.status === "healthy";

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">仪表盘</h1>
        <p className="text-sm text-muted-foreground mt-1">RAGAgent 系统概览</p>
      </div>

      {/* Stats cards */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {cards.map((card) => (
          <Card key={card.title}>
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle className="text-sm font-medium">{card.title}</CardTitle>
              <card.icon className="h-4 w-4 text-muted-foreground" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">{card.value}</div>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Health check */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Activity className="h-5 w-5" />
            系统健康检查
            {health && (
              <Badge
                variant={isHealthy ? "secondary" : "destructive"}
                className="ml-1 text-[10px]"
              >
                {isHealthy ? "全部正常" : "部分异常"}
              </Badge>
            )}
          </CardTitle>
        </CardHeader>
        <CardContent>
          {health ? (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {health.components.map((comp) => (
                <div
                  key={comp.name}
                  className="flex items-center justify-between rounded-lg border p-3 text-sm"
                >
                  <div className="flex items-center gap-2">
                    {comp.status === "ok" ? (
                      <CheckCircle className="h-4 w-4 text-green-500 shrink-0" />
                    ) : (
                      <XCircle className="h-4 w-4 text-red-500 shrink-0" />
                    )}
                    <span>{COMP_LABELS[comp.name] || comp.name}</span>
                  </div>
                  <Badge
                    variant={comp.status === "ok" ? "secondary" : "destructive"}
                    className="text-[10px] px-1.5"
                  >
                    {comp.status === "ok" ? "OK" : "ERROR"}
                  </Badge>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-sm text-muted-foreground">加载中…</div>
          )}
        </CardContent>
      </Card>

      {/* Quick start */}
      <Card>
        <CardHeader>
          <CardTitle>快速开始</CardTitle>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground space-y-2">
          <p>1. 前往 <strong>文档管理</strong> 上传 PDF/DOCX/PPTX/图片文件</p>
          <p>2. 在文档列表中对文件启动 <strong>索引 Pipeline</strong></p>
          <p>3. 前往 <strong>知识图谱</strong> 查看自动构建的图谱</p>
          <p>4. 在 <strong>问答</strong> 页面基于图谱进行智能问答</p>
          <p>5. 使用 <strong>搜索</strong> 功能探索实体与路径</p>
        </CardContent>
      </Card>
    </div>
  );
}

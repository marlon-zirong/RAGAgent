import { useState, useRef, useEffect, useCallback } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { apiFetch } from "@/lib/utils";
import { Button } from "@/app/components/ui/button";
import { Input } from "@/app/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "@/app/components/ui/card";
import { Badge } from "@/app/components/ui/badge";
import {
  Send, MessageSquare, Loader2, History, ChevronDown, ChevronRight,
  Sparkles, Clock, ExternalLink, Network, Bot, User, Lightbulb
} from "lucide-react";
import { toast } from "sonner";

// ── Types ───────────────────────────────────────────────────────────────────

interface ToolCall {
  step: number; tool_name: string; tool_input: string; tool_output: string;
}

interface QAAnswer {
  id: string; question: string; answer: string;
  tool_calls: ToolCall[]; cited_nodes: { name: string; type: string }[];
  duration_seconds: number; timestamp: string;
}

interface HistoryItem {
  question: string; answer: string; tool_calls?: ToolCall[];
  cited_nodes?: { name: string; type: string }[]; timestamp: string;
}

const SUGGESTIONS = [
  "知识图谱中有哪些实体？",
  "有哪些技术类型的实体？",
  "帮我查一下实体之间的关系",
];

// ── Simple Markdown renderer ────────────────────────────────────────────────

function Markdown({ text }: { text: string }) {
  // Bold
  let html = text.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
  // Italic
  html = html.replace(/\*(.*?)\*/g, "<em>$1</em>");
  // Code blocks
  html = html.replace(/```(\w*)\n([\s\S]*?)```/g, "<pre class='bg-muted p-2 rounded text-xs overflow-x-auto my-1'>$2</pre>");
  // Inline code
  html = html.replace(/`([^`]+)`/g, "<code class='bg-muted px-1 rounded text-xs'>$1</code>");
  // Line breaks
  html = html.replace(/\n/g, "<br />");
  // Lists
  html = html.replace(/^### (.*$)/gm, "<h4 class='font-semibold text-sm mt-2 mb-1'>$1</h4>");
  return <span dangerouslySetInnerHTML={{ __html: html }} />;
}

// ── Component ───────────────────────────────────────────────────────────────

export function QAChat() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const [messages, setMessages] = useState<{ role: string; content: string; tool_calls?: ToolCall[]; cited_nodes?: { name: string; type: string }[] }[]>([]);
  const [input, setInput] = useState(searchParams.get("q") || "");
  const [loading, setLoading] = useState(false);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [showHistory, setShowHistory] = useState(false);
  const [kbList, setKbList] = useState<{ id: string; name: string; document_count?: number; documents?: { doc_id: string; filename: string }[] }[]>([]);
  const [selectedKbId, setSelectedKbId] = useState<string>("");
  const [selectedKbInfo, setSelectedKbInfo] = useState<{ document_count?: number; documents?: { doc_id: string; filename: string }[] } | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout>>();

  // Load history and KBs
  useEffect(() => {
    apiFetch<HistoryItem[]>("/query/history?limit=20").then(setHistory).catch(() => {});
    apiFetch<{ id: string; name: string; document_count?: number; documents?: { doc_id: string; filename: string }[] }[]>("/kb").then(setKbList).catch(() => {});
    inputRef.current?.focus();
  }, []);

  // Fetch KB details when selection changes
  useEffect(() => {
    if (!selectedKbId) { setSelectedKbInfo(null); return; }
    apiFetch<{ document_count?: number; documents?: { doc_id: string; filename: string }[] }>("/kb/" + selectedKbId)
      .then((kb) => setSelectedKbInfo(kb))
      .catch(() => {});
  }, [selectedKbId]);

  // Auto-send from URL
  useEffect(() => {
    const q = searchParams.get("q");
    if (q && messages.length === 0) {
      setInput(q);
      setTimeout(() => handleSend(q), 500);
    }
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const handleSend = useCallback(async (q?: string) => {
    const question = (q || input).trim();
    if (!question || loading) return;

    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: question }]);
    setLoading(true);

    // Build history for API
    const historyMsgs = messages
      .filter((m) => m.role === "user" || m.role === "assistant")
      .slice(-6) // Last 3 turns
      .map((m) => ({ role: m.role, content: m.content }));

    // Timeout
    const timeoutPromise = new Promise<never>((_, reject) =>
      setTimeout(() => reject(new Error("TIMEOUT")), 60000)
    );

    try {
      const result = await Promise.race([
        apiFetch<QAAnswer>("/query/ask", {
          method: "POST",
          body: JSON.stringify({ 
            question, 
            history: historyMsgs.length > 0 ? historyMsgs : undefined,
            kb_id: selectedKbId || undefined,
          }),
        }),
        timeoutPromise,
      ]) as QAAnswer;

      setMessages((prev) => [...prev, {
        role: "assistant",
        content: result.answer,
        tool_calls: result.tool_calls || [],
        cited_nodes: result.cited_nodes || [],
      }]);

      // Refresh history
      apiFetch<HistoryItem[]>("/query/history?limit=20").then(setHistory).catch(() => {});
    } catch (err: any) {
      if (err.message === "TIMEOUT") {
        toast.warning("请求超时，请重试");
      } else {
        toast.error("问答请求失败");
      }
      setMessages((prev) => [...prev, {
        role: "assistant",
        content: err.message === "TIMEOUT"
          ? "抱歉，请求超时了。请重试或简化问题。"
          : "抱歉，处理您的请求时出现错误。",
      }]);
    } finally {
      setLoading(false);
    }
  }, [input, loading, messages]);

  const loadHistoryItem = (item: HistoryItem) => {
    setMessages([
      { role: "user", content: item.question },
      { role: "assistant", content: item.answer, tool_calls: item.tool_calls, cited_nodes: item.cited_nodes },
    ]);
    setShowHistory(false);
  };

  // ── Render ─────────────────────────────────────────────────────────────

  const hasMessages = messages.length > 0;

  return (
    <div className="flex gap-4 h-[calc(100vh-10rem)]">
      {/* History sidebar */}
      {showHistory && (
        <div className="w-64 shrink-0 border rounded-lg bg-card overflow-y-auto">
          <div className="p-3 border-b sticky top-0 bg-card z-10">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium flex items-center gap-1"><History className="h-3 w-3" /> 历史</span>
              <button className="text-xs text-muted-foreground hover:text-foreground" onClick={() => setShowHistory(false)}>关闭</button>
            </div>
          </div>
          {history.length === 0 ? (
            <div className="p-4 text-xs text-muted-foreground text-center">暂无历史记录</div>
          ) : (
            <div className="space-y-0.5 p-2">
              {history.map((item, i) => (
                <button key={i} className="w-full text-left p-2 rounded hover:bg-accent text-xs transition-colors"
                  onClick={() => loadHistoryItem(item)}>
                  <div className="truncate font-medium">{item.question}</div>
                  <div className="truncate text-muted-foreground mt-0.5">{item.answer.slice(0, 60)}</div>
                  <div className="text-[10px] text-muted-foreground mt-0.5">{item.timestamp?.slice(0, 10)}</div>
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Main chat area */}
      <div className="flex-1 flex flex-col min-w-0">
        <Card className="flex flex-col flex-1">
          <CardHeader className="border-b py-3 px-4">
            <div className="flex items-center justify-between">
              <CardTitle className="flex items-center gap-2 text-sm">
                <MessageSquare className="h-4 w-4" />
                对话
              </CardTitle>
              <div className="flex items-center gap-2">
                <button className="text-xs text-muted-foreground hover:text-foreground flex items-center gap-1"
                  onClick={() => setShowHistory(!showHistory)}>
                  <History className="h-3 w-3" /> 历史
                </button>
                <button className="text-xs text-muted-foreground hover:text-foreground"
                  onClick={() => { setMessages([]); setInput(""); inputRef.current?.focus(); }}>
                  清空
                </button>
              </div>
            </div>
          </CardHeader>

          <CardContent className="flex-1 overflow-y-auto p-4 space-y-4">
            {/* Welcome / Suggested prompts */}
            {!hasMessages && !loading && (
              <div className="py-8 text-center space-y-4">
                <Bot className="mx-auto h-12 w-12 text-muted-foreground/40" />
                <p className="text-sm text-muted-foreground">基于知识图谱的智能问答助手</p>
                <div className="flex flex-wrap justify-center gap-2 max-w-md mx-auto">
                  {SUGGESTIONS.map((s, i) => (
                    <button key={i}
                      className="text-xs px-3 py-1.5 rounded-full border bg-background hover:bg-accent transition-colors flex items-center gap-1"
                      onClick={() => { setInput(s); inputRef.current?.focus(); }}>
                      <Lightbulb className="h-3 w-3 text-amber-500" /> {s}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Messages */}
            {messages.map((msg, i) => (
              <div key={i} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
                <div className={`max-w-[85%] rounded-lg px-4 py-2.5 text-sm ${
                  msg.role === "user"
                    ? "bg-primary text-primary-foreground"
                    : "bg-muted border"
                }`}>
                  {msg.role === "assistant" && <Bot className="h-4 w-4 mb-1 text-muted-foreground" />}
                  <div className="whitespace-pre-wrap leading-relaxed">
                    <Markdown text={msg.content} />
                  </div>

                  {/* Tool Calls */}
                  {msg.tool_calls && msg.tool_calls.length > 0 && (
                    <details className="mt-2">
                      <summary className="text-xs text-muted-foreground cursor-pointer hover:text-foreground flex items-center gap-1">
                        <ChevronRight className="h-3 w-3" /> 工具调用 ({msg.tool_calls.length} 步)
                      </summary>
                      <div className="mt-1 space-y-1">
                        {msg.tool_calls.map((tc, j) => (
                          <div key={j} className="bg-muted/50 rounded p-2 text-xs font-mono">
                            <div className="text-muted-foreground">步骤 {tc.step}: {tc.tool_name}</div>
                            <div className="text-blue-600 dark:text-blue-400 mt-0.5">输入: {tc.tool_input}</div>
                            <div className="text-green-600 dark:text-green-400 mt-0.5 truncate" title={tc.tool_output}>输出: {tc.tool_output?.slice(0, 100)}</div>
                          </div>
                        ))}
                      </div>
                    </details>
                  )}

                  {/* Cited Nodes */}
                  {msg.cited_nodes && msg.cited_nodes.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1">
                      {msg.cited_nodes.map((node, j) => (
                        <Badge key={j} variant="outline" className="text-[10px] cursor-pointer hover:bg-accent"
                          onClick={() => navigate(`/kg?node=${encodeURIComponent(node.name)}`)}>
                          <Network className="h-2.5 w-2.5 mr-1" /> {node.name} ({node.type})
                        </Badge>
                      ))}
                    </div>
                  )}

                  {/* Duration */}
                  {msg.role === "assistant" && "duration_seconds" in msg && (msg as any).duration_seconds && (
                    <div className="mt-1 text-[10px] text-muted-foreground flex items-center gap-1">
                      <Clock className="h-2.5 w-2.5" /> {(msg as any).duration_seconds.toFixed(1)}s
                    </div>
                  )}
                </div>
              </div>
            ))}

            {/* Thinking animation */}
            {loading && (
              <div className="flex justify-start">
                <div className="bg-muted border rounded-lg px-4 py-3">
                  <div className="flex items-center gap-2 text-sm text-muted-foreground">
                    <div className="flex gap-1">
                      <span className="w-2 h-2 bg-primary rounded-full animate-bounce" style={{ animationDelay: "0ms" }} />
                      <span className="w-2 h-2 bg-primary rounded-full animate-bounce" style={{ animationDelay: "150ms" }} />
                      <span className="w-2 h-2 bg-primary rounded-full animate-bounce" style={{ animationDelay: "300ms" }} />
                    </div>
                    <span>思考中</span>
                  </div>
                </div>
              </div>
            )}

            <div ref={bottomRef} />
          </CardContent>

          {/* Input */}
          <div className="border-t p-3 space-y-2">
            <form onSubmit={(e) => { e.preventDefault(); handleSend(); }} className="flex gap-2">
              <Input ref={inputRef as any}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="输入你的问题…"
                disabled={loading}
                className="flex-1"
              />
              <Button type="submit" disabled={loading || !input.trim()}>
                {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
              </Button>
            </form>
            {kbList.length > 0 && (
              <div className="space-y-1.5">
                <div className="flex items-center gap-2 text-xs">
                  <label className="text-muted-foreground shrink-0">关联知识库：</label>
                  <select
                    value={selectedKbId}
                    onChange={(e) => setSelectedKbId(e.target.value)}
                    className="flex-1 h-7 rounded border bg-background px-2 text-xs cursor-pointer hover:bg-accent"
                  >
                    <option value="">不限（全部知识图谱）</option>
                    {kbList.map((kb) => (
                      <option key={kb.id} value={kb.id}>
                        {kb.name} ({kb.document_count ?? 0} 文档)
                      </option>
                    ))}
                  </select>
                  {selectedKbId && (
                    <button className="text-muted-foreground hover:text-foreground shrink-0" onClick={() => { setSelectedKbId(""); setSelectedKbInfo(null); }}>✕</button>
                  )}
                </div>
                {selectedKbInfo && selectedKbInfo.documents && selectedKbInfo.documents.length > 0 && (
                  <div className="text-xs text-muted-foreground bg-muted/50 rounded p-2 space-y-0.5">
                    <p>包含 {selectedKbInfo.documents.length} 个文档：</p>
                    {selectedKbInfo.documents.map((doc) => (
                      <div key={doc.doc_id} className="truncate pl-2 border-l-2 border-primary/30">
                        {doc.filename}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}

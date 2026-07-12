import { useEffect, useState, useCallback } from "react";
import { apiFetch, formatDate } from "@/lib/utils";
import { Button } from "@/app/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/app/components/ui/card";
import { Badge } from "@/app/components/ui/badge";
import { Input } from "@/app/components/ui/input";
import {
  Database, Plus, Trash2, Edit3, X, Check, Loader2, FileText,
  FolderOpen, BookOpen, ChevronRight, ChevronDown
} from "lucide-react";
import { toast } from "sonner";

interface KB {
  id: string; name: string; description: string;
  document_ids: string[]; document_count?: number;
  documents?: { doc_id: string; filename: string; format: string; status?: string }[];
  created_at: string; updated_at: string;
}

interface Doc {
  doc_id: string; filename: string; format: string; status: string;
}

export function KnowledgeBase() {
  const [kbs, setKbs] = useState<KB[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [docList, setDocList] = useState<Doc[]>([]);
  const [selectedDocs, setSelectedDocs] = useState<Set<string>>(new Set());
  const [addingDocs, setAddingDocs] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");

  const fetchKbs = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiFetch<KB[]>("/kb");
      setKbs(data);
    } catch { /* ignore */ }
    finally { setLoading(false); }
  }, []);

  const fetchDocs = useCallback(async () => {
    try {
      const data = await apiFetch<{ documents: Doc[] }>("/documents");
      setDocList(data.documents || []);
    } catch { /* ignore */ }
  }, []);

  useEffect(() => { fetchKbs(); fetchDocs(); }, [fetchKbs, fetchDocs]);

  const handleCreate = async () => {
    if (!newName.trim()) { toast.error("请输入知识库名称"); return; }
    try {
      await apiFetch("/kb", { method: "POST", body: JSON.stringify({ name: newName.trim(), description: newDesc.trim() }) });
      toast.success("知识库已创建");
      setNewName(""); setNewDesc(""); setShowCreate(false);
      fetchKbs();
    } catch { toast.error("创建失败"); }
  };

  const handleDelete = async (id: string, name: string) => {
    if (!confirm(`确定删除知识库「${name}」？`)) return;
    try {
      await apiFetch(`/kb/${id}`, { method: "DELETE" });
      toast.success("已删除");
      fetchKbs();
    } catch { toast.error("删除失败"); }
  };

  const handleUpdate = async (id: string) => {
    if (!editName.trim()) return;
    try {
      await apiFetch(`/kb/${id}`, { method: "PUT", body: JSON.stringify({ name: editName.trim() }) });
      toast.success("已更新");
      setEditingId(null);
      fetchKbs();
    } catch { toast.error("更新失败"); }
  };

  const handleAddDocs = async (kbId: string) => {
    if (selectedDocs.size === 0) { toast.error("请选择文档"); return; }
    try {
      await apiFetch(`/kb/${kbId}/documents`, {
        method: "POST",
        body: JSON.stringify({ document_ids: Array.from(selectedDocs) }),
      });
      toast.success("文档已添加");
      setSelectedDocs(new Set());
      setAddingDocs(false);
      fetchKbs();
    } catch { toast.error("添加失败"); }
  };

  const handleRemoveDoc = async (kbId: string, docId: string) => {
    try {
      await apiFetch(`/kb/${kbId}/documents/${docId}`, { method: "DELETE" });
      toast.success("已移除");
      fetchKbs();
    } catch { toast.error("移除失败"); }
  };

  const toggleExpand = (kb: KB) => {
    if (expandedId === kb.id) {
      setExpandedId(null);
      setAddingDocs(false);
    } else {
      setExpandedId(kb.id);
      setAddingDocs(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">关联知识库</h1>
          <p className="text-sm text-muted-foreground mt-1">将文档组合为知识库，用于智能问答的关联匹配</p>
        </div>
        <Button onClick={() => setShowCreate(!showCreate)}>
          <Plus className="mr-2 h-4 w-4" /> 新建知识库
        </Button>
      </div>

      {/* Create form */}
      {showCreate && (
        <Card>
          <CardContent className="pt-4 space-y-3">
            <Input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="知识库名称" />
            <Input value={newDesc} onChange={(e) => setNewDesc(e.target.value)} placeholder="描述（可选）" />
            <div className="flex gap-2">
              <Button size="sm" onClick={handleCreate}><Check className="h-4 w-4 mr-1" /> 创建</Button>
              <Button size="sm" variant="outline" onClick={() => setShowCreate(false)}>取消</Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* KB list */}
      {loading ? (
        <div className="flex justify-center py-12"><Loader2 className="h-5 w-5 animate-spin" /></div>
      ) : kbs.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center text-muted-foreground">
            <BookOpen className="mx-auto h-12 w-12 mb-3 opacity-40" />
            <p>暂无知识库</p>
            <p className="text-xs mt-1">点击右上角创建第一个知识库</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {kbs.map((kb) => (
            <Card key={kb.id}>
              <CardContent className="p-0">
                {/* Header row */}
                <div className="flex items-center justify-between p-4 cursor-pointer hover:bg-accent/50"
                  onClick={() => toggleExpand(kb)}>
                  <div className="flex items-center gap-3 min-w-0">
                    {expandedId === kb.id ? <ChevronDown className="h-4 w-4 shrink-0" /> : <ChevronRight className="h-4 w-4 shrink-0" />}
                    <FolderOpen className="h-5 w-5 text-primary shrink-0" />
                    <div className="min-w-0">
                      {editingId === kb.id ? (
                        <form onSubmit={(e) => { e.preventDefault(); handleUpdate(kb.id); }}
                          className="flex gap-1" onClick={(e) => e.stopPropagation()}>
                          <Input value={editName} onChange={(e) => setEditName(e.target.value)} className="h-7 text-sm w-48" />
                          <Button type="submit" size="sm" className="h-7"><Check className="h-3 w-3" /></Button>
                          <Button size="sm" variant="outline" className="h-7" onClick={() => setEditingId(null)}><X className="h-3 w-3" /></Button>
                        </form>
                      ) : (
                        <>
                          <span className="font-medium text-sm">{kb.name}</span>
                          {kb.description && <p className="text-xs text-muted-foreground truncate">{kb.description}</p>}
                        </>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-3 shrink-0">
                    <Badge variant="outline" className="text-[10px]">{kb.document_count || 0} 文档</Badge>
                    <div className="flex gap-0.5" onClick={(e) => e.stopPropagation()}>
                      <Button variant="ghost" size="icon" className="h-7 w-7"
                        onClick={() => { setEditingId(kb.id); setEditName(kb.name); }}>
                        <Edit3 className="h-3.5 w-3.5" />
                      </Button>
                      <Button variant="ghost" size="icon" className="h-7 w-7 text-red-500"
                        onClick={() => handleDelete(kb.id, kb.name)}>
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  </div>
                </div>

                {/* Expanded content */}
                {expandedId === kb.id && (
                  <div className="border-t px-4 py-3 space-y-3">
                    {/* Document list */}
                    {kb.documents && kb.documents.length > 0 && (
                      <div className="space-y-1">
                        <p className="text-xs text-muted-foreground">关联文档：</p>
                        {kb.documents.map((doc) => (
                          <div key={doc.doc_id} className="flex items-center justify-between text-xs py-1.5 px-2 rounded hover:bg-accent/50">
                            <div className="flex items-center gap-2 min-w-0">
                              <FileText className="h-3 w-3 shrink-0 text-muted-foreground" />
                              <span className="truncate">{doc.filename}</span>
                              <Badge variant="outline" className="text-[9px] px-1">{doc.format}</Badge>
                              {doc.status && <Badge className="text-[9px] px-1"
                                variant={doc.status === "indexed" ? "default" : "outline"}>{doc.status}</Badge>}
                            </div>
                            <Button variant="ghost" size="icon" className="h-6 w-6 text-red-400"
                              onClick={() => handleRemoveDoc(kb.id, doc.doc_id)}>
                              <X className="h-3 w-3" />
                            </Button>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Add documents */}
                    {addingDocs ? (
                      <div className="space-y-2 border rounded p-3 bg-muted/30">
                        <p className="text-xs font-medium">选择要添加的文档：</p>
                        <div className="max-h-40 overflow-y-auto space-y-1">
                          {docList
                            .filter((d) => !kb.document_ids?.includes(d.doc_id))
                            .map((doc) => (
                              <label key={doc.doc_id} className="flex items-center gap-2 text-xs py-1 px-1 rounded hover:bg-accent cursor-pointer">
                                <input type="checkbox" checked={selectedDocs.has(doc.doc_id)}
                                  onChange={() => {
                                    const next = new Set(selectedDocs);
                                    if (next.has(doc.doc_id)) next.delete(doc.doc_id); else next.add(doc.doc_id);
                                    setSelectedDocs(next);
                                  }} className="rounded" />
                                <FileText className="h-3 w-3 text-muted-foreground" />
                                <span className="truncate">{doc.filename}</span>
                                <Badge variant="outline" className="text-[9px] px-1">{doc.format}</Badge>
                              </label>
                            ))}
                          {docList.filter((d) => !kb.document_ids?.includes(d.doc_id)).length === 0 && (
                            <p className="text-xs text-muted-foreground py-2 text-center">所有文档已添加</p>
                          )}
                        </div>
                        <div className="flex gap-2">
                          <Button size="sm" className="h-7 text-xs" onClick={() => handleAddDocs(kb.id)}>
                            <Plus className="h-3 w-3 mr-1" /> 添加
                          </Button>
                          <Button size="sm" variant="outline" className="h-7 text-xs" onClick={() => setAddingDocs(false)}>取消</Button>
                        </div>
                      </div>
                    ) : (
                      <Button size="sm" variant="outline" className="h-7 text-xs" onClick={() => setAddingDocs(true)}>
                        <Plus className="h-3 w-3 mr-1" /> 添加文档
                      </Button>
                    )}
                  </div>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

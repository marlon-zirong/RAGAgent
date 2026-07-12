import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AppLayout } from "@/app/components/layout/AppLayout";
import { Dashboard } from "@/app/components/pages/Dashboard";
import { Documents } from "@/app/components/pages/Documents";
import { KGExplorer } from "@/app/components/pages/KGExplorer";
import { Agent } from "@/app/components/pages/Agent";
import { KnowledgeBase } from "@/app/components/pages/KnowledgeBase";
import { QAChat } from "@/app/components/pages/QAChat";
import { SearchPage } from "@/app/components/pages/SearchPage";

export function AppRoutes() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<AppLayout />}>
          <Route index element={<Dashboard />} />
          <Route path="documents" element={<Documents />} />
          <Route path="kg" element={<KGExplorer />} />
          <Route path="agent" element={<Agent />} />
          <Route path="knowledge-base" element={<KnowledgeBase />} />
          <Route path="qa" element={<QAChat />} />
          <Route path="search" element={<SearchPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

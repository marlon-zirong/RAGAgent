import { Link } from "react-router-dom";
import { Hexagon, Menu } from "lucide-react";
import { Button } from "@/app/components/ui/button";

interface HeaderProps {
  onMenuToggle: () => void;
}

export function Header({ onMenuToggle }: HeaderProps) {
  return (
    <header className="sticky top-0 z-50 flex h-14 items-center gap-4 border-b bg-background px-4 lg:px-6">
      <Button variant="ghost" size="icon" className="lg:hidden" onClick={onMenuToggle}>
        <Menu className="h-5 w-5" />
      </Button>
      <Link to="/" className="flex items-center gap-2 font-semibold">
        <Hexagon className="h-6 w-6 text-primary" />
        <span className="hidden sm:inline">RAGAgent</span>
      </Link>
      <div className="ml-auto flex items-center gap-2 text-sm text-muted-foreground">
        <span>多模态 RAG 问答系统 v0.1</span>
      </div>
    </header>
  );
}

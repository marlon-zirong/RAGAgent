import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function apiBaseUrl(): string {
  return "/api/v1";
}

export async function apiFetch<T>(
  path: string,
  options?: RequestInit
): Promise<T> {
  const url = `${apiBaseUrl()}${path}`;
  const res = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...options?.headers,
    },
    ...options,
  });
  const json = await res.json();
  if (json.code !== 0) {
    throw new Error(json.msg || "API error");
  }
  return json.data as T;
}

export function formatBytes(bytes: number): string {
  if (bytes === 0) return "0 B";
  const k = 1024;
  const sizes = ["B", "KB", "MB", "GB"];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("zh-CN");
}


// ─── Entity type helpers ────────────────────────────────────────────────────

export const TYPE_LABELS: Record<string, string> = {
  TECHNOLOGY: "技术",
  ORGANIZATION: "组织",
  PERSON: "人物",
  LOCATION: "地点",
  CONCEPT: "概念",
};

export const TYPE_COLORS: Record<string, string> = {
  TECHNOLOGY: "#3b82f6",
  ORGANIZATION: "#f59e0b",
  PERSON: "#ef4444",
  LOCATION: "#10b981",
  CONCEPT: "#8b5cf6",
};

export function getTypeLabel(type: string): string {
  return TYPE_LABELS[type] || type;
}

export function getTypeColor(type: string): string {
  return TYPE_COLORS[type] || "#6b7280";
}
import axios from "axios";
import type { components, paths } from "./generated";

const http = axios.create({
  baseURL: "/",
  headers: { "Content-Type": "application/json" },
});

http.interceptors.request.use((config) => {
  const token = localStorage.getItem("access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

http.interceptors.response.use(
  (r) => r,
  (error) => {
    if (axios.isAxiosError(error) && error.response?.status === 401) {
      localStorage.removeItem("access_token");
    }
    return Promise.reject(error);
  },
);

type LoginRequest = components["schemas"]["LoginRequest"];
type LoginResponse = components["schemas"]["LoginResponse"];
type ChatHistoryResponse = components["schemas"]["ChatHistoryResponse"];
type SessionResponse = components["schemas"]["SessionResponse"];
type ReportSummaryResponse = components["schemas"]["ReportSummaryResponse"];
type ReportSummaryRequest = components["schemas"]["ReportSummaryRequest"];
type KnowledgeUploadResponse = components["schemas"]["KnowledgeUploadResponse"];
type KnowledgeTaskStatusResponse = components["schemas"]["KnowledgeTaskStatusResponse"];
type ChatHistoryParams =
  paths["/api/v1/chat/history"]["get"]["parameters"]["query"];
type TemplateType = ReportSummaryRequest["template_type"];

export async function login(data: LoginRequest): Promise<LoginResponse> {
  const res = await http.post<LoginResponse>("/api/v1/auth/login", {
    username: data.username,
    password: data.password,
  });
  return res.data;
}

export async function fetchChatHistory(
  params: ChatHistoryParams,
): Promise<ChatHistoryResponse> {
  const res = await http.get<ChatHistoryResponse>("/api/v1/chat/history", {
    params,
  });
  return res.data;
}

export async function createSession(customerId: string): Promise<SessionResponse> {
  const res = await http.post<SessionResponse>("/api/v1/chat/sessions", {
    customer_id: customerId,
  });
  return res.data;
}

export async function summarizeReport(
  sessionId: string,
  templateType: TemplateType,
): Promise<ReportSummaryResponse> {
  const res = await http.post<ReportSummaryResponse>("/api/v1/reports/summarize", {
    session_id: sessionId,
    template_type: templateType,
  });
  return res.data;
}

export async function exportReportDocx(reportId: string): Promise<void> {
  const res = await http.get<Blob>(`/api/v1/reports/${reportId}/export`, {
    responseType: "blob",
  });
  const blob = new Blob([res.data], {
    type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${reportId}.docx`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export async function uploadKnowledge(file: File): Promise<KnowledgeUploadResponse> {
  // 上传走原生 fetch（不用全局 axios 实例），避免 axios 默认
  // "Content-Type: application/json" 头与 multipart FormData 冲突（422 根因）。
  // fetch 传 FormData 会自动生成带 boundary 的 multipart 头。
  const token = localStorage.getItem("access_token");
  const res = await fetch("/api/v1/knowledge/upload", {
    method: "POST",
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: (() => { const f = new FormData(); f.append("file", file); return f; })(),
  });
  if (!res.ok) throw new Error("上传失败");
  return res.json();
}

export async function fetchKnowledgeTaskStatus(
  taskId: string,
): Promise<KnowledgeTaskStatusResponse> {
  const res = await http.get<KnowledgeTaskStatusResponse>(
    `/api/v1/knowledge/tasks/${taskId}`,
  );
  return res.data;
}

export interface SSEChunk {
  type: "chunk";
  content: string;
  message_id: string;
}

export interface SSEDone {
  type: "done";
  message_id: string;
}

export type SSEEvent = SSEChunk | SSEDone;

export async function* streamChat(
  sessionId: string,
  content: string,
): AsyncGenerator<SSEEvent, void, undefined> {
  const token = localStorage.getItem("access_token");
  // 流式接口的后端地址按环境自适应：
  // - 生产（Nginx 部署，import.meta.env.PROD=true）：走相对路径 /api，由 Nginx 反代
  //   并关闭缓冲（见 nginx.conf 的 proxy_buffering off）。
  // - 本地开发：直连后端 8000，绕过 Vite dev 代理对 SSE 的缓冲。
  const backendBase = import.meta.env.PROD
    ? ""
    : (import.meta.env.VITE_BACKEND_URL ?? "http://127.0.0.1:8000");
  const response = await fetch(
    `${backendBase}/api/v1/chat/sessions/${sessionId}/stream`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ content }),
    },
  );

  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    const detail = err?.detail;
    const msg =
      (typeof detail === "string" && detail) ||
      detail?.error?.message ||
      err?.message ||
      "请求失败";
    throw new Error(msg);
  }

  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });

    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";

    for (const part of parts) {
      const line = part.trim();
      if (line.startsWith("data: ")) {
        const json = line.slice(6);
        try {
          yield JSON.parse(json) as SSEEvent;
        } catch {
          // 忽略解析失败的行
        }
      }
    }
  }
}

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

interface RequestOptions extends RequestInit {
  params?: Record<string, string>;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { params, ...init } = options;

  let url = `${BASE_URL}${path}`;
  if (params) {
    const searchParams = new URLSearchParams(params);
    url += `?${searchParams.toString()}`;
  }

  const res = await fetch(url, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init.headers,
    },
  });

  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: "Request failed" }));
    throw new Error(error.detail || `HTTP ${res.status}`);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return res.json();
}

export const api = {
  get: <T>(path: string, options?: RequestOptions) => request<T>(path, options),
  post: <T>(path: string, body: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "POST", body: JSON.stringify(body) }),
  put: <T>(path: string, body: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "PUT", body: JSON.stringify(body) }),
  patch: <T>(path: string, body: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "PATCH", body: JSON.stringify(body) }),
  delete: <T>(path: string, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "DELETE" }),
};

// ---- Convenience wrappers for AI endpoints ----

import type {
  PlanRequest,
  PlanResponse,
  ScheduleRequest,
  ScheduleResponse,
  ScheduleListResponse,
  AssignmentListResponse,
  ImportResponse,
  ScheduleImageResponse,
  ScheduleBatchRequest,
  AssignmentImageResponse,
  AssignmentBatchRequest,
  AgentChatResponse,
} from "./types";

export async function generatePlan(data: PlanRequest): Promise<PlanResponse> {
  return api.post<PlanResponse>("/generate-plan", data);
}

export async function analyzeSchedule(data: ScheduleRequest): Promise<ScheduleResponse> {
  return api.post<ScheduleResponse>("/scheduler/analyze", data);
}

// ---- Schedule & Assignment ----

export async function fetchSchedules(): Promise<ScheduleListResponse> {
  return api.get<ScheduleListResponse>("/schedule/");
}

export async function fetchAssignments(): Promise<AssignmentListResponse> {
  return api.get<AssignmentListResponse>("/assignments/");
}

export async function uploadFile<T = ImportResponse>(
  path: string,
  file: File,
): Promise<T> {
  const formData = new FormData();
  formData.append("file", file);

  const url = `${BASE_URL}${path}`;
  const res = await fetch(url, { method: "POST", body: formData });
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: "上传失败" }));
    throw new Error(error.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function importScheduleExcel(file: File): Promise<ImportResponse> {
  return uploadFile<ImportResponse>("/schedule/import", file);
}

export async function importAssignmentExcel(file: File): Promise<ImportResponse> {
  return uploadFile<ImportResponse>("/assignments/import", file);
}

// ---- Image Import ----

export async function uploadScheduleImage(
  file: File,
): Promise<ScheduleImageResponse> {
  return uploadFile<ScheduleImageResponse>("/schedule/import-image", file);
}

export async function uploadAssignmentImage(
  file: File,
): Promise<AssignmentImageResponse> {
  return uploadFile<AssignmentImageResponse>("/assignments/import-image", file);
}

export async function batchImportSchedules(
  data: ScheduleBatchRequest,
): Promise<ImportResponse> {
  return api.post<ImportResponse>("/schedule/batch-import", data);
}

export async function batchImportAssignments(
  data: AssignmentBatchRequest,
): Promise<ImportResponse> {
  return api.post<ImportResponse>("/assignments/batch-import", data);
}

// ---- Agent Chat ----

export async function sendAgentMessage(message: string): Promise<AgentChatResponse> {
  return api.post<AgentChatResponse>("/agent/chat", { message });
}

// ---- Assignment & Schedule Management (direct API) ----

export async function updateAssignment(
  id: string,
  data: Record<string, unknown>,
): Promise<Record<string, unknown>> {
  return api.put(`/assignments/${id}`, data);
}

export async function deleteAssignment(id: string): Promise<void> {
  return api.delete(`/assignments/${id}`);
}

export async function updateAssignmentStatus(
  id: string,
  status: string,
): Promise<Record<string, unknown>> {
  return api.patch(`/assignments/${id}/status`, { status });
}

export async function updateSchedule(
  id: string,
  data: Record<string, unknown>,
): Promise<Record<string, unknown>> {
  return api.put(`/schedule/${id}`, data);
}

export async function deleteSchedule(id: string): Promise<void> {
  return api.delete(`/schedule/${id}`);
}

// ---- Email ----

import type { SendPlanEmailRequest, SendPlanEmailResponse } from "./types";

export async function sendPlanEmail(
  data: SendPlanEmailRequest,
): Promise<SendPlanEmailResponse> {
  return api.post<SendPlanEmailResponse>("/demo/send-plan-email", data);
}

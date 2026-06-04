const API_BASE = "/api";

export interface ChatMessage {
  role: "user" | "assistant" | "human" | "ai" | "system" | "tool";
  content: string;
}

export interface ChatResponse {
  response: string;
  thread_id: string;
}

export interface MachineStatus {
  sensors: Record<string, { value: number; unit: string }>;
  recent_anomalies: number;
  health: "healthy" | "warning" | "critical" | "unknown";
}

export interface FactoryStatus {
  machines: Record<string, MachineStatus>;
  active_alerts: Record<string, unknown>;
  maintenance: Record<string, unknown>;
  pending_approvals: ApprovalRequest[];
}

export interface SensorReading {
  machine_id: string;
  sensor_name: string;
  value: number;
  unit: string;
  timestamp: string;
}

export interface Alert {
  id: string;
  severity: "emergency" | "critical" | "warning" | "info";
  machine_id: string;
  message: string;
  recommended_action: string;
  timestamp: string;
  acknowledged: boolean;
}

export interface AlertsData {
  summary: {
    total_alerts: number;
    active_alerts: number;
    by_severity: Record<string, number>;
  };
  alerts: Alert[];
}

export interface MaintenanceTask {
  machine_id: string;
  type: string;
  description: string;
  priority: "low" | "medium" | "high" | "critical";
  scheduled_for: string;
  estimated_duration_hours: number;
  requires_shutdown: boolean;
}

export interface MaintenanceData {
  summary: {
    total_tasks: number;
    scheduled: number;
    completed: number;
  };
  tasks: MaintenanceTask[];
}

export interface ApprovalRequest {
  id: string;
  action_type: string;
  description: string;
  details: Record<string, unknown>;
  thread_id: string | null;
  created_at: string;
}

export interface MemoryDocument {
  id: string;
  document: string;
  metadata: Record<string, string>;
}

export interface MemoryData {
  total: number;
  by_type: Record<string, number>;
  documents: MemoryDocument[];
}

export interface MemorySearchResult {
  id: string;
  document: string;
  metadata: Record<string, string>;
  distance: number | null;
}

export interface SSEEvent {
  type: string;
  thread_id?: string;
  status?: string;
  response?: string;
  approved?: boolean;
  error?: string;
  [key: string]: unknown;
}

async function apiFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!resp.ok) {
    const text = await resp.text();
    throw new Error(`API ${resp.status}: ${text}`);
  }
  return resp.json();
}

export const api = {
  getStatus: () => apiFetch<FactoryStatus>("/status"),

  getThreads: () => apiFetch<{ threads: string[] }>("/threads"),

  getThreadHistory: (threadId: string) =>
    apiFetch<{ thread_id: string; messages: ChatMessage[] }>(
      `/threads/${encodeURIComponent(threadId)}`
    ),

  chat: (message: string, threadId: string) =>
    apiFetch<ChatResponse>("/chat", {
      method: "POST",
      body: JSON.stringify({ message, thread_id: threadId }),
    }),

  monitor: () =>
    apiFetch<{ report: string }>("/monitor", { method: "POST" }),

  getSensorHistory: () =>
    apiFetch<{ readings: SensorReading[] }>("/sensors/history"),

  getAlerts: () => apiFetch<AlertsData>("/alerts"),

  acknowledgeAlert: (alertId: string) =>
    apiFetch<unknown>(`/alerts/${alertId}/acknowledge`, { method: "POST" }),

  getMaintenance: () => apiFetch<MaintenanceData>("/maintenance"),

  getApprovals: () => apiFetch<{ pending: ApprovalRequest[] }>("/approvals"),

  resolveApproval: (requestId: string, action: "approve" | "reject", reason?: string) =>
    apiFetch<{
      status: string;
      request_id: string;
      thread_id: string | null;
      agent_resuming: boolean;
    }>(`/approvals/${requestId}`, {
      method: "POST",
      body: JSON.stringify({ action, reason: reason || "" }),
    }),

  getMemory: () => apiFetch<MemoryData>("/memory"),

  searchMemory: (query: string, nResults = 10) =>
    apiFetch<{ results: MemorySearchResult[] }>("/memory/search", {
      method: "POST",
      body: JSON.stringify({ query, n_results: nResults }),
    }),

  deleteMemory: (docId: string) =>
    apiFetch<{ status: string; id: string }>(`/memory/${encodeURIComponent(docId)}`, {
      method: "DELETE",
    }),

  getSystemInfo: () => apiFetch<{ service: string; status: string }>("/"),
};

export function subscribeSSE(onEvent: (event: SSEEvent) => void): () => void {
  const es = new EventSource(`${API_BASE}/events`);

  es.onmessage = (e) => {
    try {
      const data = JSON.parse(e.data);
      onEvent(data);
    } catch {
      // ignore parse errors
    }
  };

  es.onerror = () => {
    // EventSource will auto-reconnect
  };

  return () => es.close();
}

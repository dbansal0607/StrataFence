import {
  EventSchema,
  IncidentSchema,
  PolicyConfigSchema,
  ProvenanceGraphSchema,
  RecoveryPlanSchema,
  RunSummarySchema,
  ScenarioMetaSchema,
  type Incident,
  type PolicyConfig,
  type ProvenanceGraph,
  type RecoveryPlan,
  type RunSummary,
  type RuntimeEvent,
  type ScenarioMeta,
} from "./schemas";
import { z } from "zod";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL && process.env.NEXT_PUBLIC_API_URL !== "proxy"
    ? process.env.NEXT_PUBLIC_API_URL
    : "/api/backend";

function resolveApiUrl(path: string): string {
  if (API_BASE === "/api/backend") {
    if (path === "/health" || path === "/ready") return `/api/backend${path}`;
    if (path.startsWith("/api/v1/")) return `/api/backend${path.slice("/api/v1".length)}`;
    return `/api/backend${path}`;
  }
  return `${API_BASE}${path}`;
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(resolveApiUrl(path), {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      msg = errBody?.error?.message || errBody?.detail?.message || msg;
    } catch {
      // ignore json parse failure
    }
    throw new Error(msg);
  }
  return res.json();
}

export const api = {
  health: () => fetchJson<{ status: string }>("/health"),
  overview: () => fetchJson<any>("/api/v1/overview"),
  agents: () => fetchJson<any[]>("/api/v1/agents"),
  scenarios: async (): Promise<ScenarioMeta[]> =>
    z.array(ScenarioMetaSchema).parse(await fetchJson("/api/v1/scenarios")),
  createRun: async (
    payload: {
      scenario_id: string;
      mode: "unprotected" | "blanket_block" | "stratafence";
      ai_mode: "offline" | "live";
      seed?: number;
      params?: Record<string, unknown>;
    },
    sync = false
  ): Promise<RunSummary> =>
    RunSummarySchema.parse(
      await fetchJson(`/api/v1/runs${sync ? "?sync=true" : ""}`, {
        method: "POST",
        body: JSON.stringify(payload),
      })
    ),
  listRuns: async (limit = 25): Promise<RunSummary[]> =>
    z.array(RunSummarySchema).parse(await fetchJson(`/api/v1/runs?limit=${limit}`)),
  getRun: async (runId: string): Promise<RunSummary> =>
    RunSummarySchema.parse(await fetchJson(`/api/v1/runs/${runId}`)),
  cancelRun: async (runId: string): Promise<RunSummary> =>
    RunSummarySchema.parse(await fetchJson(`/api/v1/runs/${runId}/cancel`, { method: "POST" })),
  getRunEventsJson: async (runId: string): Promise<RuntimeEvent[]> =>
    z.array(EventSchema).parse(await fetchJson(`/api/v1/runs/${runId}/events?format=json`)),
  verifyRunChain: (runId: string) =>
    fetchJson<{ run_id: string; valid: boolean; event_count: number; head_hash: string }>(
      `/api/v1/runs/${runId}/events/verify`
    ),
  getRunGraph: async (runId: string): Promise<ProvenanceGraph> =>
    ProvenanceGraphSchema.parse(await fetchJson(`/api/v1/runs/${runId}/graph`)),
  getRunIncidents: async (runId: string): Promise<Incident[]> =>
    z.array(IncidentSchema).parse(await fetchJson(`/api/v1/runs/${runId}/incidents`)),
  listIncidents: async (): Promise<Incident[]> =>
    z.array(IncidentSchema).parse(await fetchJson("/api/v1/incidents")),
  getIncidentRecovery: async (incidentId: string): Promise<RecoveryPlan[]> =>
    z.array(RecoveryPlanSchema).parse(await fetchJson(`/api/v1/incidents/${incidentId}/recovery`)),
  listRecoveries: async (): Promise<RecoveryPlan[]> =>
    z.array(RecoveryPlanSchema).parse(await fetchJson("/api/v1/recoveries")),
  listPolicies: async (): Promise<PolicyConfig[]> =>
    z.array(PolicyConfigSchema).parse(await fetchJson("/api/v1/policies")),
  patchPolicy: async (
    policyId: string,
    adminToken: string,
    body: { enabled?: boolean; parameters?: Record<string, unknown> }
  ): Promise<PolicyConfig> =>
    PolicyConfigSchema.parse(
      await fetchJson(`/api/v1/policies/${policyId}`, {
        method: "PATCH",
        headers: { "X-StrataFence-Admin-Token": adminToken },
        body: JSON.stringify(body),
      })
    ),
  getBenchmarks: () => fetchJson<any>("/api/v1/benchmarks"),
  runBenchmarks: (adminToken: string) =>
    fetchJson<any>("/api/v1/benchmarks/run", {
      method: "POST",
      headers: { "X-StrataFence-Admin-Token": adminToken },
    }),
};

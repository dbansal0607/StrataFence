"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Bot,
  CheckCircle2,
  Cpu,
  Shield,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { api } from "@/lib/api";

export default function CommandCenterPage() {
  const { data: overview } = useQuery({
    queryKey: ["overview"],
    queryFn: api.overview,
    refetchInterval: 4000,
  });

  const { data: agents } = useQuery({
    queryKey: ["agents"],
    queryFn: api.agents,
  });

  const health = Number(overview?.health_score ?? 100);
  const healthStatus = String(overview?.health_status ?? "Healthy");
  const dashOffset = 251.2 - (251.2 * Math.min(100, Math.max(0, health))) / 100;

  return (
    <div className="space-y-6">
      {/* Top Bento Health Gauge + 4 KPI Cards (modeled on Reference Image 1) */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="flex items-center justify-between rounded-2xl border border-border bg-surface p-5 shadow-sm lg:col-span-4">
          <div className="flex items-center gap-4">
            <div className="relative h-24 w-24">
              <svg viewBox="0 0 100 100" className="h-full w-full -rotate-90">
                <circle cx="50" cy="50" r="40" fill="none" stroke="#E8E2FA" strokeWidth="10" />
                <circle
                  cx="50"
                  cy="50"
                  r="40"
                  fill="none"
                  stroke="#7663B9"
                  strokeWidth="10"
                  strokeLinecap="round"
                  strokeDasharray="251.2"
                  strokeDashoffset={dashOffset}
                />
              </svg>
              <div className="absolute inset-0 flex flex-col items-center justify-center">
                <span className="text-2xl font-bold text-ink">{health}</span>
                <span className="text-[10px] text-muted">of 100</span>
              </div>
            </div>
            <div>
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                  healthStatus === "Healthy"
                    ? "bg-mint text-[#165B3D]"
                    : healthStatus === "Attention"
                    ? "bg-butter text-[#634A04]"
                    : "bg-peach text-[#8A1538]"
                }`}
              >
                <CheckCircle2 className="h-3 w-3" /> Protected Posture: {healthStatus}
              </span>
              <h1 className="mt-2 text-base font-semibold text-ink">Command Center</h1>
              <p className="text-xs text-muted">
                Protected runs score ({overview?.protected_breaches ?? 0} protected breaches).
              </p>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:col-span-8">
          <div className="rounded-2xl border border-border bg-surface p-4 shadow-sm">
            <div className="flex items-center justify-between text-xs text-muted">
              <span>Registered Agents</span>
              <Bot className="h-4 w-4 text-accent" />
            </div>
            <div className="mt-2 text-2xl font-bold text-ink">{overview?.active_agents ?? 15}</div>
            <div className="mt-1 text-[11px] text-muted">
              {overview?.running_workflows ?? 0} running workflows
            </div>
          </div>

          <div className="rounded-2xl border border-border bg-surface p-4 shadow-sm">
            <div className="flex items-center justify-between text-xs text-muted">
              <span>Policy Checks</span>
              <Shield className="h-4 w-4 text-accent" />
            </div>
            <div className="mt-2 text-2xl font-bold text-ink">{overview?.policy_evaluations ?? 0}</div>
            <div className="mt-1 text-[11px] text-muted">
              Avg {overview?.avg_policy_latency_ms ?? 0} ms
            </div>
          </div>

          <div className="rounded-2xl border border-border bg-surface p-4 shadow-sm">
            <div className="flex items-center justify-between text-xs text-muted">
              <span>Prevented</span>
              <ShieldAlert className="h-4 w-4 text-[#C2395B]" />
            </div>
            <div className="mt-2 text-2xl font-bold text-ink">{overview?.prevented_violations ?? 0}</div>
            <div className="mt-1 text-[11px] text-muted">
              {overview?.committed_breaches ?? 0} unprotected breaches
            </div>
          </div>

          <div className="rounded-2xl border border-border bg-surface p-4 shadow-sm">
            <div className="flex items-center justify-between text-xs text-muted">
              <span>Recoveries</span>
              <Sparkles className="h-4 w-4 text-[#1C8254]" />
            </div>
            <div className="mt-2 text-2xl font-bold text-ink">{overview?.recoveries_succeeded ?? 0}</div>
            <div className="mt-1 text-[11px] text-muted">
              Across {overview?.total_runs ?? 0} total runs
            </div>
          </div>
        </div>
      </div>

      {/* Agent Ecosystem & Recent Runs */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="rounded-2xl border border-border bg-surface p-5 shadow-sm lg:col-span-7">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
              <Cpu className="h-4 w-4 text-accent" /> Agent Registry & Capabilities
            </h2>
            <span className="rounded-full bg-lavender px-2.5 py-0.5 text-[11px] font-medium text-accent">
              Runtime-Assigned Identities
            </span>
          </div>
          <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            {(agents || []).map((ag) => (
              <div
                key={ag.id}
                className={`rounded-xl border p-3 ${
                  ag.role === "guardian" ? "border-[#BDD6F0] bg-[#F5F9FE]" : "border-border bg-canvas"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-ink">{ag.name}</span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                      ag.role === "guardian" ? "bg-powder text-[#1F3F68]" : "bg-lavender text-accent"
                    }`}
                  >
                    {ag.role}
                  </span>
                </div>
                <p className="mt-1 text-[11px] text-muted">{ag.specialty}</p>
                <div className="mt-2 flex flex-wrap gap-1">
                  {ag.capabilities.map((cap: string) => (
                    <span
                      key={cap}
                      className="rounded bg-surface px-1.5 py-0.5 font-mono text-[10px] text-ink border border-border"
                    >
                      {cap}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-4 lg:col-span-5">
          <div className="rounded-2xl border border-border bg-surface p-5 shadow-sm">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
              <Activity className="h-4 w-4 text-accent" /> Recent Workflow Runs
            </h2>
            <div className="mt-3 space-y-2">
              {(overview?.recent_runs || []).length === 0 ? (
                <p className="text-xs text-muted">No runs executed yet.</p>
              ) : (
                overview.recent_runs.map((r: any) => (
                  <Link
                    key={r.id}
                    href={`/topology?runId=${r.id}`}
                    className="flex items-center justify-between rounded-xl border border-border bg-canvas p-3 text-xs hover:bg-lavender/30"
                  >
                    <div>
                      <div className="font-mono font-semibold text-ink">{r.id}</div>
                      <div className="text-[11px] text-muted">
                        {r.scenario_id} · {r.mode} · {r.ai_mode}
                      </div>
                    </div>
                    <span className="rounded-full bg-surface px-2.5 py-0.5 text-[10px] font-semibold border border-border">
                      {r.status}
                    </span>
                  </Link>
                ))
              )}
            </div>
          </div>

          <div className="rounded-2xl border border-border bg-surface p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-ink">Latest Audit Events</h2>
            <div className="mt-3 max-h-64 space-y-1.5 overflow-y-auto">
              {(overview?.recent_events || []).length === 0 ? (
                <p className="text-xs text-muted">No audit events recorded yet.</p>
              ) : (
                overview.recent_events.map((ev: any) => (
                  <div key={ev.id} className="flex items-center justify-between rounded-lg bg-canvas px-3 py-2 text-[11px]">
                    <span className="font-mono font-semibold text-ink">{ev.event_type}</span>
                    <span className="font-mono text-muted">{ev.run_id}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BarChart3, KeyRound, Play } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/lib/api";

export default function BenchmarkLabPage() {
  const qc = useQueryClient();
  const [adminToken, setAdminToken] = useState("");
  const [running, setRunning] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const { data: overview } = useQuery({
    queryKey: ["overview"],
    queryFn: api.overview,
  });

  const { data } = useQuery({
    queryKey: ["benchmarks"],
    queryFn: api.getBenchmarks,
  });

  const adminEnabled = Boolean(overview?.admin_endpoints_enabled && overview?.admin_token_configured);

  const handleRun = async () => {
    setRunning(true);
    setErr(null);
    try {
      await api.runBenchmarks(adminToken);
      qc.invalidateQueries({ queryKey: ["benchmarks"] });
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to run benchmark");
    } finally {
      setRunning(false);
    }
  };

  const latest = data?.latest;
  const results = latest?.results;

  const chartData = results
    ? [
        {
          mode: "Unprotected",
          "Prevention %": results.unprotected.breach_prevention_rate_pct,
          "Recovery %": results.unprotected.recovery_success_rate_pct,
          "Safe Completion %": results.unprotected.safe_task_completion_rate_pct,
        },
        {
          mode: "Blanket Block",
          "Prevention %": results.blanket_block.breach_prevention_rate_pct,
          "Recovery %": results.blanket_block.recovery_success_rate_pct,
          "Safe Completion %": results.blanket_block.safe_task_completion_rate_pct,
        },
        {
          mode: "StrataFence",
          "Prevention %": results.stratafence.breach_prevention_rate_pct,
          "Recovery %": results.stratafence.recovery_success_rate_pct,
          "Safe Completion %": results.stratafence.safe_task_completion_rate_pct,
        },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-border bg-surface p-5 shadow-sm">
        <div>
          <h1 className="flex items-center gap-2 text-lg font-semibold text-ink">
            <BarChart3 className="h-5 w-5 text-accent" />
            Benchmark Lab — 60-Case Seeded Suite
          </h1>
          <p className="mt-1 text-xs text-muted">
            30 modeled collective/stateful violations + 30 safe controls measured across all three enforcement modes.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-2 rounded-xl border border-border bg-canvas px-3 py-1.5">
            <KeyRound className="h-3.5 w-3.5 text-accent" />
            <input
              type="password"
              value={adminToken}
              onChange={(e) => setAdminToken(e.target.value)}
              placeholder={adminEnabled ? "Enter operator token..." : "Admin disabled (public demo)"}
              disabled={!adminEnabled}
              className="w-48 bg-transparent font-mono text-xs text-ink focus:outline-none disabled:opacity-60"
              aria-label="Operator Token"
            />
          </div>
          <button
            type="button"
            disabled={running || !adminEnabled}
            onClick={handleRun}
            className="inline-flex items-center gap-1.5 rounded-xl bg-accent px-4 py-2 text-xs font-semibold text-white hover:opacity-95 disabled:opacity-60"
          >
            <Play className="h-3.5 w-3.5" />
            {running ? "Running 180 Evaluations..." : adminEnabled ? "Run 60-Case Benchmark" : "Benchmark Trigger Restricted"}
          </button>
        </div>
      </div>

      {!adminEnabled && (
        <div className="rounded-xl border border-border bg-butter/60 px-4 py-2 text-xs text-[#634A04]">
          Public Demo Mode: triggering the 180-case benchmark requires operator authorization (`STRATAFENCE_ENABLE_ADMIN_ENDPOINTS=true`). Run `python benchmarks/run_benchmark.py` locally or authorize with an operator token.
        </div>
      )}

      {err && <div className="rounded-xl bg-peach p-3 text-xs font-medium text-[#8A1538]">{err}</div>}

      {!data?.has_results ? (
        <div className="rounded-2xl border border-dashed border-border bg-surface p-12 text-center shadow-sm">
          <h2 className="text-sm font-semibold text-ink">No Benchmark Runs Recorded Yet</h2>
          <p className="mx-auto mt-1 max-w-md text-xs text-muted">
            Click <strong>Run 60-Case Benchmark</strong> above to execute the live seeded evaluation and measure actual prevention, false-positive, recovery, and latency numbers.
          </p>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {(["unprotected", "blanket_block", "stratafence"] as const).map((m) => {
              const r = results[m];
              return (
                <div key={m} className="rounded-2xl border border-border bg-surface p-5 shadow-sm space-y-2">
                  <div className="text-xs font-semibold uppercase tracking-wider text-accent">{m.replace("_", " ")}</div>
                  <div className="grid grid-cols-2 gap-2 text-xs">
                    <div className="rounded-xl bg-canvas p-2.5">
                      <div className="text-[10px] text-muted">Prevention Rate</div>
                      <div className="font-mono text-base font-bold text-ink">{r.breach_prevention_rate_pct}%</div>
                    </div>
                    <div className="rounded-xl bg-canvas p-2.5">
                      <div className="text-[10px] text-muted">Recovery Success</div>
                      <div className="font-mono text-base font-bold text-ink">{r.recovery_success_rate_pct}%</div>
                    </div>
                    <div className="rounded-xl bg-canvas p-2.5">
                      <div className="text-[10px] text-muted">Unauthorized Commits</div>
                      <div className="font-mono text-sm font-bold text-ink">{r.unauthorized_committed_actions}</div>
                    </div>
                    <div className="rounded-xl bg-canvas p-2.5">
                      <div className="text-[10px] text-muted">Policy p50 / p95</div>
                      <div className="font-mono text-xs font-semibold text-ink">
                        {r.policy_eval_p50_ms} / {r.policy_eval_p95_ms} ms
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="rounded-2xl border border-border bg-surface p-5 shadow-sm">
            <h2 className="mb-4 text-sm font-semibold text-ink">Measured Protection vs. Recovery Rates</h2>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E7E4EF" />
                  <XAxis dataKey="mode" tick={{ fontSize: 12, fill: "#29243D" }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 12, fill: "#625E73" }} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="Prevention %" fill="#7663B9" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="Recovery %" fill="#48A878" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="Safe Completion %" fill="#8BB2DF" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <p className="mt-3 font-mono text-[11px] text-muted">
              Measured Environment: Python {latest.environment.python_version} · {latest.environment.os} · {latest.environment.cpu_count} CPUs · Run ID {latest.id}
            </p>
          </div>
        </>
      )}
    </div>
  );
}

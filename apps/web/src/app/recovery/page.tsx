"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, Sparkles, XCircle } from "lucide-react";
import { api } from "@/lib/api";

function RecoveryInner() {
  const searchParams = useSearchParams();
  const initialRun = searchParams.get("runId");
  const [selectedRunId, setSelectedRunId] = useState<string>(initialRun || "all");

  const { data: incidents } = useQuery({
    queryKey: ["rec-incidents", selectedRunId],
    queryFn: () =>
      selectedRunId !== "all" ? api.getRunIncidents(selectedRunId) : api.listIncidents(),
  });

  const { data: plans } = useQuery({
    queryKey: ["recoveries"],
    queryFn: api.listRecoveries,
  });

  const uniqueRuns = Array.from(new Set((plans || []).map((p) => p.run_id)));

  useEffect(() => {
    if (!initialRun && selectedRunId === "all" && uniqueRuns.length > 0) {
      setSelectedRunId(uniqueRuns[0]);
    }
  }, [initialRun, selectedRunId, uniqueRuns]);

  const filteredPlans =
    selectedRunId !== "all"
      ? (plans || []).filter((p) => p.run_id === selectedRunId)
      : plans || [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-border bg-surface p-5 shadow-sm">
        <div>
          <h1 className="flex items-center gap-2 text-lg font-semibold text-ink">
            <Sparkles className="h-5 w-5 text-[#1C8254]" />
            Recovery Center — Minimum-Intervention Verified Plans
          </h1>
          <p className="mt-1 text-xs text-muted">
            Every candidate recovery plan is counterfactually simulated against all mandatory invariants before selection and gateway execution.
          </p>
        </div>

        {uniqueRuns.length > 0 && (
          <div className="flex items-center gap-2">
            <label htmlFor="rec-run-select" className="text-xs font-medium text-muted">
              Filter Run:
            </label>
            <select
              id="rec-run-select"
              value={selectedRunId}
              onChange={(e) => setSelectedRunId(e.target.value)}
              className="rounded-xl border border-border bg-canvas px-3 py-1.5 font-mono text-xs text-ink"
            >
              <option value="all">All Runs ({plans?.length || 0} plans)</option>
              {uniqueRuns.map((rid) => (
                <option key={rid} value={rid}>
                  {rid}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {filteredPlans.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-border bg-surface p-12 text-center text-xs text-muted">
          No recovery plans evaluated yet. Run a scenario in Full StrataFence mode to generate and verify repairs.
        </div>
      ) : (
        <div className="space-y-4">
          {filteredPlans.map((plan) => {
            const relatedInc = incidents?.find((i) => i.id === plan.incident_id);
            return (
              <div
                key={plan.id}
                className={`rounded-2xl border p-5 shadow-sm ${
                  plan.selected
                    ? "border-[#66B58B] bg-[#F5FBF8]"
                    : !plan.simulation_valid
                    ? "border-[#E8B4BF] bg-[#FFF8F9]"
                    : "border-border bg-surface"
                }`}
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-ink">{plan.strategy}</span>
                      <span className="rounded-full bg-surface px-2 py-0.5 font-mono text-[10px] border border-border">
                        {plan.source}
                      </span>
                      {plan.selected && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-mint px-2.5 py-0.5 text-[10px] font-semibold text-[#165B3D]">
                          <CheckCircle2 className="h-3 w-3" /> Selected & {plan.executed ? "Executed" : "Pending"}
                        </span>
                      )}
                      {!plan.simulation_valid && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-[#FDECEF] px-2.5 py-0.5 text-[10px] font-semibold text-[#8A1538]">
                          <XCircle className="h-3 w-3" /> Rejected by Simulator
                        </span>
                      )}
                    </div>
                    <div className="mt-1 font-mono text-[11px] text-muted">
                      Plan {plan.id} · Incident {plan.incident_id} · Run {plan.run_id}
                      {relatedInc ? ` · Policy ${relatedInc.violated_policies.join(", ")}` : ""}
                    </div>
                  </div>

                  <div className="rounded-xl border border-border bg-surface px-3 py-1.5 text-right">
                    <div className="text-[10px] uppercase text-muted">Intervention Cost</div>
                    <div className="font-mono text-base font-bold text-ink">{plan.total_cost.toFixed(3)}</div>
                  </div>
                </div>

                {plan.rejection_reason && (
                  <div className="mt-3 rounded-xl bg-[#FDECEF] p-3 text-xs text-[#8A1538]">
                    <strong>Counterfactual Rejection Reason:</strong> {plan.rejection_reason}
                  </div>
                )}

                <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-6">
                  {Object.entries(plan.cost_breakdown).map(([k, v]) => (
                    <div key={k} className="rounded-xl border border-border bg-surface p-2 text-center">
                      <div className="truncate text-[10px] text-muted">{k.replaceAll("_", " ")}</div>
                      <div className="font-mono text-xs font-semibold text-ink">{v}</div>
                    </div>
                  ))}
                </div>

                <div className="mt-3">
                  <div className="text-[11px] font-semibold text-muted mb-1">Gateway Steps:</div>
                  <pre className="overflow-x-auto rounded-xl border border-border bg-surface p-3 font-mono text-[11px] text-ink">
                    {JSON.stringify(plan.steps, null, 2)}
                  </pre>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function RecoveryPage() {
  return (
    <Suspense fallback={<div className="p-8 text-xs text-muted">Loading recovery plans...</div>}>
      <RecoveryInner />
    </Suspense>
  );
}

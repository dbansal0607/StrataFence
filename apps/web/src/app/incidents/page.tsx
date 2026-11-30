"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowRight, ShieldAlert, ShieldOff } from "lucide-react";
import { api } from "@/lib/api";
import { CausalReplayCanvas } from "@/components/CausalReplayCanvas";

function IncidentsInner() {
  const searchParams = useSearchParams();
  const runFilter = searchParams.get("runId");

  const { data: incidents } = useQuery({
    queryKey: ["incidents", runFilter],
    queryFn: () => (runFilter ? api.getRunIncidents(runFilter) : api.listIncidents()),
  });

  const [selectedId, setSelectedId] = useState<string | null>(null);

  useEffect(() => {
    if (incidents && incidents.length > 0 && !incidents.some((i) => i.id === selectedId)) {
      setSelectedId(incidents[0].id);
    }
  }, [incidents, selectedId]);

  const selected = incidents?.find((i) => i.id === selectedId) ?? null;

  const { data: graph } = useQuery({
    queryKey: ["inc-graph", selected?.run_id],
    queryFn: () => api.getRunGraph(selected!.run_id),
    enabled: Boolean(selected?.run_id),
  });

  const { data: events } = useQuery({
    queryKey: ["inc-events", selected?.run_id],
    queryFn: () => api.getRunEventsJson(selected!.run_id),
    enabled: Boolean(selected?.run_id),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border bg-surface p-5 shadow-sm">
        <div>
          <h1 className="flex items-center gap-2 text-lg font-semibold text-ink">
            <AlertTriangle className="h-5 w-5 text-[#C2395B]" />
            Incident Explorer & Causal Breach Replay
          </h1>
          <p className="mt-1 text-xs text-muted">
            Distinguishes pre-execution blocked violations from committed breaches in unprotected runs.
          </p>
        </div>
        {runFilter && (
          <Link href="/incidents" className="rounded-full border border-border bg-canvas px-3 py-1 text-xs text-muted hover:text-ink">
            Show All Runs (Filtering {runFilter})
          </Link>
        )}
      </div>

      {!incidents || incidents.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-border bg-surface p-12 text-center text-xs text-muted">
          No security incidents recorded yet. Run a scenario in the Playground to inspect causal chains.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Incident List */}
          <div className="max-h-[700px] space-y-2.5 overflow-y-auto pr-1 lg:col-span-4">
            {incidents.map((inc) => {
              const active = inc.id === selected?.id;
              return (
                <button
                  key={inc.id}
                  type="button"
                  onClick={() => setSelectedId(inc.id)}
                  className={`w-full rounded-2xl border p-4 text-left transition-all ${
                    active ? "border-accent bg-lavender/35 shadow-sm" : "border-border bg-surface hover:bg-canvas"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold text-ink">{inc.id}</span>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        inc.blocked ? "bg-mint text-[#165B3D]" : "bg-peach text-[#8A1538]"
                      }`}
                    >
                      {inc.blocked ? (
                        <>
                          <ShieldAlert className="h-3 w-3" /> PREVENTED
                        </>
                      ) : (
                        <>
                          <ShieldOff className="h-3 w-3" /> COMMITTED BREACH
                        </>
                      )}
                    </span>
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {inc.violated_policies.map((p) => (
                      <span key={p} className="rounded bg-surface px-1.5 py-0.5 font-mono text-[10px] font-semibold text-accent border border-border">
                        {p}
                      </span>
                    ))}
                    <span className="rounded bg-canvas px-1.5 py-0.5 font-mono text-[10px] text-muted">
                      {inc.resolution_status}
                    </span>
                  </div>
                  <p className="mt-2 line-clamp-2 text-[11px] text-muted">{inc.explanation}</p>
                </button>
              );
            })}
          </div>

          {/* Incident Detail + Replay */}
          {selected && (
            <div className="space-y-5 lg:col-span-8">
              <div className="rounded-2xl border border-border bg-surface p-5 shadow-sm space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-sm font-bold text-ink">{selected.id}</span>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                          selected.blocked ? "bg-mint text-[#165B3D]" : "bg-[#FDECEF] text-[#8A1538]"
                        }`}
                      >
                        {selected.blocked ? "Blocked Pre-Execution" : "Committed Breach (Unprotected Mode)"}
                      </span>
                    </div>
                    <p className="mt-1 font-mono text-xs text-muted">
                      Run: {selected.run_id} · Action: {selected.action_id} · Status: {selected.resolution_status}
                    </p>
                  </div>
                  <Link
                    href={`/recovery?runId=${selected.run_id}`}
                    className="inline-flex items-center gap-1 rounded-full bg-accent px-3 py-1.5 text-xs font-medium text-white hover:opacity-90"
                  >
                    View Recovery Plans <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>

                <div className="rounded-xl bg-canvas p-3 text-xs text-ink">
                  <span className="font-semibold">Block / Violation Explanation: </span>
                  {selected.explanation}
                </div>

                <div>
                  <div className="text-xs font-semibold text-ink mb-2">Extracted Causal Chain</div>
                  <div className="flex flex-wrap items-center gap-2">
                    {selected.causal_path.map((step, idx) => (
                      <div key={String(step.node_id || idx)} className="flex items-center gap-2">
                        <span className="rounded-xl border border-border bg-canvas px-2.5 py-1 text-[11px]">
                          <span className="font-semibold text-ink">{String(step.label)}</span>
                          {step.classification ? (
                            <span className="ml-1.5 rounded bg-peach px-1 py-0.5 font-mono text-[9px] text-[#7D2E0A]">
                              {String(step.classification)}
                            </span>
                          ) : null}
                        </span>
                        {idx < selected.causal_path.length - 1 && (
                          <ArrowRight className="h-3.5 w-3.5 text-muted" />
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {graph && (
                <div className="rounded-2xl border border-border bg-surface p-5 shadow-sm">
                  <h2 className="mb-3 text-sm font-semibold text-ink">
                    Causal Breach Replay ({selected.run_id})
                  </h2>
                  <CausalReplayCanvas graph={graph} events={events || []} heightClass="h-[420px]" />
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function IncidentsPage() {
  return (
    <Suspense fallback={<div className="p-8 text-xs text-muted">Loading incidents...</div>}>
      <IncidentsInner />
    </Suspense>
  );
}

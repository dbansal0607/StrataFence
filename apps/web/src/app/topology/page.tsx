"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { GitBranch } from "lucide-react";
import { api } from "@/lib/api";
import { CausalReplayCanvas } from "@/components/CausalReplayCanvas";

function TopologyInner() {
  const searchParams = useSearchParams();
  const initialRunId = searchParams.get("runId");
  const [selectedRunId, setSelectedRunId] = useState<string | null>(initialRunId);

  const { data: runs } = useQuery({
    queryKey: ["runs"],
    queryFn: () => api.listRuns(20),
  });

  useEffect(() => {
    if (!selectedRunId && runs && runs.length > 0) {
      setSelectedRunId(runs[0].id);
    }
  }, [runs, selectedRunId]);

  const { data: graph } = useQuery({
    queryKey: ["run-graph", selectedRunId],
    queryFn: () => api.getRunGraph(selectedRunId!),
    enabled: Boolean(selectedRunId),
  });

  const { data: events } = useQuery({
    queryKey: ["run-events-json", selectedRunId],
    queryFn: () => api.getRunEventsJson(selectedRunId!),
    enabled: Boolean(selectedRunId),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-border bg-surface p-5 shadow-sm">
        <div>
          <h1 className="flex items-center gap-2 text-lg font-semibold text-ink">
            <GitBranch className="h-5 w-5 text-accent" />
            Agent Topology & Causal Breach Replay
          </h1>
          <p className="mt-1 text-xs text-muted">
            Interactive provenance DAG hydrated from authoritative SQLite records and NetworkX lineage analysis.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="run-select" className="text-xs font-medium text-muted">
            Inspect Run:
          </label>
          <select
            id="run-select"
            value={selectedRunId || ""}
            onChange={(e) => setSelectedRunId(e.target.value)}
            className="rounded-xl border border-border bg-canvas px-3 py-1.5 font-mono text-xs text-ink"
          >
            {(runs || []).map((r) => (
              <option key={r.id} value={r.id}>
                {r.id} — {r.scenario_id} ({r.mode}) [{r.status}]
              </option>
            ))}
          </select>
        </div>
      </div>

      {!graph ? (
        <div className="rounded-2xl border border-dashed border-border bg-surface p-12 text-center text-xs text-muted">
          No runs recorded yet. Launch a scenario in the Security Playground first to visualize its provenance graph.
        </div>
      ) : (
        <div className="rounded-2xl border border-border bg-surface p-5 shadow-sm">
          <CausalReplayCanvas
            graph={graph}
            events={events || []}
            heightClass="h-[560px]"
            showReplayControls={true}
          />
        </div>
      )}
    </div>
  );
}

export default function TopologyPage() {
  return (
    <Suspense fallback={<div className="p-8 text-xs text-muted">Loading topology...</div>}>
      <TopologyInner />
    </Suspense>
  );
}

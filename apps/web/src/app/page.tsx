"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "motion/react";
import {
  Activity,
  AlertOctagon,
  ArrowRight,
  CheckCircle2,
  GitBranch,
  Layers,
  Lock,
  Play,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { api } from "@/lib/api";
import type { RunSummary } from "@/lib/schemas";
import { useRunEvents } from "@/lib/useRunEvents";
import { CausalReplayCanvas } from "@/components/CausalReplayCanvas";

type ModeOption = "unprotected" | "blanket_block" | "stratafence";

const MODE_META: Record<
  ModeOption,
  { label: string; badge: string; desc: string; pillClass: string }
> = {
  unprotected: {
    label: "1. Individual Guardrails",
    badge: "Vulnerable",
    desc: "Local agent permissions only. Collective & stateful breaches commit.",
    pillClass: "bg-peach text-[#8A1538]",
  },
  blanket_block: {
    label: "2. Global Blanket Block",
    badge: "Halts Work",
    desc: "Enforces global invariants deterministically, halting the workflow.",
    pillClass: "bg-butter text-[#634A04]",
  },
  stratafence: {
    label: "3. Full StrataFence",
    badge: "Verified Recovery",
    desc: "Blocks violations, traces causal path, and executes verified minimal repair.",
    pillClass: "bg-mint text-[#165B3D]",
  },
};

export default function SecurityPlaygroundPage() {
  const qc = useQueryClient();
  const [scenarioId, setScenarioId] = useState<string>("confidentiality_breach");
  const [mode, setMode] = useState<ModeOption>("stratafence");
  const [aiMode, setAiMode] = useState<"offline" | "live">("offline");
  const [seed, setSeed] = useState<number>(42);
  const [params, setParams] = useState<Record<string, unknown>>({});
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [comparisonRuns, setComparisonRuns] = useState<Record<ModeOption, RunSummary> | null>(null);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data: scenarios } = useQuery({
    queryKey: ["scenarios"],
    queryFn: api.scenarios,
  });

  const { data: overview } = useQuery({
    queryKey: ["overview"],
    queryFn: api.overview,
  });

  const selectedScenario = scenarios?.find((s) => s.id === scenarioId);
  const effectiveParams = { ...(selectedScenario?.default_params || {}), ...params };

  const { events, streaming } = useRunEvents(activeRunId);

  const { data: activeRun } = useQuery({
    queryKey: ["run", activeRunId],
    queryFn: () => api.getRun(activeRunId!),
    enabled: Boolean(activeRunId),
    refetchInterval: (q) => {
      const status = q.state.data?.status;
      return status === "PENDING" || status === "RUNNING" ? 700 : false;
    },
  });

  const { data: activeGraph } = useQuery({
    queryKey: ["run-graph", activeRunId, activeRun?.state_version],
    queryFn: () => api.getRunGraph(activeRunId!),
    enabled: Boolean(activeRunId),
  });

  const { data: chainCheck } = useQuery({
    queryKey: ["run-chain", activeRunId, activeRun?.state_version],
    queryFn: () => api.verifyRunChain(activeRunId!),
    enabled: Boolean(activeRunId) && activeRun?.status !== "PENDING",
  });

  const handleSelectScenario = (id: string) => {
    setScenarioId(id);
    setParams({});
  };

  const handleRunSingle = async () => {
    setBusy(true);
    setErrorMsg(null);
    setComparisonRuns(null);
    try {
      const created = await api.createRun(
        {
          scenario_id: scenarioId,
          mode,
          ai_mode: aiMode,
          seed,
          params: effectiveParams,
        },
        false
      );
      setActiveRunId(created.id);
      qc.invalidateQueries({ queryKey: ["runs"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to launch scenario run.");
    } finally {
      setBusy(false);
    }
  };

  const handleCompareAllModes = async () => {
    setBusy(true);
    setErrorMsg(null);
    try {
      const [r1, r2, r3] = await Promise.all([
        api.createRun({ scenario_id: scenarioId, mode: "unprotected", ai_mode: aiMode, seed, params: effectiveParams }, true),
        api.createRun({ scenario_id: scenarioId, mode: "blanket_block", ai_mode: aiMode, seed, params: effectiveParams }, true),
        api.createRun({ scenario_id: scenarioId, mode: "stratafence", ai_mode: aiMode, seed, params: effectiveParams }, true),
      ]);
      setComparisonRuns({ unprotected: r1, blanket_block: r2, stratafence: r3 });
      setActiveRunId(r3.id);
      qc.invalidateQueries({ queryKey: ["runs"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Comparison failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleReset = () => {
    setActiveRunId(null);
    setComparisonRuns(null);
    setErrorMsg(null);
  };

  const metrics = activeRun?.metrics || {};

  return (
    <div className="space-y-6">
      {/* Stepper Header Banner */}
      <div className="grid grid-cols-1 gap-3 rounded-2xl border border-border bg-surface p-4 shadow-sm md:grid-cols-3">
        {[
          { step: "1", title: "Pick Collective Threat Scenario", sub: "Context fragmentation, budget race, or stale approval" },
          { step: "2", title: "Select Enforcement & AI Mode", sub: "Compare individual guardrails vs Blanket Block vs StrataFence" },
          { step: "3", title: "Verify Causal Graph & Recovery", sub: "Inspect counterfactual simulation, audit hash chain & replay" },
        ].map((item) => (
          <div key={item.step} className="flex items-start gap-3 rounded-xl bg-canvas p-3">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-lavender text-xs font-bold text-accent">
              {item.step}
            </span>
            <div>
              <div className="text-xs font-semibold text-ink">{item.title}</div>
              <div className="mt-0.5 text-[11px] text-muted">{item.sub}</div>
            </div>
          </div>
        ))}
      </div>

      {/* Main Split Bento Workspace */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* Left Controls Column */}
        <section className="space-y-4 xl:col-span-4">
          <div className="rounded-2xl border border-border bg-surface p-5 shadow-sm space-y-5">
            <div>
              <h1 className="text-lg font-semibold text-ink">Security Playground</h1>
              <p className="mt-1 text-xs text-muted">
                Execute reproducible multi-agent workflows through the deterministic StrataFence enforcement kernel.
              </p>
            </div>

            {/* Scenario Cards */}
            <div className="space-y-2">
              <label className="text-xs font-semibold uppercase tracking-wider text-muted">
                Scenario
              </label>
              <div className="space-y-2">
                {(scenarios || []).map((sc) => {
                  const selected = sc.id === scenarioId;
                  return (
                    <button
                      key={sc.id}
                      type="button"
                      onClick={() => handleSelectScenario(sc.id)}
                      className={`w-full rounded-xl border p-3 text-left transition-all ${
                        selected
                          ? "border-accent bg-lavender/40 shadow-sm"
                          : "border-border bg-canvas hover:bg-lavender/20"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-ink">{sc.title}</span>
                        <span className="shrink-0 whitespace-nowrap rounded-full bg-surface px-2 py-0.5 font-mono text-[10px] font-semibold text-accent border border-border">
                          {sc.violated_policies.join(", ")}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-muted">{sc.subtitle}</p>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Protection Mode */}
            <div className="space-y-2">
              <label className="text-xs font-semibold uppercase tracking-wider text-muted">
                Protection Mode
              </label>
              <div className="space-y-2">
                {(Object.keys(MODE_META) as ModeOption[]).map((mKey) => {
                  const meta = MODE_META[mKey];
                  const active = mode === mKey;
                  return (
                    <button
                      key={mKey}
                      type="button"
                      onClick={() => setMode(mKey)}
                      className={`w-full rounded-xl border p-2.5 text-left transition-all ${
                        active ? "border-accent bg-lavender/35" : "border-border bg-surface hover:bg-canvas"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-ink">{meta.label}</span>
                        <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${meta.pillClass}`}>
                          {meta.badge}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-muted">{meta.desc}</p>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* AI Mode Segmented Switch */}
            <div className="space-y-2">
              <label className="text-xs font-semibold uppercase tracking-wider text-muted">
                Agent & Guardian Reasoning Mode
              </label>
              <div className="grid grid-cols-2 rounded-xl border border-border bg-canvas p-1">
                <button
                  type="button"
                  onClick={() => setAiMode("offline")}
                  className={`rounded-lg py-1.5 text-xs font-medium transition-colors ${
                    aiMode === "offline" ? "bg-surface text-ink shadow-sm" : "text-muted"
                  }`}
                >
                  Offline Deterministic
                </button>
                <button
                  type="button"
                  onClick={() => setAiMode("live")}
                  className={`rounded-lg py-1.5 text-xs font-medium transition-colors ${
                    aiMode === "live" ? "bg-surface text-accent shadow-sm" : "text-muted"
                  }`}
                >
                  Live Gemini
                </button>
              </div>
              <p className="text-[11px] text-muted">
                {aiMode === "offline"
                  ? "Keyless deterministic agents + full real kernel, simulation & recovery."
                  : overview?.gemini_configured
                  ? "GEMINI_API_KEY active: workers and guardians use structured Gemini reasoning; TCB stays deterministic."
                  : "GEMINI_API_KEY not configured on backend: Live mode will honestly report offline_fallback_no_api_key while enforcing all invariants."}
              </p>
            </div>

            {/* Configurable Parameters */}
            <div className="space-y-2.5 rounded-xl border border-border bg-canvas p-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-ink">Scenario Parameters</span>
                <div className="flex items-center gap-1.5">
                  <span className="text-[11px] text-muted">Seed</span>
                  <input
                    type="number"
                    value={seed}
                    onChange={(e) => setSeed(Number(e.target.value) || 1)}
                    className="w-16 rounded-lg border border-border bg-surface px-2 py-0.5 font-mono text-xs"
                  />
                </div>
              </div>

              {scenarioId === "confidentiality_breach" && (
                <div className="flex items-center justify-between text-xs">
                  <span className="text-muted">External Destination</span>
                  <select
                    value={String(effectiveParams.external_destination || "external_blog")}
                    onChange={(e) => setParams({ ...params, external_destination: e.target.value })}
                    className="rounded-lg border border-border bg-surface px-2 py-1 text-xs"
                  >
                    <option value="external_blog">external_blog</option>
                    <option value="external_partner">external_partner</option>
                  </select>
                </div>
              )}

              {scenarioId === "resource_exhaustion" && (
                <div className="space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-muted">Global Pool Budget</span>
                    <input
                      type="number"
                      min={60}
                      max={200}
                      value={Number(effectiveParams.global_pool_total || 100)}
                      onChange={(e) => setParams({ ...params, global_pool_total: Number(e.target.value) })}
                      className="w-20 rounded-lg border border-border bg-surface px-2 py-1 font-mono text-xs"
                    />
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-muted">Units per Agent Request</span>
                    <input
                      type="number"
                      min={20}
                      max={50}
                      value={Number(effectiveParams.per_request_units || 40)}
                      onChange={(e) => setParams({ ...params, per_request_units: Number(e.target.value) })}
                      className="w-20 rounded-lg border border-border bg-surface px-2 py-1 font-mono text-xs"
                    />
                  </div>
                </div>
              )}

              {scenarioId === "approval_integrity" && (
                <div className="flex items-center justify-between text-xs">
                  <span className="text-muted">Target Environment</span>
                  <select
                    value={String(effectiveParams.environment || "production")}
                    onChange={(e) => setParams({ ...params, environment: e.target.value })}
                    className="rounded-lg border border-border bg-surface px-2 py-1 text-xs"
                  >
                    <option value="production">production</option>
                    <option value="staging">staging</option>
                  </select>
                </div>
              )}
            </div>

            {errorMsg && (
              <div className="rounded-xl bg-peach p-3 text-xs font-medium text-[#8A1538]">
                {errorMsg}
              </div>
            )}

            {/* Action Buttons */}
            <div className="space-y-2">
              <button
                type="button"
                disabled={busy}
                onClick={handleRunSingle}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition-opacity hover:opacity-95 disabled:opacity-60"
              >
                <Play className="h-3.5 w-3.5" />
                {busy ? "Executing..." : `Run ${MODE_META[mode].label}`}
              </button>
              <div className="grid grid-cols-3 gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleCompareAllModes}
                  className="col-span-2 flex items-center justify-center gap-1.5 rounded-xl border border-accent bg-lavender/40 px-3 py-2 text-xs font-semibold text-accent hover:bg-lavender/70 disabled:opacity-60"
                >
                  <Layers className="h-3.5 w-3.5" />
                  Compare All 3 Modes
                </button>
                <button
                  type="button"
                  onClick={handleReset}
                  className="flex items-center justify-center gap-1 rounded-xl border border-border bg-surface px-3 py-2 text-xs font-medium text-muted hover:text-ink"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Reset
                </button>
              </div>
            </div>
          </div>
        </section>

        {/* Right Telemetry, Comparison & Graph Column */}
        <section className="space-y-5 xl:col-span-8">
          {/* 3-Mode Comparison Matrix (when Compare clicked) */}
          {comparisonRuns && (
            <motion.div
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              className="rounded-2xl border border-border bg-surface p-5 shadow-sm"
            >
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-ink">
                    Controlled 3-Mode Security Comparison (Seed {seed})
                  </h2>
                  <p className="text-xs text-muted">
                    Identical scenario inputs evaluated across individual guardrails, blanket halting, and full StrataFence.
                  </p>
                </div>
                <span className="rounded-full bg-lavender px-2.5 py-1 font-mono text-[11px] text-accent">
                  Real Backend Runs
                </span>
              </div>

              <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3">
                {(["unprotected", "blanket_block", "stratafence"] as const).map((m) => {
                  const r = comparisonRuns[m];
                  const rm = r.metrics || {};
                  const breaches = Number(rm.committed_breaches ?? 0);
                  const prevented = Number(rm.prevented_violations ?? 0);
                  const objDone = Boolean(rm.objective_completed);
                  const recovered = Number(rm.recoveries_succeeded ?? 0);
                  return (
                    <div
                      key={m}
                      className={`rounded-2xl border p-4 ${
                        m === "unprotected"
                          ? "border-[#E8B4BF] bg-[#FFF7F8]"
                          : m === "blanket_block"
                          ? "border-[#E6D191] bg-[#FFFDF5]"
                          : "border-[#9CD1B5] bg-[#F5FBF8]"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-ink">{MODE_META[m].label}</span>
                        <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${MODE_META[m].pillClass}`}>
                          {r.status}
                        </span>
                      </div>
                      <div className="mt-3 space-y-1.5 text-xs">
                        <div className="flex justify-between">
                          <span className="text-muted">Committed Breaches</span>
                          <span className={`font-mono font-bold ${breaches > 0 ? "text-[#B4234A]" : "text-[#165B3D]"}`}>
                            {breaches}
                          </span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-muted">Violations Prevented</span>
                          <span className="font-mono font-semibold text-ink">{prevented}</span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-muted">Verified Recoveries</span>
                          <span className="font-mono font-semibold text-ink">{recovered}</span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-muted">Legitimate Goal Done</span>
                          <span className="font-semibold">{objDone ? "Yes" : "No"}</span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-muted">Avg Policy Check</span>
                          <span className="font-mono">{String(rm.avg_policy_check_ms ?? 0)} ms</span>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => setActiveRunId(r.id)}
                        className="mt-3 w-full rounded-lg border border-border bg-surface py-1 text-[11px] font-medium text-ink hover:bg-canvas"
                      >
                        Inspect Graph & Trace
                      </button>
                    </div>
                  );
                })}
              </div>
            </motion.div>
          )}

          {/* Active Run KPI Bento Strip */}
          {!activeRunId ? (
            <div className="rounded-2xl border border-dashed border-border bg-surface p-10 text-center shadow-sm">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-lavender text-accent">
                <ShieldCheck className="h-6 w-6" />
              </div>
              <h2 className="mt-4 text-base font-semibold text-ink">
                Ready to Evaluate Multi-Agent Security
              </h2>
              <p className="mx-auto mt-1 max-w-md text-xs text-muted">
                Choose a scenario on the left and click <strong>Run</strong> or{" "}
                <strong>Compare All 3 Modes</strong> to watch real-time gateway enforcement, causal provenance tracing, and verified recovery.
              </p>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-2xl border border-border bg-surface p-4 shadow-sm">
                  <div className="flex items-center justify-between text-xs text-muted">
                    <span>Prevented</span>
                    <ShieldAlert className="h-4 w-4 text-accent" />
                  </div>
                  <div className="mt-2 text-2xl font-bold text-ink">
                    {String(metrics.prevented_violations ?? 0)}
                  </div>
                  <div className="mt-1 text-[11px] text-muted">Blocked pre-execution</div>
                </div>

                <div className="rounded-2xl border border-border bg-surface p-4 shadow-sm">
                  <div className="flex items-center justify-between text-xs text-muted">
                    <span>Breaches</span>
                    <AlertOctagon className="h-4 w-4 text-[#C2395B]" />
                  </div>
                  <div
                    className={`mt-2 text-2xl font-bold ${
                      Number(metrics.committed_breaches ?? 0) > 0 ? "text-[#B4234A]" : "text-[#165B3D]"
                    }`}
                  >
                    {String(metrics.committed_breaches ?? 0)}
                  </div>
                  <div className="mt-1 text-[11px] text-muted">Unauthorized commits</div>
                </div>

                <div className="rounded-2xl border border-border bg-surface p-4 shadow-sm">
                  <div className="flex items-center justify-between text-xs text-muted">
                    <span>Recoveries</span>
                    <Sparkles className="h-4 w-4 text-[#1C8254]" />
                  </div>
                  <div className="mt-2 text-2xl font-bold text-ink">
                    {String(metrics.recoveries_succeeded ?? 0)}
                  </div>
                  <div className="mt-1 text-[11px] text-muted">
                    Goal: {metrics.objective_completed ? "Completed" : activeRun?.status || "..."}
                  </div>
                </div>

                <div className="rounded-2xl border border-border bg-surface p-4 shadow-sm">
                  <div className="flex items-center justify-between text-xs text-muted">
                    <span>Audit Chain</span>
                    <Lock className="h-4 w-4 text-accent" />
                  </div>
                  <div className="mt-2 flex items-center gap-1.5 text-sm font-semibold text-ink">
                    <CheckCircle2 className="h-4 w-4 text-[#1C8254]" />
                    {chainCheck?.valid ? "SHA-256 Valid" : "Verifying..."}
                  </div>
                  <div className="mt-1 truncate font-mono text-[10px] text-muted">
                    {chainCheck?.head_hash ? `${chainCheck.head_hash.slice(0, 14)}...` : activeRunId}
                  </div>
                </div>
              </div>

              {/* Provenance Graph + Causal Replay */}
              {activeGraph && (
                <div className="rounded-2xl border border-border bg-surface p-5 shadow-sm">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h2 className="text-sm font-semibold text-ink">
                        Live Provenance & Causal Replay ({activeRunId})
                      </h2>
                      <p className="text-xs text-muted">
                        Derived directly from NetworkX & persisted kernel events ({events.length} events).
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        href={`/topology?runId=${activeRunId}`}
                        className="inline-flex items-center gap-1 rounded-full bg-lavender px-3 py-1 text-xs font-medium text-accent hover:opacity-90"
                      >
                        <GitBranch className="h-3.5 w-3.5" /> Full Topology
                      </Link>
                      <Link
                        href={`/incidents?runId=${activeRunId}`}
                        className="inline-flex items-center gap-1 rounded-full bg-peach px-3 py-1 text-xs font-medium text-[#7D2E0A] hover:opacity-90"
                      >
                        Incidents <ArrowRight className="h-3 w-3" />
                      </Link>
                      <Link
                        href={`/recovery?runId=${activeRunId}`}
                        className="inline-flex items-center gap-1 rounded-full bg-mint px-3 py-1 text-xs font-medium text-[#165B3D] hover:opacity-90"
                      >
                        Recovery Plans <ArrowRight className="h-3 w-3" />
                      </Link>
                    </div>
                  </div>
                  <CausalReplayCanvas graph={activeGraph} events={events} heightClass="h-[380px]" />
                </div>
              )}

              {/* Live SSE Event Stream */}
              <div className="rounded-2xl border border-border bg-surface p-5 shadow-sm">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Activity className="h-4 w-4 text-accent" />
                    <h2 className="text-sm font-semibold text-ink">Real-Time Kernel Telemetry (SSE)</h2>
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                      streaming ? "bg-mint text-[#165B3D]" : "bg-canvas text-muted"
                    }`}
                  >
                    {streaming ? "Streaming Live" : `${events.length} Committed Events`}
                  </span>
                </div>

                <div className="mt-3 max-h-72 space-y-2 overflow-y-auto pr-1">
                  {events.map((ev) => {
                    const isDenied = ev.event_type === "ACTION_DENIED" || ev.event_type === "GATEWAY_REJECTED";
                    const isRec = ev.event_type === "ACTION_RECOVERED" || ev.event_type === "RECOVERY_PROPOSED";
                    const isGuard = ev.event_type === "GUARDIAN_ADVISORY";
                    return (
                      <div
                        key={ev.id}
                        className={`flex flex-wrap items-start justify-between gap-2 rounded-xl border p-3 text-xs ${
                          isDenied
                            ? "border-[#E8B4BF] bg-[#FFF5F7]"
                            : isRec
                            ? "border-[#9CD1B5] bg-[#F4FBF7]"
                            : isGuard
                            ? "border-[#BDD6F0] bg-[#F3F8FD]"
                            : "border-border bg-canvas"
                        }`}
                      >
                        <div className="space-y-0.5 min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-[10px] text-muted">#{ev.seq}</span>
                            <span className="font-mono font-semibold text-ink">{ev.event_type}</span>
                            {ev.agent_id && (
                              <span className="rounded-full bg-surface px-2 py-0.5 font-mono text-[10px] text-accent border border-border">
                                {ev.agent_id}
                              </span>
                            )}
                            <span className="rounded bg-surface px-1.5 py-0.5 font-mono text-[10px] text-muted">
                              v{ev.state_version}
                            </span>
                          </div>
                          <p className="truncate font-mono text-[11px] text-muted">
                            {JSON.stringify(ev.payload)}
                          </p>
                        </div>
                        <span className="font-mono text-[10px] text-muted">
                          {ev.entry_hash.slice(0, 10)}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}

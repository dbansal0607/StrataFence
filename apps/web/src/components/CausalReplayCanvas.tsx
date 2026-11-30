"use client";

import "@xyflow/react/dist/style.css";
import { useEffect, useMemo, useState } from "react";
import {
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Pause,
  Play,
  RotateCcw,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import type { ProvenanceGraph, RuntimeEvent } from "@/lib/schemas";

const COLUMN_BY_TYPE: Record<string, number> = {
  agent: 0,
  guardian: 0,
  artifact: 1,
  approval: 1,
  action: 2,
  resource: 3,
  incident: 3,
};

function nodeColors(nodeType: string, status: string, classification?: string | null) {
  if (nodeType === "incident") {
    return status === "BREACHED"
      ? { bg: "#FDECEF", border: "#C2395B", text: "#8A1538" }
      : { bg: "#F8E5DB", border: "#C25E28", text: "#7D2E0A" };
  }
  if (nodeType === "guardian") {
    return { bg: "#DDEAF8", border: "#8BB2DF", text: "#1F3F68" };
  }
  if (nodeType === "artifact") {
    if (classification === "RESTRICTED" || classification === "CONFIDENTIAL") {
      return { bg: "#F8E5DB", border: "#D97B48", text: "#7D2E0A" };
    }
    if (classification === "PUBLIC") {
      return { bg: "#DDEEE5", border: "#66B58B", text: "#165B3D" };
    }
    return { bg: "#F7EDCF", border: "#D4B65E", text: "#634A04" };
  }
  if (nodeType === "approval") {
    return status === "STALE"
      ? { bg: "#F8E5DB", border: "#D97B48", text: "#7D2E0A" }
      : { bg: "#DDEEE5", border: "#66B58B", text: "#165B3D" };
  }
  if (nodeType === "action") {
    if (status === "DENIED") return { bg: "#FDECEF", border: "#C2395B", text: "#8A1538" };
    if (status === "RECOVERED") return { bg: "#DDEEE5", border: "#2B9464", text: "#165B3D" };
    return { bg: "#FFFFFF", border: "#7663B9", text: "#29243D" };
  }
  if (nodeType === "resource") {
    return { bg: "#E8E2FA", border: "#7663B9", text: "#29243D" };
  }
  return { bg: "#FFFFFF", border: "#D3CDE4", text: "#29243D" };
}

export function CausalReplayCanvas({
  graph,
  events = [],
  heightClass = "h-[480px]",
  showReplayControls = true,
}: {
  graph: ProvenanceGraph;
  events?: RuntimeEvent[];
  heightClass?: string;
  showReplayControls?: boolean;
}) {
  const [filter, setFilter] = useState<"all" | "agents" | "artifacts" | "incidents">("all");
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);
  const [replayIndex, setReplayIndex] = useState<number>(events.length);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    setReplayIndex(events.length);
    setPlaying(false);
  }, [events.length, graph.run_id]);

  useEffect(() => {
    if (!playing) return;
    if (replayIndex >= events.length) {
      setPlaying(false);
      return;
    }
    const timer = setTimeout(() => {
      setReplayIndex((i) => Math.min(events.length, i + 1));
    }, 900);
    return () => clearTimeout(timer);
  }, [playing, replayIndex, events.length]);

  const activeEvent: RuntimeEvent | null =
    events.length > 0 && replayIndex > 0 ? events[Math.min(replayIndex - 1, events.length - 1)] : null;

  const visibleActionIdsAtStep = useMemo(() => {
    if (!events.length || replayIndex >= events.length) return null;
    const set = new Set<string>();
    for (let i = 0; i < replayIndex; i++) {
      const ev = events[i];
      if (ev.action_id) set.add(`action:${ev.action_id}`);
    }
    return set;
  }, [events, replayIndex]);

  const { nodes, edges } = useMemo(() => {
    const filtered = graph.nodes.filter((n) => {
      if (filter === "agents") return n.node_type === "agent" || n.node_type === "guardian";
      if (filter === "artifacts") return n.node_type === "artifact" || n.node_type === "approval";
      if (filter === "incidents") return n.node_type === "action" || n.node_type === "incident";
      return true;
    });

    const colCounts: Record<number, number> = { 0: 0, 1: 0, 2: 0, 3: 0 };
    const causalSet = new Set(graph.causal_violation_path);
    const repairedSet = new Set(graph.repaired_path);

    const rfNodes: Node[] = filtered.map((n) => {
      const col = COLUMN_BY_TYPE[n.node_type] ?? 2;
      const row = colCounts[col] ?? 0;
      colCounts[col] = row + 1;

      const colors = nodeColors(n.node_type, n.status, n.classification);
      const isHighlightedByReplay =
        activeEvent &&
        ((activeEvent.action_id && n.id === `action:${activeEvent.action_id}`) ||
          (activeEvent.agent_id && n.id === `agent:${activeEvent.agent_id}`));

      const dimmedByReplay =
        visibleActionIdsAtStep !== null &&
        n.node_type === "action" &&
        !visibleActionIdsAtStep.has(n.id);

      const isCausal = causalSet.has(n.id);
      const isRepaired = repairedSet.has(n.id);

      return {
        id: n.id,
        position: { x: col * 290 + 30, y: row * 115 + 30 },
        style: {
          background: colors.bg,
          border: `${isHighlightedByReplay ? 3 : 1.5}px solid ${
            isHighlightedByReplay ? "#7663B9" : colors.border
          }`,
          color: colors.text,
          borderRadius: 16,
          padding: "10px 14px",
          width: 235,
          opacity: dimmedByReplay ? 0.25 : 1,
          boxShadow: isHighlightedByReplay
            ? "0 0 0 4px rgba(118, 99, 185, 0.2)"
            : isCausal
            ? "0 4px 14px rgba(194, 57, 91, 0.14)"
            : "0 2px 8px rgba(41, 36, 61, 0.05)",
        },
        data: {
          label: (
            <div className="text-left">
              <div className="flex items-center justify-between gap-1 text-[10px] font-semibold uppercase tracking-wider opacity-75">
                <span>{n.node_type}</span>
                {n.classification ? (
                  <span className="rounded-full bg-white/70 px-1.5 py-0.5 font-mono text-[9px]">
                    {n.classification}
                  </span>
                ) : isRepaired ? (
                  <span className="rounded-full bg-white/80 px-1.5 py-0.5 text-[9px]">REPAIRED</span>
                ) : null}
              </div>
              <div className="mt-1 truncate text-xs font-semibold">{n.label}</div>
              <div className="mt-0.5 truncate font-mono text-[10px] opacity-70">{n.status}</div>
            </div>
          ),
        },
      };
    });

    const nodeIds = new Set(rfNodes.map((n) => n.id));
    const rfEdges: Edge[] = graph.edges
      .filter((e) => nodeIds.has(e.source) && nodeIds.has(e.target))
      .map((e) => {
        const isBad = e.status === "blocked" || e.status === "breached" || e.status === "tainted" || e.status === "stale";
        const isRepaired = e.status === "repaired";
        const stroke = isBad ? "#C2395B" : isRepaired ? "#1C8254" : "#8F87AD";
        return {
          id: e.id,
          source: e.source,
          target: e.target,
          label: e.edge_type.replaceAll("_", " "),
          animated: isBad || isRepaired,
          style: {
            stroke,
            strokeWidth: isBad || isRepaired ? 2.2 : 1.4,
            strokeDasharray: e.status === "blocked" || e.status === "stale" ? "5 4" : undefined,
          },
          labelStyle: { fontSize: 10, fill: "#625E73", fontWeight: 500 },
          markerEnd: { type: MarkerType.ArrowClosed, color: stroke },
        };
      });

    return { nodes: rfNodes, edges: rfEdges };
  }, [graph, filter, activeEvent, visibleActionIdsAtStep]);

  const selectedNode = graph.nodes.find((n) => n.id === selectedNodeId) ?? null;
  const selectedEdge = graph.edges.find((e) => e.id === selectedEdgeId) ?? null;

  return (
    <div className="space-y-3">
      {/* Top Toolbar: Filters + Legend */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              ["all", "All Nodes"],
              ["agents", "Agents & Guardians"],
              ["artifacts", "Artifacts & Approvals"],
              ["incidents", "Actions & Incidents"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setFilter(key)}
              className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                filter === key
                  ? "bg-accent text-white"
                  : "border border-border bg-surface text-muted hover:bg-lavender/50"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-3 text-[11px] text-muted">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[#7663B9]" /> Normal Flow
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[#C2395B]" /> Tainted / Blocked Causal Path
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[#1C8254]" /> Verified Recovery Path
          </span>
        </div>
      </div>

      {/* Causal Breach Replay Bar */}
      {showReplayControls && events.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border bg-canvas px-4 py-2.5">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                if (replayIndex >= events.length) setReplayIndex(1);
                setPlaying((p) => !p);
              }}
              className="inline-flex items-center gap-1 rounded-full bg-accent px-3 py-1 text-xs font-medium text-white hover:opacity-90"
            >
              {playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
              {playing ? "Pause Replay" : "Replay Breach"}
            </button>
            <button
              type="button"
              onClick={() => {
                setPlaying(false);
                setReplayIndex((i) => Math.max(1, i - 1));
              }}
              aria-label="Previous event"
              className="rounded-full border border-border bg-surface p-1 text-ink hover:bg-lavender/50"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => {
                setPlaying(false);
                setReplayIndex((i) => Math.min(events.length, i + 1));
              }}
              aria-label="Next event"
              className="rounded-full border border-border bg-surface p-1 text-ink hover:bg-lavender/50"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => {
                setPlaying(false);
                setReplayIndex(events.length);
              }}
              className="inline-flex items-center gap-1 rounded-full border border-border bg-surface px-2.5 py-1 text-xs text-muted hover:text-ink"
            >
              <RotateCcw className="h-3 w-3" /> Full Graph
            </button>
          </div>

          <div className="flex flex-1 items-center gap-3 min-w-[200px]">
            <input
              type="range"
              min={1}
              max={events.length}
              value={Math.max(1, replayIndex)}
              onChange={(e) => {
                setPlaying(false);
                setReplayIndex(Number(e.target.value));
              }}
              className="w-full accent-[#7663B9]"
              aria-label="Replay step slider"
            />
            <span className="whitespace-nowrap font-mono text-xs text-muted">
              Step {replayIndex}/{events.length}
            </span>
          </div>

          {activeEvent && (
            <div className="flex items-center gap-2 rounded-xl bg-surface px-3 py-1.5 text-xs border border-border">
              {activeEvent.event_type === "ACTION_DENIED" ? (
                <ShieldAlert className="h-3.5 w-3.5 text-[#C2395B]" />
              ) : activeEvent.event_type === "ACTION_RECOVERED" ? (
                <Sparkles className="h-3.5 w-3.5 text-[#1C8254]" />
              ) : (
                <AlertTriangle className="h-3.5 w-3.5 text-accent" />
              )}
              <span className="font-mono font-semibold">{activeEvent.event_type}</span>
              {activeEvent.agent_id && <span className="text-muted">({activeEvent.agent_id})</span>}
              <span className="rounded bg-lavender px-1.5 py-0.5 font-mono text-[10px]">
                v{activeEvent.state_version}
              </span>
            </div>
          )}
        </div>
      )}

      {/* React Flow Canvas */}
      <div className={`${heightClass} w-full overflow-hidden rounded-2xl border border-border bg-[#FCFBFE]`}>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          fitView
          onNodeClick={(_ev, node) => {
            setSelectedEdgeId(null);
            setSelectedNodeId(node.id);
          }}
          onEdgeClick={(_ev, edge) => {
            setSelectedNodeId(null);
            setSelectedEdgeId(edge.id);
          }}
        >
          <Background color="#E7E4EF" gap={20} />
          <Controls />
          <MiniMap
            nodeColor={(n) => String(n.style?.border || "#7663B9")}
            maskColor="rgba(248, 247, 252, 0.75)"
          />
        </ReactFlow>
      </div>

      {/* Node / Edge Inspector Drawer */}
      {(selectedNode || selectedEdge) && (
        <div className="rounded-2xl border border-border bg-surface p-4 text-xs shadow-sm">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-ink">
              {selectedNode ? `Node Inspector — ${selectedNode.label}` : `Edge Inspector — ${selectedEdge?.edge_type}`}
            </span>
            <button
              type="button"
              onClick={() => {
                setSelectedNodeId(null);
                setSelectedEdgeId(null);
              }}
              className="text-muted hover:text-ink"
            >
              Close
            </button>
          </div>
          <pre className="mt-2 overflow-x-auto rounded-xl bg-canvas p-3 font-mono text-[11px] text-ink">
            {JSON.stringify(selectedNode || selectedEdge, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}

"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Sliders } from "lucide-react";
import { api } from "@/lib/api";

export default function PolicyStudioPage() {
  const qc = useQueryClient();
  const [adminToken, setAdminToken] = useState("");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const { data: overview } = useQuery({
    queryKey: ["overview"],
    queryFn: api.overview,
  });

  const { data: policies } = useQuery({
    queryKey: ["policies"],
    queryFn: api.listPolicies,
  });

  const adminEnabled = Boolean(overview?.admin_endpoints_enabled && overview?.admin_token_configured);

  const handleToggle = async (id: string, currentEnabled: boolean) => {
    setStatusMsg(null);
    try {
      await api.patchPolicy(id, adminToken, { enabled: !currentEnabled });
      qc.invalidateQueries({ queryKey: ["policies"] });
      setStatusMsg(`Updated ${id} enforcement state.`);
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Authorization failed");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-border bg-surface p-5 shadow-sm">
        <div>
          <h1 className="flex items-center gap-2 text-lg font-semibold text-ink">
            <Sliders className="h-5 w-5 text-accent" />
            Policy Studio — Deterministic Global Invariants
          </h1>
          <p className="mt-1 text-xs text-muted">
            Typed, validated security predicates evaluated deterministically inside the TCB. Natural-language policy strings are never dynamically executed.
          </p>
        </div>

        <div className="flex items-center gap-2 rounded-xl border border-border bg-canvas px-3 py-2">
          <KeyRound className="h-4 w-4 text-accent" />
          <input
            type="password"
            value={adminToken}
            onChange={(e) => setAdminToken(e.target.value)}
            placeholder={adminEnabled ? "Enter operator token..." : "Admin disabled (public demo)"}
            disabled={!adminEnabled}
            className="w-52 bg-transparent font-mono text-xs text-ink focus:outline-none disabled:opacity-60"
          />
        </div>
      </div>

      {!adminEnabled && (
        <div className="rounded-xl border border-border bg-butter/60 px-4 py-2 text-xs text-[#634A04]">
          Public Demo Mode: policy mutations require operator authorization and a configured server-side secret (`STRATAFENCE_ENABLE_ADMIN_ENDPOINTS=true`). Viewing live enforced policies in read-only mode.
        </div>
      )}

      {statusMsg && (
        <div className="rounded-xl border border-border bg-lavender/40 px-4 py-2 text-xs font-medium text-ink">
          {statusMsg}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {(policies || []).map((pol) => (
          <div key={pol.id} className="rounded-2xl border border-border bg-surface p-5 shadow-sm space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="flex items-center gap-2">
                  <span className="rounded-lg bg-lavender px-2 py-0.5 font-mono text-xs font-bold text-accent">
                    {pol.id}
                  </span>
                  <h2 className="text-sm font-semibold text-ink">{pol.name}</h2>
                </div>
                <div className="mt-1 flex items-center gap-2 text-[11px]">
                  <span
                    className={`rounded-full px-2 py-0.5 font-semibold ${
                      pol.severity === "CRITICAL" ? "bg-peach text-[#8A1538]" : "bg-butter text-[#634A04]"
                    }`}
                  >
                    {pol.severity}
                  </span>
                  <span className="font-mono text-muted">{pol.enforcement_behavior}</span>
                </div>
              </div>

              <button
                type="button"
                onClick={() => handleToggle(pol.id, pol.enabled)}
                className={`rounded-full px-3 py-1 text-xs font-semibold ${
                  pol.enabled ? "bg-mint text-[#165B3D]" : "bg-canvas text-muted border border-border"
                }`}
              >
                {pol.enabled ? "Enabled" : "Disabled"}
              </button>
            </div>

            <p className="text-xs text-muted">{pol.description}</p>

            <div className="rounded-xl bg-canvas p-3">
              <div className="text-[10px] font-semibold uppercase text-muted">Typed Parameters</div>
              <pre className="mt-1 overflow-x-auto font-mono text-[11px] text-ink">
                {JSON.stringify(pol.parameters, null, 2)}
              </pre>
            </div>

            <div className="text-[11px] text-muted">
              <span className="font-semibold text-ink">Example: </span>
              {pol.examples[0]}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

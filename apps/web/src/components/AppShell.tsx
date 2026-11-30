"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  GitBranch,
  Play,
  Shield,
  ShieldCheck,
  Sliders,
  Sparkles,
} from "lucide-react";
import type { ReactNode } from "react";
import { api } from "@/lib/api";

const NAV_ITEMS = [
  { href: "/", label: "Playground", icon: Play },
  { href: "/topology", label: "Agent Topology", icon: GitBranch },
  { href: "/overview", label: "Command Center", icon: Activity },
  { href: "/incidents", label: "Incidents", icon: AlertTriangle },
  { href: "/recovery", label: "Recovery", icon: Sparkles },
  { href: "/policies", label: "Policy Studio", icon: Sliders },
  { href: "/benchmarks", label: "Benchmarks", icon: BarChart3 },
];

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { data: health, isError } = useQuery({
    queryKey: ["health"],
    queryFn: api.health,
    refetchInterval: 10000,
  });

  return (
    <div className="min-h-screen bg-canvas text-ink">
      {/* Top Pill Navigation Header (inspired by Pastel Bento reference) */}
      <header className="sticky top-0 z-30 border-b border-border bg-surface/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-accent text-white shadow-sm">
              <Shield className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-base font-semibold tracking-tight text-ink">StrataFence</span>
                <span className="hidden rounded-full bg-lavender px-2 py-0.5 text-[11px] font-medium text-accent sm:inline-block">
                  Runtime v1.0
                </span>
              </div>
              <p className="hidden text-[11px] text-muted md:block">
                Intelligence can be distributed. Security cannot be fragmented.
              </p>
            </div>
          </Link>

          <nav
            aria-label="Primary Navigation"
            className="flex items-center gap-1 overflow-x-auto rounded-full border border-border bg-canvas p-1"
          >
            {NAV_ITEMS.map((item) => {
              const active = pathname === item.href;
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-1.5 whitespace-nowrap rounded-full px-3.5 py-1.5 text-xs font-medium transition-colors ${
                    active
                      ? "bg-accent text-white shadow-sm"
                      : "text-muted hover:bg-lavender/50 hover:text-ink"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>

          <div className="flex items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ${
                isError
                  ? "bg-peach text-[#9E2440]"
                  : health?.status === "ok"
                  ? "bg-mint text-[#165B3D]"
                  : "bg-butter text-[#7A5901]"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  isError ? "bg-[#C2395B]" : health?.status === "ok" ? "bg-[#1C8254]" : "bg-[#C28D0A]"
                }`}
              />
              {isError ? "API Offline" : health?.status === "ok" ? "Kernel Ready" : "Connecting"}
            </span>
          </div>
        </div>
      </header>

      {/* Main Content with Slim Left Quick-Rail */}
      <div className="mx-auto flex max-w-[1440px] gap-5 px-4 py-6 sm:px-6">
        <aside className="hidden w-14 shrink-0 flex-col items-center gap-2 rounded-2xl border border-border bg-surface py-4 shadow-sm lg:flex">
          {NAV_ITEMS.map((item) => {
            const active = pathname === item.href;
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                title={item.label}
                aria-label={item.label}
                className={`flex h-10 w-10 items-center justify-center rounded-xl transition-colors ${
                  active
                    ? "bg-accent text-white shadow-sm"
                    : "text-muted hover:bg-lavender/60 hover:text-ink"
                }`}
              >
                <Icon className="h-4 w-4" />
              </Link>
            );
          })}
          <div className="mt-auto pt-4">
            <div
              title="Deterministic TCB Active"
              className="flex h-9 w-9 items-center justify-center rounded-xl bg-mint text-[#165B3D]"
            >
              <ShieldCheck className="h-4 w-4" />
            </div>
          </div>
        </aside>

        <main className="min-w-0 flex-1">{children}</main>
      </div>
    </div>
  );
}

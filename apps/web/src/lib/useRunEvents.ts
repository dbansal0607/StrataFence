"use client";

import { useEffect, useState } from "react";
import { API_BASE, api } from "./api";
import { EventSchema, type RuntimeEvent } from "./schemas";

export function useRunEvents(runId: string | null) {
  const [events, setEvents] = useState<RuntimeEvent[]>([]);
  const [streaming, setStreaming] = useState(false);

  useEffect(() => {
    if (!runId) {
      setEvents([]);
      setStreaming(false);
      return;
    }

    let cancelled = false;
    setEvents([]);
    setStreaming(true);

    const sseUrl =
      API_BASE === "/api/backend"
        ? `/api/backend/runs/${runId}/events`
        : `${API_BASE}/api/v1/runs/${runId}/events`;
    const es = new EventSource(sseUrl);
    const seen = new Set<number>();

    const handleEvent = (raw: MessageEvent) => {
      if (cancelled) return;
      try {
        const parsed = EventSchema.parse(JSON.parse(raw.data));
        if (seen.has(parsed.seq)) return;
        seen.add(parsed.seq);
        setEvents((prev) => [...prev, parsed].sort((a, b) => a.seq - b.seq));
      } catch {
        // ignore parse noise
      }
    };

    const eventTypes = [
      "RUN_CREATED",
      "RUN_STARTED",
      "ACTION_PROPOSED",
      "ACTION_EXECUTED",
      "ACTION_DENIED",
      "ACTION_RECOVERED",
      "GUARDIAN_ADVISORY",
      "RECOVERY_PROPOSED",
      "RECOVERY_FAILED",
      "RECOVERY_HALTED",
      "GATEWAY_REJECTED",
      "RUN_COMPLETED",
      "RUN_FAILED",
      "RUN_CANCELLED",
    ];
    for (const type of eventTypes) {
      es.addEventListener(type, handleEvent as EventListener);
    }

    es.addEventListener("stream_end", () => {
      setStreaming(false);
      es.close();
    });

    es.onerror = async () => {
      es.close();
      setStreaming(false);
      if (!cancelled) {
        try {
          const snapshot = await api.getRunEventsJson(runId);
          if (!cancelled) setEvents(snapshot);
        } catch {
          // ignore
        }
      }
    };

    return () => {
      cancelled = true;
      es.close();
    };
  }, [runId]);

  return { events, streaming };
}

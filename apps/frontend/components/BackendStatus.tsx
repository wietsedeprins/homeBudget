"use client";

import { useEffect, useState } from "react";

import { type BackendState, fetchBackendState } from "@/lib/api";

const LABELS: Record<BackendState["kind"] | "loading", string> = {
  loading: "Backend controleren…",
  ok: "Backend en database bereikbaar",
  degraded: "Backend bereikbaar, database niet",
  offline: "Backend niet bereikbaar",
};

export function BackendStatus({ load = fetchBackendState }: { load?: () => Promise<BackendState> }) {
  const [state, setState] = useState<BackendState | null>(null);

  useEffect(() => {
    let active = true;
    load().then((s) => {
      if (active) setState(s);
    });
    return () => {
      active = false;
    };
  }, [load]);

  const kind = state?.kind ?? "loading";
  return (
    <p className={`status status-${kind}`} role="status">
      <span className="dot" aria-hidden="true" />
      {LABELS[kind]}
      {state?.kind === "ok" && state.revision ? ` · schema ${state.revision}` : null}
    </p>
  );
}

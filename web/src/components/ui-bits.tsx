"use client";
// Small shared pieces: status badges, async loading, dates.
import { useCallback, useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { useSession } from "@/lib/session";

const TONE: Record<string, string> = {
  yes: "bg-emerald-100 text-emerald-900", done: "bg-emerald-100 text-emerald-900",
  completed: "bg-emerald-100 text-emerald-900", closed: "bg-emerald-100 text-emerald-900",
  partial: "bg-amber-100 text-amber-900", contained: "bg-amber-100 text-amber-900", medium: "bg-amber-100 text-amber-900",
  open: "bg-sky-100 text-sky-900", not_found: "bg-slate-100 text-slate-900", low: "bg-slate-100 text-slate-900",
  no: "bg-red-100 text-red-900", overdue: "bg-red-100 text-red-900", high: "bg-red-100 text-red-900",
  rejected: "bg-slate-200 text-slate-900", drill: "bg-violet-100 text-violet-900",
  healthy: "bg-emerald-100 text-emerald-900", available: "bg-emerald-100 text-emerald-900", stale: "bg-amber-100 text-amber-900",
};

export function Status({ value }: { value: string | null | undefined }) {
  const v = value ?? "unknown";
  return <Badge className={TONE[v] ?? "bg-slate-100 text-slate-900"}>{v.replace(/_/g, " ")}</Badge>;
}

/** GET a path with the session token; returns [data, error, reload]. */
export function useApiData<T>(path: string | null): [T | null, string | null, () => void] {
  const { api } = useSession();
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    if (!path) return;
    api<T>(path).then(setData, (e) => setError(String(e.message ?? e)));
  }, [api, path]);
  useEffect(load, [load]);
  return [data, error, load];
}

export function Loading({ error }: { error?: string | null }) {
  return error ? <p className="text-destructive">{error}</p> : <p className="text-muted-foreground">Loading…</p>;
}

export const fmt = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "—";


/** A secret the API returns once (tokens, signing secrets): show it with a warning, never store it. */
export function SecretOnce({ label, value, children }: { label: string; value: string; children?: React.ReactNode }) {
  return (
    <div className="space-y-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm" role="alert">
      <p className="font-medium">{label}: copy it now. It won&apos;t be shown again.</p>
      <code className="block break-all rounded bg-white p-2" data-testid="secret">{value}</code>
      {children}
    </div>
  );
}

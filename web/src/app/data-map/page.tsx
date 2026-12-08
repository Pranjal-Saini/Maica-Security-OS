"use client";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Loading, Status, fmt, useApiData } from "@/components/ui-bits";
import { canAny, useSession } from "@/lib/session";
import { AddSystem, Processors, RecordProcessing, type Prefill } from "./declare";
import { DataFlow } from "./flow";

type System = {
  id: string; name: string; kind: string; country: string | null; connected: boolean; last_scan_at: string | null;
  discovered: { id: string; name: string; sensitivity: string; locations: number }[];
  declared: { category_id: string; category: string; purpose: string; legal_basis: string; processor: string | null;
              processor_country: string | null; contract_signed: boolean | null }[];
  risks: { type: string; detail: string }[];
};

export default function DataMap() {
  const s = useSession();
  const [systems, error, reload] = useApiData<System[]>("/data-map");
  const [prefill, setPrefill] = useState<Prefill | null>(null);
  if (!systems) return <Loading error={error} />;
  const write = canAny(s, "owner", "dpo", "analyst", "system_owner");
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Data map</h1>
        {canAny(s, "owner", "dpo", "auditor") && (
          <Button variant="outline" onClick={() => s.download("/ropa.csv", "ropa.csv").catch((e) => alert(e.message))}>
            Export RoPA (CSV)</Button>
        )}
      </div>
      {systems.length === 0 && <p className="text-muted-foreground">No systems yet. Register a scanner agent on the Integrations page, or add systems by hand below.</p>}
      <DataFlow systems={systems} />
      {systems.map((x) => (
        <Card key={x.id} data-testid="system">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              {x.name} <span className="text-sm font-normal text-muted-foreground">{x.kind}{x.country ? ` · ${x.country}` : ""}</span>
              <Status value={x.connected ? "connected" : "manual"} />
              {x.risks.length > 0 && <Status value="high" />}
            </CardTitle>
            {x.last_scan_at && <p className="text-xs text-muted-foreground">last scan {fmt(x.last_scan_at)}</p>}
          </CardHeader>
          <CardContent className="grid gap-4 text-sm md:grid-cols-3">
            <div><h3 className="mb-1 font-medium">Discovered</h3>
              {x.discovered.length ? x.discovered.map((f) => <div key={f.id}>{f.name} <Status value={f.sensitivity} /> <span className="text-xs text-muted-foreground">{f.locations} locations</span>
                {write && !x.declared.some((d) => d.category_id === f.id) && (
                  <Button variant="link" size="sm" onClick={() => { setPrefill({ system_id: x.id, data_category_id: f.id });
                    document.getElementById("record-processing")?.scrollIntoView({ behavior: "smooth" }); }}>record purpose</Button>)}</div>)
                : <span className="text-muted-foreground">nothing found</span>}</div>
            <div><h3 className="mb-1 font-medium">Declared processing</h3>
              {x.declared.length ? x.declared.map((d, i) => <div key={i}>{d.category} → {d.purpose} <span className="text-xs text-muted-foreground">({d.legal_basis.replace(/_/g, " ")}{d.processor ? `, via ${d.processor}` : ""})</span></div>)
                : <span className="text-muted-foreground">none recorded</span>}</div>
            <div><h3 className="mb-1 font-medium">Risks</h3>
              {x.risks.length ? x.risks.map((r, i) => <div key={i} className="text-red-800">{r.detail}</div>)
                : <span className="text-muted-foreground">none</span>}</div>
          </CardContent>
        </Card>
      ))}
      {write && <>
        <RecordProcessing key={systems.length} prefill={prefill} onDone={reload} />  {/* remount refetches its lists after a system is added */}
        <AddSystem onDone={reload} />
      </>}
      <Processors key={`p${systems.length}`} write={write} onDone={reload} />
    </div>
  );
}

"use client";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Loading, Status, fmt, useApiData } from "@/components/ui-bits";
import { canAny, useSession } from "@/lib/session";

type System = {
  id: string; name: string; kind: string; country: string | null; connected: boolean; last_scan_at: string | null;
  discovered: { id: string; name: string; sensitivity: string; locations: number }[];
  declared: { category: string; purpose: string; legal_basis: string; processor: string | null }[];
  risks: { type: string; detail: string }[];
};

export default function DataMap() {
  const s = useSession();
  const [systems, error] = useApiData<System[]>("/data-map");
  if (!systems) return <Loading error={error} />;
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Data map</h1>
        {canAny(s, "owner", "dpo", "auditor") && (
          <Button variant="outline" onClick={() => s.download("/ropa.csv", "ropa.csv").catch((e) => alert(e.message))}>
            Export RoPA (CSV)</Button>
        )}
      </div>
      {systems.length === 0 && <p className="text-muted-foreground">No systems yet. Register a scanner agent or add systems through the API.</p>}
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
              {x.discovered.length ? x.discovered.map((f) => <div key={f.id}>{f.name} <Status value={f.sensitivity} /> <span className="text-xs text-muted-foreground">{f.locations} locations</span></div>)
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
    </div>
  );
}

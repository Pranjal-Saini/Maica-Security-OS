"use client";
// Data inventory: every place personal data was found, who owns it, and each category's sensitivity and retention.
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Loading, Status, fmt, useApiData } from "@/components/ui-bits";
import { canAny, useSession } from "@/lib/session";

type Finding = { id: string; location: string; matches: number; sampled: number; first_seen: string; system_id: string;
  system: string; kind: string; owner_email: string | null; last_scan_at: string | null; category_id: string; category: string };
type Category = { id: string; name: string; code: string | null; sensitivity: string; children: boolean;
  retention_days: number | null; locations: number };
const sel = "rounded-md border bg-background px-2 py-1 text-sm";

function CategoryRow({ c, write, onSaved }: { c: Category; write: boolean; onSaved: () => void }) {
  const s = useSession();
  const [days, setDays] = useState(c.retention_days?.toString() ?? "");
  const patch = (body: object) => s.api(`/graph/data-categories/${c.id}`, { method: "PATCH", body: JSON.stringify(body) })
    .then(onSaved, (e) => alert(e.message));
  return (
    <tr className="border-t" data-testid="category">
      <td className="py-1.5">{c.name}</td>
      <td>{write ? <select aria-label={`Sensitivity of ${c.name}`} className={sel} value={c.sensitivity}
                           onChange={(e) => patch({ sensitivity: e.target.value })}>
          <option>low</option><option>medium</option><option>high</option></select> : <Status value={c.sensitivity} />}</td>
      <td><Checkbox aria-label={`Children's data: ${c.name}`} checked={c.children} disabled={!write}
                    onCheckedChange={(v) => patch({ children: !!v })} /></td>
      <td>{write ? <span className="flex items-center gap-1">
          <Input aria-label={`Retention days for ${c.name}`} className="h-8 w-24" type="number" min={1} value={days}
                 onChange={(e) => setDays(e.target.value)} />
          <Button size="sm" variant="outline" disabled={days === (c.retention_days?.toString() ?? "")}
                  onClick={() => patch({ retention_days: days ? Number(days) : null })}>Save</Button></span>
        : (c.retention_days ? `${c.retention_days} days` : "not set")}</td>
      <td className="text-right">{c.locations}</td>
    </tr>
  );
}

function OwnerCell({ f, write, onSaved }: { f: Finding; write: boolean; onSaved: () => void }) {
  const s = useSession();
  const [v, setV] = useState(f.owner_email ?? "");
  if (!write) return <>{f.owner_email ?? <span className="text-red-800">no owner</span>}</>;
  return (
    <span className="flex items-center gap-1">
      <Input aria-label={`Owner of ${f.system}`} className="h-8 w-48" type="email" placeholder="owner@company" value={v}
             onChange={(e) => setV(e.target.value)} />
      <Button size="sm" variant="outline" disabled={v === (f.owner_email ?? "")}
              onClick={() => s.api(`/graph/systems/${f.system_id}`, { method: "PATCH", body: JSON.stringify({ owner_email: v || null }) })
                .then(onSaved, (e) => alert(e.message))}>Save</Button>
    </span>
  );
}

export default function Inventory() {
  const s = useSession();
  const [inv, error, reload] = useApiData<{ findings: Finding[]; categories: Category[] }>("/inventory");
  if (!inv) return <Loading error={error} />;
  const write = canAny(s, "owner", "dpo");
  const seenSystems = new Set<string>();
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Data inventory</h1>
      <Card>
        <CardHeader><CardTitle className="text-base">Data categories</CardTitle>
          <p className="text-sm text-muted-foreground">Sensitivity, children&apos;s data and how long each category is kept. A purpose&apos;s own retention overrides the category&apos;s.</p></CardHeader>
        <CardContent>
          <table className="w-full text-sm">
            <thead className="text-left text-muted-foreground"><tr><th>Category</th><th>Sensitivity</th><th>Children</th><th>Retention</th><th className="text-right">Locations</th></tr></thead>
            <tbody>{inv.categories.map((c) => <CategoryRow key={c.id + c.retention_days + c.sensitivity + c.children} c={c} write={write} onSaved={reload} />)}</tbody>
          </table>
          {inv.categories.length === 0 && <p className="text-muted-foreground">No categories yet.</p>}
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle className="text-base">Every finding</CardTitle>
          <p className="text-sm text-muted-foreground">Found by the scanner agent inside your network. Only counts reach us, never the values.</p></CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-muted-foreground"><tr><th>System</th><th>Location</th><th>Category</th><th className="text-right">Matches</th><th>Owner</th><th>Last scan</th></tr></thead>
            <tbody>{inv.findings.map((f) => {
              const first = !seenSystems.has(f.system_id); seenSystems.add(f.system_id);
              return (
                <tr key={f.id} className="border-t" data-testid="finding">
                  <td className="py-1.5">{f.system}</td>
                  <td className="font-mono text-xs">{f.location}</td>
                  <td>{f.category}</td>
                  <td className="text-right">{f.matches} / {f.sampled}</td>
                  <td>{first ? <OwnerCell key={f.owner_email} f={f} write={write} onSaved={reload} /> : <span className="text-muted-foreground">″</span>}</td>
                  <td className="text-xs text-muted-foreground">{fmt(f.last_scan_at)}</td>
                </tr>);
            })}</tbody>
          </table>
          {inv.findings.length === 0 && <p className="text-muted-foreground">No findings yet. Register a scanner agent on the Integrations page.</p>}
        </CardContent>
      </Card>
    </div>
  );
}

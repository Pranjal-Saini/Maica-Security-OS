"use client";
import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Loading, Status, fmt, useApiData } from "@/components/ui-bits";
import { canAny, useSession } from "@/lib/session";

type Duty = { id: string; duty: string; ref: string; module: string; status: string; why: string; source: string; owner: string | null };
type Dashboard = {
  readiness: { score: number; assessed_at: string | null; duties: Duty[] };
  deadlines: { kind: string; id: string; label: string; due_at: string; is_drill: boolean }[];
  counts: Record<string, number>;
  days_to_dpdp: number;
};

export default function Overview() {
  const s = useSession();
  const [d, error, reload] = useApiData<Dashboard>("/dashboard");
  const [busy, setBusy] = useState(false);
  if (!d) return <Loading error={error} />;
  const r = d.readiness;
  const editOwners = canAny(s, "owner", "dpo");

  async function setOwner(duty: string, current: string | null) {
    const email = prompt("Owner email for this duty", current ?? "");
    if (!email) return;
    await s.api(`/dashboard/owners/${duty}`, { method: "PUT", body: JSON.stringify({ owner_email: email }) })
      .then(reload, (e) => alert(e.message));
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-4 md:grid-cols-4">
        <Card>
          <CardHeader><CardTitle className="text-sm text-muted-foreground">DPDP readiness</CardTitle></CardHeader>
          <CardContent><p className="text-4xl font-semibold" data-testid="score">{r.score}<span className="text-lg">/100</span></p>
            <p className="text-xs text-muted-foreground">{r.assessed_at ? `assessed ${fmt(r.assessed_at)}` : <Link prefetch={false} className="underline" href="/assessment">take the assessment</Link>}</p></CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="text-sm text-muted-foreground">Days until 13 May 2027</CardTitle></CardHeader>
          <CardContent><p className="text-4xl font-semibold">{d.days_to_dpdp}</p></CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="text-sm text-muted-foreground">Rights requests</CardTitle></CardHeader>
          <CardContent><p className="text-4xl font-semibold">{d.counts.open_requests}</p>
            <p className="text-xs text-muted-foreground">{d.counts.overdue_requests} overdue</p></CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="text-sm text-muted-foreground">Systems / open breaches</CardTitle></CardHeader>
          <CardContent><p className="text-4xl font-semibold">{d.counts.systems} / {d.counts.open_breaches}</p>
            <p className="text-xs text-muted-foreground">{d.counts.agents} agents, {d.counts.findings} findings</p></CardContent>
        </Card>
      </div>

      {d.deadlines.length > 0 && (
        <Card>
          <CardHeader><CardTitle>Upcoming deadlines</CardTitle></CardHeader>
          <CardContent>
            <ul className="space-y-1 text-sm">
              {d.deadlines.map((x) => (
                <li key={x.id}>
                  <Link prefetch={false} className="underline" href={`/${x.kind === "breach" ? "breaches" : "requests"}/view?id=${x.id}`}>
                    {x.kind === "breach" ? "Board report" : "Rights request"}: {x.label}</Link>
                  {x.is_drill && <> <Status value="drill" /></>} due {fmt(x.due_at)}
                  {new Date(x.due_at) < new Date() && <> <Status value="overdue" /></>}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Duties</CardTitle>
          {canAny(s, "owner", "dpo", "auditor") && (
            <Button disabled={busy} onClick={async () => {
              setBusy(true);
              await s.download("/evidence-pack", "evidence-pack.zip").catch((e) => alert(e.message));
              setBusy(false);
            }}>{busy ? "Preparing…" : "Download evidence pack"}</Button>
          )}
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader><TableRow>
              <TableHead>Duty</TableHead><TableHead>Status</TableHead><TableHead>Why</TableHead><TableHead>Owner</TableHead>
            </TableRow></TableHeader>
            <TableBody>
              {r.duties.map((x) => (
                <TableRow key={x.id} data-testid={`duty-${x.id}`}>
                  <TableCell><div className="font-medium">{x.duty}</div><div className="text-xs text-muted-foreground">{x.ref}</div></TableCell>
                  <TableCell><Status value={x.status} /></TableCell>
                  <TableCell className="max-w-sm whitespace-normal text-sm">{x.why}
                    <span className="text-xs text-muted-foreground"> ({x.source === "evidence" ? "from platform evidence" : "self-assessed"})</span></TableCell>
                  <TableCell>
                    {editOwners
                      ? <Button variant="link" size="sm" onClick={() => setOwner(x.id, x.owner)}>{x.owner ?? "assign"}</Button>
                      : x.owner ?? "—"}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}

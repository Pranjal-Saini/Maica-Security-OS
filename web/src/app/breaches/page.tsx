"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { Loading, Status, fmt, useApiData } from "@/components/ui-bits";
import { canAny, useSession } from "@/lib/session";

type Breach = { id: string; title: string; severity: string; status: string; is_drill: boolean; aware_at: string;
  board_due_at: string; hours_left: number | null; overdue: boolean };
type System = { id: string; name: string };

export default function Breaches() {
  const s = useSession();
  const router = useRouter();
  const [list, error] = useApiData<Breach[]>("/breaches");
  const [systems] = useApiData<System[]>("/graph/systems");
  const [form, setForm] = useState({ title: "", description: "", severity: "high", is_drill: false, system_ids: [] as string[] });
  if (!list) return <Loading error={error} />;

  async function create() {
    try {
      const b = await s.api<{ id: string }>("/breaches", { method: "POST", body: JSON.stringify(form) });
      router.push(`/breaches/view?id=${b.id}`);
    } catch (e) { alert((e as Error).message); }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Breaches and incidents</h1>
      {canAny(s, "owner", "dpo", "analyst", "system_owner") && (
        <Card>
          <CardHeader><CardTitle>Report a breach</CardTitle>
            <p className="text-sm text-muted-foreground">The 72-hour clock for the Board report starts now. Record it first, polish later.</p></CardHeader>
          <CardContent className="space-y-3">
            <div><Label htmlFor="title">What happened (short)</Label>
              <Input id="title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></div>
            <div><Label htmlFor="desc">Details</Label>
              <Textarea id="desc" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></div>
            <div className="flex flex-wrap gap-4 text-sm">
              <span>Affected systems:</span>
              {(systems ?? []).map((x) => (
                <label key={x.id} className="flex items-center gap-1">
                  <Checkbox checked={form.system_ids.includes(x.id)} onCheckedChange={(v) => setForm({ ...form,
                    system_ids: v ? [...form.system_ids, x.id] : form.system_ids.filter((y) => y !== x.id) })} />{x.name}
                </label>
              ))}
            </div>
            <div className="flex items-center gap-4 text-sm">
              <label className="flex items-center gap-1">Severity
                <select className="rounded border px-2 py-1" value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value })}>
                  <option>low</option><option>medium</option><option>high</option></select></label>
              <label className="flex items-center gap-1"><Checkbox checked={form.is_drill} onCheckedChange={(v) => setForm({ ...form, is_drill: !!v })} />This is a drill</label>
            </div>
            <Button disabled={!form.title} onClick={create}>Start breach response</Button>
          </CardContent>
        </Card>
      )}
      <Card><CardContent>
        {list.length === 0 ? <p className="py-4 text-muted-foreground">No breaches recorded.</p> : (
          <Table>
            <TableHeader><TableRow><TableHead>Breach</TableHead><TableHead>Status</TableHead><TableHead>Board report due</TableHead></TableRow></TableHeader>
            <TableBody>
              {list.map((b) => (
                <TableRow key={b.id}>
                  <TableCell><Link prefetch={false} className="underline" href={`/breaches/view?id=${b.id}`}>{b.title}</Link>
                    {b.is_drill && <> <Status value="drill" /></>}</TableCell>
                  <TableCell><Status value={b.status} /> <Status value={b.severity} /></TableCell>
                  <TableCell>{b.hours_left === null ? "reported" : b.overdue ? <Status value="overdue" /> : `${b.hours_left} h left`}
                    <div className="text-xs text-muted-foreground">{fmt(b.board_due_at)}</div></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent></Card>
    </div>
  );
}

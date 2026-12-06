"use client";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Loading, Status, fmt, useApiData } from "@/components/ui-bits";
import { canAny, useSession } from "@/lib/session";

type Step = { id: string; step: string; done: boolean; at?: string; by?: string };
type Breach = { id: string; title: string; description: string; severity: string; status: string; is_drill: boolean;
  aware_at: string; board_due_at: string; overdue: boolean; affected_count: number | null; cause: string | null;
  measures: string | null; checklist: Step[]; systems: { id: string; name: string }[];
  categories: { name: string; sensitivity: string; children: boolean }[] };

function Countdown({ due, reported }: { due: string; reported: boolean }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);
  if (reported) return <span className="text-emerald-700">Board report sent</span>;
  const ms = new Date(due).getTime() - now;
  const h = Math.floor(Math.abs(ms) / 3.6e6), m = Math.floor((Math.abs(ms) % 3.6e6) / 6e4), sec = Math.floor((Math.abs(ms) % 6e4) / 1e3);
  const t = `${h}h ${String(m).padStart(2, "0")}m ${String(sec).padStart(2, "0")}s`;
  return <span className={ms < 0 ? "text-red-700" : h < 12 ? "text-amber-700" : ""} data-testid="countdown">
    {ms < 0 ? `${t} overdue` : `${t} left`}</span>;
}

export default function BreachView() {
  const s = useSession();
  const id = useSearchParams().get("id");
  const [b, error, reload] = useApiData<Breach>(id ? `/breaches/${id}` : null);
  const [edit, setEdit] = useState<{ affected_count: string; cause: string; measures: string } | null>(null);
  const [drafts, setDrafts] = useState<{ people_notice: string; board_report: string; note: string } | null>(null);
  if (!id) return <p>No breach selected.</p>;
  if (!b) return <Loading error={error} />;
  const staff = canAny(s, "owner", "dpo", "analyst", "system_owner");
  const lead = canAny(s, "owner", "dpo");
  const reported = b.checklist.find((x) => x.id === "report_board")?.done ?? false;
  const act = (p: Promise<unknown>) => p.then(reload, (e) => alert(e.message));
  const form = edit ?? { affected_count: b.affected_count?.toString() ?? "", cause: b.cause ?? "", measures: b.measures ?? "" };

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">{b.title} {b.is_drill && <Status value="drill" />} <Status value={b.status} /> <Status value={b.severity} /></h1>
      <Card><CardContent className="grid gap-2 pt-6 text-sm md:grid-cols-3">
        <div>Became aware: {fmt(b.aware_at)}</div>
        <div>Board report due: {fmt(b.board_due_at)}</div>
        <div className="text-lg font-semibold"><Countdown due={b.board_due_at} reported={reported} /></div>
        <div className="md:col-span-3">{b.description}</div>
        <div className="md:col-span-3">Affected systems: {b.systems.map((x) => x.name).join(", ") || "none linked"}</div>
        <div className="md:col-span-3">Affected data: {b.categories.length ? b.categories.map((c) => (
          <span key={c.name} className="mr-2">{c.name} <Status value={c.sensitivity} />{c.children && " (children)"}</span>)) : "unknown yet"}</div>
      </CardContent></Card>

      <Card>
        <CardHeader><CardTitle>Response checklist</CardTitle></CardHeader>
        <CardContent className="space-y-2">
          {b.checklist.map((x, i) => (
            <label key={x.id} className="flex items-start gap-2 text-sm" data-testid={`step-${x.id}`}>
              <Checkbox checked={x.done} disabled={!staff}
                        onCheckedChange={(v) => act(s.api(`/breaches/${b.id}/checklist/${x.id}`, { method: "POST", body: JSON.stringify({ done: !!v }) }))} />
              <span>{i + 1}. {x.step}{x.done && <span className="text-xs text-muted-foreground"> — {fmt(x.at)} by {x.by}</span>}</span>
            </label>
          ))}
        </CardContent>
      </Card>

      {lead && (
        <Card>
          <CardHeader><CardTitle>Assessment</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <div><Label htmlFor="count">People affected (estimate)</Label>
              <Input id="count" type="number" min={0} value={form.affected_count} onChange={(e) => setEdit({ ...form, affected_count: e.target.value })} /></div>
            <div><Label htmlFor="cause">Cause</Label>
              <Textarea id="cause" value={form.cause} onChange={(e) => setEdit({ ...form, cause: e.target.value })} /></div>
            <div><Label htmlFor="measures">Measures taken</Label>
              <Textarea id="measures" value={form.measures} onChange={(e) => setEdit({ ...form, measures: e.target.value })} /></div>
            <div className="flex flex-wrap gap-2">
              <Button disabled={!edit} onClick={() => act(s.api(`/breaches/${b.id}`, { method: "PATCH", body: JSON.stringify({
                affected_count: form.affected_count === "" ? null : Number(form.affected_count), cause: form.cause, measures: form.measures }) })
                .then(() => setEdit(null)))}>Save</Button>
              {(["contained", "closed", "open"] as const).filter((x) => x !== b.status).map((x) => (
                <Button key={x} variant="outline" onClick={() => act(s.api(`/breaches/${b.id}`, { method: "PATCH", body: JSON.stringify({ status: x }) }))}>Mark {x}</Button>
              ))}
              <Button variant="secondary" onClick={() => s.api<typeof drafts>(`/breaches/${b.id}/templates`).then(setDrafts, (e) => alert(e.message))}>
                Draft notices</Button>
            </div>
          </CardContent>
        </Card>
      )}

      {drafts && (
        <div className="grid gap-4 md:grid-cols-2">
          <Card><CardHeader><CardTitle>Notice to affected people</CardTitle></CardHeader>
            <CardContent><pre className="whitespace-pre-wrap text-sm" data-testid="people-notice">{drafts.people_notice}</pre></CardContent></Card>
          <Card><CardHeader><CardTitle>Report to the Data Protection Board</CardTitle></CardHeader>
            <CardContent><pre className="whitespace-pre-wrap text-sm">{drafts.board_report}</pre></CardContent></Card>
          <p className="text-xs text-muted-foreground md:col-span-2">{drafts.note}</p>
        </div>
      )}
    </div>
  );
}

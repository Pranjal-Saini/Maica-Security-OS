"use client";
// Policy library and staff acknowledgement (wireframe: Policies & notices, Phase 2; D77).
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { Loading, Status, fmt, useApiData } from "@/components/ui-bits";
import { canAny, useSession } from "@/lib/session";

type Row = { id: string; title: string; version: number; status: string; published_at: string | null; sent: number; acknowledged: number };
type Policy = Row & { body: string; people: { email: string; sent_at: string; acknowledged_at: string | null }[] };

function PolicyView({ id, onChange }: { id: string; onChange: () => void }) {
  const s = useSession();
  const [p, error, reload] = useApiData<Policy>(`/policies/${id}`);
  const [draft, setDraft] = useState<{ title: string; body: string } | null>(null);
  const [emails, setEmails] = useState("");
  if (!p) return <Loading error={error} />;
  const editor = canAny(s, "owner", "dpo");
  const done = () => { reload(); onChange(); };
  const act = (path: string, body?: unknown) => s.api<{ id?: string; sent?: number; already_asked?: number }>(path,
    { method: "POST", body: JSON.stringify(body ?? {}) });
  const fail = (e: Error) => alert(e.message);
  const f = draft ?? { title: p.title, body: p.body };
  return (
    <Card data-testid="policy">
      <CardHeader className="flex flex-row flex-wrap items-center gap-2">
        <CardTitle>{p.title}</CardTitle><span className="text-sm text-muted-foreground">version {p.version}</span><Status value={p.status} />
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        {p.status === "draft" && editor ? (
          <div className="space-y-2">
            <div><Label htmlFor="p-title">Title</Label><Input id="p-title" value={f.title} onChange={(e) => setDraft({ ...f, title: e.target.value })} /></div>
            <div><Label htmlFor="p-body">Text</Label><Textarea id="p-body" rows={10} value={f.body} onChange={(e) => setDraft({ ...f, body: e.target.value })} /></div>
            <div className="flex gap-2">
              <Button variant="outline" onClick={() => s.api(`/policies/${id}`, { method: "PATCH", body: JSON.stringify(f) }).then(done, fail)}>Save draft</Button>
              <Button onClick={() => confirm("Publish? A published policy can't be changed; a change becomes a new version.")
                && act(`/policies/${id}/publish`).then(done, fail)}>Publish</Button>
            </div>
          </div>
        ) : <div className="whitespace-pre-wrap rounded border p-3">{p.body}</div>}

        {p.status === "published" && editor && (
          <div className="space-y-2 border-t pt-3">
            <Label htmlFor="p-emails">Ask staff to read it (one email per line)</Label>
            <Textarea id="p-emails" rows={4} value={emails} onChange={(e) => setEmails(e.target.value)} placeholder="ravi@yourcompany.in" />
            <div className="flex gap-2">
              <Button disabled={!emails.trim()} onClick={() => act(`/policies/${id}/send`, { emails: emails.split(/[\s,;]+/).filter(Boolean) })
                .then((r) => { alert(`Sent ${r.sent}. Already asked: ${r.already_asked}.`); setEmails(""); done(); }, fail)}>Send links</Button>
              <Button variant="outline" onClick={() => act(`/policies/${id}/new-version`).then(done, fail)}>Make a new version</Button>
            </div>
          </div>)}

        {p.people.length > 0 && (
          <div className="border-t pt-3">
            <p className="font-medium">{p.people.filter((x) => x.acknowledged_at).length} of {p.people.length} have confirmed they read it</p>
            {p.people.map((x) => (
              <div key={x.email} className="flex gap-2" data-testid="ack">
                <span className="w-64">{x.email}</span>
                {x.acknowledged_at ? <span className="text-green-800">read {fmt(x.acknowledged_at)}</span>
                  : <span className="text-muted-foreground">asked {fmt(x.sent_at)}, not yet</span>}
              </div>))}
          </div>)}
      </CardContent>
    </Card>
  );
}

export default function Policies() {
  const s = useSession();
  const [list, error, reload] = useApiData<Row[]>("/policies");
  const [open, setOpen] = useState<string | null>(null);
  const [f, setF] = useState({ title: "", body: "" });
  if (!list) return <Loading error={error} />;
  const create = () => s.api<{ id: string }>("/policies", { method: "POST", body: JSON.stringify(f) })
    .then((p) => { setF({ title: "", body: "" }); reload(); setOpen(p.id); }, (e) => alert(e.message));
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Policies</h1>
      <p className="text-sm text-muted-foreground">Keep your privacy and security policies here, and a record of which staff have read each version.</p>
      <Card><CardContent>
        {list.length === 0 ? <p className="py-4 text-muted-foreground">No policies yet.</p> : (
          <Table>
            <TableHeader><TableRow><TableHead>Policy</TableHead><TableHead>Status</TableHead><TableHead>Read by staff</TableHead></TableRow></TableHeader>
            <TableBody>
              {list.map((p) => (
                <TableRow key={p.id}>
                  <TableCell><button className="underline" onClick={() => setOpen(p.id)}>{p.title}</button> <span className="text-muted-foreground">v{p.version}</span></TableCell>
                  <TableCell><Status value={p.status} /></TableCell>
                  <TableCell>{p.sent ? `${p.acknowledged} of ${p.sent}` : "—"}</TableCell>
                </TableRow>))}
            </TableBody>
          </Table>)}
      </CardContent></Card>
      {open && <PolicyView key={open} id={open} onChange={reload} />}
      {canAny(s, "owner", "dpo") && (
        <Card>
          <CardHeader><CardTitle>New policy</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            <div><Label htmlFor="n-title">Title</Label><Input id="n-title" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></div>
            <div><Label htmlFor="n-body">Text</Label><Textarea id="n-body" rows={6} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} /></div>
            <Button disabled={!f.title || !f.body} onClick={create}>Save as draft</Button>
          </CardContent>
        </Card>)}
    </div>
  );
}

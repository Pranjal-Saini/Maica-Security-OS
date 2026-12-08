"use client";
// Vendors & due diligence (wireframe card; DPDP s.8(2)): risk tier, DPA renewal and a security questionnaire per processor.
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Loading, Status, fmt, useApiData } from "@/components/ui-bits";
import { canAny, useSession } from "@/lib/session";

type Answer = "yes" | "partial" | "no";
type Vendor = { id: string; name: string; country: string | null; contract_signed: boolean; services: string | null;
  contact_email: string | null; dpa_expires_on: string | null; questionnaire: Record<string, Answer>;
  reviewed_at: string | null; categories: string[]; systems: string[];
  risk: { score: number; tier: "low" | "medium" | "high"; reasons: { points: number; why: string }[] } };
type Question = { id: string; text: string };
const sel = "rounded-md border bg-background px-2 py-1.5 text-sm";

function Details({ v, onSaved }: { v: Vendor; onSaved: () => void }) {
  const s = useSession();
  const [f, setF] = useState({ services: v.services ?? "", contact_email: v.contact_email ?? "", dpa_expires_on: v.dpa_expires_on ?? "" });
  const save = () => s.api(`/graph/processors/${v.id}`, { method: "PATCH", body: JSON.stringify(
    Object.fromEntries(Object.entries(f).map(([k, x]) => [k, x || null]))) }).then(onSaved, (e) => alert(e.message));
  return (
    <div className="grid gap-2 md:grid-cols-[2fr_2fr_1fr_auto] md:items-end">
      <div><Label htmlFor={`svc-${v.id}`}>Services</Label><Input id={`svc-${v.id}`} value={f.services} onChange={(e) => setF({ ...f, services: e.target.value })} /></div>
      <div><Label htmlFor={`mail-${v.id}`}>Privacy contact</Label><Input id={`mail-${v.id}`} type="email" value={f.contact_email} onChange={(e) => setF({ ...f, contact_email: e.target.value })} /></div>
      <div><Label htmlFor={`dpa-${v.id}`}>DPA ends</Label><Input id={`dpa-${v.id}`} type="date" value={f.dpa_expires_on} onChange={(e) => setF({ ...f, dpa_expires_on: e.target.value })} /></div>
      <Button variant="outline" onClick={save}>Save details</Button>
    </div>
  );
}

function Questionnaire({ v, questions, onSaved }: { v: Vendor; questions: Question[]; onSaved: () => void }) {
  const s = useSession();
  const [a, setA] = useState<Record<string, Answer>>(v.questionnaire);
  const save = () => s.api(`/vendors/${v.id}/questionnaire`, { method: "PUT", body: JSON.stringify({ answers: a }) })
    .then(onSaved, (e) => alert(e.message));
  return (
    <div className="space-y-1">
      {questions.map((q) => (
        <div key={q.id} className="flex items-center justify-between gap-2 border-t pt-1">
          <span>{q.text}</span>
          <select aria-label={q.text} className={sel} value={a[q.id] ?? ""}
                  onChange={(e) => setA({ ...a, [q.id]: e.target.value as Answer })}>
            <option value="" disabled>not answered</option><option value="yes">yes</option>
            <option value="partial">partly</option><option value="no">no</option></select>
        </div>))}
      <Button size="sm" onClick={save}>Save questionnaire</Button>
    </div>
  );
}

function VendorCard({ v, questions, edit, onSaved }: { v: Vendor; questions: Question[]; edit: boolean; onSaved: () => void }) {
  return (
    <Card data-testid="vendor">
      <CardHeader className="flex flex-row flex-wrap items-center gap-3">
        <CardTitle className="text-base">{v.name}</CardTitle>
        <Status value={v.risk.tier} /><span className="text-xs text-muted-foreground">risk {v.risk.score}</span>
        <span className="text-sm text-muted-foreground">
          {v.country ?? "country unknown"} · {v.contract_signed ? "contract signed" : "no contract"}
          {v.dpa_expires_on ? ` · DPA ends ${v.dpa_expires_on}` : ""}{v.reviewed_at ? ` · reviewed ${fmt(v.reviewed_at)}` : ""}</span>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <p>{v.services ?? "Services not recorded"}{v.contact_email ? ` · ${v.contact_email}` : ""}</p>
        <p className="text-muted-foreground">Handles: {v.categories.length ? `${v.categories.join(", ")} from ${v.systems.join(", ")}` : "nothing recorded in the data map"}</p>
        {v.risk.reasons.length > 0 && <ul className="list-disc pl-5" data-testid="risk-reasons">
          {v.risk.reasons.map((r) => <li key={r.why}>{r.why} (+{r.points})</li>)}</ul>}
        {edit && <details><summary className="cursor-pointer font-medium">Edit details and questionnaire</summary>
          <div className="space-y-4 pt-2">
            <Details v={v} onSaved={onSaved} />
            <Questionnaire v={v} questions={questions} onSaved={onSaved} />
          </div></details>}
      </CardContent>
    </Card>
  );
}

export default function VendorsPage() {
  const s = useSession();
  const [vendors, error, reload] = useApiData<Vendor[]>("/vendors");
  const [questions] = useApiData<Question[]>("/vendors/questions");
  if (!vendors || !questions) return <Loading error={error} />;
  const order = { high: 0, medium: 1, low: 2 };
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Vendors &amp; due diligence</h1>
      <p className="text-sm text-muted-foreground">Every processor from the data map, with what it handles, its contract, a security questionnaire and a risk tier you can explain. The owner of the processors duty is emailed 30 days before a DPA ends. Add processors on the Data map.</p>
      {vendors.length === 0 && <p className="text-muted-foreground">No processors recorded yet.</p>}
      {[...vendors].sort((a, b) => order[a.risk.tier] - order[b.risk.tier]).map((v) => (
        <VendorCard key={`${v.id}-${v.reviewed_at}-${v.dpa_expires_on}`} v={v} questions={questions}
                    edit={canAny(s, "owner", "dpo")} onSaved={reload} />))}
    </div>
  );
}

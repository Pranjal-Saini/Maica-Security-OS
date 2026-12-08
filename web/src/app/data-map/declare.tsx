"use client";
// Forms that complete the data map by hand: systems the agent can't reach, and why each category is processed.
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useApiData } from "@/components/ui-bits";
import { useSession } from "@/lib/session";

type Named = { id: string; name: string };
export type Prefill = { system_id: string; data_category_id: string };
const NEW = "__new";
const BASES = ["consent", "legitimate_use", "contract", "legal_obligation", "vital_interests", "public_task", "legitimate_interests"];
const KINDS = ["database", "saas", "file_store", "website", "app", "other"];
const sel = "w-full rounded-md border bg-background px-2 py-1.5 text-sm";

export function AddSystem({ onDone }: { onDone: () => void }) {
  const s = useSession();
  const [f, setF] = useState({ name: "", kind: "saas", country: "" });
  return (
    <Card>
      <CardHeader><CardTitle className="text-base">Add a system by hand</CardTitle></CardHeader>
      <CardContent className="grid gap-2 md:grid-cols-[2fr_1fr_1fr_auto] md:items-end">
        <div><Label htmlFor="sysname">Name</Label><Input id="sysname" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></div>
        <div><Label htmlFor="syskind">Kind</Label>
          <select id="syskind" className={sel} value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>
            {KINDS.map((k) => <option key={k} value={k}>{k.replace("_", " ")}</option>)}</select></div>
        <div><Label htmlFor="syscountry">Country (2 letters)</Label>
          <Input id="syscountry" maxLength={2} value={f.country} onChange={(e) => setF({ ...f, country: e.target.value.toUpperCase() })} /></div>
        <Button disabled={!f.name} onClick={() => s.api("/graph/systems", { method: "POST",
          body: JSON.stringify({ ...f, country: f.country || null, connected: false }) })
          .then(() => { setF({ name: "", kind: "saas", country: "" }); onDone(); }, (e) => alert(e.message))}>Add</Button>
      </CardContent>
    </Card>
  );
}

type Processor = { id: string; name: string; country: string | null; contract_signed: boolean };

export function Processors({ write, onDone }: { write: boolean; onDone: () => void }) {
  const s = useSession();
  const [rows, , reload] = useApiData<Processor[]>("/graph/processors");
  const [f, setF] = useState({ name: "", country: "", contract_signed: false });
  const done = () => { reload(); onDone(); };
  const fail = (e: Error) => alert(e.message);
  return (
    <Card id="processors">
      <CardHeader><CardTitle className="text-base">Processors</CardTitle>
        <p className="text-sm text-muted-foreground">Outside companies that handle personal data for you. Record where each one is and whether you have a contract with it.</p></CardHeader>
      <CardContent className="space-y-3 text-sm">
        {(rows ?? []).map((p) => (
          <div key={p.id} className="flex items-center gap-3" data-testid="processor">
            <span className="min-w-40 font-medium">{p.name}</span>
            <span className={p.country && p.country !== "IN" ? "text-red-800" : "text-muted-foreground"}>{p.country ?? "country unknown"}</span>
            <label className="flex items-center gap-1.5">
              <Checkbox aria-label={`Contract signed with ${p.name}`} checked={p.contract_signed} disabled={!write}
                onCheckedChange={(v) => s.api(`/graph/processors/${p.id}`, { method: "PATCH", body: JSON.stringify({ contract_signed: !!v }) }).then(done, fail)} />
              contract signed</label>
          </div>))}
        {rows?.length === 0 && <p className="text-muted-foreground">No processors recorded.</p>}
        {write && (
          <div className="grid gap-2 md:grid-cols-[2fr_1fr_auto_auto] md:items-end">
            <div><Label htmlFor="procname">Processor name</Label><Input id="procname" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></div>
            <div><Label htmlFor="proccountry">Country (2 letters)</Label>
              <Input id="proccountry" maxLength={2} value={f.country} onChange={(e) => setF({ ...f, country: e.target.value.toUpperCase() })} /></div>
            <label className="flex items-center gap-1.5 pb-2"><Checkbox aria-label="Contract signed" checked={f.contract_signed}
              onCheckedChange={(v) => setF({ ...f, contract_signed: !!v })} /> contract signed</label>
            <Button disabled={!f.name} onClick={() => s.api("/graph/processors", { method: "POST", body: JSON.stringify({ ...f, country: f.country || null }) })
              .then(() => { setF({ name: "", country: "", contract_signed: false }); done(); }, fail)}>Add processor</Button>
          </div>)}
      </CardContent>
    </Card>
  );
}

export function RecordProcessing({ prefill, onDone }: { prefill: Prefill | null; onDone: () => void }) {
  const s = useSession();
  const [systems] = useApiData<Named[]>("/graph/systems");
  const [cats, , reloadCats] = useApiData<Named[]>("/graph/data-categories");
  const [purposes, , reloadPurposes] = useApiData<Named[]>("/graph/purposes");
  const [processors] = useApiData<Named[]>("/graph/processors");
  const empty = { system_id: "", data_category_id: "", purpose_id: "", processor_id: "", retention_days: "",
                  cat_name: "", cat_sensitivity: "medium", purpose_name: "", legal_basis: "consent" };
  const [f, setF] = useState(empty);
  const [seen, setSeen] = useState<Prefill | null>(null);
  if (prefill !== seen) { setSeen(prefill); if (prefill) setF({ ...f, ...prefill }); }  // adopt a new prefill once

  async function save() {
    const post = (path: string, body: object) => s.api<{ id: string }>(path, { method: "POST", body: JSON.stringify(body) });
    try {
      const data_category_id = f.data_category_id === NEW
        ? (await post("/graph/data-categories", { name: f.cat_name, sensitivity: f.cat_sensitivity })).id : f.data_category_id;
      const purpose_id = f.purpose_id === NEW
        ? (await post("/graph/purposes", { name: f.purpose_name, legal_basis: f.legal_basis })).id : f.purpose_id;
      await post("/graph/processing-activities", { system_id: f.system_id, data_category_id, purpose_id,
        processor_id: f.processor_id || null,
        retention_days: f.retention_days ? Number(f.retention_days) : null });
      setF(empty); reloadCats(); reloadPurposes(); onDone();
    } catch (e) { alert((e as Error).message); }
  }

  const ready = f.system_id && (f.data_category_id === NEW ? f.cat_name : f.data_category_id)
    && (f.purpose_id === NEW ? f.purpose_name : f.purpose_id);
  return (
    <Card id="record-processing">
      <CardHeader><CardTitle className="text-base">Record why data is processed</CardTitle>
        <p className="text-sm text-muted-foreground">Each row is one entry in your Record of Processing: system × data × purpose, with its legal basis.</p></CardHeader>
      <CardContent className="grid gap-3 md:grid-cols-5">
        <div><Label htmlFor="psys">System</Label>
          <select id="psys" className={sel} value={f.system_id} onChange={(e) => setF({ ...f, system_id: e.target.value })}>
            <option value="">choose…</option>{(systems ?? []).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></div>
        <div className="space-y-1"><Label htmlFor="pcat">Data category</Label>
          <select id="pcat" className={sel} value={f.data_category_id} onChange={(e) => setF({ ...f, data_category_id: e.target.value })}>
            <option value="">choose…</option>{(cats ?? []).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            <option value={NEW}>new category…</option></select>
          {f.data_category_id === NEW && <>
            <Input aria-label="New category name" placeholder="e.g. Salary" value={f.cat_name} onChange={(e) => setF({ ...f, cat_name: e.target.value })} />
            <select aria-label="Sensitivity" className={sel} value={f.cat_sensitivity} onChange={(e) => setF({ ...f, cat_sensitivity: e.target.value })}>
              <option>low</option><option>medium</option><option>high</option></select></>}</div>
        <div className="space-y-1"><Label htmlFor="ppur">Purpose</Label>
          <select id="ppur" className={sel} value={f.purpose_id} onChange={(e) => setF({ ...f, purpose_id: e.target.value })}>
            <option value="">choose…</option>{(purposes ?? []).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            <option value={NEW}>new purpose…</option></select>
          {f.purpose_id === NEW && <>
            <Input aria-label="New purpose name" placeholder="e.g. Payroll" value={f.purpose_name} onChange={(e) => setF({ ...f, purpose_name: e.target.value })} />
            <select aria-label="Legal basis" className={sel} value={f.legal_basis} onChange={(e) => setF({ ...f, legal_basis: e.target.value })}>
              {BASES.map((b) => <option key={b} value={b}>{b.replace(/_/g, " ")}</option>)}</select></>}</div>
        <div><Label htmlFor="pproc">Shared with (optional)</Label>
          <select id="pproc" className={sel} value={f.processor_id} onChange={(e) => setF({ ...f, processor_id: e.target.value })}>
            <option value="">nobody</option>{(processors ?? []).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></div>
        <div><Label htmlFor="pret">Keep for (days, optional)</Label>
          <Input id="pret" type="number" min={1} value={f.retention_days} onChange={(e) => setF({ ...f, retention_days: e.target.value })} /></div>
        <div className="md:col-span-5"><Button disabled={!ready} onClick={save}>Record</Button></div>
      </CardContent>
    </Card>
  );
}

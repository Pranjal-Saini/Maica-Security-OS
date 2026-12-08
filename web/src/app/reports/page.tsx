"use client";
// Audit & reports (wireframe 10): one-click reports, the evidence locker and the tamper-proof activity log.
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Loading, fmt, useApiData } from "@/components/ui-bits";
import { canAny, useSession } from "@/lib/session";

type Evidence = { id: string; duty: string | null; title: string; filename: string; size: number; sha256: string;
  uploaded_by: string; created_at: string };
type Entry = { id: number; at: string; op: string; table: string | null; actor: string | null; ip: string | null; row: unknown };
type Question = { id: string; duty: string };
const sel = "rounded-md border bg-background px-2 py-1.5 text-sm";
const TABLES = ["", "systems", "data_categories", "purposes", "processors", "processing_activities", "notices", "sites",
  "webhooks", "cases", "case_tasks", "breaches", "duty_owners", "evidence_files", "org_settings", "api_keys", "agents"];

function Reports() {
  const s = useSession();
  const fail = (e: Error) => alert(e.message);
  return (
    <Card>
      <CardHeader><CardTitle className="text-base">Reports</CardTitle></CardHeader>
      <CardContent className="flex flex-wrap gap-2">
        <Button onClick={() => s.download("/evidence-pack", "evidence-pack.zip").catch(fail)}>Evidence pack (zip)</Button>
        <Button variant="outline" onClick={() => s.download("/ropa.csv", "ropa.csv").catch(fail)}>Record of processing (CSV)</Button>
        <p className="w-full text-sm text-muted-foreground">The evidence pack holds readiness, the data map, RoPA, notices, consent totals, rights and breach registers, the evidence locker&apos;s files and the activity log, with a SHA-256 for every file. Each download is logged.</p>
      </CardContent>
    </Card>
  );
}

function Locker() {
  const s = useSession();
  const [files, error, reload] = useApiData<Evidence[]>("/evidence");
  const [duties] = useApiData<Question[]>("/readiness/questions");
  const [f, setF] = useState<{ title: string; duty: string; file: File | null }>({ title: "", duty: "", file: null });
  const [inputKey, setInputKey] = useState(0);
  if (!files) return <Loading error={error} />;
  const fail = (e: Error) => alert(e.message);
  const dutyName = (id: string | null) => duties?.find((d) => d.id === id)?.duty ?? id ?? "general";
  const upload = () => {
    if (!f.file) return;
    const q = new URLSearchParams({ title: f.title, filename: f.file.name, ...(f.duty ? { duty: f.duty } : {}) });
    s.api(`/evidence?${q}`, { method: "POST", body: f.file, headers: { "content-type": f.file.type || "application/octet-stream" } })
      .then(() => { setF({ title: "", duty: "", file: null }); setInputKey(inputKey + 1); reload(); }, fail);
  };
  return (
    <Card>
      <CardHeader><CardTitle className="text-base">Evidence locker</CardTitle>
        <p className="text-sm text-muted-foreground">Signed processor contracts, policies, training records and certificates. Stored encrypted; up to 10 MB each.</p></CardHeader>
      <CardContent className="space-y-3 text-sm">
        {files.map((e) => (
          <div key={e.id} className="flex flex-wrap items-center gap-3 border-t pt-2" data-testid="evidence">
            <span className="min-w-40 font-medium">{e.title}</span>
            <span className="text-muted-foreground">{dutyName(e.duty)}</span>
            <span className="text-xs text-muted-foreground">{e.filename}, {(e.size / 1024).toFixed(1)} KB, {fmt(e.created_at)}</span>
            <code className="text-xs" title={e.sha256}>sha256 {e.sha256.slice(0, 12)}…</code>
            <Button size="sm" variant="outline" onClick={() => s.download(`/evidence/${e.id}/download`, e.filename).catch(fail)}>Download</Button>
            {canAny(s, "owner") && <Button size="sm" variant="outline" onClick={() => confirm(`Delete "${e.title}"? The deletion is logged.`)
              && s.api(`/evidence/${e.id}`, { method: "DELETE" }).then(reload, fail)}>Delete</Button>}
          </div>))}
        {files.length === 0 && <p className="text-muted-foreground">No evidence uploaded yet.</p>}
        {canAny(s, "owner", "dpo") && (
          <div className="flex flex-wrap items-end gap-2 border-t pt-3">
            <div><Label htmlFor="evtitle">Title</Label><Input id="evtitle" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></div>
            <div><Label htmlFor="evduty">Proves</Label>
              <select id="evduty" className={sel} value={f.duty} onChange={(e) => setF({ ...f, duty: e.target.value })}>
                <option value="">general</option>{(duties ?? []).map((d) => <option key={d.id} value={d.id}>{d.duty}</option>)}</select></div>
            <div><Label htmlFor="evfile">File</Label>
              <Input key={inputKey} id="evfile" type="file" onChange={(e) => setF({ ...f, file: e.target.files?.[0] ?? null })} /></div>
            <Button disabled={!f.title || !f.file} onClick={upload}>Upload</Button>
          </div>)}
      </CardContent>
    </Card>
  );
}

function Entries({ table }: { table: string }) {
  const s = useSession();
  const q = (before?: number) => "/audit?" + new URLSearchParams({ limit: "50", ...(table ? { table } : {}),
                                                                   ...(before ? { before: String(before) } : {}) });
  const [first, error] = useApiData<Entry[]>(q());
  const [older, setOlder] = useState<Entry[]>([]);
  if (!first) return <Loading error={error} />;
  const entries = [...first, ...older];
  return <>
    <table className="w-full">
      <thead className="text-left text-muted-foreground"><tr><th>When</th><th>Who</th><th>What</th><th>IP</th></tr></thead>
      <tbody>{entries.map((e) => (
        <tr key={e.id} className="border-t align-top" data-testid="audit-entry">
          <td className="whitespace-nowrap py-1 text-xs">{fmt(e.at)}</td>
          <td className="text-xs">{e.actor ?? "system"}</td>
          <td><details><summary className="cursor-pointer">{e.op.toLowerCase()} {e.table?.replace(/_/g, " ") ?? ""}</summary>
            <pre className="max-w-xl overflow-x-auto whitespace-pre-wrap text-xs">{JSON.stringify(e.row, null, 1)}</pre></details></td>
          <td className="text-xs text-muted-foreground">{e.ip}</td>
        </tr>))}</tbody>
    </table>
    {entries.length === 0 && <p className="text-muted-foreground">Nothing logged.</p>}
    {entries.length > 0 && entries.length % 50 === 0 && (
      <Button variant="outline" size="sm" onClick={() => s.api<Entry[]>(q(entries[entries.length - 1].id))
        .then((more) => setOlder([...older, ...more]), (e) => alert(e.message))}>Load older</Button>)}
  </>;
}

function ActivityLog() {
  const s = useSession();
  const [table, setTable] = useState("");
  const [verify, setVerify] = useState<{ ok: boolean; entries: number; broken_at: number | null } | null>(null);
  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
        <CardTitle className="text-base">Activity log</CardTitle>
        <div className="flex items-center gap-2 text-sm">
          <select aria-label="Filter by table" className={sel} value={table} onChange={(e) => setTable(e.target.value)}>
            {TABLES.map((t) => <option key={t} value={t}>{t ? t.replace(/_/g, " ") : "everything"}</option>)}</select>
          <Button variant="outline" onClick={() => s.api<typeof verify>("/audit/verify").then(setVerify, (e) => alert(e.message))}>Verify chain</Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-2 text-sm">
        <p className="text-muted-foreground">Every change and export: who, when, from where. Append-only and hash-chained, so editing or deleting any entry breaks the chain.</p>
        {verify && <p data-testid="chain" className={verify.ok ? "text-green-700" : "text-red-800"}>
          {verify.ok ? `Chain intact: ${verify.entries} entries verified.` : `Chain broken at entry ${verify.broken_at}.`}</p>}
        <Entries key={table} table={table} />
      </CardContent>
    </Card>
  );
}

export default function ReportsPage() {
  const s = useSession();
  if (!canAny(s, "owner", "dpo", "auditor")) return <p>Audit and reports are for Owners, DPOs and Auditors.</p>;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Audit &amp; reports</h1>
      <Reports />
      <Locker />
      <ActivityLog />
    </div>
  );
}

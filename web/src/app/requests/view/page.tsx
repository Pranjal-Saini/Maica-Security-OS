"use client";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { Loading, Status, fmt, useApiData } from "@/components/ui-bits";
import { canAny, useSession } from "@/lib/session";

type Task = { id: string; system: string; owner_email: string | null; status: string; note: string | null; done_by: string | null; done_at: string | null };
type Case = { id: string; kind: string; status: string; requester: string; phone?: string; details?: string; response?: string | null;
  created_at: string; verified_at: string | null; due_at: string | null; closed_at: string | null; ready_at: string | null;
  overdue: boolean; tasks: Task[]; draft?: string;
  corrections?: { what: string; value: string | null }[];
  correction_plan?: { changes: { source: string; table: string; column: string; what: string }[]; by_hand: string[] } | null;
  find?: { jobs: { id: string; action: Action; agent: string; status: string; error: string | null; done_at: string | null;
                   file_sha256: string | null; file_bytes: number | null }[];
           matches: { system: string; erase_enabled: boolean; action: Action; location: string; matches: number; categories: string[]; id_kind: "email" | "phone"; how: "deleted" | "anonymised" | null }[] } };
type Action = "find" | "erase" | "export" | "correct";
const JOB = { find: ["search", "searching"], erase: ["erasure", "erasing"], export: ["copy", "copying"],
  correct: ["correction", "correcting"] } as const;

export default function RequestView() {
  const s = useSession();
  const id = useSearchParams().get("id");
  const [c, error, reload] = useApiData<Case>(id ? `/cases/${id}` : null);
  const [response, setResponse] = useState<string | null>(null);
  const [aiOn] = useApiData<{ ai_enabled: boolean }>("/settings");
  const [drafting, setDrafting] = useState(false);
  if (!id) return <p>No request selected.</p>;
  if (!c) return <Loading error={error} />;
  const reply = response ?? (c.ready_at ? c.draft ?? "" : "");
  const found = c.find?.matches.filter((m) => m.action === "find" && m.matches > 0) ?? [];
  const erased = c.find?.matches.filter((m) => m.action === "erase") ?? [];
  const copied = c.find?.matches.filter((m) => m.action === "export") ?? [];
  const corrected = c.find?.matches.filter((m) => m.action === "correct") ?? [];
  const plan = c.correction_plan;
  const waiting = (a: Action) => c.find?.jobs.some((j) => j.action === a && (j.status === "pending" || j.status === "claimed"));
  const erasing = waiting("erase");
  const copyable = c.kind === "access" && c.status === "open" && !waiting("export")
    && c.tasks.some((t) => t.status === "open" && found.some((m) => m.system === t.system));
  const erasable = c.kind === "erasure" && c.status === "open" && !erasing && found.some((m) => m.erase_enabled)
    && c.tasks.some((t) => t.status === "open" && found.some((m) => m.erase_enabled && m.system === t.system));
  const staff = canAny(s, "owner", "dpo", "analyst", "system_owner");
  const closer = canAny(s, "owner", "dpo");
  const act = (p: Promise<unknown>) => p.then(reload, (e) => alert(e.message));

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold capitalize">{c.kind} request <Status value={c.status} />{c.overdue && <> <Status value="overdue" /></>}</h1>
      <Card><CardContent className="grid gap-2 pt-6 text-sm md:grid-cols-2">
        <div>From: <strong>{c.requester}</strong>{c.phone && <> · phone <strong>{c.phone}</strong></>}</div>
        <div>Due: {fmt(c.due_at)}</div>
        <div>Received: {fmt(c.created_at)} · verified {fmt(c.verified_at)}</div>
        <div>Closed: {fmt(c.closed_at)}</div>
        {c.details !== undefined && <div className="md:col-span-2">Details: {c.details || "—"}</div>}
        {c.corrections && <div className="md:col-span-2" data-testid="corrections">Asks to correct: {c.corrections.map((x) =>
          `${x.what}${x.value === null ? "" : ` → ${x.value}`}`).join("; ")}</div>}
        {c.response && <div className="md:col-span-2">Response sent: {c.response}</div>}
      </CardContent></Card>

      {c.find && (c.find.jobs.length > 0 || c.status === "open") && (
        <Card data-testid="find">
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Where this person&apos;s data was found</CardTitle>
            {closer && c.status === "open" && <span className="flex gap-1">
              {["access", "correction", "erasure"].includes(c.kind) && <Button size="sm" variant="outline" onClick={() => {
                const phone = prompt("The requester's mobile number. The email code doesn't prove the phone: check the person's identity before adding it.", c.phone ?? "");
                if (phone) act(s.api(`/cases/${c.id}/phone`, { method: "POST", body: JSON.stringify({ phone }) }));
              }}>{c.phone ? "Change phone" : "Match by phone too"}</Button>}
              <Button size="sm" variant="outline"
                onClick={() => act(s.api(`/cases/${c.id}/find`, { method: "POST" }))}>Search again</Button></span>}
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <p className="text-muted-foreground">Your scanner agents search the places where they found email addresses for this requester&apos;s email, inside your network. Only the number of matching records comes back.</p>
            {c.find.jobs.length === 0 && <p>No agent has seen email addresses yet, so there is nothing to search automatically. Check the systems below by hand.</p>}
            {c.find.jobs.map((j) => (
              <div key={j.id} className="flex flex-wrap gap-2"><span className="font-medium">{j.agent}</span>
                <span className="text-muted-foreground">{JOB[j.action][0]}</span>
                <Status value={j.status === "pending" || j.status === "claimed" ? JOB[j.action][1] : j.status} />
                {j.done_at && <span className="text-muted-foreground">{fmt(j.done_at)}</span>}
                {j.error && <span className="text-red-800">{j.error}</span>}
                {j.file_sha256 && <span data-testid="copy-file">file <code className="text-xs">{j.action === "correct" ? "correction" : "access"}-{j.id}.json</code> ({Math.ceil((j.file_bytes ?? 0) / 1024)} KB,
                  SHA-256 <code className="text-xs" title={j.file_sha256}>{j.file_sha256.slice(0, 12)}…</code>)</span>}</div>))}
            {found.map((m, i) => (
              <div key={i} data-testid="match"><strong>{m.matches}</strong> record{m.matches === 1 ? "" : "s"} in {m.system} at <code className="text-xs">{m.location}</code>
                {m.id_kind === "phone" && <span> by phone</span>}
                {m.categories.length > 0 && <span> · with {m.categories.join(", ")}</span>}
                {c.kind === "erasure" && <span className="text-muted-foreground"> · {m.erase_enabled ? "the agent can erase these" : "erase by hand (agent erasure is off for this system)"}</span>}</div>))}
            {erased.map((m, i) => (
              <div key={`e${i}`} data-testid="erased" className="text-green-800">{m.how === "anonymised" ? "Blanked the personal fields of" : "Erased"} <strong>{m.matches}</strong> record{m.matches === 1 ? "" : "s"} in {m.system} at <code className="text-xs">{m.location}</code></div>))}
            {copied.map((m, i) => (
              <div key={`c${i}`} data-testid="copied" className="text-green-800">Copied <strong>{m.matches}</strong> record{m.matches === 1 ? "" : "s"} from {m.system} at <code className="text-xs">{m.location}</code></div>))}
            {corrected.map((m, i) => (
              <div key={`k${i}`} data-testid="corrected" className="text-green-800">Corrected <strong>{m.matches}</strong> record{m.matches === 1 ? "" : "s"} in {m.system} at <code className="text-xs">{m.location}</code></div>))}
            {c.find.jobs.some((j) => j.status === "done") && found.length === 0 &&
              <p>No records found in the searched locations.</p>}
            {closer && erasable && (
              <div className="space-y-1 border-t pt-2">
                <p>Erasure can&apos;t be undone. Check first that no law requires you to keep these records (for example KYC or tax records). The agent counts again before deleting and stops if anything has changed.</p>
                <Button variant="destructive" onClick={() => confirm("Approve erasure? The agent will delete these records in your systems.")
                  && act(s.api(`/cases/${c.id}/erase`, { method: "POST" }))}>Approve erasure</Button>
              </div>)}
            {closer && c.status === "open" && plan && !waiting("correct") && (plan.changes.length > 0 || plan.by_hand.length > 0) && (
              <div className="space-y-1 border-t pt-2" data-testid="correction-plan">
                {plan.changes.length > 0 && <>
                  <p>If you approve, the agent changes these columns for this person&apos;s records only, to the values they gave:</p>
                  <ul className="list-disc pl-5">{plan.changes.map((x, i) => (
                    <li key={i}>{x.what}: <code className="text-xs">{x.table}.{x.column}</code> in {x.source}</li>))}</ul>
                  <p className="text-muted-foreground">Check the new values are right first. The agent counts again before changing anything, and saves the old values in a receipt on your own server (<code className="text-xs">export_dir</code>), so a mistake can be undone.</p>
                  <Button onClick={() => confirm("Approve the correction? The agent will change these values in your systems.")
                    && act(s.api(`/cases/${c.id}/correct`, { method: "POST" }))}>Approve correction</Button></>}
                {plan.by_hand.length > 0 && <p>Correct by hand in: {plan.by_hand.join(", ")} (a table there has more than one column for the same detail, so the agent can&apos;t tell which one to change).</p>}
              </div>)}
            {closer && copyable && (
              <div className="space-y-1 border-t pt-2">
                <p>The agent writes a copy of these records to the export folder on your own server (<code className="text-xs">export_dir</code> in its settings). The records never leave your network: only the file&apos;s name, size and fingerprint come back here. Check the file, then send it to the person securely.</p>
                <Button onClick={() => act(s.api(`/cases/${c.id}/export`, { method: "POST" }))}>Prepare copy</Button>
              </div>)}
          </CardContent>
        </Card>)}

      <Card>
        <CardHeader><CardTitle>Systems to check</CardTitle></CardHeader>
        <CardContent className="space-y-2">
          {c.tasks.length === 0 && <p className="text-sm text-muted-foreground">No system tasks for this kind of request.</p>}
          {c.tasks.map((t) => (
            <div key={t.id} className="flex flex-wrap items-center gap-2 text-sm" data-testid="task">
              <span className="w-48 font-medium">{t.system}</span><Status value={t.status} />
              <span className="text-muted-foreground">{t.owner_email ?? ""} {t.note ? `· ${t.note}` : ""}</span>
              {staff && c.status === "open" && (
                <span className="ml-auto flex gap-1">
                  {(["done", "not_found", "open"] as const).filter((x) => x !== t.status).map((x) => (
                    <Button key={x} size="xs" variant="outline"
                            onClick={() => act(s.api(`/cases/${c.id}/tasks/${t.id}`, { method: "PATCH",
                              body: JSON.stringify({ status: x, note: x === "open" ? "" : (prompt("Note (optional)") ?? "") }) }))}>
                      mark {x.replace("_", " ")}</Button>
                  ))}
                </span>
              )}
            </div>
          ))}
        </CardContent>
      </Card>

      {closer && c.status === "open" && (
        <Card>
          <CardHeader><CardTitle>Respond and close</CardTitle>
            {c.ready_at && <p className="text-sm text-green-800" data-testid="ready">Ready for review since {fmt(c.ready_at)}: every system has been dealt with. A reply has been drafted below; check it before sending.</p>}</CardHeader>
          <CardContent className="space-y-2">
            {aiOn?.ai_enabled && <p className="text-xs text-muted-foreground">An AI draft is a starting point: check every fact before sending. Only facts about the request are sent to Claude, never the person&apos;s details.</p>}
            <Textarea rows={c.ready_at ? 8 : 3} value={reply} onChange={(e) => setResponse(e.target.value)} placeholder="Response emailed to the requester" />
            <div className="flex gap-2">
              <Button disabled={!reply} onClick={() => act(s.api(`/cases/${c.id}/close`, { method: "POST", body: JSON.stringify({ status: "completed", response: reply }) }))}>Complete</Button>
              <Button variant="outline" disabled={!reply} onClick={() => act(s.api(`/cases/${c.id}/close`, { method: "POST", body: JSON.stringify({ status: "rejected", response: reply }) }))}>Reject</Button>
              {aiOn?.ai_enabled && <Button variant="outline" disabled={drafting} onClick={() => {
                setDrafting(true);
                s.api<{ draft: string }>(`/cases/${c.id}/ai-draft`, { method: "POST" })
                  .then((r) => setResponse(r.draft), (e) => alert(e.message)).finally(() => setDrafting(false));
              }}>{drafting ? "Drafting…" : "Draft with AI"}</Button>}
            </div>
          </CardContent>
        </Card>
      )}
      {canAny(s, "owner", "dpo", "auditor") && (
        <Button variant="outline" onClick={() => s.download(`/cases/${c.id}/response-pack`, `response-pack-${c.id}.json`).catch((e) => alert(e.message))}>
          Download response pack</Button>
      )}
    </div>
  );
}

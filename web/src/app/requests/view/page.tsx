"use client";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { Loading, Status, fmt, useApiData } from "@/components/ui-bits";
import { canAny, useSession } from "@/lib/session";

type Task = { id: string; system: string; owner_email: string | null; status: string; note: string | null; done_by: string | null; done_at: string | null };
type Case = { id: string; kind: string; status: string; requester: string; details?: string; response?: string | null;
  created_at: string; verified_at: string | null; due_at: string | null; closed_at: string | null; overdue: boolean; tasks: Task[] };

export default function RequestView() {
  const s = useSession();
  const id = useSearchParams().get("id");
  const [c, error, reload] = useApiData<Case>(id ? `/cases/${id}` : null);
  const [response, setResponse] = useState("");
  if (!id) return <p>No request selected.</p>;
  if (!c) return <Loading error={error} />;
  const staff = canAny(s, "owner", "dpo", "analyst", "system_owner");
  const closer = canAny(s, "owner", "dpo");
  const act = (p: Promise<unknown>) => p.then(reload, (e) => alert(e.message));

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold capitalize">{c.kind} request <Status value={c.status} />{c.overdue && <> <Status value="overdue" /></>}</h1>
      <Card><CardContent className="grid gap-2 pt-6 text-sm md:grid-cols-2">
        <div>From: <strong>{c.requester}</strong></div>
        <div>Due: {fmt(c.due_at)}</div>
        <div>Received: {fmt(c.created_at)} · verified {fmt(c.verified_at)}</div>
        <div>Closed: {fmt(c.closed_at)}</div>
        {c.details !== undefined && <div className="md:col-span-2">Details: {c.details || "—"}</div>}
        {c.response && <div className="md:col-span-2">Response sent: {c.response}</div>}
      </CardContent></Card>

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
          <CardHeader><CardTitle>Respond and close</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            <Textarea value={response} onChange={(e) => setResponse(e.target.value)} placeholder="Response emailed to the requester" />
            <div className="flex gap-2">
              <Button disabled={!response} onClick={() => act(s.api(`/cases/${c.id}/close`, { method: "POST", body: JSON.stringify({ status: "completed", response }) }))}>Complete</Button>
              <Button variant="outline" disabled={!response} onClick={() => act(s.api(`/cases/${c.id}/close`, { method: "POST", body: JSON.stringify({ status: "rejected", response }) }))}>Reject</Button>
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

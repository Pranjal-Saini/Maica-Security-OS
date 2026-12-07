"use client";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Loading, SecretOnce, Status, fmt, useApiData } from "@/components/ui-bits";
import { canAny, useSession } from "@/lib/session";

type Agent = { id: string; name: string; created_at: string; last_seen_at: string | null; revoked_at: string | null };
type Hook = { id: string; url: string; events: string[]; created_at: string; pending: number; last_error: string | null };
const EVENTS = ["consent.granted", "consent.withdrawn", "rights_request.verified", "rights_request.completed"];

function Agents() {
  const s = useSession();
  const [agents, error, reload] = useApiData<Agent[]>("/agents");
  const [token, setToken] = useState<{ token: string; expires_at: string } | null>(null);
  if (!agents) return <Loading error={error} />;
  const fail = (e: Error) => alert(e.message);
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle>Scanner agents</CardTitle>
        {canAny(s, "owner", "dpo") && (
          <Button onClick={() => s.api<typeof token>("/agents/tokens", { method: "POST" }).then(setToken, fail)}>New registration token</Button>
        )}
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <p className="text-muted-foreground">The agent runs inside your network, reads your systems with read-only access and sends us counts, never the data itself.</p>
        {token && (
          <SecretOnce label="Registration token" value={token.token}>
            <p>Valid once, until {fmt(token.expires_at)}. On the agent host:</p>
            <pre className="overflow-x-auto rounded bg-white p-2 text-xs">{`python -m sos_agent register --config agent.toml --token ${token.token}
python -m sos_agent scan --config agent.toml --dry-run   # see exactly what would be sent
python -m sos_agent scan --config agent.toml`}</pre>
          </SecretOnce>
        )}
        {agents.length === 0 && <p>No agents registered yet.</p>}
        {agents.map((a) => (
          <div key={a.id} className="flex flex-wrap items-center gap-2 border-t pt-2" data-testid="agent">
            <span className="font-medium">{a.name}</span><Status value={a.revoked_at ? "revoked" : "active"} />
            <span className="text-muted-foreground">registered {fmt(a.created_at)} · last seen {fmt(a.last_seen_at)}</span>
            {canAny(s, "owner") && !a.revoked_at && (
              <Button className="ml-auto" size="sm" variant="destructive"
                      onClick={() => confirm(`Revoke ${a.name}? It will be refused from now on.`) &&
                        s.api(`/agents/${a.id}/revoke`, { method: "POST" }).then(reload, fail)}>Revoke</Button>
            )}
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

function Webhooks() {
  const s = useSession();
  const [hooks, error, reload] = useApiData<Hook[]>("/webhooks");
  const [form, setForm] = useState({ url: "", events: [...EVENTS] });
  const [secret, setSecret] = useState<string | null>(null);
  if (!hooks) return <Loading error={error} />;
  const owner = canAny(s, "owner");
  const fail = (e: Error) => alert(e.message);
  return (
    <Card>
      <CardHeader><CardTitle>Webhooks</CardTitle>
        <p className="text-sm text-muted-foreground">We POST signed events to your systems so they can act on withdrawals and rights requests.</p></CardHeader>
      <CardContent className="space-y-3 text-sm">
        {secret && <SecretOnce label="Webhook signing secret" value={secret}><p>Verify the <code>X-SOS-Signature</code> header with it.</p></SecretOnce>}
        {hooks.length === 0 && <p>No webhooks.</p>}
        {hooks.map((h) => (
          <div key={h.id} className="flex flex-wrap items-center gap-2 border-t pt-2" data-testid="webhook">
            <span className="font-medium break-all">{h.url}</span>
            <span className="text-muted-foreground">{h.events.join(", ")}</span>
            {h.pending > 0 && <Status value={`${h.pending} pending`} />}
            {h.last_error && <span className="text-red-800">{h.last_error}</span>}
            {owner && <Button className="ml-auto" size="sm" variant="outline"
                              onClick={() => confirm("Delete this webhook?") && s.api(`/webhooks/${h.id}`, { method: "DELETE" }).then(reload, fail)}>Delete</Button>}
          </div>
        ))}
        {owner && (
          <div className="space-y-2 border-t pt-3">
            <Label htmlFor="hurl">Endpoint (https)</Label>
            <Input id="hurl" placeholder="https://hooks.example.in/security-os" value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} />
            <div className="flex flex-wrap gap-4">
              {EVENTS.map((ev) => (
                <label key={ev} className="flex items-center gap-1">
                  <Checkbox checked={form.events.includes(ev)} onCheckedChange={(v) => setForm({ ...form,
                    events: v ? [...form.events, ev] : form.events.filter((x) => x !== ev) })} />{ev}
                </label>
              ))}
            </div>
            <Button disabled={!form.url || form.events.length === 0}
                    onClick={() => s.api<{ secret: string }>("/webhooks", { method: "POST", body: JSON.stringify(form) })
                      .then((r) => { setSecret(r.secret); setForm({ url: "", events: [...EVENTS] }); reload(); }, fail)}>Add webhook</Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export default function Integrations() {
  const s = useSession();
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Integrations</h1>
      <Agents />
      {canAny(s, "owner", "dpo") && <Webhooks />}
    </div>
  );
}

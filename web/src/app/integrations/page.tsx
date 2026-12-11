"use client";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Loading, SecretOnce, Status, fmt, useApiData } from "@/components/ui-bits";
import { API_URL, canAny, useSession } from "@/lib/session";

type Agent = { id: string; name: string; created_at: string; last_seen_at: string | null; revoked_at: string | null };
type Hook = { id: string; url: string; events: string[]; created_at: string; pending: number; last_error: string | null };
const EVENTS = ["consent.granted", "consent.withdrawn", "rights_request.verified", "rights_request.completed"];
type Sys = { id: string; name: string; kind: string; connector: string | null; connected: boolean; last_scan_at: string | null };

// The wireframe's connector catalogue. "agent" connectors run inside the client network (raw data never leaves).
const CATALOGUE: { name: string; how: string; status: "available" | "later"; connector?: string; note?: string }[] = [
  { name: "PostgreSQL", how: "scanner agent", status: "available", connector: "postgres" },
  { name: "MySQL / MariaDB", how: "scanner agent", status: "available", connector: "mysql" },
  { name: "Amazon S3", how: "scanner agent", status: "available", connector: "s3" },
  { name: "File shares and folders", how: "scanner agent", status: "available", connector: "files" },
  { name: "Webhooks", how: "signed events to your systems", status: "available" },
  { name: "Consent banner SDK (JavaScript)", how: "embed on your site", status: "available" },
  { name: "Slack / Microsoft Teams alerts", how: "Settings → Alerts", status: "available" },
  { name: "REST API", how: "API keys in Settings", status: "available" },
  { name: "MongoDB", how: "scanner agent", status: "later" },
  { name: "SharePoint / OneDrive", how: "scanner agent", status: "later" },
  { name: "Zoho CRM, Salesforce, HubSpot, Freshworks", how: "SaaS connector", status: "later", note: "the first two are chosen with pilot clients" },
  { name: "Tally / ERP", how: "connector", status: "later", note: "phase 2" },
  { name: "Kafka / CDC real-time sync", how: "connector", status: "later", note: "phase 3" },
  { name: "Android, iOS and Python SDKs", how: "SDK", status: "later" },
];
const DAY = 86_400_000;
const health = (x: Sys) => !x.connected ? "manual"
  : x.last_scan_at && Date.now() - new Date(x.last_scan_at).getTime() < 2 * DAY ? "healthy" : "stale";

function Catalogue() {
  const [systems, error] = useApiData<Sys[]>("/data-map");
  if (!systems) return <Loading error={error} />;
  return (
    <Card>
      <CardHeader><CardTitle>Connected systems</CardTitle>
        <p className="text-sm text-muted-foreground">Healthy: scanned in the last 2 days. Stale: the agent hasn&apos;t reported for longer; check it&apos;s running.</p></CardHeader>
      <CardContent className="space-y-1 text-sm">
        {systems.map((x) => (
          <div key={x.id} className="flex flex-wrap items-center gap-2 border-t pt-1.5" data-testid="connected-system">
            <span className="min-w-48 font-medium">{x.name}</span><Status value={health(x)} />
            <span className="text-muted-foreground">{x.connector ?? x.kind.replace("_", " ")}{x.last_scan_at ? ` · last scan ${fmt(x.last_scan_at)}` : ""}</span>
          </div>))}
        {systems.length === 0 && <p className="text-muted-foreground">Nothing connected yet.</p>}
        <h3 className="pt-4 font-medium">Connector catalogue</h3>
        <table className="w-full"><tbody>{CATALOGUE.map((c) => {
          const n = c.connector ? systems.filter((x) => x.connector === c.connector).length : 0;
          return (
            <tr key={c.name} className="border-t" data-testid="catalogue-item">
              <td className="py-1.5 font-medium">{c.name}</td><td className="text-muted-foreground">{c.how}</td>
              <td><Status value={c.status === "available" ? "available" : "coming later"} /></td>
              <td className="text-xs text-muted-foreground">{n ? `${n} connected` : c.note ?? ""}</td>
            </tr>);
        })}</tbody></table>
      </CardContent>
    </Card>
  );
}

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
            <p className="font-medium">With Docker (recommended): save this as agent.toml next to where you run it</p>
            <pre className="overflow-x-auto rounded bg-white p-2 text-xs">{`control_plane = "${API_URL}"
name = "agent-1"
state_dir = "/state"
# Optional: where the agent writes copies for access requests (add -v "$PWD/exports:/exports" to docker run)
# export_dir = "/exports"

[[sources]]
name = "CRM database"
type = "postgres"            # postgres | mysql | s3 | files
dsn = "\${CRM_DSN}"          # read-only user; the value stays on your server
country = "IN"
# Optional: let the agent delete a person's records after your DPO approves an erasure request
# actions = ["erase"]
# write_dsn = "\${CRM_WRITE_DSN}"   # a separate login allowed to delete (and to blank fields
#                                   # where other records depend on a row). Files: a read-write
#                                   # folder. S3: write_profile = "<AWS profile that can write>"
# Optional: let the agent fix a person's name, email or mobile after your DPO approves
# a correction request (databases; needs write_dsn and export_dir for the receipt)
# actions = ["erase", "correct"]`}</pre>
            <pre className="overflow-x-auto rounded bg-white p-2 text-xs">{`docker run -d --name sos-agent --restart unless-stopped --read-only \\
  -e SOS_TOKEN=${token.token} -e CRM_DSN='postgresql+psycopg://reader:...@db-host/crm' \\
  -v "$PWD/agent.toml:/config/agent.toml:ro" -v sos-agent-state:/state \\
  securityos/agent:latest`}</pre>
            <p className="text-xs">It registers on first start, then scans once a day. Outbound HTTPS only; no inbound ports. Until the signed image is published, build it from <code>agent/Dockerfile</code>.</p>
            <p className="font-medium">Or with Python on the host</p>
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
      <Catalogue />
      <Agents />
      {canAny(s, "owner", "dpo") && <Webhooks />}
    </div>
  );
}

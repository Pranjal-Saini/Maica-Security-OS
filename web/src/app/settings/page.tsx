"use client";
// Settings (wireframe 12): organisation and officers, regulations in scope, alert channels, users and roles, API keys.
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Loading, SecretOnce, fmt, useApiData } from "@/components/ui-bits";
import { canAny, useSession } from "@/lib/session";

type Settings = { legal_name: string | null; industry: string | null; dpo_name: string | null; dpo_email: string | null;
  grievance_name: string | null; grievance_email: string | null; regulations: string[]; digest_enabled: boolean;
  slack_set: boolean; teams_set: boolean; ai_enabled: boolean };
type Key = { id: string; name: string; role: string; prefix: string; created_by: string; created_at: string;
  last_used_at: string | null; revoked_at: string | null };

const REGULATIONS: [string, string][] = [
  ["dpdp", "DPDP Act 2023 and Rules 2025"], ["gdpr", "GDPR (EU / UK data subjects)"],
  ["sdf", "Significant Data Fiduciary duties (DPIA, audits)"], ["sector", "Sector rules: RBI, SEBI, IRDAI (coming later)"]];
const ROLE_MATRIX: [string, string][] = [
  ["Owner", "Everything, including settings, API keys, agents and publishing notices"],
  ["DPO", "All privacy modules and reports; reports breaches to the Board"],
  ["Analyst", "Data map, inventory and rights requests"],
  ["System owner", "The systems they own and their tasks in rights requests"],
  ["Auditor", "Read-only: reports, evidence and the activity log"]];
const OFFICER_FIELDS: [keyof Settings, string][] = [["legal_name", "Legal name"], ["industry", "Industry"],
  ["dpo_name", "Data Protection Officer"], ["dpo_email", "DPO email"], ["grievance_name", "Grievance officer"], ["grievance_email", "Grievance officer email"]];
const AUTHORITY = process.env.NEXT_PUBLIC_OIDC_AUTHORITY ?? "http://localhost:8080/realms/securityos";
const KEYCLOAK_ADMIN = AUTHORITY.replace(/\/realms\/([^/]+)$/, "/admin/$1/console/");

function Organisation({ st, owner, onSaved }: { st: Settings; owner: boolean; onSaved: () => void }) {
  const s = useSession();
  const [f, setF] = useState(Object.fromEntries(OFFICER_FIELDS.map(([k]) => [k, (st[k] as string | null) ?? ""])));
  const [regs, setRegs] = useState(st.regulations);
  const save = () => s.api("/settings", { method: "PUT", body: JSON.stringify({
    ...Object.fromEntries(Object.entries(f).map(([k, v]) => [k, v || null])), regulations: regs }) }).then(onSaved, (e) => alert(e.message));
  return (
    <Card>
      <CardHeader><CardTitle className="text-base">Organisation and regulations</CardTitle></CardHeader>
      <CardContent className="space-y-4 text-sm">
        <div className="grid gap-3 md:grid-cols-2">
          {OFFICER_FIELDS.map(([k, label]) => (
            <div key={k}><Label htmlFor={k}>{label}</Label>
              <Input id={k} disabled={!owner} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></div>))}
        </div>
        <div><h3 className="mb-1 font-medium">Regulations in scope</h3>
          {REGULATIONS.map(([k, label]) => (
            <label key={k} className="flex items-center gap-2 py-0.5">
              <Checkbox aria-label={label} disabled={!owner} checked={regs.includes(k)}
                onCheckedChange={(v) => setRegs(v ? [...regs, k] : regs.filter((r) => r !== k))} /> {label}</label>))}
        </div>
        {owner && <Button onClick={save}>Save</Button>}
      </CardContent>
    </Card>
  );
}

function Alerts({ st, owner, onSaved }: { st: Settings; owner: boolean; onSaved: () => void }) {
  const s = useSession();
  const [urls, setUrls] = useState({ slack_url: "", teams_url: "" });
  const put = (body: object) => s.api("/settings", { method: "PUT", body: JSON.stringify(body) })
    .then(() => { setUrls({ slack_url: "", teams_url: "" }); onSaved(); }, (e) => alert(e.message));
  return (
    <Card>
      <CardHeader><CardTitle className="text-base">Alerts</CardTitle>
        <p className="text-sm text-muted-foreground">Deadline reminders and new breaches are emailed to duty owners. Add a Slack or Teams incoming-webhook URL to post them to a channel too. URLs are stored encrypted and never shown again.</p></CardHeader>
      <CardContent className="space-y-3 text-sm">
        {([["slack_url", "Slack", st.slack_set], ["teams_url", "Microsoft Teams", st.teams_set]] as const).map(([k, label, set]) => (
          <div key={k} className="flex flex-wrap items-end gap-2">
            <div className="min-w-72 flex-1"><Label htmlFor={k}>{label} webhook URL {set && <span className="text-green-700">(set)</span>}</Label>
              <Input id={k} type="url" disabled={!owner} placeholder={set ? "replace…" : "https://…"} value={urls[k]}
                     onChange={(e) => setUrls({ ...urls, [k]: e.target.value })} /></div>
            {owner && <Button variant="outline" disabled={!urls[k]} onClick={() => put({ [k]: urls[k] })}>Save</Button>}
            {owner && set && <Button variant="outline" onClick={() => put({ [k]: "" })}>Remove</Button>}
          </div>))}
        <label className="flex items-center gap-2">
          <Checkbox aria-label="Weekly digest" disabled={!owner} checked={st.digest_enabled}
                    onCheckedChange={(v) => put({ digest_enabled: !!v })} />
          Weekly digest for leadership (readiness, open risks, deadlines), emailed to the DPO once a week</label>
      </CardContent>
    </Card>
  );
}

function AiHelp({ st, owner, onSaved }: { st: Settings; owner: boolean; onSaved: () => void }) {
  const s = useSession();
  const [key, setKey] = useState("");
  const put = (ai_key: string) => s.api("/settings", { method: "PUT", body: JSON.stringify({ ai_key }) })
    .then(() => { setKey(""); onSaved(); }, (e) => alert(e.message));
  return (
    <Card data-testid="ai-help">
      <CardHeader><CardTitle className="text-base">AI writing help {st.ai_enabled
        ? <span className="text-sm text-green-700">(on)</span> : <span className="text-sm text-muted-foreground">(off)</span>}</CardTitle>
        <p className="text-sm text-muted-foreground">Optional. Claude drafts replies to rights requests for you to check and edit. It uses your company&apos;s own Claude API key, so your company is billed for what it uses. Only facts about the request are sent (its type, dates, and each system&apos;s name and outcome), never the person&apos;s name, email, message or details. Each use is recorded in the activity log. The key is stored encrypted and never shown again.</p></CardHeader>
      {owner && <CardContent className="flex flex-wrap items-end gap-2 text-sm">
        <div className="min-w-72 flex-1"><Label htmlFor="ai_key">Claude API key</Label>
          <Input id="ai_key" type="password" autoComplete="off" placeholder={st.ai_enabled ? "replace…" : "sk-ant-…"} value={key}
                 onChange={(e) => setKey(e.target.value.trim())} /></div>
        <Button variant="outline" disabled={!key} onClick={() => put(key)}>Save and switch on</Button>
        {st.ai_enabled && <Button variant="outline" onClick={() => put("")}>Switch off</Button>}
      </CardContent>}
    </Card>
  );
}

function Users() {
  const s = useSession();
  return (
    <Card>
      <CardHeader><CardTitle className="text-base">Users, roles and single sign-on</CardTitle>
        <p className="text-sm text-muted-foreground">People and their roles are managed in your identity provider (Keycloak), which can also connect Google Workspace, Microsoft Entra ID or any SAML / OIDC provider for single sign-on.</p></CardHeader>
      <CardContent className="space-y-3 text-sm">
        <table className="w-full"><tbody>{ROLE_MATRIX.map(([r, what]) => (
          <tr key={r} className="border-t"><td className="w-36 py-1.5 font-medium">{r}</td><td>{what}</td></tr>))}</tbody></table>
        <p>Your roles: <strong>{s.roles.join(", ") || "none"}</strong></p>
        {canAny(s, "owner") && <a className="text-blue-700 underline" href={KEYCLOAK_ADMIN} target="_blank" rel="noreferrer">Manage users and SSO →</a>}
      </CardContent>
    </Card>
  );
}

function ApiKeys() {
  const s = useSession();
  const owner = canAny(s, "owner");
  const [keys, error, reload] = useApiData<Key[]>("/api-keys");
  const [f, setF] = useState({ name: "", role: "auditor" });
  const [made, setMade] = useState<{ key: string; name: string } | null>(null);
  if (!keys) return <Loading error={error} />;
  const fail = (e: Error) => alert(e.message);
  return (
    <Card>
      <CardHeader><CardTitle className="text-base">API keys</CardTitle>
        <p className="text-sm text-muted-foreground">For scripts and other systems calling the REST API (<a className="underline" href={`${process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"}/docs`} target="_blank" rel="noreferrer">reference</a>). Each key has one role and can never be an Owner. Send it as <code>Authorization: Bearer sos_…</code>.</p></CardHeader>
      <CardContent className="space-y-3 text-sm">
        {made && <SecretOnce label={`API key "${made.name}"`} value={made.key} />}
        {keys.map((k) => (
          <div key={k.id} className="flex flex-wrap items-center gap-3 border-t pt-2" data-testid="api-key">
            <span className="min-w-32 font-medium">{k.name}</span><span>{k.role.replace("_", " ")}</span>
            <code className="text-xs">{k.prefix}…</code>
            <span className="text-xs text-muted-foreground">created {fmt(k.created_at)}, last used {fmt(k.last_used_at) || "never"}</span>
            {k.revoked_at ? <span className="text-red-800">revoked</span>
              : owner && <Button size="sm" variant="outline" onClick={() => s.api(`/api-keys/${k.id}/revoke`, { method: "POST" }).then(reload, fail)}>Revoke</Button>}
          </div>))}
        {keys.length === 0 && <p className="text-muted-foreground">No API keys.</p>}
        {owner && (
          <div className="flex flex-wrap items-end gap-2">
            <div><Label htmlFor="keyname">Key name</Label><Input id="keyname" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></div>
            <div><Label htmlFor="keyrole">Role</Label>
              <select id="keyrole" className="rounded-md border bg-background px-2 py-1.5" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>
                {["auditor", "analyst", "system_owner", "dpo", "alert_sender"].map((r) => <option key={r} value={r}>{r === "alert_sender" ? "security tool (sends alerts only)" : r.replace("_", " ")}</option>)}</select></div>
            <Button disabled={!f.name} onClick={() => s.api<{ key: string; name: string }>("/api-keys", { method: "POST", body: JSON.stringify(f) })
              .then((k) => { setMade(k); setF({ name: "", role: "auditor" }); reload(); }, fail)}>Create key</Button>
          </div>)}
      </CardContent>
    </Card>
  );
}

export default function SettingsPage() {
  const s = useSession();
  const [st, error, reload] = useApiData<Settings>("/settings");
  if (!st) return <Loading error={error} />;
  const owner = canAny(s, "owner");
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Settings</h1>
      <Organisation key={JSON.stringify(st)} st={st} owner={owner} onSaved={reload} />
      <Alerts st={st} owner={owner} onSaved={reload} />
      <AiHelp st={st} owner={owner} onSaved={reload} />
      <Users />
      {canAny(s, "owner", "auditor") && <ApiKeys />}
      <Card><CardHeader><CardTitle className="text-base">Billing</CardTitle></CardHeader>
        <CardContent className="text-sm text-muted-foreground">Billing is not set up during the pilot.</CardContent></Card>
    </div>
  );
}

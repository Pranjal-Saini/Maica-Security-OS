"use client";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Loading, SecretOnce, Status, fmt, useApiData } from "@/components/ui-bits";
import { API_URL, canAny, useSession } from "@/lib/session";

type Content = Record<string, { title: string; body: string }>;
type Notice = { id: string; version: number; content: Content; published_at: string | null; created_at: string };
type Site = { id: string; name: string; allowed_origins: string[]; created_at: string; previous_valid_until: string | null };

const embed = (site: string) => `<script src="${API_URL}/sdk/consent.js"></script>
<script>
  const consent = SecurityOS.init({ api: "${API_URL}", site: "${site}" });
  document.querySelector("#privacy-choices").onclick = () => consent.open();
</script>`;

function NoticeEditor({ initial, onSave, onCancel }: { initial: Content; onSave: (c: Content) => void; onCancel: () => void }) {
  const [content, setContent] = useState<Content>(initial);
  const [lang, setLang] = useState("en");
  const [newLang, setNewLang] = useState("");
  const cur = content[lang];
  const set = (k: "title" | "body", v: string) => setContent({ ...content, [lang]: { ...cur, [k]: v } });
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {Object.keys(content).map((l) => (
          <Button key={l} size="sm" variant={l === lang ? "default" : "outline"} onClick={() => setLang(l)}>{l}</Button>
        ))}
        <Input className="w-24" placeholder="hi, ta…" value={newLang} aria-label="New language code"
               onChange={(e) => setNewLang(e.target.value.toLowerCase())} />
        <Button size="sm" variant="outline" disabled={!/^[a-z]{2,3}$/.test(newLang) || newLang in content}
                onClick={() => { setContent({ ...content, [newLang]: { title: "", body: "" } }); setLang(newLang); setNewLang(""); }}>
          Add language</Button>
        {lang !== "en" && <Button size="sm" variant="ghost" onClick={() => {
          const rest = { ...content }; delete rest[lang]; setContent(rest); setLang("en"); }}>Remove {lang}</Button>}
      </div>
      <div><Label htmlFor="ntitle">Title ({lang})</Label>
        <Input id="ntitle" value={cur.title} onChange={(e) => set("title", e.target.value)} /></div>
      <div><Label htmlFor="nbody">Text ({lang})</Label>
        <Textarea id="nbody" rows={14} value={cur.body} onChange={(e) => set("body", e.target.value)} /></div>
      <p className="text-xs text-muted-foreground">Translations are written by people, not machines. Have counsel review the wording before publishing.</p>
      <div className="flex gap-2">
        <Button disabled={Object.values(content).some((t) => !t.title || !t.body)} onClick={() => onSave(content)}>Save draft</Button>
        <Button variant="outline" onClick={onCancel}>Cancel</Button>
      </div>
    </div>
  );
}

export default function Notices() {
  const s = useSession();
  const [notices, error, reloadNotices] = useApiData<Notice[]>("/notices");
  const [sites, , reloadSites] = useApiData<Site[]>("/sites");
  const [editing, setEditing] = useState<{ id?: string; content: Content } | null>(null);
  const [siteForm, setSiteForm] = useState({ name: "", origins: "" });
  const [created, setCreated] = useState<{ site_key: string; secret: string; previous_valid_until?: string | null } | null>(null);
  if (!notices) return <Loading error={error} />;
  const lead = canAny(s, "owner", "dpo");
  const fail = (e: Error) => alert(e.message);

  async function save(content: Content) {
    const init = { method: editing?.id ? "PATCH" : "POST", body: JSON.stringify({ content }) };
    await s.api(editing?.id ? `/notices/${editing.id}` : "/notices", init).then(() => { setEditing(null); reloadNotices(); }, fail);
  }

  async function rotate(site: Site) {
    const answer = prompt(`Rotate the signing secret of "${site.name}"?

Hours the old secret keeps working while you update your servers (0 if it leaked):`, "168");
    if (answer === null) return;
    if (!/^\d+$/.test(answer.trim()) || Number(answer) > 720) {  // empty must never mean "cut off now"
      alert("Enter a whole number of hours from 0 to 720. Nothing was changed."); return;
    }
    await s.api<{ site_key: string; secret: string; previous_valid_until: string | null }>(`/sites/${site.id}/rotate-secret`,
      { method: "POST", body: JSON.stringify({ overlap_hours: Number(answer) }) }).then((r) => { setCreated(r); reloadSites(); }, fail);
  }

  async function createSite() {
    const allowed_origins = siteForm.origins.split(/[\s,]+/).filter(Boolean);
    await s.api<{ site_key: string; secret: string }>("/sites", { method: "POST", body: JSON.stringify({ name: siteForm.name, allowed_origins }) })
      .then((r) => { setCreated(r); setSiteForm({ name: "", origins: "" }); reloadSites(); }, fail);
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Privacy notice and consent</h1>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Notice versions</CardTitle>
          {lead && !editing && (
            <Button onClick={() => s.api<{ content: Content }>("/notices/draft", { method: "POST" }).then((d) => setEditing({ content: d.content }), fail)}>
              New draft from the data map</Button>
          )}
        </CardHeader>
        <CardContent className="space-y-4">
          {editing && <NoticeEditor initial={editing.content} onSave={save} onCancel={() => setEditing(null)} />}
          {notices.length === 0 && !editing && <p className="text-sm text-muted-foreground">No notice yet. Start a draft from the data map.</p>}
          {notices.map((n) => (
            <div key={n.id} className="flex flex-wrap items-center gap-2 border-t pt-3 text-sm" data-testid="notice">
              <span className="font-medium">Version {n.version}</span>
              <Status value={n.published_at ? "published" : "draft"} />
              <span className="text-muted-foreground">{Object.keys(n.content).join(", ")} · {n.published_at ? `published ${fmt(n.published_at)}` : `created ${fmt(n.created_at)}`}</span>
              {lead && !n.published_at && !editing && (
                <span className="ml-auto flex gap-2">
                  <Button size="sm" variant="outline" onClick={() => setEditing({ id: n.id, content: n.content })}>Edit</Button>
                  <Button size="sm" onClick={() => confirm(`Publish version ${n.version}? Published versions can't be changed.`) &&
                    s.api(`/notices/${n.id}/publish`, { method: "POST" }).then(reloadNotices, fail)}>Publish</Button>
                </span>
              )}
            </div>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Sites (consent banner and rights portal)</CardTitle>
          <p className="text-sm text-muted-foreground">A site is a website or app that shows your banner. Its key goes in the embed code; its secret stays on your server and signs logged-in users.</p></CardHeader>
        <CardContent className="space-y-4">
          {created && (
            <SecretOnce label="Site signing secret" value={created.secret}>
              {created.previous_valid_until !== undefined && <p>{created.previous_valid_until
                ? `The old secret keeps working until ${fmt(created.previous_valid_until)}. Update your servers before then.`
                : "The old secret has stopped working."}</p>}
              <p>Embed code for site <code>{created.site_key}</code>:</p>
              <pre className="overflow-x-auto rounded bg-white p-2 text-xs">{embed(created.site_key)}</pre>
            </SecretOnce>
          )}
          {(sites ?? []).map((x) => (
            <details key={x.id} className="border-t pt-3 text-sm" data-testid="site">
              <summary className="cursor-pointer"><span className="font-medium">{x.name}</span>
                <span className="text-muted-foreground"> · {x.allowed_origins.join(", ") || "any origin"} · key {x.id}</span>
                {x.previous_valid_until && <span className="text-amber-800"> · old secret valid until {fmt(x.previous_valid_until)}</span>}</summary>
              <div className="mt-2 space-y-2">
                <p>Rights portal: <a className="underline" href={`${API_URL}/portal/${x.id}`} target="_blank" rel="noreferrer">{`${API_URL}/portal/${x.id}`}</a></p>
                <pre className="overflow-x-auto rounded bg-muted p-2 text-xs">{embed(x.id)}</pre>
                {lead && <Button size="sm" variant="outline" onClick={() => rotate(x)}>Rotate signing secret</Button>}
              </div>
            </details>
          ))}
          {lead && (
            <div className="grid gap-2 border-t pt-3 md:grid-cols-[1fr_2fr_auto] md:items-end">
              <div><Label htmlFor="sname">Site name</Label>
                <Input id="sname" value={siteForm.name} onChange={(e) => setSiteForm({ ...siteForm, name: e.target.value })} /></div>
              <div><Label htmlFor="sorig">Allowed origins (space or comma separated)</Label>
                <Input id="sorig" placeholder="https://www.example.in" value={siteForm.origins} onChange={(e) => setSiteForm({ ...siteForm, origins: e.target.value })} /></div>
              <Button disabled={!siteForm.name} onClick={createSite}>Create site</Button>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

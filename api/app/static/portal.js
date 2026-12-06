// Hosted rights and grievance portal: /portal/<site_key>. Status links: /portal/<site_key>?case=<id>&token=<t>
(function () {
  const site = location.pathname.split("/").filter(Boolean).pop();
  const api = (path, opts) => fetch(`/public/${site}${path}`, {
    headers: { "content-type": "application/json" }, ...opts,
  }).then(async (r) => {
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Something went wrong, please try again.");
    return body;
  });
  const $ = (id) => document.getElementById(id);
  const fail = (e) => { $("error").textContent = e.message; };

  async function showStatus(caseId, token) {
    const s = await api(`/requests/${caseId}?token=${encodeURIComponent(token)}`);
    const box = $("status");
    box.hidden = false;
    box.replaceChildren();
    const lines = [
      `Request: ${s.kind}`,
      `Status: ${s.status}`,
      s.due_at ? `We will respond by: ${new Date(s.due_at).toLocaleDateString()}` : null,
      s.response ? `Our response: ${s.response}` : null,
    ];
    for (const text of lines.filter(Boolean)) {
      const p = document.createElement("p");
      p.textContent = text; // never innerHTML: responses are free text
      box.append(p);
    }
    const link = document.createElement("p");
    link.className = "note";
    link.textContent = `Bookmark this page to check progress: ${location.origin}${location.pathname}?case=${caseId}&token=${token}`;
    box.append(link);
  }

  let pending = null;
  $("request").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    $("error").textContent = "";
    try {
      pending = await api("/requests", { method: "POST", body: JSON.stringify({
        kind: $("kind").value, email: $("email").value, details: $("details").value }) });
      $("request").hidden = true;
      $("verify").hidden = false;
    } catch (e) { fail(e); }
  });

  $("verify").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    $("error").textContent = "";
    try {
      await api(`/requests/${pending.case_id}/verify`, { method: "POST", body: JSON.stringify({ code: $("code").value }) });
      $("verify").hidden = true;
      await showStatus(pending.case_id, pending.status_token);
    } catch (e) { fail(e); }
  });

  const q = new URLSearchParams(location.search);
  if (q.get("case") && q.get("token")) {
    $("request").hidden = true;
    showStatus(q.get("case"), q.get("token")).catch(fail);
  }
})();

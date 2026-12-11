// Hosted rights and grievance portal: /portal/<site_key>. Status links: /portal/<site_key>?case=<id>&token=<t>
(function () {
  const site = location.pathname.split("/").filter(Boolean).pop();
  const api = (path, opts) => fetch(`/public/${site}${path}`, {
    headers: { "content-type": "application/json" }, ...opts,
  }).then(async (r) => {
    const body = await r.json().catch(() => ({}));
    if (!r.ok) {
      const d = body.detail, first = Array.isArray(d) && d[0] && d[0].msg;
      throw new Error(typeof d === "string" ? d : first ? first.replace(/^Value error, /, "") : "Something went wrong, please try again.");
    }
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

  const showFix = () => { $("fix").hidden = $("kind").value !== "correction"; };
  $("kind").addEventListener("change", showFix);
  showFix();

  let pending = null;
  $("request").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    $("error").textContent = "";
    try {
      const kind = $("kind").value, corrections = {};
      if (kind === "correction") {
        for (const [code, id] of [["PERSON", "fix-name"], ["EMAIL_ADDRESS", "fix-email"], ["IN_MOBILE", "fix-phone"]]) {
          if ($(id).value.trim()) corrections[code] = $(id).value;
        }
      }
      pending = await api("/requests", { method: "POST", body: JSON.stringify({
        kind, email: $("email").value, details: $("details").value, corrections }) });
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

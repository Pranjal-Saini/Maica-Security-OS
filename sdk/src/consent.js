/*! Security OS consent SDK. No dependencies, no build step.
 *
 *   <script src="https://<api>/sdk/consent.js"></script>
 *   <script>
 *     const consent = SecurityOS.init({ api: "https://<api>", site: "<site key>", lang: "hi",
 *                                       principal: "<optional token signed by your backend>" });
 *     // a "Privacy choices" link anywhere on the page: withdrawal as easy as giving
 *     document.querySelector("#privacy-choices").onclick = () => consent.open();
 *   </script>
 *
 * Without `principal`, a random anon:<uuid> is kept in localStorage. For logged-in users, pass
 * "<user id>.<base64url HMAC-SHA256(site secret, user id)>" computed on your server.
 */
(function (global) {
  "use strict";
  const STORAGE_KEY = "sos_principal";

  function create(opts) {
    const api = opts.api.replace(/\/$/, "");
    const doc = opts.document || global.document;
    const storage = opts.storage || global.localStorage;
    const fetchFn = opts.fetch || global.fetch.bind(global);
    let state = null; // { notice, choices }

    function principal() {
      if (opts.principal) return opts.principal;
      let id = storage.getItem(STORAGE_KEY);
      if (!id) {
        id = "anon:" + global.crypto.randomUUID();
        storage.setItem(STORAGE_KEY, id);
      }
      return id;
    }

    async function call(path, init) {
      const r = await fetchFn(`${api}/public/${opts.site}${path}`, init);
      if (!r.ok) throw new Error(`Security OS ${r.status}`);
      return r.json();
    }

    async function load() {
      const notice = await call(`/notice?lang=${encodeURIComponent(opts.lang || "en")}`);
      const { choices } = await call(`/consents?principal=${encodeURIComponent(principal())}`);
      state = { notice, choices };
      return { ...state, answered: notice.purposes.every((p) => p.id in choices) };
    }

    async function save(choices) {
      await call("/consents", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ principal: principal(), notice_id: state.notice.notice_id,
                               language: state.notice.language, choices }),
      });
      Object.assign(state.choices, choices);
      if (opts.onChange) opts.onChange({ ...state.choices });
      return { ...state.choices };
    }

    function el(tag, props, ...children) {
      const e = doc.createElement(tag);
      Object.assign(e, props);
      e.append(...children);
      return e;
    }

    function close() {
      const old = doc.getElementById("sos-consent");
      if (old) old.remove();
    }

    // Banner: every purpose unticked unless the person already agreed (consent must be affirmative).
    // All text goes in via textContent, never innerHTML.
    function open() {
      close();
      const n = state.notice;
      const boxes = n.purposes.map((p) => {
        const box = el("input", { type: "checkbox", checked: state.choices[p.id] === true, value: p.id });
        const label = el("label", {}, box, " " + p.name);
        if (p.description) label.append(el("small", { textContent: " " + p.description }));
        return { box, row: el("div", {}, label) };
      });
      const all = (v) => Object.fromEntries(n.purposes.map((p) => [p.id, v]));
      const done = (choices) => save(choices).then(close);
      const btn = (text, onclick) => el("button", { type: "button", textContent: text, onclick });
      const panel = el("div", { id: "sos-consent", role: "dialog", ariaLabel: n.title },
        el("h2", { textContent: n.title }),
        el("div", { textContent: n.body, style: "white-space:pre-line;max-height:40vh;overflow:auto" }),
        ...boxes.map((b) => b.row),
        btn("Reject all", () => done(all(false))),
        btn("Save choices", () => done(Object.fromEntries(boxes.map((b) => [b.box.value, b.box.checked])))),
        btn("Accept all", () => done(all(true))));
      panel.style.cssText = "position:fixed;bottom:0;left:0;right:0;z-index:2147483647;background:#fff;" +
        "color:#111;padding:1rem;box-shadow:0 -2px 12px rgba(0,0,0,.2);font:14px/1.4 system-ui,sans-serif";
      doc.body.append(panel);
      return panel;
    }

    return {
      load, save, open, close, principal,
      withdraw: (purposeId) => save({ [purposeId]: false }),
      choices: () => ({ ...(state ? state.choices : {}) }),
      ready: null,
    };
  }

  function init(opts) {
    const c = create(opts);
    c.ready = c.load().then((s) => { if (!s.answered) c.open(); return s; });
    return c;
  }

  const SecurityOS = { create, init };
  if (typeof module === "object" && module.exports) module.exports = SecurityOS;
  else global.SecurityOS = SecurityOS;
})(typeof window !== "undefined" ? window : globalThis);

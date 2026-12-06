const { test } = require("node:test");
const assert = require("node:assert/strict");
const { JSDOM } = require("jsdom");
const SecurityOS = require("../src/consent.js");

const NOTICE = {
  notice_id: "n-1", version: 3, language: "en", title: "Privacy notice",
  body: "<img src=x onerror=alert(1)>We use your email.",
  purposes: [{ id: "p-mkt", name: "Marketing emails", description: null },
             { id: "p-ana", name: "Analytics", description: "Usage statistics" }],
};

function setup({ choices = {} } = {}) {
  const dom = new JSDOM("<!DOCTYPE html><body></body>");
  const calls = [];
  const store = new Map();
  const fetch = async (url, init = {}) => {
    calls.push({ url, init });
    const body = url.includes("/notice") ? NOTICE : init.method === "POST" ? { changed: 1 } : { choices };
    return { ok: true, json: async () => body };
  };
  const storage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) };
  const c = SecurityOS.create({ api: "https://api.test/", site: "site-1", fetch, storage, document: dom.window.document });
  return { c, calls, dom, store };
}

const click = (dom, text) =>
  [...dom.window.document.querySelectorAll("#sos-consent button")].find((b) => b.textContent === text).click();
const flush = () => new Promise((r) => setTimeout(r, 0));

test("anonymous principal is generated once and reused", async () => {
  const { c, store } = setup();
  const id = c.principal();
  assert.match(id, /^anon:[0-9a-f-]{36}$/);
  assert.equal(c.principal(), id);
  assert.equal(store.get("sos_principal"), id);
});

test("banner: purposes start unticked, text is not parsed as HTML", async () => {
  const { c, dom } = setup();
  const s = await c.load();
  assert.equal(s.answered, false);
  const panel = c.open();
  const boxes = panel.querySelectorAll("input[type=checkbox]");
  assert.equal(boxes.length, 2);
  assert.ok([...boxes].every((b) => !b.checked));
  assert.equal(panel.querySelector("img"), null); // notice body injected as text
  assert.match(panel.textContent, /<img src=x onerror=alert\(1\)>We use your email\./);
  assert.equal(dom.window.document.querySelectorAll("#sos-consent").length, 1);
});

test("save choices posts only what was ticked, with the notice version shown", async () => {
  const { c, calls, dom } = setup();
  await c.load();
  const panel = c.open();
  panel.querySelector("input[value=p-ana]").checked = true;
  click(dom, "Save choices");
  await flush();
  const post = calls.find((x) => x.init.method === "POST");
  assert.equal(post.url, "https://api.test/public/site-1/consents");
  assert.deepEqual(JSON.parse(post.init.body), {
    principal: c.principal(), notice_id: "n-1", language: "en", choices: { "p-mkt": false, "p-ana": true } });
  assert.equal(dom.window.document.getElementById("sos-consent"), null); // closed after saving
});

test("reject all and withdraw are one action each", async () => {
  const { c, calls, dom } = setup({ choices: { "p-mkt": true, "p-ana": true } });
  const s = await c.load();
  assert.equal(s.answered, true);
  c.open();
  click(dom, "Reject all");
  await flush();
  assert.deepEqual(JSON.parse(calls.at(-1).init.body).choices, { "p-mkt": false, "p-ana": false });
  await c.withdraw("p-mkt");
  assert.deepEqual(JSON.parse(calls.at(-1).init.body).choices, { "p-mkt": false });
});

test("signed principal from the client's backend is passed through", async () => {
  const dom = new JSDOM("<body></body>");
  const urls = [];
  const fetch = async (url) => { urls.push(url); return { ok: true, json: async () => (url.includes("/notice") ? NOTICE : { choices: {} }) }; };
  const c = SecurityOS.create({ api: "https://api.test", site: "s", principal: "cust-9.sig", fetch, document: dom.window.document });
  await c.load();
  assert.ok(urls[1].endsWith("principal=cust-9.sig"));
});

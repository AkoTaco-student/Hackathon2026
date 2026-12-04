// TCS Digital Assistance – member web app (no build step, no framework).
import { b64, importRecipient, openJson, seal, sealJson, sessionKeyPair, sha256Hex, unb64 } from "./crypto.js";
import { apply, lang, pick, setLang, t } from "./i18n.js";
import { prepareImage } from "./image.js";
import { renderMeter } from "./meter.js";

const MEMBER_CN = "member-session";
const STEPS = ["encrypt", "upload", "privacy", "reading_image", "checking", "ai", "assess"];
const CHANNELS = ["sms", "whatsapp", "email", "letter", "phone", "website", "qr", "marketplace", "other"];
const $ = (sel, root = document) => root.querySelector(sel);

const state = {
  config: null, recipients: {}, session: null, image: null, cards: new Map(), pending: new Map(), stream: null,
};

// ------------------------------------------------------------------ session (kept in IndexedDB, key non-extractable)
function idb() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open("tcs-digital-assistance", 1);
    req.onupgradeneeded = () => req.result.createObjectStore("kv");
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}
async function kv(op, key, value) {
  try {
    const db = await idb();
    return await new Promise((resolve, reject) => {
      const tx = db.transaction("kv", op === "get" ? "readonly" : "readwrite");
      const store = tx.objectStore("kv");
      const req = op === "get" ? store.get(key) : op === "del" ? store.delete(key) : store.put(value, key);
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  } catch { return undefined; }
}

async function api(path, { method = "GET", body } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (state.session) headers["X-Session-Token"] = state.session.token;
  const res = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined, cache: "no-store",
                                  credentials: "omit", referrerPolicy: "no-referrer" });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) { const err = new Error(data.error || `HTTP ${res.status}`); err.status = res.status; throw err; }
  return data;
}

async function newSession() {
  const pair = await sessionKeyPair();
  const result = await api("/api/member/session", { method: "POST", body: { public_key: pair.publicRawB64, lang: lang() } });
  state.session = { ...result, privateKey: pair.privateKey, publicRawB64: pair.publicRawB64 };
  await kv("put", "session", state.session);
}

async function initSession() {
  const saved = await kv("get", "session");
  if (saved?.token && saved?.privateKey) state.session = saved; else await newSession();
  const fp = (await sha256Hex(unb64(state.session.publicRawB64))).slice(0, 16);
  $("#fpSession").textContent = fp;
}

// ------------------------------------------------------------------ envelopes
async function sealForHub(payload) {
  const nonce = b64(crypto.getRandomValues(new Uint8Array(18)));
  const container = await sealJson({ ...payload, nonce, ts: new Date().toISOString(), ui_lang: lang() }, [state.recipients.hub]);
  return b64(container);
}
async function openFromHub(sealed) {
  return openJson(sealed, MEMBER_CN, state.session.privateKey);
}

// ------------------------------------------------------------------ event stream (Server-Sent Events, sealed payloads)
function connect() {
  if (state.stream) state.stream.close();
  const es = new EventSource(`/api/member/stream?token=${encodeURIComponent(state.session.token)}`);
  state.stream = es;
  es.onmessage = async (ev) => {
    try {
      const outer = JSON.parse(ev.data);
      if (outer.sealed) handleEvent(await openFromHub(outer.sealed));
    } catch (err) { console.warn("could not open event", err); }
  };
  es.onerror = async () => {
    if (es.readyState === EventSource.CLOSED) {
      // Session unknown to the hub (e.g. hub reset): start a fresh anonymous session.
      try { await api("/api/member/config"); await kv("del", "session"); await newSession(); connect(); } catch { setTimeout(connect, 3000); }
    }
  };
}

function handleEvent(ev) {
  const id = ev.report_id || ev.report?.report_id;
  if (ev.type === "history") { for (const item of ev.items) renderFromHistory(item); return; }
  if (ev.type === "campaign_alert") { showCampaignAlert(ev); return; }
  if (id && !state.cards.has(id)) {
    // Events can arrive before the POST response maps the card: buffer them.
    if (!state.pending.has(id)) state.pending.set(id, []);
    state.pending.get(id).push(ev);
    return;
  }
  const card = state.cards.get(id);
  if (!card) return;
  if (ev.type === "progress") setStep(card, ev.step);
  else if (ev.type === "assessment") { finishSteps(card); renderResult(card, ev.report); if (ev.message) addMessage(card, ev.message); }
  else if (ev.type === "assessment_update") updateAssessment(card, ev.assessment, ev.by);
  else if (ev.type === "message") addMessage(card, ev.message);
  else if (ev.type === "error") { finishSteps(card); addError(card, ev.message); }
}

function bindCard(id, card) {
  card.id = id;
  state.cards.set(id, card);
  for (const ev of state.pending.get(id) || []) handleEvent(ev);
  state.pending.delete(id);
}

// ------------------------------------------------------------------ rendering
function newCard({ text, link, image }) {
  const node = $("#tplReport").content.firstElementChild.cloneNode(true);
  apply(node);
  const card = { node, id: null, result: null, assessment: null };
  const bubble = $(".bubble-text", node);
  bubble.textContent = [text, link].filter(Boolean).join("\n") || "";
  if (!bubble.textContent) bubble.remove();
  if (image) {
    const img = $(".thumb", node);
    img.src = image.previewUrl; img.hidden = false;
    const codec = $(".codec", node);
    codec.hidden = false;
    codec.textContent = imageInfo(image.meta, image.consent ? image.evidence?.meta : null) + " · " + (image.consent ? t("consent_on", { days: state.config.retention_days }) : t("consent_off"));
  }
  const steps = $(".steps", node);
  for (const s of STEPS) {
    if (s === "reading_image" && !image) continue;
    if (s === "ai" && !state.config.ai_configured) continue;
    const li = document.createElement("li");
    li.dataset.step = s; li.textContent = t(`step_${s}`);
    steps.appendChild(li);
  }
  node.querySelectorAll("[data-fb]").forEach((btn) => btn.addEventListener("click", () => sendFeedback(card, btn)));
  $(".ask", node).addEventListener("submit", (e) => { e.preventDefault(); ask(card); });
  $("#feed").appendChild(node);
  node.scrollIntoView({ behavior: "smooth", block: "end" });
  return card;
}

function imageInfo(meta, evidenceMeta) {
  const line = t("image_info", { codec: meta.codec === "image/webp" ? "WebP" : "PNG", mode: t(meta.mode),
    kb: (meta.bytes / 1024).toFixed(0), w: meta.width, h: meta.height })
    + ` (${t("reason_" + (meta.classifier?.reason || "photo"))})`;
  if (!evidenceMeta) return line;
  return line + " · " + t("evidence_copy", { mode: t(evidenceMeta.mode), kb: (evidenceMeta.bytes / 1024).toFixed(0) });
}

function setStep(card, step) {
  const items = [...card.node.querySelectorAll(".steps li")];
  const idx = items.findIndex((li) => li.dataset.step === step);
  if (idx < 0) return;
  items.forEach((li, i) => { li.classList.toggle("done", i < idx); li.classList.toggle("active", i === idx); });
}
function finishSteps(card) {
  const progress = $(".progress", card.node);
  if (progress) progress.remove();
}

function renderResult(card, report) {
  card.report = report;
  const result = $(".result", card.node);
  result.hidden = false;
  $(".ask", card.node).hidden = false;
  paintAssessment(card, report.assessment);
  const qrInfo = $(".qr-info", card.node);
  qrInfo.replaceChildren();
  for (const q of report.qr || []) {
    const div = document.createElement("div");
    div.textContent = q.kind === "swiss_qr_bill"
      ? t("qr_bill", { amount: q.amount ?? "?", currency: q.currency, creditor: q.creditor, iban: q.iban })
      : t("qr_link", { payload: q.payload });
    qrInfo.appendChild(div);
  }
  const red = report.privacy?.text_redactions || [];
  if (red.length) {
    const div = document.createElement("div");
    div.className = "muted";
    div.textContent = t("privacy_done", { items: red.join(", ") });
    qrInfo.appendChild(div);
  }
}

function paintAssessment(card, a) {
  card.assessment = a;
  const node = card.node;
  renderMeter($(".meter", node), a, { risk: t("risk_level"), noNeedle: t("no_needle") });
  $(".band-title", node).textContent = a.band_title;
  $(".band-explain", node).textContent = a.band_explain;
  const badges = $(".badges", node);
  badges.replaceChildren();
  const badge = (text, cls = "") => { const s = document.createElement("span"); s.className = "tag " + cls; s.textContent = text; badges.appendChild(s); };
  if (a.source === "expert") badge(t("expert_reviewed"), "expert");
  if (a.band !== "new" && a.reliability != null) badge(t("sure", { pct: Math.round(a.reliability * 100) }));
  if ((a.reasons || []).some((r) => r.key === "confirmed_campaign")) badge(t("campaign_badge"), "expert");
  const reasons = $(".reasons", node);
  reasons.replaceChildren();
  for (const r of a.reasons || []) { const li = document.createElement("li"); li.textContent = r.text; reasons.appendChild(li); }
  $(".action-text", node).textContent = a.action?.text || "";
  const official = $(".official", node);
  official.replaceChildren();
  const ch = a.action?.official_channel || {};
  const line = (label, value, href) => {
    const div = document.createElement("div");
    div.append(`${label}: `);
    if (href) { const link = document.createElement("a"); link.href = href; link.textContent = value; link.target = "_blank"; link.rel = "noopener noreferrer"; div.appendChild(link); }
    else div.append(value);
    official.appendChild(div);
  };
  const who = a.action?.organisation_name ? ` (${a.action.organisation_name})` : "";
  if (ch.url) line(t("official_site") + who, ch.url.replace(/^https?:\/\//, ""), ch.url);
  if (ch.phone) line(t("official_phone"), ch.phone, `tel:${ch.phone.replace(/\s/g, "")}`);
  if (ch.report_form) line(t("report_form"), ch.report_form.replace(/^https?:\/\//, ""), ch.report_form);
}

function updateAssessment(card, assessment, by) {
  if (!card.report) return;
  paintAssessment(card, assessment);
  const result = $(".result", card.node);
  result.classList.remove("updated"); void result.offsetWidth; result.classList.add("updated");
  if (by === "learning") {
    const s = document.createElement("span"); s.className = "tag"; s.textContent = t("updated_learning");
    $(".badges", card.node).appendChild(s);
  }
}

function bubble(role, label, tagText, tagClass) {
  const div = document.createElement("div");
  div.className = `bubble ${role}`;
  const who = document.createElement("div");
  who.className = "who";
  who.textContent = label;
  if (tagText) { const tag = document.createElement("span"); tag.className = `tag ${tagClass || ""}`; tag.textContent = tagText; who.appendChild(tag); }
  div.appendChild(who);
  return div;
}

function addMessage(card, m) {
  const thread = $(".thread", card.node);
  if (m.id && thread.querySelector(`[data-mid="${m.id}"]`)) return;
  let div;
  if (m.role === "member") { div = document.createElement("div"); div.className = "bubble member"; div.textContent = m.text; }
  else if (m.role === "assistant") {
    div = bubble("assistant", t("assistant"), m.source === "ai" ? t("ai_badge") : t("template_badge"), m.source === "ai" ? "ai" : "");
    div.append(m.text);
  } else if (m.role === "expert") {
    div = bubble("expert", t("expert"), "TCS", "expert");
    div.append(m.text);
  } else {
    div = bubble("system", t("system"));
    if (m.kind === "emergency_plan") renderPlan(div, m.plan);
    else if (m.kind === "campaign_match") div.append(t("campaign_match", { count: m.report_count }));
    else if (m.kind === "dispute_received") div.append(t("dispute_received"));
    else div.append(m.text || "");
  }
  if (m.id) div.dataset.mid = m.id;
  thread.appendChild(div);
  div.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function renderPlan(div, plan) {
  div.classList.add("plan");
  const h = document.createElement("strong"); h.textContent = plan.title; div.appendChild(h);
  const ol = document.createElement("ol");
  for (const step of plan.steps || []) { const li = document.createElement("li"); li.textContent = step; ol.appendChild(li); }
  div.appendChild(ol);
  for (const c of plan.contacts || []) {
    const p = document.createElement("div");
    p.append(`${c.label}${c.phone ? ": " : ""}`);
    if (c.phone) { const a = document.createElement("a"); a.href = `tel:${c.phone.replace(/\s/g, "")}`; a.textContent = c.phone; p.appendChild(a); }
    if (c.url) { const a = document.createElement("a"); a.href = c.url; a.target = "_blank"; a.rel = "noopener noreferrer"; a.textContent = " " + c.url.replace(/^https?:\/\//, ""); p.appendChild(a); }
    div.appendChild(p);
  }
  if (plan.general_reporting?.url) {
    const p = document.createElement("div");
    const a = document.createElement("a"); a.href = plan.general_reporting.url; a.target = "_blank"; a.rel = "noopener noreferrer";
    a.textContent = plan.general_reporting.name || t("general_reporting");
    p.appendChild(a); div.appendChild(p);
  }
}

function addError(card, message) {
  const p = document.createElement("p"); p.className = "error"; p.textContent = message;
  $(".thread", card.node).appendChild(p);
}

function renderFromHistory(item) {
  const id = item.report.report_id;
  if (state.cards.has(id)) return;
  const card = newCard({ text: "", link: "", image: null });
  finishSteps(card);
  $(".bubble.member", card.node).remove();
  bindCard(id, card);
  renderResult(card, item.report);
  for (const m of item.messages) addMessage(card, m);
}

function showCampaignAlert(ev) {
  const box = document.createElement("div");
  box.className = "alert";
  box.setAttribute("role", "alert");
  const text = document.createElement("div");
  const strong = document.createElement("strong"); strong.textContent = t("campaign_alert_title");
  text.append(strong, document.createElement("br"), t("campaign_alert_text", { title: ev.title, count: ev.report_count }));
  const close = document.createElement("button"); close.type = "button"; close.textContent = "×"; close.setAttribute("aria-label", t("close"));
  close.onclick = () => box.remove();
  box.append(text, close);
  $("#alerts").appendChild(box);
}

// ------------------------------------------------------------------ actions
async function submit(e) {
  e.preventDefault();
  const text = $("#text").value.trim(), link = $("#link").value.trim(), channel = $("#channel").value;
  const consent = $("#consent").checked && !!state.image;
  if (!text && !link && !state.image) { alert(t("nothing")); return; }
  const button = $("#submit");
  button.disabled = true;
  const image = state.image ? { ...state.image, consent } : null;
  const card = newCard({ text, link, image });
  setStep(card, "encrypt");
  try {
    const payload = { text, link, channel };
    if (image) payload.image = { ...image.meta, b64: b64(image.bytes) };
    const body = { analysis: await sealForHub(payload), consent };
    if (consent) {
      // Second, independent envelope: only the TCS Desk key can open it. The hub stores it but cannot read it.
      const copy = image.evidence || { bytes: image.bytes, meta: image.meta };
      body.evidence = b64(await seal(copy.bytes, [state.recipients.desk], copy.meta.codec));
    }
    setStep(card, "upload");
    const result = await api("/api/member/reports", { method: "POST", body });
    bindCard(result.report_id, card);
    $("#composer").reset(); clearImage();
  } catch (err) {
    finishSteps(card);
    addError(card, t("send_failed", { msg: err.message }));
    if (err.status === 401) { await kv("del", "session"); await newSession(); connect(); }
  } finally { button.disabled = false; }
}

async function sendFeedback(card, btn) {
  if (!card.id) return;
  btn.disabled = true;
  try {
    await api(`/api/member/reports/${card.id}/feedback`, { method: "POST", body: { sealed: await sealForHub({ kind: btn.dataset.fb }) } });
  } catch (err) { btn.disabled = false; addError(card, t("send_failed", { msg: err.message })); }
}

async function ask(card) {
  const input = $(".ask input", card.node);
  const text = input.value.trim();
  if (!text || !card.id) return;
  input.value = "";
  try {
    await api(`/api/member/reports/${card.id}/messages`, { method: "POST", body: { sealed: await sealForHub({ text }) } });
  } catch (err) { addError(card, t("send_failed", { msg: err.message })); }
}

async function useFile(file) {
  if (!file || !file.type.startsWith("image/")) return;
  if (file.size > 40 * 1024 * 1024) { alert(t("too_big")); return; }
  clearImage();
  state.image = await prepareImage(file);
  if (state.image.bytes.length + (state.image.evidence?.bytes.length || 0) > state.config.max_upload_bytes) { clearImage(); alert(t("too_big")); return; }
  $("#previewImg").src = state.image.previewUrl;
  $("#previewInfo").textContent = imageInfo(state.image.meta, state.image.evidence?.meta);
  $("#preview").hidden = false;
}
function clearImage() {
  if (state.image) URL.revokeObjectURL(state.image.previewUrl);
  state.image = null;
  $("#preview").hidden = true;
  $("#file").value = "";
}

// ------------------------------------------------------------------ language
function renderStatic() {
  apply(document, { days: state.config?.retention_days ?? 30 });
  document.querySelectorAll(".lang button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === lang())));
  const select = $("#channel");
  const value = select.value || "sms";
  select.replaceChildren(...CHANNELS.map((c) => { const o = document.createElement("option"); o.value = c; o.textContent = t(`ch_${c}`); return o; }));
  select.value = value;
}

async function boot() {
  const saved = (() => { try { return localStorage.getItem("lang"); } catch { return null; } })();
  setLang(saved || "en"); // English by default; French strings fall back to English and vice versa
  state.config = await api("/api/member/config");
  renderStatic();
  state.recipients.hub = await importRecipient(state.config.keys.hub.cn, state.config.keys.hub.raw);
  state.recipients.desk = await importRecipient(state.config.keys.desk.cn, state.config.keys.desk.raw);
  $("#fpHub").textContent = state.config.keys.hub.fingerprint;
  $("#fpDesk").textContent = state.config.keys.desk.fingerprint;
  await initSession();
  connect();

  $("#composer").addEventListener("submit", submit);
  $("#file").addEventListener("change", (e) => useFile(e.target.files[0]));
  $("#removeImage").addEventListener("click", clearImage);
  $("#privacyBtn").addEventListener("click", () => $("#privacy").showModal());
  document.addEventListener("paste", (e) => {
    const item = [...(e.clipboardData?.items || [])].find((i) => i.type.startsWith("image/"));
    if (item) { e.preventDefault(); useFile(item.getAsFile()); }
  });
  const composer = $("#composer");
  composer.addEventListener("dragover", (e) => { e.preventDefault(); composer.classList.add("dragging"); });
  composer.addEventListener("dragleave", () => composer.classList.remove("dragging"));
  composer.addEventListener("drop", (e) => { e.preventDefault(); composer.classList.remove("dragging"); useFile(e.dataTransfer.files[0]); });
  document.querySelectorAll(".lang button").forEach((b) => b.addEventListener("click", () => {
    setLang(b.dataset.lang);
    try { localStorage.setItem("lang", b.dataset.lang); } catch { /* storage unavailable */ }
    renderStatic();
  }));
  window.__tcs = { state, pick }; // handy in the browser console during the demo
}

boot().catch((err) => {
  document.body.insertAdjacentHTML("beforeend", `<p class="error" style="padding:16px">Could not start: ${String(err.message).replace(/[<>&]/g, "")}</p>`);
});

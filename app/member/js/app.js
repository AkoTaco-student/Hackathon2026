// TCS Digital Assistance – member chat (no build step, no framework).
// Design: design/screens/member-chat-flow-v7.html + design/COMPONENTS.md.
// Everything sent is sealed in the browser to the hub key; everything received is sealed to this device's key.
import { b64, importRecipient, openJson, seal, sealJson, sessionKeyPair, sha256Hex, unb64 } from "./crypto.js";
import { apply, lang, setLang, t } from "./i18n.js";
import { prepareImage } from "./image.js";
import { gauge, waveBarPath } from "./gauge.js";
import { listen, onDeviceStatus } from "./stt.js";

const MEMBER_CN = "member-session";
const ICON = (name) => `/static/icons/${name}.svg`;
const PINS = [
  { kind: "diagnosis", label: "pin_diagnosis", icon: "tab-diagnosis", help: false },
  { kind: "help", label: "pin_help", icon: "tab-help-sos", help: true },
  { kind: "next", label: "pin_next", icon: "tab-whats-next", help: false },
];
const BAND_ICON = { no_indications: "alert-no-indications", suspicious: "alert-suspicious", very_likely_scam: "alert-very-likely" };
const REASON_ICON = {
  urgency: "reason-time-pressure", threat: "reason-time-pressure", small_fee: "reason-time-pressure",
  lookalike_domain: "reason-fake-link", lookalike_ocr: "reason-fake-link", brand_link_mismatch: "reason-fake-link",
  link_shortener: "reason-fake-link", qr_unknown_domain: "reason-fake-link", qr_bill_mismatch: "reason-fake-link", foreign_iban: "reason-fake-link",
  asks_codes: "reason-card-asked", asks_payment: "reason-card-asked", remote_access: "reason-card-asked", gift_card_crypto: "reason-card-asked",
  safe_account: "reason-card-asked", changed_bank: "reason-card-asked",
  known_scam_indicator: "reason-community", confirmed_campaign: "reason-community", suspected_campaign: "reason-community", learned_pattern: "reason-community",
  ai_pattern: "reason-ai-checked", ai_rules_disagree: "reason-ai-checked",
};
const $ = (sel, root = document) => root.querySelector(sel);

const state = {
  config: null, recipients: {}, session: null, stream: null,
  cases: new Map(),            // report_id -> {report, messages: [], progress, pending: [], thumbs: Map}
  current: null,               // report_id shown in the chat (null = welcome)
  pin: -1,                     // open pin index, -1 = none
  seen: {},                    // `${id}:${kind}` -> last version seen
  image: null, channel: "other", signedIn: false, view: "chat", rec: null, sosOpen: false,
};

// ------------------------------------------------------------------ tiny DOM helper (text only, never innerHTML for server data)
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "html") el.innerHTML = v;            // only for our own strings and generated SVG
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat(Infinity)) if (c != null && c !== false) el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return el;
}
const img = (name, cls) => h("img", { src: ICON(name), alt: "", class: cls });
const clock = (iso) => { const d = iso ? new Date(iso) : new Date(); return d.toLocaleTimeString(lang() === "fr" ? "fr-CH" : "en-GB", { hour: "2-digit", minute: "2-digit" }); };

// ------------------------------------------------------------------ storage (session key is non-extractable, kept in IndexedDB)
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
}

async function sealForHub(payload) {
  const nonce = b64(crypto.getRandomValues(new Uint8Array(18)));
  return b64(await sealJson({ ...payload, nonce, ts: new Date().toISOString(), ui_lang: lang() }, [state.recipients.hub]));
}

// ------------------------------------------------------------------ event stream
function connect() {
  if (state.stream) state.stream.close();
  const es = new EventSource(`/api/member/stream?token=${encodeURIComponent(state.session.token)}`);
  state.stream = es;
  es.onmessage = async (ev) => {
    try {
      const outer = JSON.parse(ev.data);
      if (outer.sealed) handleEvent(await openJson(outer.sealed, MEMBER_CN, state.session.privateKey));
    } catch (err) { console.warn("could not open event", err); }
  };
  es.onerror = async () => {
    if (es.readyState === EventSource.CLOSED) {
      try { await api("/api/member/config"); await kv("del", "session"); await newSession(); connect(); } catch { setTimeout(connect, 3000); }
    }
  };
}

function caseOf(id) {
  if (!state.cases.has(id)) state.cases.set(id, { report: null, messages: [], progress: null, pending: [], thumbs: new Map() });
  return state.cases.get(id);
}
function addMsg(c, m) {
  if (m.id && c.messages.some((x) => x.id === m.id)) return;
  c.messages.push(m);
  c.messages.sort((a, b) => (a.id || 0) - (b.id || 0));
  if (m.role === "member" && c.pending.length) {
    const p = c.pending.shift();
    if (p.thumb) c.thumbs.set(m.id, p.thumb);
  }
  if (m.role === "assistant" || m.role === "expert" || ["diagnosis_card", "help_card", "case_closed"].includes(m.kind)) c.progress = null;
  const pin = { diagnosis_card: "diagnosis", help_card: "help", next_card: "next" }[m.kind];
  if (pin) {
    const key = `${m.report_id}:${pin}`;
    const isOpen = state.current === m.report_id && state.pin >= 0 && PINS[state.pin].kind === pin;
    if (isOpen || (m.version === 1 && pin !== "help")) state.seen[key] = m.version;   // first diagnosis/next: no dot
  }
}

function handleEvent(ev) {
  if (ev.type === "history") {
    for (const item of ev.items) {
      const c = caseOf(item.report.report_id);
      c.report = item.report;
      for (const m of item.messages) { addMsg(c, m); const p = pinOf(m); if (p) state.seen[`${m.report_id}:${p}`] = m.version; }
    }
    if (!state.current && ev.items.length) {
      const last = ev.items[ev.items.length - 1].report;
      if (!last.closed) state.current = last.report_id;
    }
    render(); return;
  }
  if (ev.type === "campaign_alert") { toast(ev); return; }
  const id = ev.report_id || ev.report?.report_id;
  if (!id) return;
  const c = caseOf(id);
  if (ev.type === "progress") c.progress = ev.step;
  else if (ev.type === "assessment") { c.report = ev.report; if (ev.message) addMsg(c, ev.message); }
  else if (ev.type === "case") c.report = ev.report;
  else if (ev.type === "assessment_update") { if (c.report) c.report.assessment = { ...c.report.assessment, ...ev.assessment }; }
  else if (ev.type === "message") addMsg(c, ev.message);
  else if (ev.type === "done") c.progress = null;
  else if (ev.type === "error") { c.progress = null; c.messages.push({ local: true, kind: "error", text: ev.message }); }
  if (id === state.current) render();
}
const pinOf = (m) => ({ diagnosis_card: "diagnosis", help_card: "help", next_card: "next", emergency_plan: "help" }[m.kind]);

// ------------------------------------------------------------------ rendering
function latest(c, kind) {
  const kinds = kind === "help" ? ["help_card", "emergency_plan"] : [`${kind}_card`];
  return [...c.messages].reverse().find((m) => kinds.includes(m.kind)) || null;
}
function hasDot(id, kind) {
  const c = state.cases.get(id);
  const m = c && latest(c, kind);
  return !!m && (state.seen[`${id}:${kind}`] || 0) < (m.version || 1);
}

function render() {
  const c = state.current ? state.cases.get(state.current) : null;
  const waved = !!c && c.messages.some((m) => m.role === "member");
  $("#app").classList.toggle("waved", waved && state.view === "chat");
  renderWave(waved && state.view === "chat");
  renderFeed(c);
  renderComposer(c);
  if (state.pin >= 0 && c) renderPop(c); else closePop(false);
}

function renderWave(show) {
  const wave = $("#wave");
  wave.hidden = !show;
  if (!show) return;
  const W = wave.clientWidth || $("#app").clientWidth || 375;
  const xs = PINS.map((_, i) => Math.round(W * (i + 0.5) / PINS.length));
  const cx = state.pin >= 0 ? xs[state.pin] : null;
  wave.replaceChildren();
  wave.insertAdjacentHTML("afterbegin", `<svg class="bg" viewBox="0 0 ${W} 76" preserveAspectRatio="none" aria-hidden="true"><path d="${waveBarPath(W, cx)}" fill="#fff"/></svg>`);
  PINS.forEach((p, i) => {
    const on = i === state.pin;
    const btn = h("button", { type: "button", class: `it${on ? " on" : ""}${p.help ? " help" : ""}`, style: `left:${xs[i]}px`,
                              "aria-pressed": String(on), "aria-label": t(p.label), onclick: () => togglePin(i) },
      on ? h("b", {}, t(p.label)) : null, img(on ? `${p.icon}-active` : p.icon),
      !on && hasDot(state.current, p.kind) ? h("span", { class: "dot", "aria-label": "updated" }) : null);
    wave.append(btn);
  });
}

function bot(children, who = "assistant", tag = null) {
  return h("div", { class: "bot" },
    h("div", { class: "who" }, h("i", { class: who === "expert" ? "ex" : "" }), t(who), tag ? h("span", { class: "tag" }, tag) : null),
    children);
}

function renderFeed(c) {
  const feed = $("#feed");
  const atBottom = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 80;
  feed.replaceChildren(h("div", { class: "spacer" }));
  if (!c) { feed.append(welcome()); return; }
  let lastTime = 0, lastRole = null;
  const latestIds = {};
  for (const kind of ["diagnosis_card", "help_card", "next_card", "emergency_plan"]) {
    const m = [...c.messages].reverse().find((x) => x.kind === kind || (kind === "help_card" && x.kind === "emergency_plan"));
    if (m) latestIds[kind === "emergency_plan" ? "help_card" : kind] = m.id;
  }
  const closedIdx = c.messages.map((m) => m.kind).lastIndexOf("case_closed");
  c.messages.forEach((m, i) => {
    const ts = m.created_at ? Date.parse(m.created_at) : Date.now();
    if (ts - lastTime > 10 * 60 * 1000) { feed.append(h("span", { class: "time" }, t("today", { time: clock(m.created_at) }))); lastRole = null; }
    lastTime = ts;
    if (m.local && m.kind === "error") { feed.append(h("div", { class: "err", role: "alert" }, m.text)); return; }
    if (m.role === "member") {
      const th = c.thumbs.get(m.id);
      feed.append(h("div", { class: "me" }, th ? h("img", { src: th, alt: "" }) : m.has_image ? h("span", { class: "att" }, "📷") : null, m.text || ""));
      lastRole = "member"; return;
    }
    if (m.role === "assistant" || m.role === "expert") {
      const tag = m.role === "expert" ? "TCS" : m.source === "ai" ? t("ai_tag") : null;
      const el = lastRole === m.role ? h("div", { class: "bot" }, m.text) : bot(m.text, m.role, tag);
      feed.append(el); lastRole = m.role; return;
    }
    lastRole = null;
    const kind = m.kind === "emergency_plan" ? "help_card" : m.kind;
    if (kind === "diagnosis_card") feed.append(diagnosisCard(m, latestIds.diagnosis_card === m.id));
    else if (kind === "help_card") feed.append(helpCard(m, latestIds.help_card === m.id));
    else if (kind === "next_card") feed.append(nextCard(m, latestIds.next_card === m.id));
    else if (kind === "case_closed") {
      feed.append(h("div", { class: "closed" }, h("b", {}, t("case_closed", { time: clock(m.created_at) })),
        t("case_closed_sub", { id: m.case_id || c.report?.case_id || "" }), h("br"), t("write_to_reopen")));
      if (i === closedIdx && c.report?.closed && !c.didAnswered) feed.append(didCard(c));
    } else if (kind === "case_reopened") feed.append(h("span", { class: "note" }, t("reopened")));
    else if (kind === "campaign_match") feed.append(bot(t("campaign_match", { count: m.report_count })));
    else if (kind === "dispute_received") feed.append(bot(t("dispute_received")));
    else if (kind === "action_recorded") { /* acknowledged once, below the chips */ }
    else if (m.text) feed.append(bot(m.text));
  });
  if (c.didThanks) feed.append(bot(t("did_thanks")));
  if (c.progress) feed.append(h("div", { class: "typing" }, h("span", { class: "dots" }, h("i"), h("i"), h("i")), t(`steps_${c.progress}`)));
  if (latest(c, "diagnosis") && c.report && !c.report.closed && !c.progress) {
    feed.append(h("div", { class: "closerow" }, h("span", { html: t("all_sorted") }),
      h("button", { type: "button", class: "pill sm out", onclick: () => closeSheet() }, t("close_case"))));
  }
  if (atBottom || c.scrollNext) { feed.scrollTop = feed.scrollHeight; c.scrollNext = false; }
}

function welcome() {
  return h("div", { class: "welcome" },
    bot([h("h1", {}, t("welcome_title")), t("welcome_text")]),
    h("div", { class: "sugg" },
      h("button", { type: "button", onclick: () => { state.channel = "other"; $("#file").setAttribute("capture", "environment"); $("#file").click(); } }, img("suggest-photo"), t("s_photo")),
      h("button", { type: "button", onclick: () => { state.channel = "sms"; hintText("paste_hint"); } }, img("suggest-paste"), t("s_paste")),
      h("button", { type: "button", onclick: () => { state.channel = "phone"; hintText("call_hint"); } }, img("phone"), t("s_call"))));
}
function hintText(key) { const ta = $("#text"); state.hinting = true; ta.placeholder = t(key); ta.focus(); }

function pinChip(isLatest, m, latestKey) {
  return h("span", { class: "pin" }, img("pin"), isLatest ? t(latestKey) : t("replaced", { time: clock(m.created_at) }));
}
function levelRow(m, cls = "lv") {
  const isNew = m.band === "new" || m.show_needle === false;
  return h("div", { class: cls }, !isNew && BAND_ICON[m.band] ? img(BAND_ICON[m.band]) : null, m.band_title || "");
}
function gaugeEl(m, width) {
  const risk = (m.band === "new" || m.show_needle === false) ? null : Math.max(0, Math.min(100, Number(m.risk_percent) || 0));
  return h("span", { html: gauge(risk, width) });
}
function diagnosisCard(m, isLatest) {
  if (!isLatest) {
    return h("div", { class: "card old" }, pinChip(false, m),
      h("div", { class: "dg" }, gaugeEl(m, 70), h("div", { class: "lv", style: "font-size:14px" }, BAND_ICON[m.band] && m.show_needle !== false ? img(BAND_ICON[m.band]) : null,
        (m.band_title || "") + (m.show_needle !== false && m.band !== "new" ? ` · ${m.risk_percent}%` : ""))));
  }
  return h("div", { class: "card" }, pinChip(true, m, "latest_diagnosis"),
    h("div", { class: "dg" }, gaugeEl(m, 110), h("div", {}, levelRow(m), h("h4", {}, m.headline || ""))),
    aiLine(m),
    h("button", { type: "button", class: "open", onclick: () => openPin(0) }, t("see_diagnosis"), h("span", {}, "›")));
}
function aiLine(m) {
  const ai = m.ai;
  if (!ai) return null;
  return h("div", { class: `ailine${ai.used ? "" : " off"}` }, img("reason-ai-checked"),
    ai.used ? t("ai_card_on", { pct: ai.risk_percent }) : t("ai_card_off"));
}
function aiBlock(m) {
  const ai = m.ai;
  if (!ai) return null;
  if (!ai.used) return h("div", { class: "aibox off" }, h("h3", {}, img("reason-ai-checked"), t("ai_title")), h("p", {}, t("ai_off")));
  const verdict = t(`ai_v_${ai.verdict === "scam" ? "scam" : ai.verdict === "legit" ? "legit" : "suspicious"}`);
  return h("div", { class: "aibox" },
    h("h3", {}, img("reason-ai-checked"), t("ai_title")),
    h("div", { class: "airow" }, h("span", { html: gauge(Math.max(0, Math.min(100, Number(ai.risk_percent) || 0)), 74) }),
      h("div", {}, h("b", {}, t("ai_said", { pct: ai.risk_percent, verdict })),
        ai.confidence != null ? h("small", {}, t("ai_sure", { pct: Math.round(ai.confidence * 100) })) : null)),
    ai.tactics?.length ? [h("p", { class: "ainote" }, t("ai_noticed")), h("ul", { class: "how" }, ai.tactics.map((x) => h("li", {}, img("tip-doc"), x)))] : null,
    ai.rationale ? h("p", { class: "ainote" }, `“${ai.rationale}”`) : null,
    h("p", { class: "airel" }, t(`rel_${ai.relation}`, { final: ai.final_percent })),
    h("p", { class: "ainote" }, t("ai_local")));
}
function helpCard(m, isLatest) {
  const short = m.short || m.plan?.steps?.[0] || "";
  return h("div", { class: `card${isLatest ? "" : " old"}` }, pinChip(isLatest, m, "latest_help"), h("p", {}, short),
    isLatest ? h("button", { type: "button", class: "open", onclick: () => openPin(1) }, t("open_help"), h("span", {}, "›")) : null);
}
function nextCard(m, isLatest) {
  const web = (m.links || []).find((l) => l.kind === "web" && l.url);
  return h("div", { class: `card${isLatest ? "" : " old"}` }, pinChip(isLatest, m, "latest_next"), h("p", {}, m.text || ""),
    isLatest && web ? h("a", { class: "pill", href: web.url, target: "_blank", rel: "noopener noreferrer" }, web.title) : null,
    isLatest && !web ? h("button", { type: "button", class: "open", onclick: () => openPin(2) }, t("pin_next"), h("span", {}, "›")) : null);
}
function didCard(c) {
  const chosen = new Set(c.report?.member_actions || []);
  const acts = ["ignored", "blocked_card", "called_bank", "reported_police", "paid", "nothing_yet"];
  const chips = acts.map((a) => h("button", { type: "button", class: `chip${chosen.has(a) ? " on" : ""}`, "aria-pressed": String(chosen.has(a)),
    onclick: (e) => { const on = e.currentTarget.classList.toggle("on"); e.currentTarget.setAttribute("aria-pressed", String(on)); } }, t(`act_${a}`)));
  const card = h("div", { class: "card did" }, h("h3", {}, t("did_title"), " ", h("span", {}, t("did_optional"))),
    h("div", { class: "chips" }, chips), h("p", {}, t("did_note")),
    h("button", { type: "button", class: "pill", onclick: async () => {
      const picked = acts.filter((a, i) => chips[i].classList.contains("on") && !chosen.has(a));
      c.didAnswered = true; c.didThanks = picked.length > 0; render();
      for (const a of picked) {
        try { await api(`/api/member/reports/${state.current}/feedback`, { method: "POST", body: { sealed: await sealForHub({ kind: "action", action: a }) } }); }
        catch (err) { showError(err); }
      }
    } }, t("send")),
    h("button", { type: "button", class: "pill out", onclick: () => { c.didAnswered = true; render(); } }, t("skip")));
  return card;
}

// ------------------------------------------------------------------ pins / pop-ups
function togglePin(i) { if (state.pin === i) closePop(); else openPin(i); }
function openPin(i) {
  state.pin = i;
  const c = state.cases.get(state.current);
  const m = c && latest(c, PINS[i].kind);
  if (m) state.seen[`${state.current}:${PINS[i].kind}`] = m.version || 1;
  render();
}
function closePop(rerender = true) {
  const was = state.pin;
  state.pin = -1;
  $("#pop").hidden = true; $("#dim").hidden = true;
  if (rerender && was >= 0) render();
}

function renderPop(c) {
  const pop = $("#pop");
  const kind = PINS[state.pin].kind;
  const body = kind === "diagnosis" ? diagnosisPop(c) : kind === "help" ? helpPop(c) : nextPop(c);
  const footer = h("div", { class: "popf", id: "popf" },
    h("span", { class: "pd" }, PINS.map((_, i) => h("i", { class: i === state.pin ? "on" : "" }))),
    h("span", { class: "grab2" }), h("span", { class: "hint" }, t("swipe_hint")));
  pop.replaceChildren(h("div", { class: "in" }, body), footer);
  pop.setAttribute("aria-label", t(PINS[state.pin].label));
  pop.hidden = false; $("#dim").hidden = false;
}

function verLine(m, firstText) {
  if (!m) return h("p", { class: "ver" }, firstText);
  const parts = [h("b", {}, `v${m.version || 1}`)];
  if (m.kind === "diagnosis_card" && m.previous) {
    const key = m.by === "expert" ? "updated_expert" : m.by === "learning" ? "updated_learning" : "updated";
    const prev = m.previous.show_needle === false || m.previous.band === "new" ? m.previous.band_title : `${m.previous.risk_percent}% ${m.previous.band_title}`;
    parts.push(`${t(key, { time: clock(m.created_at) })} · ${t("before", { what: prev })}`);
  } else if (m.kind === "diagnosis_card") parts.push(t("first_assessment", { time: clock(m.created_at) }));
  else if (m.reason) parts.push(m.reason);
  else parts.push(firstText);
  return h("p", { class: "ver" }, parts);
}

function diagnosisPop(c) {
  const m = latest(c, "diagnosis");
  if (!m) return [h("h2", {}, t("pin_diagnosis")), h("p", {}, t("welcome_text"))];
  const isNew = m.band === "new" || m.show_needle === false;
  const risky = m.band === "suspicious" || m.band === "very_likely_scam";
  const reasons = (m.reasons || []).map((r) => h("li", {}, img(REASON_ICON[r.key] || "tip-doc"), r.text));
  if (m.ai_used && !m.ai) reasons.push(h("li", {}, img("reason-ai-checked"), t("ai_checked")));
  const disputed = (c.report?.status === "disputed") || c.disputed;
  return [
    h("h2", {}, t("pin_diagnosis")), verLine(m),
    h("div", { class: "box gaugebox" }, gaugeEl(m, 150),
      h("div", { class: "lvl" }, h("span", {}, m.band_title || "", isNew ? h("small", {}, t("expert_checking")) : null),
        !isNew && BAND_ICON[m.band] ? img(BAND_ICON[m.band]) : null)),
    risky ? h("div", { class: "warn" }, img("warning-hand-stop"), h("div", {}, h("h4", {}, m.headline || ""), h("p", {}, m.action || m.band_explain || "")))
          : h("div", { class: "warn" }, h("div", {}, h("h4", {}, m.headline || ""), h("p", {}, m.band_explain || ""))),
    aiBlock(m),
    h("h3", { class: "st" }, t("how_reached")), h("ul", { class: "how" }, reasons),
    m.reliability != null ? h("p", { class: "ver" }, t("sure", { pct: Math.round(m.reliability * 100) })) : null,
    h("button", { type: "button", class: "textlink", disabled: disputed, onclick: async (e) => {
      e.currentTarget.disabled = true; c.disputed = true;
      try { await api(`/api/member/reports/${state.current}/feedback`, { method: "POST", body: { sealed: await sealForHub({ kind: "wrong_assessment" }) } }); }
      catch (err) { showError(err); }
    } }, disputed ? t("reported_wrong") : t("seems_wrong")),
  ];
}

function helpPop(c) {
  const m = latest(c, "help");
  const plan = m?.plan;
  const steps = plan?.steps?.length ? plan.steps : [t("gen_step1"), t("gen_step2"), t("gen_step3")];
  const contacts = (plan?.contacts || []).filter((x) => x.phone || x.url);
  return [
    h("h2", {}, t("pin_help")), verLine(m, t("help_general")),
    h("h3", { class: "st", style: "margin-top:6px" }, t("do_this_now")),
    h("ol", { class: "steps" }, steps.map((s) => h("li", {}, s))),
    contacts.length ? [h("h3", { class: "st" }, t("contacts")),
      contacts.map((x) => h("a", { class: "link", href: x.phone ? `tel:${x.phone}` : x.url, rel: "noopener noreferrer", target: x.phone ? null : "_blank" },
        img("phone"), h("div", {}, h("b", {}, x.label), h("small", {}, x.phone || x.url)), img("external", "go")))] : null,
    h("div", { class: "box helpbox" },
      h("button", { type: "button", class: "sos", "aria-label": t("sos_title"), onclick: sosSheet }, h("img", { src: ICON("sos-button-glyph"), alt: "" })),
      h("b", {}, t("sos_title")), h("small", {}, t("sos_sub"))),
  ];
}

function nextPop(c) {
  const m = latest(c, "next");
  const links = (m?.links || []).filter((l) => l.kind !== "tcs");
  const icon = { web: "link-website", app: "link-app", phone: "phone" };
  return [
    h("h2", {}, t("next_title")), verLine(m, t("next_official")),
    m?.text ? h("p", { style: "margin:0 0 4px;font-size:15px" }, m.text) : null,
    links.map((l) => h("a", { class: "link", href: l.url, target: l.kind === "web" ? "_blank" : null, rel: "noopener noreferrer" },
      img(icon[l.kind] || "link-website"), h("div", {}, h("b", {}, l.title), h("small", {}, l.subtitle || "")), img("external", "go"))),
    h("button", { type: "button", class: "link", onclick: () => contactSheet("call") }, img("phone"),
      h("div", {}, h("b", {}, t("call_tcs")), h("small", {}, t("call_tcs_sub"))), state.signedIn ? img("external", "go") : h("span", { class: "lk go", style: "width:auto" }, img("lock"), t("sign_in_badge"))),
    h("h3", { class: "st" }, t("good_to_know")),
    h("ul", { class: "how" }, h("li", {}, img("tip-doc"), t("tip_link")), h("li", {}, img("reason-time-pressure"), t("tip_pressure"))),
  ];
}

// swipe: up = close, sideways = previous / next pin (past the ends = close); tap on the dimmed chat closes too
function bindGestures() {
  const pop = $("#pop");
  let x0 = 0, y0 = 0, active = false;
  pop.addEventListener("pointerdown", (e) => { x0 = e.clientX; y0 = e.clientY; active = true; });
  pop.addEventListener("pointerup", (e) => {
    if (!active) return; active = false;
    const dx = e.clientX - x0, dy = e.clientY - y0;
    if (dy < -60 && Math.abs(dy) > Math.abs(dx)) closePop();
    else if (Math.abs(dx) > 70 && Math.abs(dx) > Math.abs(dy)) {
      const next = state.pin + (dx < 0 ? 1 : -1);
      if (next < 0 || next >= PINS.length) closePop(); else openPin(next);
    }
  });
  $("#dim").addEventListener("click", () => closePop());
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { if (!$("#sheet").hidden) hideSheet(); else if (!$("#menu").hidden) hideMenu(); else closePop(); }
    if (state.pin >= 0 && (e.key === "ArrowRight" || e.key === "ArrowLeft") && document.activeElement?.tagName !== "TEXTAREA") {
      const next = state.pin + (e.key === "ArrowRight" ? 1 : -1);
      if (next < 0 || next >= PINS.length) closePop(); else openPin(next);
    }
  });
}

// ------------------------------------------------------------------ sheets and menu
function showSheet(...children) {
  $("#sheet").replaceChildren(h("div", { class: "grab" }), ...children.flat(Infinity).filter((x) => x != null && x !== false));
  $("#sheet").hidden = false; $("#ov").hidden = false;
}
function hideSheet() { $("#sheet").hidden = true; if ($("#menu").hidden) $("#ov").hidden = true; }

function closeSheet() {
  showSheet(h("h2", {}, t("close_q")), h("p", {}, t("close_text")),
    h("button", { type: "button", class: "pill", onclick: async () => {
      hideSheet();
      try { await api(`/api/member/reports/${state.current}/feedback`, { method: "POST", body: { sealed: await sealForHub({ kind: "close" }) } }); }
      catch (err) { showError(err); }
    } }, t("close_yes")),
    h("button", { type: "button", class: "pill out", onclick: hideSheet }, t("close_no")));
}

function sosSheet() {
  const send = async (kind) => {
    hideSheet(); closePop();
    if (!state.current) return;
    const c = caseOf(state.current); c.progress = "thinking"; c.scrollNext = true; render();
    try { await api(`/api/member/reports/${state.current}/feedback`, { method: "POST", body: { sealed: await sealForHub({ kind }) } }); }
    catch (err) { c.progress = null; showError(err); }
  };
  showSheet(h("h2", {}, t("sos_sheet")), h("p", {}, t("sos_sheet_text")),
    h("button", { type: "button", class: "pill", disabled: !state.current, onclick: () => send("already_paid") }, t("sos_paid")),
    h("button", { type: "button", class: "pill", disabled: !state.current, onclick: () => send("gave_codes") }, t("sos_codes")),
    h("button", { type: "button", class: "pill out", onclick: hideSheet }, t("cancel")));
}

function signInSheet(titleKey, after) {
  showSheet(h("h2", {}, t(titleKey)), h("p", {}, t("signin_text")),
    h("button", { type: "button", class: "pill", onclick: async () => { state.signedIn = true; await kv("put", "signedIn", true); hideSheet(); renderMenu(); after?.(); } }, t("signin_btn")),
    h("button", { type: "button", class: "pill out", onclick: hideSheet }, t("not_now")),
    h("p", { class: "small", html: t("become_member") }), h("p", { class: "small" }, t("demo_note")));
}

function contactSheet(which) {
  if (!state.signedIn) { signInSheet(which === "call" ? "signin_sheet_call" : "signin_sheet_tech", () => contactSheet(which)); return; }
  const tcs = state.config.tcs_contact || {};
  const id = state.cases.get(state.current)?.report?.case_id || "—";
  if (which === "call") {
    showSheet(h("h2", {}, t("m_call")), h("p", {}, t("call_sheet_text", { id })),
      tcs.phone ? h("a", { class: "pill", href: `tel:${tcs.phone}` }, img("phone"), tcs.phone) : h("p", {}, t("call_missing")),
      h("button", { type: "button", class: "pill out", onclick: hideSheet }, t("close")));
  } else {
    const target = tcs.email ? `mailto:${tcs.email}` : tcs.url || "";
    showSheet(h("h2", {}, t("m_tech")), h("p", {}, t("tech_text", { id })),
      target ? h("a", { class: "pill", href: target, target: "_blank", rel: "noopener noreferrer" }, img("headset"), tcs.email || tcs.url) : h("p", {}, t("tech_missing")),
      h("button", { type: "button", class: "pill out", onclick: hideSheet }, t("close")));
  }
}

function renderMenu() {
  const c = state.current ? state.cases.get(state.current) : null;
  const lock = () => (state.signedIn ? null : h("span", { class: "lk" }, img("lock"), t("sign_in_badge")));
  const item = (icon, label, onclick, extra) => h("button", { type: "button", class: "mi", onclick }, img(icon), h("span", {}, t(label)), extra || null);
  $("#menu").replaceChildren(...[
    h("h2", {}, t("menu"), h("button", { type: "button", class: "iconbtn", "aria-label": t("close"), onclick: hideMenu }, img("close-x"))),
    state.signedIn
      ? h("button", { type: "button", class: "signin done", onclick: async () => { state.signedIn = false; await kv("del", "signedIn"); renderMenu(); } },
          h("b", {}, t("signed_in")), t("sign_out"))
      : h("button", { type: "button", class: "signin", onclick: () => signInSheet("signin_title") }, h("b", {}, t("signin_title")), t("signin_sub")),
    item("menu-new-case", "m_new", () => { hideMenu(); newCase(); }),
    item("archive", "m_cases", () => { if (!state.signedIn) { signInSheet("signin_sheet_cases", () => { hideMenu(); showCases(); }); return; } hideMenu(); showCases(); }, lock()),
    item("link-website", "m_lang", () => { const next = lang() === "en" ? "fr" : "en"; setLang(next); try { localStorage.setItem("lang", next); } catch { /* */ } applyStatic(); renderMenu(); render(); }, h("small", {}, t("m_lang_value"))),
    item("lock", "m_privacy", () => { hideMenu(); showPrivacy(); }),
    item("phone", "m_call", () => contactSheet("call"), lock()),
    item("headset", "m_tech", () => contactSheet("tech"), lock()),
    c?.report && !c.report.closed ? item("close-case", "m_close", () => { hideMenu(); closeSheet(); }) : null,
    h("div", { class: "caseid" }, t("case_number"), h("b", {}, c?.report?.case_id || t("no_case")), t("case_number_sub")),
  ].filter((x) => x != null));   // replaceChildren() would print a null child as the text "null"
}
function showMenu() { renderMenu(); $("#menu").hidden = false; $("#ov").hidden = false; }
function hideMenu() { $("#menu").hidden = true; if ($("#sheet").hidden) $("#ov").hidden = true; }

function newCase() { state.current = null; state.view = "chat"; state.pin = -1; state.channel = "other"; $("#pane").hidden = true; applyStatic(); render(); $("#text").focus(); }

async function showCases() {
  const pane = $("#pane");
  state.view = "pane"; closePop(false); render();
  pane.hidden = false;
  pane.replaceChildren(h("button", { type: "button", class: "back", onclick: backToChat }, t("back")), h("h2", {}, t("my_cases")), h("p", { class: "ver" }, t("signed_as")));
  try {
    const data = await api("/api/member/cases");
    const kindIcon = { sms: "case-sms", whatsapp: "case-sms", letter: "case-letter", email: "case-letter", phone: "phone" };
    pane.append(...[
      h("div", { class: "contrib" }, h("small", {}, t("warned_title")), h("div", { class: "n" }, String(data.warned_total || 0)), h("small", {}, t("warned_sub"))),
      data.cases.length ? data.cases.map((x) => h("button", { type: "button", class: "case", onclick: () => { state.current = x.report_id; backToChat(); } },
        img(kindIcon[x.channel] || "case-sms"),
        h("div", {}, h("b", {}, x.title || x.case_id), h("small", {}, `${new Date(x.created_at).toLocaleDateString(lang() === "fr" ? "fr-CH" : "en-GB")} · ${t(x.closed || x.status === "expert_reviewed" ? "st_closed" : x.status === "disputed" || x.status === "new" ? "st_expert" : "st_open")} · ${x.band_title || ""}`),
          h("small", {}, x.case_id)),
        h("div", { class: "eye" }, String(x.warned), h("small", {}, h("br"), t("warned")))))
        : h("p", {}, t("no_cases"))].flat());
  } catch (err) { pane.append(h("div", { class: "err" }, t("send_failed", { msg: err.message }))); }
}
async function showPrivacy() {
  const pane = $("#pane");
  state.view = "pane"; closePop(false); render();
  pane.hidden = false;
  const fp = (await sha256Hex(unb64(state.session.publicRawB64))).slice(0, 16);
  const days = state.config.retention_days ?? 30;
  pane.replaceChildren(h("button", { type: "button", class: "back", onclick: backToChat }, t("back")), h("h2", {}, t("privacy_title")),
    h("ul", { class: "how" }, h("li", {}, img("lock"), t("privacy_1")), h("li", {}, img("suggest-photo"), t("privacy_2", { days })), h("li", {}, img("reason-community"), t("privacy_3"))),
    h("h3", { class: "st" }, t("keys")),
    h("p", { class: "ver" }, `${t("key_server")}: `, h("span", { class: "mono" }, state.config.keys.hub.fingerprint)),
    h("p", { class: "ver" }, `${t("key_desk")}: `, h("span", { class: "mono" }, state.config.keys.desk.fingerprint)),
    h("p", { class: "ver" }, `${t("key_you")}: `, h("span", { class: "mono" }, fp)));
}
function backToChat() { state.view = "chat"; $("#pane").hidden = true; render(); }

function toast(ev) {
  const box = h("div", { class: "toast", role: "alert" }, h("b", {}, t("campaign_alert_title")),
    t("campaign_alert_text", { title: ev.title || "", count: ev.report_count || "" }),
    h("button", { type: "button", "aria-label": t("close"), onclick: () => box.remove() }, "×"));
  $("#toasts").append(box);
  setTimeout(() => box.remove(), 15000);
}
function showError(err) {
  const c = state.current ? caseOf(state.current) : null;
  if (c) { c.messages.push({ local: true, kind: "error", text: t("send_failed", { msg: err.message }) }); render(); }
  else alert(t("send_failed", { msg: err.message }));
}

// ------------------------------------------------------------------ composer
function renderComposer(c) {
  const closed = !!c?.report?.closed;
  const ta = $("#text");
  if (!ta.value && !state.hinting) ta.placeholder = t(closed ? "placeholder_closed" : "placeholder");
  $("#composer").hidden = state.view !== "chat";
}

async function submit(e) {
  e.preventDefault();
  const ta = $("#text");
  const text = ta.value.trim();
  if (!text && !state.image) { state.hinting = true; ta.placeholder = t("nothing"); return; }
  state.hinting = false;
  if (state.rec) { state.rec.stop(); state.rec = null; }
  const button = $("#sendBtn");
  button.disabled = true;
  const image = state.image;
  const consent = !!image && $("#consent").checked;
  const existing = state.current && state.cases.get(state.current)?.report ? state.current : null;
  try {
    if (existing && !image) {
      const c = caseOf(existing); c.progress = "thinking"; c.scrollNext = true; ta.value = ""; autosize(); render();
      await api(`/api/member/reports/${existing}/messages`, { method: "POST", body: { sealed: await sealForHub({ text }) } });
    } else {
      const payload = { text, link: "", channel: state.channel };
      if (image) payload.image = { ...image.meta, b64: b64(image.bytes) };
      const body = { analysis: await sealForHub(payload), consent };
      if (consent) {
        // independent envelope only the TCS expert desk can open; the hub stores it but cannot read it
        const copy = image.evidence || { bytes: image.bytes, meta: image.meta };
        body.evidence = b64(await seal(copy.bytes, [state.recipients.desk], copy.meta.codec));
      }
      const path = existing ? `/api/member/reports/${existing}/add` : "/api/member/reports";
      const result = await api(path, { method: "POST", body });
      const c = caseOf(result.report_id);
      c.pending.push({ thumb: image?.previewUrl || null });
      if (!c.progress) c.progress = image ? "reading_image" : "checking";
      c.scrollNext = true;
      // a member message may already have arrived before the POST returned
      const unmatched = c.messages.filter((m) => m.role === "member" && !c.thumbs.has(m.id)).pop();
      if (unmatched && image) { c.thumbs.set(unmatched.id, image.previewUrl); c.pending.shift(); }
      state.current = result.report_id;
      ta.value = ""; autosize(); clearImage(false); render();
    }
  } catch (err) {
    showError(err);
    if (err.status === 401) { await kv("del", "session"); await newSession(); connect(); }
  } finally { button.disabled = false; }
}

async function useFile(file) {
  if (!file || !file.type.startsWith("image/")) return;
  if (file.size > 40 * 1024 * 1024) { alert(t("too_big")); return; }
  clearImage();
  state.image = await prepareImage(file);
  if (state.image.bytes.length + (state.image.evidence?.bytes.length || 0) > state.config.max_upload_bytes) { clearImage(); alert(t("too_big")); return; }
  $("#attachImg").src = state.image.previewUrl;
  $("#consentText").textContent = t("consent", { days: state.config.retention_days ?? 30 });
  $("#consent").checked = false;
  $("#attach").hidden = false;
}
function clearImage(revoke = true) {
  if (state.image && revoke) URL.revokeObjectURL(state.image.previewUrl);
  state.image = null;
  $("#attach").hidden = true;
  $("#file").value = "";
  $("#file").removeAttribute("capture");
}
function autosize() { const ta = $("#text"); ta.style.height = "auto"; ta.style.height = Math.min(120, ta.scrollHeight) + "px"; }

async function setupMic() {
  const btn = $("#micBtn");
  const status = await onDeviceStatus(lang());
  btn.hidden = status === "unavailable";          // never offer cloud speech recognition
  btn.onclick = async () => {
    if (state.rec) { state.rec.stop(); return; }
    const ta = $("#text");
    const base = ta.value ? ta.value.trimEnd() + " " : "";
    btn.classList.add("rec");
    try {
      state.rec = await listen(lang(), {
        onText: (txt) => { ta.value = base + txt; autosize(); },
        onEnd: () => { btn.classList.remove("rec"); state.rec = null; },
        onError: (msg) => { btn.classList.remove("rec"); state.rec = null; if (msg !== "no-speech" && msg !== "aborted") showError(new Error(t("mic_error", { msg }))); },
      });
    } catch (err) { btn.classList.remove("rec"); state.rec = null; showError(err); }
  };
}

function applyStatic() {
  apply(document, { days: state.config?.retention_days ?? 30 });
  document.title = lang() === "fr" ? "Assistance digitale TCS · Contrôle d'arnaque" : "TCS Digital Assistance · Scam check";
}

// ------------------------------------------------------------------ boot
async function boot() {
  const saved = (() => { try { return localStorage.getItem("lang"); } catch { return null; } })();
  setLang(saved || "en");
  state.config = await api("/api/member/config");
  applyStatic();
  state.recipients.hub = await importRecipient(state.config.keys.hub.cn, state.config.keys.hub.raw);
  state.recipients.desk = await importRecipient(state.config.keys.desk.cn, state.config.keys.desk.raw);
  state.signedIn = !!(await kv("get", "signedIn"));
  await initSession();
  render();
  connect();
  bindGestures();
  setupMic();

  $("#composer").addEventListener("submit", submit);
  $("#text").addEventListener("input", autosize);
  $("#text").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#composer").requestSubmit(); } });
  $("#plusBtn").addEventListener("click", () => $("#file").click());
  $("#file").addEventListener("change", (e) => useFile(e.target.files[0]));
  $("#attachX").addEventListener("click", () => clearImage());
  $("#menuBtn").addEventListener("click", showMenu);
  $("#ov").addEventListener("click", () => { hideSheet(); hideMenu(); });
  document.addEventListener("paste", (e) => {
    const item = [...(e.clipboardData?.items || [])].find((i) => i.type.startsWith("image/"));
    if (item) { e.preventDefault(); useFile(item.getAsFile()); }
  });
  const app = $("#app");
  app.addEventListener("dragover", (e) => e.preventDefault());
  app.addEventListener("drop", (e) => { e.preventDefault(); useFile(e.dataTransfer.files[0]); });
  window.addEventListener("resize", () => render());
  window.__tcs = { state }; // handy in the browser console during the demo
}

boot().catch((err) => {
  document.body.insertAdjacentHTML("beforeend", `<p class="err" style="margin:16px">Could not start: ${String(err.message).replace(/[<>&]/g, "")}</p>`);
});

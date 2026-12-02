// "Risk level" gauge: 0-30 / 30-70 / 70-100. Never labelled "safe".
// For "Can't judge yet" (band "new") there is NO needle and NO number: the arc is greyed out.
const NS = "http://www.w3.org/2000/svg";
const BANDS = [
  { from: 0, to: 30, color: "#2e7d4f" },
  { from: 30, to: 70, color: "#e39a00" },
  { from: 70, to: 100, color: "#c62828" },
];
const CX = 100, CY = 100, R = 80;

function point(pct, r = R) {
  const angle = Math.PI * (1 - pct / 100);
  return [CX + r * Math.cos(angle), CY - r * Math.sin(angle)];
}
function arc(from, to, r = R) {
  const [x1, y1] = point(from, r), [x2, y2] = point(to, r);
  return `M ${x1.toFixed(2)} ${y1.toFixed(2)} A ${r} ${r} 0 0 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`;
}
function el(name, attrs, parent) {
  const node = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (parent) parent.appendChild(node);
  return node;
}

export function renderMeter(container, assessment, labels) {
  container.replaceChildren();
  const svg = el("svg", { viewBox: "-14 0 228 130", role: "img" }, container);
  const noNeedle = !assessment.show_needle || assessment.band === "new";
  svg.setAttribute("aria-label", noNeedle ? labels.noNeedle : `${labels.risk}: ${assessment.risk_percent}% – ${assessment.band_title}`);
  for (const band of BANDS) {
    el("path", { d: arc(band.from + 0.6, band.to - 0.6), stroke: noNeedle ? "#d5d8de" : band.color, "stroke-width": 18,
                 fill: "none", "stroke-linecap": "butt", opacity: noNeedle ? 1 : 0.9 }, svg);
  }
  for (const tick of [0, 30, 70, 100]) {
    const [x, y] = point(tick, R + 16);
    const text = el("text", { x: x.toFixed(1), y: (y + 4).toFixed(1), "text-anchor": "middle", "font-size": 9, fill: "#6b7280" }, svg);
    text.textContent = String(tick);
  }
  if (noNeedle) {
    const q = el("text", { x: CX, y: CY - 10, "text-anchor": "middle", "font-size": 34, "font-weight": 700, fill: "#7b8190" }, svg);
    q.textContent = "?";
    const s = el("text", { x: CX, y: CY + 16, "text-anchor": "middle", "font-size": 10, fill: "#4a505c" }, svg);
    s.textContent = labels.noNeedle;
    return;
  }
  const pct = Math.max(0, Math.min(100, assessment.risk_percent));
  const needle = el("g", { class: "needle" }, svg);
  const [nx, ny] = point(0, R - 14);
  el("line", { x1: CX, y1: CY, x2: nx.toFixed(2), y2: ny.toFixed(2), stroke: "#16181d", "stroke-width": 4, "stroke-linecap": "round" }, needle);
  el("circle", { cx: CX, cy: CY, r: 7, fill: "#16181d" }, svg);
  const value = el("text", { x: CX, y: CY + 26, "text-anchor": "middle", "font-size": 20, "font-weight": 700, fill: "#16181d" }, svg);
  value.textContent = `${pct}%`;
  const target = pct * 1.8; // degrees from the left end
  const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  if (reduce) { needle.setAttribute("transform", `rotate(${target} ${CX} ${CY})`); return; }
  const start = performance.now();
  const from = Number(container.dataset.lastAngle || 0);
  const step = (now) => {
    const k = Math.min(1, (now - start) / 900);
    const eased = 1 - Math.pow(1 - k, 3);
    needle.setAttribute("transform", `rotate(${(from + (target - from) * eased).toFixed(2)} ${CX} ${CY})`);
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
  container.dataset.lastAngle = String(target);
}

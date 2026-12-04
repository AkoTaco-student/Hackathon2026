/* TCS Scam Meter – reference drawing code (framework-free).
   gauge(risk, width)  -> SVG string. risk = 0..100, or null for "Can't judge yet".
   pictogram()         -> SVG <g> content of the black line meter used on the splash and app icon (viewBox 0 0 100 100).
   Geometry: 270° arc, opening at the bottom. 0 % at bottom-left (225°), 100 % at bottom-right (-45°). */
const RISK_COLORS = ['#BFC3C9', '#FFEB00', '#DA291C'];      // 0–30 grey · 30–70 yellow · 70–100 Swiss red
const BANDS = [[0, 30], [30, 70], [70, 100]];
const NEW_COLOR = '#D3D5D9';                                   // "Can't judge yet": whole arc light grey, no needle

const point = (p, r, c = 100) => { const a = (225 - 2.7 * p) * Math.PI / 180; return [c + r * Math.cos(a), c - r * Math.sin(a)]; };
const arc = (p1, p2, r, c = 100) => {
  const [x1, y1] = point(p1, r, c), [x2, y2] = point(p2, r, c);
  return `M${x1.toFixed(1)} ${y1.toFixed(1)} A${r} ${r} 0 ${(p2 - p1) * 2.7 > 180 ? 1 : 0} 1 ${x2.toFixed(1)} ${y2.toFixed(1)}`;
};

export function bandOf(risk) { return risk == null ? 'new' : risk < 30 ? 'no_indications' : risk < 70 ? 'suspicious' : 'very_likely'; }

export function gauge(risk, width = 196) {
  const isNew = risk == null;
  let s = `<svg viewBox="0 0 200 166" width="${width}" role="img" aria-label="${isNew ? "Risk level: can't judge yet" : 'Risk level ' + risk + '%'}">`;
  // 1. three segments, 16 wide, small gaps (0.8 % each side)
  BANDS.forEach((b, i) => s += `<path d="${arc(b[0] + .8, b[1] - .8, 82)}" fill="none" stroke="${isNew ? NEW_COLOR : RISK_COLORS[i]}" stroke-width="16"/>`);
  // 2. inner ticks every 5 %, longer every 10 %
  for (let q = 0; q <= 100; q += 5) {
    const major = q % 10 === 0, [x1, y1] = point(q, 68), [x2, y2] = point(q, major ? 58 : 63);
    s += `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="#1A1A1A" stroke-width="${major ? 2.2 : 1.2}" stroke-linecap="round"/>`;
  }
  if (isNew) return s + `<text x="100" y="114" text-anchor="middle" font-size="40" font-weight="700" font-family="Roboto Slab,serif" fill="#1A1A1A">?</text></svg>`;
  // 3. needle: thin, square tip, stops before the ticks (r 54); round hub r 8; % under the hub, small
  const [x, y] = point(risk, 54);
  s += `<line x1="100" y1="100" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="#1A1A1A" stroke-width="3.5" stroke-linecap="square"/>`;
  s += `<circle cx="100" cy="100" r="8" fill="#1A1A1A"/>`;
  s += `<text x="100" y="132" text-anchor="middle" font-size="17" font-weight="700" font-family="Roboto Slab,serif" fill="#1A1A1A">${risk}%</text>`;
  return s + '</svg>';
}

export function pictogram() { // black line meter for splash + app icon, viewBox 0 0 100 100
  let s = '';
  BANDS.forEach(b => s += `<path d="${arc(b[0] + 2.4, b[1] - 2.4, 40, 50)}" fill="none" stroke="#000" stroke-width="6"/>`);
  for (let q = 0; q <= 100; q += 10) { const [x, y] = point(q, 28, 50); s += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${q % 50 === 0 ? 2.3 : 1.6}" fill="#000"/>`; }
  const [x, y] = point(62, 20, 50);
  return s + `<line x1="50" y1="50" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="#000" stroke-width="2.4" stroke-linecap="square"/><circle cx="50" cy="50" r="5" fill="#000"/>`;
}

/* Top wave bar background. W = bar width, cx = centre x of the active pin (or null when none is open).
   Flat bar 52 px high; the hump under the active pin is 48 px wide and goes down to 64 px. */
export function waveBarPath(W, cx) {
  if (cx == null) return `M0 0 H${W} V52 H0 Z`;
  return `M0 0 H${W} V52 H${cx + 24} C${cx + 16} 52 ${cx + 13} 64 ${cx} 64 C${cx - 13} 64 ${cx - 16} 52 ${cx - 24} 52 H0 Z`;
}

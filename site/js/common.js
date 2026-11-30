// Shared helpers: header/footer, theme, SVG building, scales, tooltip, courts.

export const PAGES = [
  { key: "elam", href: "elam.html", title: "Elam Ending", year: "2020" },
  { key: "winprob", href: "win-probability.html", title: "Win Probability", year: "2020" },
  { key: "shotcharts", href: "shot-charts.html", title: "Shot Profiles", year: "2019" },
  { key: "lastpass", href: "last-pass.html", title: "The Last Pass", year: "2020" },
  { key: "shotmodel", href: "shot-model.html", title: "Shot Model", year: "2020" },
];

const BALL_ICON = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
<circle cx="12" cy="12" r="9.5" fill="var(--accent)" stroke="var(--accent)"/>
<path d="M2.5 12h19M12 2.5v19M5.2 5.4c3 2.6 3 10.6 0 13.2M18.8 5.4c-3 2.6-3 10.6 0 13.2" stroke="var(--bg)" stroke-width="1.3"/></svg>`;

export function chrome(current) {
  const head = document.querySelector("header.site-head");
  if (head) {
    head.innerHTML = `<div class="wrap">
      <a class="logo" href="index.html">${BALL_ICON}<span>nba-projects</span></a>
      <nav class="nav" aria-label="Projects">${PAGES.map(
        (p) => `<a href="${p.href}"${p.key === current ? ' aria-current="page"' : ""}>${p.title}</a>`
      ).join("")}</nav>
      <button class="theme-btn" type="button" aria-label="Toggle dark mode" title="Toggle dark mode">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>
      </button></div>`;
    head.querySelector(".theme-btn").addEventListener("click", toggleTheme);
  }
  const foot = document.querySelector("footer.site-foot");
  if (foot) {
    foot.innerHTML = `<div class="wrap">
      <span>Avyay Varadarajan · projects from 2019–2020, rebuilt in 2026</span>
      <span><a href="https://github.com/avyayv/nba-projects">Code</a> · <a href="https://github.com/avyayv/nba-data">Data</a> · <a href="https://nba.avyayv.com">AvPM (the current project)</a></span></div>`;
  }
  const i = PAGES.findIndex((p) => p.key === current);
  const pager = document.querySelector(".pager");
  if (pager && i >= 0) {
    const prev = PAGES[i - 1], next = PAGES[i + 1];
    pager.innerHTML =
      (prev ? `<a href="${prev.href}"><span>← Previous</span>${prev.title}</a>` : `<a href="index.html"><span>← Back</span>All projects</a>`) +
      (next ? `<a class="next" href="${next.href}"><span>Next →</span>${next.title}</a>` : `<a class="next" href="index.html"><span>Back to →</span>All projects</a>`);
  }
}

function toggleTheme() {
  const root = document.documentElement;
  const dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = dark ? "light" : "dark";
  try { localStorage.setItem("theme", root.dataset.theme); } catch {}
  window.dispatchEvent(new Event("themechange"));
}
try {
  const t = localStorage.getItem("theme");
  if (t) document.documentElement.dataset.theme = t;
} catch {}
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => window.dispatchEvent(new Event("themechange")));

export const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

const cache = new Map();
export function load(name) {
  if (!cache.has(name)) cache.set(name, fetch(`data/${name}.json`).then((r) => r.json()));
  return cache.get(name);
}

// ---- DOM / SVG -------------------------------------------------------------------------
const NS = "http://www.w3.org/2000/svg";
export function s(tag, attrs = {}, parent) {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null) n.setAttribute(k, v);
  if (parent) parent.appendChild(n);
  return n;
}
export function svgRoot(container, w, h, label) {
  container.innerHTML = "";
  const root = s("svg", { viewBox: `0 0 ${w} ${h}`, role: "img", "aria-label": label || "" }, container);
  return root;
}
export function h(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) n.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k !== null && k !== undefined) n.append(k.nodeType ? k : document.createTextNode(k));
  return n;
}

// ---- scales / format --------------------------------------------------------------------
export function linear([d0, d1], [r0, r1]) {
  const f = (x) => r0 + ((x - d0) / (d1 - d0)) * (r1 - r0);
  f.invert = (y) => d0 + ((y - r0) / (r1 - r0)) * (d1 - d0);
  f.domain = [d0, d1];
  return f;
}
export function ticks(a, b, n = 5) {
  const step0 = Math.abs(b - a) / n;
  const mag = 10 ** Math.floor(Math.log10(step0));
  const err = step0 / mag;
  const step = (err >= 7.5 ? 10 : err >= 3.5 ? 5 : err >= 1.5 ? 2 : 1) * mag;
  const out = [];
  const lo = Math.ceil(Math.min(a, b) / step) * step;
  for (let v = lo; v <= Math.max(a, b) + step * 1e-9; v += step) out.push(+v.toFixed(10));
  return out;
}
export const pct = (x, d = 0) => (x == null ? "–" : `${(x * 100).toFixed(d)}%`);
export const fixed = (x, d = 1) => (x == null ? "–" : x.toFixed(d));
export const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
export const clock = (secLeft) => {
  if (secLeft < 0) {
    const ot = Math.floor(-secLeft / 300) + 1;
    const left = 300 - (-secLeft % 300);
    return `OT${ot > 1 ? ot : ""} ${Math.floor(left / 60)}:${String(Math.round(left % 60)).padStart(2, "0")}`;
  }
  const q = Math.min(4, Math.floor((2880 - secLeft) / 720) + 1);
  const left = secLeft - (4 - q) * 720;
  return `Q${q} ${Math.floor(left / 60)}:${String(Math.round(left % 60)).padStart(2, "0")}`;
};

// Interpolate between CSS hex colours.
function hex(c) {
  c = c.replace("#", "");
  if (c.length === 3) c = [...c].map((x) => x + x).join("");
  return [0, 2, 4].map((i) => parseInt(c.slice(i, i + 2), 16));
}
export function mix(a, b, t) {
  const A = hex(a), B = hex(b);
  return `rgb(${A.map((v, i) => Math.round(v + (B[i] - v) * t)).join(",")})`;
}
export function ramp(stops) {
  return (t) => {
    t = clamp(t, 0, 1) * (stops.length - 1);
    const i = Math.min(stops.length - 2, Math.floor(t));
    return mix(stops[i], stops[i + 1], t - i);
  };
}
export const heatRamp = () => ramp(["--heat-0", "--heat-1", "--heat-2", "--heat-3", "--heat-4"].map(cssVar));
export const divRamp = () => {
  const r = ramp([cssVar("--div-b"), cssVar("--div-mid"), cssVar("--div-a")]);
  return (p) => r(p); // 0 = away (red), 0.5 = even, 1 = home (blue)
};

// ---- axes -----------------------------------------------------------------------------
export function axisLeft(g, y, x0, x1, opts = {}) {
  const tk = opts.ticks || ticks(...y.domain, opts.n || 5);
  for (const t of tk) {
    const yy = y(t);
    s("line", { x1: x0, x2: x1, y1: yy, y2: yy, class: "gridline", stroke: "var(--line)", "stroke-width": 1 }, g);
    const tx = s("text", { x: x0 - 8, y: yy + 4, "text-anchor": "end" }, g);
    tx.textContent = opts.fmt ? opts.fmt(t) : t;
  }
}
export function axisBottom(g, x, y0, opts = {}) {
  const tk = opts.ticks || ticks(...x.domain, opts.n || 6);
  s("line", { x1: x.range0 ?? x(x.domain[0]), x2: x(x.domain[1]), y1: y0, y2: y0, stroke: "var(--line-2)" }, g);
  for (const t of tk) {
    const xx = x(t);
    s("line", { x1: xx, x2: xx, y1: y0, y2: y0 + 4, stroke: "var(--line-2)" }, g);
    const tx = s("text", { x: xx, y: y0 + 17, "text-anchor": "middle" }, g);
    tx.textContent = opts.fmt ? opts.fmt(t) : t;
  }
}

// ---- tooltip --------------------------------------------------------------------------
let tipEl;
export function tip(html, ev) {
  if (!tipEl) tipEl = document.body.appendChild(h("div", { class: "tip", role: "status" }));
  if (html == null) { tipEl.classList.remove("on"); return; }
  tipEl.innerHTML = html;
  tipEl.classList.add("on");
  const pad = 14, r = tipEl.getBoundingClientRect();
  let x = ev.clientX + pad, y = ev.clientY + pad;
  if (x + r.width > innerWidth - 8) x = ev.clientX - r.width - pad;
  if (y + r.height > innerHeight - 8) y = ev.clientY - r.height - pad;
  tipEl.style.left = `${Math.max(8, x)}px`;
  tipEl.style.top = `${Math.max(8, y)}px`;
}
export const hideTip = () => tip(null);

// Map a pointer event to SVG user coordinates.
export function svgPoint(svg, ev) {
  const p = svg.createSVGPoint();
  p.x = ev.clientX; p.y = ev.clientY;
  return p.matrixTransform(svg.getScreenCTM().inverse());
}

// ---- courts (feet) ----------------------------------------------------------------------
// Half court, baseline at the top: x across (0-50), y from the baseline (0-47); hoop at (25, 5.25).
export function halfCourt(g, { floor = true } = {}) {
  if (g.ownerSVGElement) g.ownerSVGElement.style.overflow = "hidden";
  if (floor) s("rect", { x: 0, y: 0, width: 50, height: 47, class: "court-floor" }, g);
  const L = (attrs) => s(attrs.d ? "path" : attrs.r ? "circle" : attrs.x2 !== undefined ? "line" : "rect", { class: "court-line", ...attrs }, g);
  L({ x: 0, y: 0, width: 50, height: 47 });
  L({ x: 17, y: 0, width: 16, height: 19 });
  L({ x: 19, y: 0, width: 12, height: 19 });
  L({ d: "M19 19 A6 6 0 0 0 31 19" });
  L({ d: "M19 19 A6 6 0 0 1 31 19", "stroke-dasharray": "0.6 0.6" });
  L({ d: "M21 5.25 A4 4 0 0 0 29 5.25" });
  L({ x1: 22, x2: 28, y1: 4, y2: 4 });
  L({ cx: 25, cy: 5.25, r: 0.75 });
  // three-point line: corners at x = 3 and 47 to where they meet the 23.75 ft arc
  const yc = 5.25 + Math.sqrt(23.75 ** 2 - 22 ** 2);
  L({ d: `M3 0 L3 ${yc} A23.75 23.75 0 0 0 47 ${yc} L47 0` });
  L({ d: "M19 47 A6 6 0 0 1 31 47" });
  return g;
}
// Full court: x along the length (0-94), y across (0-50); hoops at x = 5.25 and 88.75.
export function fullCourt(g) {
  if (g.ownerSVGElement) g.ownerSVGElement.style.overflow = "hidden";
  s("rect", { x: 0, y: 0, width: 94, height: 50, class: "court-floor" }, g);
  const L = (attrs) => s(attrs.d ? "path" : attrs.r ? "circle" : attrs.x2 !== undefined ? "line" : "rect", { class: "court-line", ...attrs }, g);
  L({ x: 0, y: 0, width: 94, height: 50 });
  L({ x1: 47, x2: 47, y1: 0, y2: 50 });
  L({ cx: 47, cy: 25, r: 6 });
  L({ cx: 47, cy: 25, r: 2 });
  const xc = Math.sqrt(23.75 ** 2 - 22 ** 2);
  for (const [hx, dir] of [[5.25, 1], [88.75, -1]]) {
    const base = dir > 0 ? 0 : 94;
    L({ x: dir > 0 ? 0 : 75, y: 17, width: 19, height: 16 });
    L({ cx: base + dir * 19, cy: 25, r: 6 });
    L({ cx: hx, cy: 25, r: 0.75 });
    L({ x1: base + dir * 4, x2: base + dir * 4, y1: 22, y2: 28 });
    L({ d: `M${hx} 21 A4 4 0 0 ${dir > 0 ? 1 : 0} ${hx} 29` });
    L({ d: `M${base} 3 L${hx + dir * xc} 3 A23.75 23.75 0 0 ${dir > 0 ? 1 : 0} ${hx + dir * xc} 47 L${base} 47` });
  }
  return g;
}

export function onTheme(fn) {
  window.addEventListener("themechange", fn);
}

export function debounce(fn, ms = 60) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}

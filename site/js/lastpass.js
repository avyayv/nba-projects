import { chrome, load, s, svgRoot, h, pct, onTheme, tip, hideTip, halfCourt, heatRamp, svgPoint } from "./common.js";

chrome("lastpass");
const $ = (id) => document.getElementById(id);
const POS = ["guards", "forwards", "centers"];

// Pointy-top hex bins in feet. Court frame: u across (0-50), v from baseline (0-47).
const SIZE = 1.25;
function hexKey(u, v) {
  const q = ((Math.sqrt(3) / 3) * u - v / 3) / SIZE, r = ((2 / 3) * v) / SIZE;
  let x = q, z = r, y = -x - z;
  let rx = Math.round(x), ry = Math.round(y), rz = Math.round(z);
  const dx = Math.abs(rx - x), dy = Math.abs(ry - y), dz = Math.abs(rz - z);
  if (dx > dy && dx > dz) rx = -ry - rz; else if (dy <= dz) rz = -rx - ry;
  return [rx, rz];
}
function hexCenter(q, r) { return [SIZE * Math.sqrt(3) * (q + r / 2), SIZE * 1.5 * r]; }
function hexPath(size) {
  const p = [];
  for (let k = 0; k < 6; k++) { const a = (Math.PI / 180) * (60 * k - 30); p.push(`${(size * Math.cos(a)).toFixed(3)},${(size * Math.sin(a)).toFixed(3)}`); }
  return `M${p.join("L")}Z`;
}

load("lastpass").then((d) => {
  const r = d.rows, n = r.px.length;
  const f = { zone: -1, made: -1, pos: -1, team: -1, passer: -1, show: "pass", ast: -1, touch: -1 };
  const TOUCH = [[0, 1], [1, 2], [2, 99]];

  d.zones.forEach((z, i) => $("f-zone").append(h("option", { value: i }, z.label)));
  d.teams.forEach((t, i) => t && $("f-team").append(h("option", { value: i }, t)));
  const byCount = new Map();
  for (let i = 0; i < n; i++) byCount.set(r.passer[i], (byCount.get(r.passer[i]) || 0) + 1);
  const passers = [...byCount.entries()].filter(([, c]) => c >= 40).sort((a, b) => d.passers[a[0]].localeCompare(d.passers[b[0]]));
  passers.forEach(([p, c]) => $("f-passer").append(h("option", { value: p }, `${d.passers[p]} (${c})`)));

  const seg = (id, key, num = true) => {
    for (const b of $(id).children) b.addEventListener("click", () => {
      f[key] = num ? +b.dataset.v : b.dataset.v;
      [...$(id).children].forEach((c) => c.setAttribute("aria-pressed", c === b));
      draw();
    });
  };
  seg("f-made", "made"); seg("f-pos", "pos"); seg("f-show", "show", false); seg("f-ast", "ast"); seg("f-touch", "touch");
  for (const [id, key] of [["f-zone", "zone"], ["f-team", "team"], ["f-passer", "passer"]]) $(id).addEventListener("change", (e) => { f[key] = +e.target.value; draw(); });

  const match = (i, ff = f) =>
    (ff.zone < 0 || r.zone[i] === ff.zone) && (ff.made < 0 || r.made[i] === ff.made) && (ff.pos < 0 || r.pos[i] === ff.pos) &&
    (ff.team < 0 || r.team[i] === ff.team) && (ff.passer < 0 || r.passer[i] === ff.passer) &&
    (ff.ast < 0 || (r.made[i] === 1 && r.ast[i] === ff.ast)) &&
    (ff.touch < 0 || (r.touch[i] >= TOUCH[ff.touch][0] && r.touch[i] < TOUCH[ff.touch][1]));

  function bins(idx, layer) {
    const m = new Map();
    for (const i of idx) {
      const u = layer === "pass" ? r.py[i] : r.sy[i], v = layer === "pass" ? r.px[i] : r.sx[i];
      if (v < 0 || v > 47 || u < 0 || u > 50) continue;
      const [q, rr] = hexKey(u, v);
      const k = `${q},${rr}`;
      const b = m.get(k) || { q, r: rr, n: 0, made: 0 };
      b.n++; b.made += r.made[i];
      m.set(k, b);
    }
    return [...m.values()];
  }

  function court(el, idx, layer, { label, interactive = true, small = false } = {}) {
    const svg = svgRoot(el, 100, 100, label);
    svg.setAttribute("viewBox", small ? "-1 -1 52 40" : "-1 -1 52 49");
    halfCourt(s("g", {}, svg));
    const bs = bins(idx, layer);
    const max = Math.max(1, ...bs.map((b) => b.n));
    const heat = heatRamp();
    const g = s("g", {}, svg);
    for (const b of bs) {
      const [u, v] = hexCenter(b.q, b.r);
      const k = b.n / max;
      if (k < 0.04 && max > 20) continue;
      const hex = s("path", { d: hexPath(SIZE * (0.35 + 0.63 * Math.sqrt(k))), transform: `translate(${u.toFixed(2)} ${v.toFixed(2)})`, fill: heat(0.1 + 0.9 * k) }, g);
      if (interactive) {
        hex.addEventListener("pointermove", (ev) => tip(`<b>${b.n.toLocaleString()}</b> ${layer === "pass" ? "passes from here" : "shots from here"}<br>${pct(b.made / b.n)} of those shots went in`, ev));
        hex.addEventListener("pointerleave", hideTip);
      }
    }
    return { svg, max };
  }

  function draw() {
    const idx = [];
    for (let i = 0; i < n; i++) if (match(i)) idx.push(i);
    const { max } = court($("map"), idx, f.show, { label: "Last-pass map" });
    const made = idx.reduce((a, i) => a + r.made[i], 0);
    const touches = idx.map((i) => r.touch[i]).sort((a, b) => a - b);
    const med = touches.length ? touches[Math.floor(touches.length / 2)] : null;
    $("lp-stats").innerHTML = [
      ["Passes", idx.length.toLocaleString()],
      ["Shots made", idx.length ? pct(made / idx.length) : "–"],
      ["Median touch", med == null ? "–" : `${med.toFixed(1)}<small> s</small>`],
    ].map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="v">${v}</div></div>`).join("");
    const parts = [];
    if (f.passer >= 0) parts.push(`passes by ${d.passers[f.passer]}`);
    else if (f.pos >= 0) parts.push(`passes by ${POS[f.pos]}`);
    if (f.team >= 0) parts.push(d.teams[f.team]);
    if (f.zone >= 0) parts.push(`before ${d.zones[f.zone].label.toLowerCase()}s`);
    if (f.made >= 0) parts.push(f.made ? "that went in" : "that missed");
    if (f.ast >= 0) parts.push(f.ast ? "official assists" : "makes with no assist credited");
    if (f.touch >= 0) parts.push(["caught and shot within 1 s", "held 1–2 s", "held 2 s or more"][f.touch]);
    $("map-title").textContent = f.show === "pass" ? "Where the pass came from" : "Where the shot was";
    $("map-sub").textContent = parts.length ? parts.join(" · ") : `Every last pass, 2015-16 (${d.games} tracked games). Backcourt passes (${pct(d.backcourt)}) are off the map.`;
    const heat = heatRamp();
    $("map-legend").innerHTML = `<span>Fewer</span>` + [0.12, 0.35, 0.6, 0.85, 1].map((v) => `<span><i class="sq" style="background:${heat(v)}"></i></span>`).join("") + `<span>More (densest hex: ${max})</span>`;
  }

  function multiples() {
    const box = $("multiples");
    box.innerHTML = "";
    d.zones.forEach((z, zi) => {
      const el = h("div", { class: "chart" });
      box.append(h("div", { class: "panel panel-tight" }, h("h3", { style: "font-size:14px" }, z.label), el));
      const idx = [];
      for (let i = 0; i < n; i++) if (r.zone[i] === zi) idx.push(i);
      court(el, idx, "pass", { label: `${z.label} passes`, small: true, interactive: true });
    });
  }

  $("lp-check").innerHTML = [
    ["Passes found", `<span class="then-now"><span class="then">${d.old_n.toLocaleString()}</span>${n.toLocaleString()}</span>`, "2020 pipeline → rewrite"],
    ["Matches official assister", pct(d.assist_match), "when an assist was credited"],
  ].map(([k, v, dd]) => `<div class="stat"><div class="k">${k}</div><div class="v">${v}</div><div class="d">${dd}</div></div>`).join("");
  $("match-inline").textContent = pct(d.assist_match);
  $("mult-text").textContent = `Passer locations for each kind of shot (all teams, all results). Make rates: ` +
    d.zones.map((z) => `${z.label.toLowerCase()} ${pct(d.zone_rates[z.key])}`).join(", ") + ".";
  const all = () => { draw(); multiples(); };
  all();
  onTheme(all);
});

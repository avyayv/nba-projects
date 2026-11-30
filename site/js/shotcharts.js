import { chrome, load, s, svgRoot, h, linear, pct, onTheme, tip, hideTip, halfCourt, heatRamp, svgPoint, ticks } from "./common.js";

chrome("shotcharts");
const $ = (id) => document.getElementById(id);
const COLORS = ["--s1", "--s2", "--s3", "--s4", "--s5"].map((v) => `var(${v})`);
const ERA_LABEL = { "1999-02": "1999–2002", "2008-11": "2008–11", "2016-19": "2016–19" };

load("shotcharts").then((d) => {
  let era = d.fit_era;

  function legend(el) {
    el.innerHTML = d.clusters.map((c, i) => `<span><i class="sq" style="background:${COLORS[i]}"></i>${c.name}</span>`).join("");
  }

  function drawEras() {
    legend($("era-legend"));
    const W = 960, rowH = 44, m = { l: 96, r: 16, t: 6, b: 10 };
    const H = m.t + d.eras.length * (rowH + 14) + m.b;
    const svg = svgRoot($("eras"), W, H, "Archetype share by era");
    const x = linear([0, 1], [m.l, W - m.r]);
    d.eras.forEach((e, r) => {
      const y0 = m.t + r * (rowH + 14);
      s("text", { x: m.l - 12, y: y0 + rowH / 2 + 4, "text-anchor": "end", class: "lbl-strong" }, svg).textContent = ERA_LABEL[e];
      let acc = 0;
      d.era_share[e].forEach((v, c) => {
        const x0 = x(acc), x1 = x(acc + v);
        const rect = s("rect", { x: x0 + 1, y: y0, width: Math.max(0, x1 - x0 - 2), height: rowH, rx: 4, fill: COLORS[c] }, svg);
        if (x1 - x0 > 44) {
          const t = s("text", { x: (x0 + x1) / 2, y: y0 + rowH / 2 + 4, "text-anchor": "middle", style: "font: 600 12px var(--mono); fill: #fff; pointer-events:none" }, svg);
          t.textContent = pct(v);
        }
        const n = Math.round(v * d.counts[e]);
        rect.addEventListener("pointermove", (ev) => tip(`<b>${d.clusters[c].name}</b>, ${ERA_LABEL[e]}<br>${pct(v, 1)} of players (${n} of ${d.counts[e]})`, ev));
        rect.addEventListener("pointerleave", hideTip);
        acc += v;
      });
    });
  }

  function hexPath(size) {
    const pts = [];
    for (let k = 0; k < 6; k++) { const a = (Math.PI / 180) * (60 * k - 30); pts.push(`${(size * Math.cos(a)).toFixed(3)},${(size * Math.sin(a)).toFixed(3)}`); }
    return `M${pts.join("L")}Z`;
  }

  function drawClusters() {
    const box = $("clusters");
    box.innerHTML = "";
    const heat = heatRamp();
    const zones = d.zones;
    d.clusters.forEach((c, i) => {
      const card = h("div", { class: "panel" });
      const title = h("h3", {}, h("span", { class: "swatch", style: `background:${COLORS[i]}` }), c.name);
      const court = h("div", { class: "chart" });
      const bars = h("div", { class: "chart" });
      const ex = h("p", { class: "faint", style: "font-size:13px;margin:10px 0 0" }, (c.examples[era] || []).join(", ") || "No players in this era");
      card.append(title, h("div", { class: "sub" }, c.blurb), court, bars, ex);
      box.append(card);

      // hexbin court (feet; baseline at top)
      const svg = svgRoot(court, 100, 100, `${c.name} shot locations`);
      svg.setAttribute("viewBox", "-1 -1 52 34");
      halfCourt(s("g", {}, svg));
      const size = 1.2; // 12 tenths of a foot
      const max = Math.max(...c.hex.map((b) => b[2]));
      const g = s("g", {}, svg);
      for (const [q, r, v] of c.hex) {
        const X = size * Math.sqrt(3) * (q + r / 2), Y = size * 1.5 * r;
        const fx = 25 + X, fy = 5.25 + Y;
        if (fy > 33) continue;
        const k = Math.sqrt(v / max);
        s("path", { d: hexPath(size * (0.45 + 0.5 * k)), transform: `translate(${fx.toFixed(2)} ${fy.toFixed(2)})`, fill: heat(0.15 + 0.85 * k) }, g);
      }
      // zone bars
      const W = 300, rowH = 15, m = { l: 128, r: 40 };
      const bsvg = svgRoot(bars, W, zones.length * rowH + 6, `${c.name} shot mix`);
      const x = linear([0, 0.75], [m.l, W - m.r]);
      zones.forEach((z, j) => {
        const v = c.centre[j], y = 3 + j * rowH;
        s("text", { x: m.l - 6, y: y + 10, "text-anchor": "end", style: "font-size:10.5px" }, bsvg).textContent = z.label;
        s("rect", { x: m.l, y: y + 2, width: Math.max(1, x(v) - m.l), height: rowH - 5, rx: 2, fill: COLORS[i] }, bsvg);
        s("text", { x: x(v) + 4, y: y + 10, style: "font: 10.5px var(--mono)" }, bsvg).textContent = pct(v);
      });
    });
  }

  function eraPicker() {
    const pick = $("era-pick");
    pick.innerHTML = "";
    for (const e of d.eras) {
      const b = h("button", { type: "button", "aria-pressed": e === era ? "true" : "false" }, `Examples from ${ERA_LABEL[e]}`);
      b.addEventListener("click", () => { era = e; eraPicker(); drawClusters(); });
      pick.append(b);
    }
  }

  function drawPlayers() {
    const q = $("q").value.trim().toLowerCase();
    const rows = d.players.filter((p) => !q || p[0].toLowerCase().includes(q)).slice(0, q ? 200 : 60);
    const zones = d.zones.map((z) => z.key);
    const threes = (p) => p[6 + zones.indexOf("corner3")] + p[6 + zones.indexOf("wing3")] + p[6 + zones.indexOf("top3")];
    const rim = (p) => p[6 + zones.indexOf("rim")];
    $("players").innerHTML = `<thead><tr><th>Player</th><th>Season</th><th>Archetype</th><th class="n">FGA</th><th class="n">Rim</th><th class="n">3PT</th><th class="n">eFG</th></tr></thead><tbody>` +
      rows.map((p) => `<tr><td>${p[0]}</td><td class="num">${p[1]}</td><td><span class="swatch" style="background:${COLORS[p[3]]}"></span>${d.clusters[p[3]].name}</td><td class="n">${p[4]}</td><td class="n">${pct(rim(p))}</td><td class="n">${pct(threes(p))}</td><td class="n">${pct(p[5], 1)}</td></tr>`).join("") +
      (rows.length ? "" : `<tr><td colspan="7" class="faint">No player matches.</td></tr>`) + `</tbody>`;
  }

  function drawEfg() {
    const W = 520, H = 280, m = { l: 150, r: 20, t: 10, b: 30 };
    const svg = svgRoot($("efg"), W, H, "eFG% by archetype and era");
    const vals = d.clusters.flatMap((c) => Object.values(c.efg));
    const x = linear([0.44, 0.6], [m.l, W - m.r]);
    for (const t of ticks(0.44, 0.6, 4)) {
      s("line", { x1: x(t), x2: x(t), y1: m.t, y2: H - m.b, stroke: "var(--line)" }, svg);
      s("text", { x: x(t), y: H - 10, "text-anchor": "middle" }, svg).textContent = pct(t);
    }
    const rowH = (H - m.t - m.b) / d.clusters.length;
    const eraStyle = { "1999-02": ["var(--surface)", "var(--ink-3)"], "2008-11": ["var(--ink-3)", "var(--ink-3)"], "2016-19": ["var(--ink)", "var(--ink)"] };
    d.clusters.forEach((c, i) => {
      const y = m.t + i * rowH + rowH / 2;
      s("text", { x: m.l - 10, y: y + 4, "text-anchor": "end", class: "lbl" }, svg).textContent = c.name;
      const v = d.eras.map((e) => c.efg[e]).filter((v) => v != null);
      s("line", { x1: x(Math.min(...v)), x2: x(Math.max(...v)), y1: y, y2: y, stroke: COLORS[i], "stroke-width": 3, opacity: 0.5 }, svg);
      for (const e of d.eras) {
        if (c.efg[e] == null) continue;
        const [fill, stroke] = eraStyle[e];
        const dot = s("circle", { cx: x(c.efg[e]), cy: y, r: 6, fill, stroke, "stroke-width": 2 }, svg);
        dot.addEventListener("pointermove", (ev) => tip(`<b>${c.name}</b>, ${ERA_LABEL[e]}<br>eFG ${pct(c.efg[e], 1)}`, ev));
        dot.addEventListener("pointerleave", hideTip);
      }
    });
    $("efg-legend").innerHTML = d.eras.map((e) => `<span><i class="sq" style="background:${eraStyle[e][0]};border:2px solid ${eraStyle[e][1]};border-radius:50%"></i>${ERA_LABEL[e]}</span>`).join("");
  }

  function drawElbow() {
    const W = 420, H = 200, m = { l: 50, r: 10, t: 10, b: 30 };
    const svg = svgRoot($("elbow"), W, H, "Elbow plot");
    const ks = d.elbow.map((e) => e.k), v = d.elbow.map((e) => e.inertia);
    const x = linear([ks[0], ks.at(-1)], [m.l, W - m.r]);
    const y = linear([0, Math.max(...v)], [H - m.b, m.t]);
    for (const t of ticks(0, Math.max(...v), 3)) {
      s("line", { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), stroke: "var(--line)" }, svg);
      s("text", { x: m.l - 8, y: y(t) + 4, "text-anchor": "end" }, svg).textContent = t;
    }
    for (const k of ks) s("text", { x: x(k), y: H - 10, "text-anchor": "middle" }, svg).textContent = k;
    s("path", { d: d.elbow.map((e, i) => `${i ? "L" : "M"}${x(e.k)},${y(e.inertia)}`).join(""), fill: "none", stroke: "var(--s1)", "stroke-width": 2 }, svg);
    for (const e of d.elbow) s("circle", { cx: x(e.k), cy: y(e.inertia), r: e.k === 5 ? 6 : 3.5, fill: e.k === 5 ? "var(--accent)" : "var(--s1)", stroke: "var(--surface)", "stroke-width": 2 }, svg);
  }

  $("q").addEventListener("input", drawPlayers);
  const all = () => { drawEras(); eraPicker(); drawClusters(); drawPlayers(); drawEfg(); drawElbow(); };
  all();
  onTheme(all);
});

import { chrome, load, s, svgRoot, h, linear, pct, onTheme, tip, hideTip, svgPoint, clock, ticks } from "./common.js";
import { prob, legacyProb } from "./wp-model.js";

chrome("winprob");
const $ = (id) => document.getElementById(id);

function erf(x) {
  const t = 1 / (1 + 0.3275911 * Math.abs(x));
  const y = 1 - ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x);
  return x >= 0 ? y : -y;
}
function scoreClock(t, margin) {
  const left = t >= 0 ? t : 300 - ((-t) % 300 || 300);
  const r = Math.max(left / 2880, 1e-4);
  const z = (margin + 3.78 * r) / (20.3 * Math.sqrt(r));
  return 0.5 * (1 + erf(z / Math.SQRT2));
}

load("winprob").then((d) => {
  let game = 0;
  const stats = () => {
    const last = d.brier.find((b) => b.phase === "Last minute");
    const ot = d.brier.find((b) => b.phase === "Overtime");
    $("wp-stats").innerHTML = [
      ["Possession right", `<span class="then-now"><span class="then">${pct(d.possession.legacy)}</span>${pct(d.possession.rebuilt)}</span>`, `checked before ${d.possession_n.toLocaleString()} shots`],
      ["Brier, last minute", `<span class="then-now"><span class="then">${last.legacy}</span>${last.rebuilt}</span>`, `${pct(1 - last.rebuilt / last.legacy)} lower error`],
      ["Brier, overtime", `<span class="then-now"><span class="then">${ot.legacy}</span>${ot.rebuilt}</span>`, `${pct(1 - ot.rebuilt / ot.legacy)} lower error`],
      ["Training games", d.games.train.toLocaleString(), `${d.train[0]} to ${d.train.at(-1)}; tested on ${d.games.test.toLocaleString()} from ${d.test}`],
    ].map(([k, v, dd]) => `<div class="stat"><div class="k">${k}</div><div class="v">${v}</div><div class="d">${dd}</div></div>`).join("");
  };

  const pick = $("game-pick");
  d.examples.forEach((e, i) => {
    const b = h("button", { type: "button", "aria-pressed": i === 0 ? "true" : "false" }, `${e.label}`);
    b.addEventListener("click", () => { game = i; [...pick.children].forEach((c, j) => c.setAttribute("aria-pressed", j === i)); drawGame(); });
    pick.append(b);
  });

  function drawGame() {
    const e = d.examples[game];
    const n = e.t.length;
    const pNew = e.t.map((t, i) => prob(d.rebuilt, t, e.margin[i], e.ball[i]));
    const pOld = e.t.map((t, i) => legacyProb(d.legacy, t, e.margin[i], e.legacy_ball[i]));
    const W = 960, H = 300, m = { l: 48, r: 56, t: 14, b: 26 };
    const elapsed = (t) => (t >= 0 ? 2880 - t : 2880 - t);
    const x = linear([0, elapsed(e.t[n - 1])], [m.l, W - m.r]);
    const y = linear([0, 1], [H - m.b, m.t]);
    const svg = svgRoot($("wp-chart"), W, H, `Win probability, ${e.away} at ${e.home}`);
    for (const v of [0, 0.25, 0.5, 0.75, 1]) {
      s("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), stroke: v === 0.5 ? "var(--line-2)" : "var(--line)", "stroke-dasharray": v === 0.5 ? "4 3" : null }, svg);
      s("text", { x: m.l - 8, y: y(v) + 4, "text-anchor": "end" }, svg).textContent = pct(v);
    }
    const periods = [];
    for (let q = 1; q <= 4; q++) periods.push([`Q${q}`, (q - 1) * 720]);
    for (let o = 0; 2880 + o * 300 < elapsed(e.t[n - 1]); o++) periods.push([`OT${o ? o + 1 : ""}`, 2880 + o * 300]);
    for (const [lab, el] of periods) {
      s("line", { x1: x(el), x2: x(el), y1: m.t, y2: H - m.b, stroke: "var(--line)" }, svg);
      s("text", { x: x(el) + 6, y: H - 8 }, svg).textContent = lab;
    }
    s("text", { x: W - m.r + 6, y: y(0.96) + 4, class: "lbl-strong" }, svg).textContent = e.home;
    s("text", { x: W - m.r + 6, y: y(0.04) + 4, class: "lbl-strong" }, svg).textContent = e.away;
    const path = (p) => p.map((v, i) => `${i ? "L" : "M"}${x(elapsed(e.t[i])).toFixed(1)},${y(v).toFixed(1)}`).join("");
    s("path", { d: path(pOld), fill: "none", stroke: "var(--ink-3)", "stroke-width": 1.5, "stroke-dasharray": "5 4" }, svg);
    s("path", { d: path(pNew), fill: "none", stroke: "var(--s1)", "stroke-width": 2 }, svg);
    $("wp-legend").innerHTML = `<span><i style="background:var(--s1)"></i>Rebuilt (${e.home} win chance)</span><span><i class="dash" style="color:var(--ink-3)"></i>2020 model</span><span class="faint">Final: ${e.home} ${e.final_margin > 0 ? "won" : "lost"} by ${Math.abs(e.final_margin)}</span>`;

    // margin
    const H2 = 120;
    const mx = Math.max(10, ...e.margin.map(Math.abs));
    const y2 = linear([-mx, mx], [H2 - 20, 8]);
    const svg2 = svgRoot($("margin-chart"), W, H2, "Score margin");
    s("line", { x1: m.l, x2: W - m.r, y1: y2(0), y2: y2(0), stroke: "var(--line-2)" }, svg2);
    for (const v of ticks(-mx, mx, 4)) if (v) s("text", { x: m.l - 8, y: y2(v) + 4, "text-anchor": "end" }, svg2).textContent = v > 0 ? `+${v}` : v;
    s("text", { x: W - m.r + 6, y: y2(mx * 0.6) + 4 }, svg2).textContent = `${e.home} lead`;
    s("path", { d: e.margin.map((v, i) => `${i ? "L" : "M"}${x(elapsed(e.t[i])).toFixed(1)},${y2(v).toFixed(1)}`).join(""), fill: "none", stroke: "var(--ink-2)", "stroke-width": 1.5 }, svg2);

    // hover
    for (const [sv, yy] of [[svg, y], [svg2, null]]) {
      const cur = s("line", { y1: 0, y2: sv === svg ? H - m.b : H2 - 20, stroke: "var(--ink)", opacity: 0, "stroke-width": 1 }, sv);
      const dot = sv === svg ? s("circle", { r: 4.5, fill: "var(--s1)", stroke: "var(--surface)", "stroke-width": 2, opacity: 0 }, sv) : null;
      const hit = s("rect", { x: m.l, y: 0, width: W - m.l - m.r, height: sv === svg ? H : H2, fill: "transparent" }, sv);
      sv._cur = cur; sv._dot = dot;
      hit.addEventListener("pointermove", (ev) => {
        const p = svgPoint(sv, ev);
        const el = x.invert(p.x);
        let i = 0, lo = 0, hi = n - 1;
        while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (elapsed(e.t[mid]) <= el) lo = mid; else hi = mid; }
        i = lo;
        for (const S of [svg, svg2]) {
          S._cur.setAttribute("x1", x(elapsed(e.t[i]))); S._cur.setAttribute("x2", x(elapsed(e.t[i]))); S._cur.setAttribute("opacity", 0.4);
        }
        svg._dot.setAttribute("cx", x(elapsed(e.t[i]))); svg._dot.setAttribute("cy", y(pNew[i])); svg._dot.setAttribute("opacity", 1);
        const lead = e.margin[i];
        tip(`<b>${clock(e.t[i])}</b> · ${lead === 0 ? "tied" : `${lead > 0 ? e.home : e.away} by ${Math.abs(lead)}`} · ${e.ball[i] ? e.home : e.away} ball<div class="row"><span><span class="sw" style="background:var(--s1)"></span>Rebuilt</span><span>${pct(pNew[i], 1)}</span></div><div class="row"><span><span class="sw" style="background:var(--ink-3)"></span>2020</span><span>${pct(pOld[i], 1)}</span></div>`, ev);
      });
      hit.addEventListener("pointerleave", () => { hideTip(); for (const S of [svg, svg2]) S._cur.setAttribute("opacity", 0); svg._dot.setAttribute("opacity", 0); });
    }
  }

  function drawCoef() {
    const W = 520, H = 260, m = { l: 44, r: 14, t: 14, b: 34 };
    const svg = svgRoot($("coef"), W, H, "Possession coefficient over the game");
    const x = linear([0, 2880], [m.l, W - m.r]);
    const vals = [...d.legacy.bb, ...d.rebuilt.bb.filter((_, i) => d.rebuilt.t[i] >= 0)];
    const y = linear([Math.min(-0.6, ...vals), Math.max(1, ...vals)], [H - m.b, m.t]);
    for (const v of ticks(...y.domain, 5)) {
      s("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), stroke: v === 0 ? "var(--line-2)" : "var(--line)" }, svg);
      s("text", { x: m.l - 8, y: y(v) + 4, "text-anchor": "end" }, svg).textContent = v.toFixed(1);
    }
    for (const q of [0, 1, 2, 3]) s("text", { x: x(q * 720 + 360), y: H - 10, "text-anchor": "middle" }, svg).textContent = `Q${q + 1}`;
    for (const q of [1, 2, 3]) s("line", { x1: x(2880 - q * 720), x2: x(2880 - q * 720), y1: m.t, y2: H - m.b, stroke: "var(--line)" }, svg);
    const line = (tab, color, dash, w) => {
      const pts = tab.t.map((t, i) => [t, tab.bb[i]]).filter(([t]) => t >= 0);
      s("path", { d: pts.map(([t, v], i) => `${i ? "L" : "M"}${x(2880 - t).toFixed(1)},${y(v).toFixed(1)}`).join(""), fill: "none", stroke: color, "stroke-width": w, "stroke-dasharray": dash }, svg);
    };
    line(d.legacy, "var(--ink-3)", null, 1);
    line(d.rebuilt, "var(--s1)", null, 2);
    $("coef-legend").innerHTML = `<span><i style="background:var(--s1)"></i>Rebuilt</span><span><i style="background:var(--ink-3)"></i>2020 model</span>`;
    const hit = s("rect", { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: "transparent" }, svg);
    hit.addEventListener("pointermove", (ev) => {
      const t = 2880 - x.invert(svgPoint(svg, ev).x);
      const at = (tab) => { let i = 0; for (let j = 0; j < tab.t.length; j++) if (tab.t[j] >= 0 && Math.abs(tab.t[j] - t) < Math.abs(tab.t[i] - t)) i = j; return i; };
      const a = at(d.rebuilt), b = at(d.legacy);
      tip(`<b>${clock(t)}</b><div class="row"><span>Rebuilt</span><span>${d.rebuilt.bb[a].toFixed(2)}</span></div><div class="row"><span>2020</span><span>${d.legacy.bb[b].toFixed(2)}</span></div><div class="row"><span>≈ points of lead</span><span>${(d.rebuilt.bb[a] / d.rebuilt.bm[a]).toFixed(1)}</span></div>`, ev);
    });
    hit.addEventListener("pointerleave", hideTip);
  }

  function drawBrier() {
    const rows = d.brier.map((b) => {
      const best = Math.min(b.legacy, b.rebuilt, b.scoreclock);
      const td = (v) => `<td class="n${v === best ? " best" : ""}">${v.toFixed(4)}</td>`;
      return `<tr${b.phase === "Whole game" ? ' class="hl"' : ""}><td>${b.phase}</td><td class="n">${b.n.toLocaleString()}</td>${td(b.legacy)}${td(b.rebuilt)}${td(b.scoreclock)}</tr>`;
    });
    $("brier").innerHTML = `<thead><tr><th>Phase</th><th class="n">Snapshots</th><th class="n">2020</th><th class="n">Rebuilt</th><th class="n">Score + clock</th></tr></thead><tbody>${rows.join("")}</tbody>`;
  }

  function drawCal() {
    const W = 420, H = 300, m = { l: 44, r: 14, t: 12, b: 36 };
    const svg = svgRoot($("cal"), W, H, "Calibration in the last five minutes");
    const x = linear([0, 1], [m.l, W - m.r]), y = linear([0, 1], [H - m.b, m.t]);
    for (const v of [0, 0.25, 0.5, 0.75, 1]) {
      s("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), stroke: "var(--line)" }, svg);
      s("text", { x: m.l - 8, y: y(v) + 4, "text-anchor": "end" }, svg).textContent = pct(v);
      s("text", { x: x(v), y: H - m.b + 16, "text-anchor": "middle" }, svg).textContent = pct(v);
    }
    s("text", { x: (m.l + W - m.r) / 2, y: H - 4, "text-anchor": "middle", class: "lbl" }, svg).textContent = "Predicted";
    s("line", { x1: x(0), y1: y(0), x2: x(1), y2: y(1), stroke: "var(--line-2)", "stroke-dasharray": "4 3" }, svg);
    const series = [["legacy", "var(--ink-3)", "2020 model"], ["rebuilt", "var(--s1)", "Rebuilt"]];
    for (const [k, color] of series) {
      const c = d.calibration[k];
      s("path", { d: c.map((b, i) => `${i ? "L" : "M"}${x(b.pred)},${y(b.actual)}`).join(""), fill: "none", stroke: color, "stroke-width": 2 }, svg);
      for (const b of c) {
        s("circle", { cx: x(b.pred), cy: y(b.actual), r: 4.5, fill: color, stroke: "var(--surface)", "stroke-width": 2 }, svg);
        const hit = s("circle", { cx: x(b.pred), cy: y(b.actual), r: 12, fill: "transparent" }, svg);
        hit.addEventListener("pointermove", (ev) => tip(`<b>${series.find((q) => q[0] === k)[2]}</b><br>predicted ${pct(b.pred, 1)}, actual ${pct(b.actual, 1)}<br>${b.n.toLocaleString()} snapshots`, ev));
        hit.addEventListener("pointerleave", hideTip);
      }
    }
    $("cal-legend").innerHTML = series.map(([, c, l]) => `<span><i style="background:${c}"></i>${l}</span>`).join("") + `<span><i class="dash" style="color:var(--ink-3)"></i>perfect</span>`;
  }

  let ball = 1;
  function calc() {
    const t = +$("c-time").value, lead = +$("c-lead").value;
    $("c-time-v").textContent = clock(t);
    $("c-lead-v").textContent = lead > 0 ? `+${lead}` : lead;
    $("c-new").textContent = pct(prob(d.rebuilt, t, lead, ball), 1);
    $("c-old").textContent = pct(legacyProb(d.legacy, t, lead, ball), 1);
    $("c-sc").textContent = pct(scoreClock(t, lead), 1);
  }
  $("c-time").addEventListener("input", calc);
  $("c-lead").addEventListener("input", calc);
  for (const b of $("c-ball").children) b.addEventListener("click", () => { ball = +b.dataset.v; [...$("c-ball").children].forEach((c) => c.setAttribute("aria-pressed", c === b)); calc(); });

  const all = () => { stats(); drawGame(); drawCoef(); drawBrier(); drawCal(); calc(); };
  all();
  onTheme(all);
});

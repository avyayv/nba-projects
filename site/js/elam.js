import { chrome, s, svgRoot, h, linear, pct, heatRamp, onTheme, tip, hideTip, ticks } from "./common.js";
import { winTable, shotMix, OT_POSSESSION } from "./elam-solver.js";

chrome("elam");

const $ = (id) => document.getElementById(id);
const LEAGUE_3 = 0.375; // overtime share of shots that are threes
const state = { T: 11, a: -1, b: -1, x: 4, y: 8 };

function dists() {
  const pa = state.a < 0 ? OT_POSSESSION : shotMix(state.a / 100);
  const pb = state.b < 0 ? OT_POSSESSION : shotMix(state.b / 100);
  return [pa, pb];
}

function drawGrid() {
  const { T } = state;
  const [pa, pb] = dists();
  const tab = winTable(T, pa, pb);
  const W = 520, m = { l: 46, t: 10, r: 10, b: 44 };
  const cell = (W - m.l - m.r) / T;
  const H = m.t + cell * T + m.b;
  const svg = svgRoot($("grid"), W, H, `Elam ending win probability grid to ${T}`);
  const c = heatRamp();
  const showText = cell >= 26;
  for (let x = 0; x < T; x++) for (let y = 0; y < T; y++) {
    const p = tab[x][y];
    const gx = m.l + y * cell, gy = m.t + (T - 1 - x) * cell;
    const r = s("rect", { x: gx + 1, y: gy + 1, width: cell - 2, height: cell - 2, rx: Math.min(4, cell / 6), fill: c(p), style: "cursor:pointer" }, svg);
    if (x === state.x && y === state.y) s("rect", { x: gx, y: gy, width: cell, height: cell, rx: 5, fill: "none", stroke: "var(--ink)", "stroke-width": 2 }, svg);
    if (showText) {
      const t = s("text", { x: gx + cell / 2, y: gy + cell / 2 + 4, "text-anchor": "middle", style: `font: 500 ${Math.min(11, cell / 3.2)}px var(--mono); fill: ${p > 0.62 ? "var(--surface)" : "var(--ink-2)"}; pointer-events:none` }, svg);
      t.textContent = Math.round(p * 100);
    }
    r.addEventListener("pointermove", (ev) => tip(`<b>${x}–${y}</b>, ${x} has the ball<br>wins ${pct(p, 1)} of the time`, ev));
    r.addEventListener("pointerleave", hideTip);
    r.addEventListener("click", () => { state.x = x; state.y = y; render(); });
  }
  const step = T > 14 ? 2 : 1;
  for (let i = 0; i < T; i += step) {
    s("text", { x: m.l - 8, y: m.t + (T - 1 - i) * cell + cell / 2 + 4, "text-anchor": "end" }, svg).textContent = i;
    s("text", { x: m.l + i * cell + cell / 2, y: m.t + T * cell + 16, "text-anchor": "middle" }, svg).textContent = i;
  }
  s("text", { x: m.l + (T * cell) / 2, y: H - 6, "text-anchor": "middle", class: "lbl" }, svg).textContent = "Score of the team without the ball →";
  const yl = s("text", { x: 12, y: m.t + (T * cell) / 2, "text-anchor": "middle", class: "lbl", transform: `rotate(-90 12 ${m.t + (T * cell) / 2})` }, svg);
  yl.textContent = "Score with the ball →";

  $("grid-legend").innerHTML = `<span>Win chance for the team with the ball:</span>` +
    [0, 0.25, 0.5, 0.75, 1].map((v) => `<span><i class="sq" style="background:${c(v)};border:1px solid var(--line)"></i>${pct(v)}</span>`).join("");

  const p = tab[state.x][state.y];
  $("pick-label").textContent = `With the ball, ${state.x} to ${state.y} (first to ${T})`;
  $("pick-v").innerHTML = `${pct(p, 1)} <small>vs ${pct(1 - p, 1)}</small>`;
  const even = tab[state.x][state.x];
  $("pick-d").textContent = state.x === state.y
    ? `Tied with the ball: the first possession is worth ${pct(p - 0.5, 1)} over a coin flip.`
    : `Click any square to change the score.`;
}

function drawLead() {
  // 2020 data: regular OT, 4-point lead, trailing team has the ball.
  const ot = [["4:20", 0.743], ["3:40", 0.765], ["3:00", 0.791], ["2:20", 0.832], ["1:40", 0.878], ["1:00", 0.919], ["0:20", 0.963]];
  const tab = winTable(11);
  const elam = [0, 1, 2, 3, 4, 5, 6].map((i) => [`${i}–${i + 4}`, 1 - tab[i][i + 4]]);
  const W = 520, H = 280, m = { l: 44, r: 12, t: 16, b: 52 };
  const svg = svgRoot($("lead"), W, H, "Four-point lead: regular overtime vs Elam ending");
  const y = linear([0.7, 1], [H - m.b, m.t]);
  const half = (W - m.l - m.r) / 2;
  for (const t of [0.7, 0.8, 0.9, 1]) {
    s("line", { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), stroke: "var(--line)" }, svg);
    s("text", { x: m.l - 8, y: y(t) + 4, "text-anchor": "end" }, svg).textContent = pct(t);
  }
  const series = [[ot, "var(--s1)", "Regular OT, time left", 0], [elam, "var(--s2)", "Elam, score (target 11)", 1]];
  for (const [pts, color, label, k] of series) {
    const x0 = m.l + k * half + 18, x1 = m.l + (k + 1) * half - 18;
    const x = (i) => x0 + (i * (x1 - x0)) / (pts.length - 1);
    s("path", { d: pts.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p[1])}`).join(""), fill: "none", stroke: color, "stroke-width": 2 }, svg);
    pts.forEach((p, i) => {
      const c = s("circle", { cx: x(i), cy: y(p[1]), r: 5, fill: color, stroke: "var(--surface)", "stroke-width": 2 }, svg);
      const hit = s("circle", { cx: x(i), cy: y(p[1]), r: 14, fill: "transparent" }, svg);
      hit.addEventListener("pointermove", (ev) => tip(`<b>${p[0]}</b><br>leader wins ${pct(p[1], 1)}`, ev));
      hit.addEventListener("pointerleave", hideTip);
      if (i % 2 === 0) s("text", { x: x(i), y: H - m.b + 16, "text-anchor": "middle" }, svg).textContent = p[0];
    });
    s("text", { x: (x0 + x1) / 2, y: H - 10, "text-anchor": "middle", class: "lbl-strong" }, svg).textContent = label;
  }
  s("line", { x1: m.l + half, x2: m.l + half, y1: m.t, y2: H - m.b + 4, stroke: "var(--line-2)", "stroke-dasharray": "3 3" }, svg);
  $("lead-legend").innerHTML = `<span><i style="background:var(--s1)"></i>Regular overtime (observed, 2011–19)</span><span><i style="background:var(--s2)"></i>Elam ending (exact)</span>`;
}

function drawThrees() {
  const W = 520, H = 280, m = { l: 44, r: 16, t: 16, b: 40 };
  const svg = svgRoot($("threes"), W, H, "Win probability by three-point share");
  const pts = [];
  for (let r = 0; r <= 100; r += 2) {
    // our team = B (without the ball at 0-0). P(B wins) = 1 - A[0][0] with A = league, B = mix.
    const tab = winTable(11, shotMix(LEAGUE_3), shotMix(r / 100));
    pts.push([r / 100, 1 - tab[0][0]]);
  }
  const x = linear([0, 1], [m.l, W - m.r]);
  const y = linear([0.38, 0.48], [H - m.b, m.t]);
  for (const t of ticks(0.38, 0.48, 5)) {
    s("line", { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), stroke: "var(--line)" }, svg);
    s("text", { x: m.l - 8, y: y(t) + 4, "text-anchor": "end" }, svg).textContent = pct(t);
  }
  for (const t of [0, 0.25, 0.5, 0.75, 1]) s("text", { x: x(t), y: H - m.b + 18, "text-anchor": "middle" }, svg).textContent = pct(t);
  s("text", { x: (m.l + W - m.r) / 2, y: H - 4, "text-anchor": "middle", class: "lbl" }, svg).textContent = "Share of shots that are threes";
  const league = 1 - winTable(11, shotMix(LEAGUE_3), shotMix(LEAGUE_3))[0][0];
  s("line", { x1: m.l, x2: W - m.r, y1: y(league), y2: y(league), stroke: "var(--ink-3)", "stroke-dasharray": "4 3" }, svg);
  s("text", { x: W - m.r, y: y(league) - 6, "text-anchor": "end", class: "lbl" }, svg).textContent = `league mix (37.5% threes): ${pct(league, 1)}`;
  s("path", { d: pts.map((p, i) => `${i ? "L" : "M"}${x(p[0])},${y(p[1])}`).join(""), fill: "none", stroke: "var(--s1)", "stroke-width": 2.5 }, svg);
  const cross = s("line", { y1: m.t, y2: H - m.b, stroke: "var(--ink-3)", opacity: 0 }, svg);
  const dot = s("circle", { r: 5, fill: "var(--s1)", stroke: "var(--surface)", "stroke-width": 2, opacity: 0 }, svg);
  const hit = s("rect", { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: "transparent" }, svg);
  hit.addEventListener("pointermove", (ev) => {
    const pt = svg.createSVGPoint(); pt.x = ev.clientX; pt.y = ev.clientY;
    const p = pt.matrixTransform(svg.getScreenCTM().inverse());
    const i = Math.round(Math.max(0, Math.min(1, x.invert(p.x))) * 50);
    const [r, v] = pts[i];
    cross.setAttribute("x1", x(r)); cross.setAttribute("x2", x(r)); cross.setAttribute("opacity", 1);
    dot.setAttribute("cx", x(r)); dot.setAttribute("cy", y(v)); dot.setAttribute("opacity", 1);
    tip(`<b>${pct(r)} threes</b><br>wins ${pct(v, 1)}`, ev);
  });
  hit.addEventListener("pointerleave", () => { hideTip(); cross.setAttribute("opacity", 0); dot.setAttribute("opacity", 0); });
}

function render() {
  state.x = Math.min(state.x, state.T - 1);
  state.y = Math.min(state.y, state.T - 1);
  $("t-v").textContent = state.T;
  $("a-v").textContent = state.a < 0 ? "league" : `${state.a}%`;
  $("b-v").textContent = state.b < 0 ? "league" : `${state.b}%`;
  drawGrid();
}

$("t").addEventListener("input", (e) => { state.T = +e.target.value; render(); });
$("a").addEventListener("input", (e) => { state.a = +e.target.value; render(); });
$("b").addEventListener("input", (e) => { state.b = +e.target.value; render(); });
$("reset").addEventListener("click", () => {
  Object.assign(state, { T: 11, a: -1, b: -1, x: 4, y: 8 });
  $("t").value = 11; $("a").value = 40; $("b").value = 40; render();
});
$("a").value = 40; $("b").value = 40; // slider rests near the league rate (37.5% threes)
const all = () => { render(); drawLead(); drawThrees(); };
all();
onTheme(all);

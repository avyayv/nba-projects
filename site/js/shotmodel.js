import { chrome, load, s, svgRoot, h, linear, pct, onTheme, tip, hideTip, ticks, fixed } from "./common.js";
import { replay } from "./replay.js";

chrome("shotmodel");
const $ = (id) => document.getElementById(id);

// Evaluate XGBoost's JSON tree dump. Thresholds compare in float32, as XGBoost does.
const f32 = Math.fround;
function evalTree(node, row) {
  while (node.leaf === undefined) {
    const v = row[node.split];
    const next = f32(v) < f32(node.split_condition) ? node.yes : node.no;
    node = node.children.find((c) => c.nodeid === next);
  }
  return node.leaf;
}
const predict = (model, row) => 1 / (1 + Math.exp(-(model.base_margin + model.trees.reduce((a, t) => a + evalTree(t, row), 0))));

Promise.all([load("shotmodel"), load("tracking")]).then(([d, tr]) => {
  replay($("replay"), tr, { heightChart: $("height"), autoplay: false });
  const feats = d.features;
  const label = Object.fromEntries(feats.map((f) => [f.key, f.label]));
  $("auc").textContent = d.auc.toFixed(3);
  $("auc-pct").textContent = pct(d.auc, 1);

  function stats() {
    $("sm-stats").innerHTML = [
      ["Shots rebuilt", d.n_all.toLocaleString(), `from ${d.n_games} tracked games (poster: ${d.rebuild.poster_n.toLocaleString()})`],
      ["Match the scorer's distance", pct(d.distance_agreement), "within 3 ft of the play-by-play"],
      ["Jumpers modelled", d.n.toLocaleString(), `16–30 ft, ${pct(d.make_rate, 1)} made`],
      ["Held-out AUC", d.auc.toFixed(3), `log loss ${d.logloss} vs ${d.logloss_base} constant`],
    ].map(([k, v, dd]) => `<div class="stat"><div class="k">${k}</div><div class="v">${v}</div><div class="d">${dd}</div></div>`).join("");
  }

  function compare(el, bins, a, b, fmtBin, labelX, yr) {
    const W = 520, H = 280, m = { l: 44, r: 14, t: 12, b: 42 };
    const svg = svgRoot(el, W, H, labelX);
    const nb = bins.length - 1;
    const x = linear([0, nb], [m.l, W - m.r]);
    const y = linear(yr, [H - m.b, m.t]);
    for (const t of ticks(...yr, 4)) {
      s("line", { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), stroke: "var(--line)" }, svg);
      s("text", { x: m.l - 8, y: y(t) + 4, "text-anchor": "end" }, svg).textContent = pct(t);
    }
    const bw = (W - m.l - m.r) / nb;
    for (let i = 0; i < nb; i++) s("text", { x: x(i) + bw / 2, y: H - m.b + 16, "text-anchor": "middle" }, svg).textContent = fmtBin(bins[i], bins[i + 1]);
    s("text", { x: (m.l + W - m.r) / 2, y: H - 4, "text-anchor": "middle", class: "lbl" }, svg).textContent = labelX;
    const series = [[a, "var(--ink-3)", "Poster data", 0], [b, "var(--s1)", "Rebuilt", 1]];
    const gw = (bw - 8) / 2;
    for (const [vals, color, name, k] of series) {
      vals.forEach((v, i) => {
        if (v == null) return;
        const bx = x(i) + 4 + k * gw;
        const r = s("rect", { x: bx + 1, y: y(v), width: gw - 2, height: Math.max(0, y(yr[0]) - y(v)), rx: 3, fill: color }, svg);
        r.addEventListener("pointermove", (ev) => tip(`<b>${name}</b>, ${fmtBin(bins[i], bins[i + 1])} ft<br>${pct(v, 1)} made`, ev));
        r.addEventListener("pointerleave", hideTip);
      });
    }
  }

  function drawCompare() {
    $("dist-legend").innerHTML = `<span><i class="sq" style="background:var(--ink-3)"></i>Poster data</span><span><i class="sq" style="background:var(--s1)"></i>Rebuilt</span>`;
    const R = d.rebuild;
    compare($("by-dist"), R.distance_bins, R.poster_by_distance, R.rebuilt_by_distance, (a, b) => `${a}–${b}`, "Shot distance (ft)", [0.2, 0.75]);
    compare($("by-def"), R.defender_bins, R.poster_by_defender, R.rebuilt_by_defender, (a, b) => `${a}–${b}`, "Nearest defender at release (ft)", [0.2, 0.45]);
  }

  function drawImportance() {
    const sorted = [...feats].sort((a, b) => b.importance - a.importance);
    const W = 520, rowH = 40, m = { l: 210, r: 50, t: 6 };
    const H = m.t + sorted.length * rowH;
    const svg = svgRoot($("importance"), W, H, "Feature importance");
    const x = linear([0, Math.max(...sorted.map((f) => f.importance)) * 1.1], [m.l, W - m.r]);
    sorted.forEach((f, i) => {
      const y = m.t + i * rowH;
      s("text", { x: m.l - 10, y: y + rowH / 2 + 4, "text-anchor": "end", class: "lbl" }, svg).textContent = f.label;
      s("rect", { x: m.l, y: y + 8, width: Math.max(2, x(f.importance) - m.l), height: rowH - 16, rx: 4, fill: i === 0 ? "var(--accent)" : "var(--s1)" }, svg);
      s("text", { x: x(f.importance) + 6, y: y + rowH / 2 + 4, style: "font: 12px var(--mono)" }, svg).textContent = f.importance.toFixed(3);
    });
  }

  let beeFeat = "defender_dist";
  for (const f of feats) $("bee-feat").append(h("option", { value: f.key, selected: f.key === beeFeat }, f.label));
  $("bee-feat").addEventListener("change", (e) => { beeFeat = e.target.value; drawBee(); });
  function drawBee() {
    const b = d.beeswarm[beeFeat];
    const f = feats.find((q) => q.key === beeFeat);
    const W = 520, H = 280, m = { l: 48, r: 14, t: 12, b: 40 };
    const svg = svgRoot($("bee"), W, H, `SHAP values for ${f.label}`);
    const lo = f.range[0], hi = f.range[1];
    const x = linear([lo, hi], [m.l, W - m.r]);
    const ys = b.shap;
    const ext = Math.max(0.3, ...ys.map(Math.abs));
    const y = linear([-ext, ext], [H - m.b, m.t]);
    for (const t of ticks(-ext, ext, 4)) {
      s("line", { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), stroke: t === 0 ? "var(--line-2)" : "var(--line)" }, svg);
      s("text", { x: m.l - 8, y: y(t) + 4, "text-anchor": "end" }, svg).textContent = t > 0 ? `+${t}` : t;
    }
    for (const t of ticks(lo, hi, 5)) s("text", { x: x(t), y: H - m.b + 16, "text-anchor": "middle" }, svg).textContent = beeFeat === "fg3_pct" ? pct(t) : t;
    s("text", { x: (m.l + W - m.r) / 2, y: H - 4, "text-anchor": "middle", class: "lbl" }, svg).textContent = f.label;
    const g = s("g", {}, svg);
    b.x.forEach((v, i) => {
      if (v < lo || v > hi) return;
      s("circle", { cx: x(v), cy: y(ys[i]), r: 2.4, fill: ys[i] >= 0 ? "var(--s1)" : "var(--s2)", opacity: 0.45 }, g);
    });
  }

  const row = Object.fromEntries(feats.map((f) => [f.key, f.median]));
  const sliders = $("sliders");
  const STEP = { defender_dist: 0.5, closeout: 0.5, shot_dist: 0.5, height_diff: 1, fg3_pct: 0.005 };
  const FMT = { defender_dist: (v) => `${fixed(v)} ft`, closeout: (v) => `${fixed(v)} ft`, shot_dist: (v) => `${fixed(v)} ft`, height_diff: (v) => `${v > 0 ? "+" : ""}${v} in`, fg3_pct: (v) => pct(v, 1) };
  const avg = predict(d.model, row);
  for (const f of feats) {
    const out = h("span", { class: "val" });
    const inp = h("input", { type: "range", min: f.range[0], max: f.range[1], step: STEP[f.key], value: f.median, "aria-label": f.label });
    inp.addEventListener("input", () => { row[f.key] = +inp.value; update(); });
    sliders.append(h("label", { class: "field" }, h("div", { class: "field-row" }, h("span", {}, f.label), out), inp));
    f._out = out;
  }
  function update() {
    const p = predict(d.model, row);
    for (const f of feats) f._out.textContent = FMT[f.key](row[f.key]);
    $("pred").textContent = pct(p, 1);
    const diff = p - avg;
    $("pred-d").innerHTML = `<span style="color:${diff >= 0 ? "var(--pos)" : "var(--neg)"}">${diff >= 0 ? "+" : "−"}${(Math.abs(diff) * 100).toFixed(1)}</span><small> pts</small>`;
  }
  update();

  const all = () => { stats(); drawCompare(); drawImportance(); drawBee(); };
  all();
  onTheme(all);
});
